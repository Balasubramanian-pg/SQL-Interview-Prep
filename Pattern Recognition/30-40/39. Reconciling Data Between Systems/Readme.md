### High-Level Intuition: Symmetric Comparison via `FULL OUTER JOIN`

* **Why `INNER` or `LEFT` Joins Fail for Reconciliation**:
  * An **`INNER JOIN`** drops items missing from either system—blind to orphaned inventory.
  * A **`LEFT JOIN`** from Warehouse $\rightarrow$ Accounting catches items missing in Accounting, **but misses** items sitting in Accounting that aren't in Warehouse!
  * Data reconciliation requires a **symmetric two-way comparison**: catching rows only on the left, rows only on the right, *and* rows on both sides whose values disagree.
* **The Four-Part Reconciliation Pattern**:
  1. **`FULL OUTER JOIN`**: Preserves 100% of keys from *both* tables, `NULL`-padding whichever side is missing.
  2. **`COALESCE(w.id, a.id)`**: Merges the two nullable key columns into one unified `product_id` (since at least one side is guaranteed non-`NULL`).
  3. **Discrepancy Filter (`WHERE`)**: Drops clean matches so only exceptions survive.
  4. **Triage Classification (`CASE`)**: Labels *why* each exception failed (`Missing in Warehouse`, `Missing in Accounting`, `Quantity Mismatch`) so ops teams know which system to fix.

---

### Deep-Dive Walkthrough of the Entire Flow

Suppose `warehouse_inventory` (`w`) and `accounting_inventory` (`a`) hold these 5 products:

| `product_id` | `w.quantity` *(Warehouse)* | `a.quantity` *(Accounting)* | Expected Reconciliation Result |
| :---: | :---: | :---: | :--- |
| `P1` | `50` | `50` | Exact match *(Should be excluded)* |
| `P2` | `30` | `25` | Quantity mismatch (`+5` in Warehouse) |
| `P3` | `15` | *(Row missing)* | Missing in Accounting |
| `P4` | *(Row missing)* | `20` | Missing in Warehouse |
| `P5` | `10` | `NULL` *(Corrupt qty!)* | **Mismatch!** *(Watch what happens below!)* |

Let's trace the engine step-by-step.

---

#### Step 1: Aligning Both Tables (`FULL OUTER JOIN`)

```sql
FROM warehouse_inventory w
FULL OUTER JOIN accounting_inventory a ON w.product_id = a.product_id
```

* **How `FULL OUTER JOIN` Merges the Sets**:
  * Combines `INNER JOIN` + `LEFT` leftovers + `RIGHT` leftovers into one intermediate table:

| `w.product_id` | `w.quantity` | `a.product_id` | `a.quantity` | Join Outcome |
| :---: | :---: | :---: | :---: | :--- |
| `P1` | `50` | `P1` | `50` | Matched both sides |
| `P2` | `30` | `P2` | `25` | Matched both sides |
| `P3` | `15` | `NULL` | `NULL` | Left-only (`NULL`-padded right) |
| `NULL` | `NULL` | `P4` | `20` | Right-only (`NULL`-padded left) |
| `P5` | `10` | `P5` | `NULL` | Matched both sides (`a.quantity` is `NULL`) |

---

#### Step 2: Filtering to Exceptions (`WHERE`)

```sql
WHERE w.product_id IS NULL OR a.product_id IS NULL OR w.quantity != a.quantity;
```

* **Row-by-Row Evaluation**:
  * `P1`: `FALSE OR FALSE OR (50 != 50)` $\rightarrow$ `FALSE` *(Dropped cleanly)*
  * **`P2`**: `FALSE OR FALSE OR (30 != 25)` $\rightarrow$ **`TRUE` *(Kept!)***
  * **`P3`**: `FALSE OR TRUE OR UNKNOWN` $\rightarrow$ **`TRUE` *(Kept!)*** *(In SQL 3-valued logic, `FALSE OR TRUE` = `TRUE`!)*
  * **`P4`**: `TRUE OR FALSE OR UNKNOWN` $\rightarrow$ **`TRUE` *(Kept!)***
  * **`P5` (`10` vs. `NULL`)**: `FALSE OR FALSE OR (10 != NULL)` $\rightarrow$ `FALSE OR FALSE OR UNKNOWN` $\rightarrow$ **`UNKNOWN` *(Silently DROPPED! Bug!)***

---

#### Step 3: Coalescing Keys, Computing Variance & Classifying (`SELECT`)

* **Why `COALESCE(w.product_id, a.product_id)` Is Mandatory**:
  * For `P4`, `w.product_id` is `NULL`! Selecting `w.product_id` alone would print `NULL` instead of `'P4'`. `COALESCE` grabs `'P4'` from `a.product_id`.
* **Why `CASE` Must Check `IS NULL` *Before* `w.quantity != a.quantity`**:
  * For `P3`, `a.quantity` is `NULL`, so `15 != NULL` evaluates to `UNKNOWN`. Because `WHEN a.product_id IS NULL` comes **first**, `CASE` short-circuits cleanly to `'Missing in Accounting'`.
  * *(Note)*: Because `WHERE` already filtered out matched rows, `ELSE 'Matched'` is unreachable dead code—though keeping it is great defensive practice if you ever remove `WHERE` for a full audit report.

* **Final Output of the Query as Written**:

