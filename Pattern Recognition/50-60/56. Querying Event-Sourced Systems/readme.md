### High-Level Intuition: Event Sourcing & Replaying State From Logs

* **State-Based vs. Event-Sourced Storage**:
  * A traditional `inventory` table overwrites `quantity` in place (`UPDATE inventory SET quantity = 55`), erasing *how* it got there.
  * An **event log** (`inventory_events`) is append-only: it records every immutable delta (`+100`, `-30`, `+10`, `-25`). Replaying those deltas chronologically reconstructs **both** the exact current stock *and* the stock level at any historical moment in time.
* **The Trick Used Here (Merging Initial Snapshot + Deltas)**:
  * Because `inventory_initialization` holds the starting balance in a separate table from `inventory_events`, the query injects `starting_quantity` **strictly onto `event_sequence = 1`** (`CASE WHEN e.event_sequence = 1 THEN i.quantity + e.quantity_change ELSE e.quantity_change END`), then runs an unbounded running `SUM` from row `1` to the latest event.

---

### Deep-Dive Execution Trace

Suppose `inventory_initialization` and `inventory_events` hold:
* **`inventory_initialization`**:
  * `(product=10, warehouse=1, starting_quantity = 100)`
  * `(product=20, warehouse=1, starting_quantity = 50)` *(Initialized, **no events yet**!)*
* **`inventory_events` for `(10, 1)`**:
  1. `10:00` (`event_id=1`): `'SHIPMENT_OUT'`, `-30`
  2. `11:00` (`event_id=2`): `'RETURN_IN'`, `+10`
  3. `12:00` (`event_id=3`): `'SHIPMENT_OUT'`, `-25`

#### Tracing `(10, 1)` Through the 4 Stages
1. **`inventory_events` CTE**: Numbers events chronologically (`ORDER BY event_time, event_id` breaks same-timestamp ties cleanly) $\rightarrow$ `event_sequence = 1, 2, 3`.
2. **`initial_inventory` CTE**: Looks up `100` for `(10, 1)`. *(Notice `(20, 1)` is missing from `inventory_events`, so it never enters `initial_inventory`!)*.
3. **`inventory_state` CTE** (`SUM(...) OVER (... ROWS UNBOUNDED PRECEDING)`):

| `event_sequence` | `event_type` | `quantity_change` | `CASE` Input to `SUM` | Running `SUM` (`current_quantity`) |
| :---: | :--- | :---: | :--- | :---: |
| `1` | `SHIPMENT_OUT` | `-30` | `100 + (-30) =` **`70`** *(Injects initial balance!)* | **`70`** |
| `2` | `RETURN_IN` | `+10` | `+10` | `70 + 10 =` **`80`** |
| `3` | `SHIPMENT_OUT` | `-25` | `-25` | `80 - 25 =` **`55`** |

4. **Outer `ROW_NUMBER() OVER (... ORDER BY event_sequence DESC) WHERE rn = 1`**:
   * Picks row `3` $\rightarrow$ **`(10, 1, current_quantity = 55)`**. *(Product `20` was completely lost!)*

---

### Five Critical Bugs & Architectural Insights Hidden in the Query

#### 1. Fatal CTE Name Shadowing (`WITH inventory_events AS (... FROM inventory_events)`)
* The first CTE is named **`inventory_events`**—the **exact same name** as the underlying physical table!
* While PostgreSQL resolves `FROM inventory_events` inside a non-recursive CTE to the physical table, **SQL Server and Oracle immediately reject this as an invalid circular/recursive CTE reference**! Always give the CTE a distinct name (e.g., `sequenced_events`).

#### 2. Initialization-Only Items Silently Vanish! (`(20, 1)` Lost!)
* Because `initial_inventory` reads `FROM inventory_events ie` and looks up `inventory_initialization` inside a scalar subquery:
  * Any product sitting in `inventory_initialization` with **zero subsequent events** (`(20, 1, qty=50)`) is **completely missing from the output**!
  * Worse, if `inventory_initialization` ever has 2 rows for the same `(product_id, warehouse_id)`, the scalar subquery crashes with *"more than one row returned by a subquery"*.
* **Fix**: Inject `inventory_initialization` via **`UNION ALL`** at the start of the event stream (with `event_sequence = 0`), rather than joining it afterward!