| `product_id` | `warehouse_quantity` | `accounting_quantity` | `discrepancy` | `status` |
| :---: | :---: | :---: | :---: | :--- |
| `P2` | `30` | `25` | `5` | `Quantity Mismatch` |
| `P3` | `15` | `NULL` | **`NULL`** ⚠️ | `Missing in Accounting` |
| `P4` | `NULL` | `20` | **`NULL`** ⚠️ | `Missing in Warehouse` |

*(Notice `P5` vanished silently, and `P3`/`P4` show `discrepancy = NULL` instead of `+15` / `-20`!)*

---

### Subtle Bugs, Edge Cases & Production Gotchas

#### 1. The `NULL` Quantity Blind Spot (`w.quantity != a.quantity`)
* As demonstrated with `P5` (`10` vs. `NULL`), `!=` (or `<>`) returns `UNKNOWN` whenever **either** quantity is `NULL`—causing real discrepancies (`10` vs `NULL`) to slip past `WHERE` and register as `'Matched'`!
* **Fix (Null-Safe Inequality)**:
  * **PostgreSQL, SQL Server 2022+, Snowflake, BigQuery, DuckDB**:
    `w.quantity IS DISTINCT FROM a.quantity`
  * **MySQL**: `NOT (w.quantity <=> a.quantity)`
  * **SQLite**: `w.quantity IS NOT a.quantity`
  * **Universal ANSI Fallback**: `(w.quantity <> a.quantity OR (w.quantity IS NULL) <> (a.quantity IS NULL))`

#### 2. `discrepancy = NULL` on Missing Records (`w.quantity - a.quantity`)
* In SQL, `15 - NULL` and `NULL - 20` both evaluate to **`NULL`**. That makes it impossible to run `SUM(ABS(discrepancy))` to quantify the total unit/dollar variance across missing items!
* **Fix**: Keep `warehouse_quantity` and `accounting_quantity` nullable so you can still tell `0` stock apart from missing records, **but** compute variance with `COALESCE`:
  `COALESCE(w.quantity, 0) - COALESCE(a.quantity, 0) AS discrepancy` *(Returns `+15` for `P3` and `-20` for `P4`!)*.

#### 3. Duplicate Keys / Multi-Bin Granularity Trap (False Mismatches!)
* `FULL OUTER JOIN` assumes `product_id` has **at most 1 row** in each table.
* If `warehouse_inventory` stores stock per storage bin (`P1` in Bin A = `20`, `P1` in Bin B = `30`) while `accounting_inventory` has 1 row (`P1 = 50`), joining directly creates 2 rows (`20 vs 50` and `30 vs 50`), **falsely flagging `P1` as mismatched twice**!
* **Fix**: Always pre-aggregate both tables (`SELECT product_id, SUM(quantity) AS quantity ... GROUP BY product_id`) in CTEs *before* running `FULL OUTER JOIN`!

#### 4. Dialect Limitation: MySQL Does NOT Support `FULL OUTER JOIN`!
* **MySQL (all versions, including 8.0/8.4)** and **SQLite (< 3.39)** throw a syntax error on `FULL OUTER JOIN`!
* **The Universal `UNION ALL` + `GROUP BY` Alternative (Works in EVERY SQL Engine + Handles Multi-Bin Automatically!)**:
  ```sql
  WITH combined AS (
      SELECT product_id, quantity AS w_qty, CAST(NULL AS INT) AS a_qty, 1 AS in_w, 0 AS in_a
      FROM warehouse_inventory
      UNION ALL
      SELECT product_id, CAST(NULL AS INT) AS w_qty, quantity AS a_qty, 0 AS in_w, 1 AS in_a
      FROM accounting_inventory
  ),
  aggregated AS (
      SELECT
          product_id,
          SUM(w_qty) AS warehouse_quantity,
          SUM(a_qty) AS accounting_quantity,
          MAX(in_w)  AS exists_in_w,
          MAX(in_a)  AS exists_in_a
      FROM combined
      GROUP BY product_id
  )
  SELECT
      product_id,
      warehouse_quantity,
      accounting_quantity,
      COALESCE(warehouse_quantity, 0) - COALESCE(accounting_quantity, 0) AS discrepancy,
      CASE
          WHEN exists_in_w = 0 THEN 'Missing in Warehouse'
          WHEN exists_in_a = 0 THEN 'Missing in Accounting'
          ELSE 'Quantity Mismatch'
      END AS status
  FROM aggregated
  WHERE exists_in_w = 0
     OR exists_in_a = 0
     OR warehouse_quantity IS DISTINCT FROM accounting_quantity;
  ```
  *(Notice why `in_w / in_a` flags + `UNION ALL` is rock-solid: it works in MySQL, aggregates multi-bin rows automatically, preserves `NULL` vs `0` distinctions, and avoids slow `FULL OUTER JOIN` plans!)*

#### 5. Wide-Table Reconciliation (Comparing 30 Columns at Once)
* When reconciling two snapshots across 30 columns (instead of just `quantity`), writing 30 `IS DISTINCT FROM` checks is tedious. Use symmetric `EXCEPT` (`(SELECT * FROM w EXCEPT SELECT * FROM a) UNION ALL (SELECT * FROM a EXCEPT SELECT * FROM w)`), or compare row hashes (`MD5` / `HASHBYTES`) per primary key!