#### 3. `event_type` Is Selected Twice and Never Used! (Handling Resets & Deletions)
* Decomposition Steps 1 & 4 mention *identifying event types* and *handling deletions*, yet the SQL blindly sums `quantity_change` for every `event_type`!
* In real event logs, two non-additive event types break naive summing:
  1. **Absolute Overrides (`'STOCK_COUNT_RESET'`)**: *"Physical audit counted 42 units total"* (replaces the balance instead of adding `+42`!).
  2. **Tombstones (`'DELETED'` / `'DISCONTINUED'`)**: If the latest event marks the product deleted at that warehouse, it shouldn't appear as active stock.

#### 4. Three Window Sorts Are Overkill If You Only Want *Current* Additive State!
* Look at the execution cost of the provided query just to return the *final* balance:
  * Sort #1 (`ROW_NUMBER` ASC) $\rightarrow$ `GROUP BY` + Subquery $\rightarrow$ Sort #2 (`SUM` running total) $\rightarrow$ Sort #3 (`ROW_NUMBER` DESC).
* When all events are **purely additive deltas** (`+`/`-`) and you only need the **current** balance (not the full historical ledger), addition is commutative—meaning **zero window functions or sorts are needed**:
  ```sql
  -- 10x faster for pure additive current state (Single GROUP BY, zero window sorts!)
  SELECT
      product_id,
      warehouse_id,
      SUM(qty) AS current_quantity
  FROM (
      SELECT product_id, warehouse_id, starting_quantity AS qty FROM inventory_initialization
      UNION ALL
      SELECT product_id, warehouse_id, quantity_change   AS qty FROM inventory_events
  ) combined
  GROUP BY product_id, warehouse_id;
  ```

#### 5. Scaling Event Logs Forever (Checkpointing / Snapshots)
* Replaying 100 million events from Day 1 on every query becomes too slow. Production event-sourced systems store periodic **snapshots** (`snapshot_date, quantity`)—effectively turning `inventory_initialization` into a rolling monthly/daily checkpoint—and replay **only** events where `event_time > snapshot_time`.

---

### Production-Grade Rewrite (Handling Resets, Deletions & Zero-Event Items)

When you genuinely *do* have non-commutative events (`INIT`, `COUNT_RESET`, `DELETED`) or want the full event ledger, combine `UNION ALL` + **the "Latest Reset Island" trick**:

```sql
WITH unified_stream AS (
    -- Sequence 0: Baseline / Snapshot (preserves items with 0 subsequent events!)
    SELECT
        product_id,
        warehouse_id,
        CAST('1900-01-01' AS TIMESTAMP) AS event_time,
        0 AS event_id,
        'INIT' AS event_type,
        starting_quantity AS quantity_val
    FROM inventory_initialization

    UNION ALL

    SELECT
        product_id,
        warehouse_id,
        event_time,
        event_id,
        event_type,
        quantity_change AS quantity_val
    FROM inventory_events
),
sequenced AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY product_id, warehouse_id
            ORDER BY event_time, event_id
        ) AS seq
    FROM unified_stream
),
with_reset_watermark AS (
    SELECT
        *,
        -- Find the sequence number of the latest absolute reset (INIT or COUNT_RESET)
        MAX(CASE WHEN event_type IN ('INIT', 'COUNT_RESET') THEN seq END)
            OVER (PARTITION BY product_id, warehouse_id) AS last_reset_seq,
        -- Capture the very latest event_type to detect deletions
        FIRST_VALUE(event_type) OVER (
            PARTITION BY product_id, warehouse_id
            ORDER BY seq DESC
        ) AS latest_event_type
    FROM sequenced
)
SELECT
    product_id,
    warehouse_id,
    SUM(quantity_val) AS current_quantity
FROM with_reset_watermark
WHERE seq >= COALESCE(last_reset_seq, 1) -- Ignore all deltas prior to the latest physical count reset!
  AND latest_event_type <> 'DELETED'     -- Exclude logically deleted items!
GROUP BY product_id, warehouse_id;
```
*(Notice how `WHERE seq >= last_reset_seq` cleanly discards stale pre-audit history whenever a `'COUNT_RESET'` occurs, preserves `(20, 1)` with zero events, and filters `'DELETED'` items—all without self-joins or shadowed CTE names!)*
