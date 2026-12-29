Building on your breakdown of `BETWEEN` and `COALESCE(valid_to, '9999-12-31')`, let's dig into **the hidden B-tree index performance trap inside `COALESCE`**, complete **Decomposition Step 3 (*"different types of temporal relationships"*)**, and look at **modern PostgreSQL 18+/19 native temporal constraints** and **`FOR SYSTEM_TIME AS OF`**.

---

### 1. The Index Trap: Why `COALESCE(valid_to, '9999-12-31')` Disables B-Tree Seeks

* Look at the `WHERE` predicate in the example:
  `'2023-03-15' BETWEEN valid_from AND COALESCE(valid_to, '9999-12-31')`
* **Why This Hurts at Scale (Non-SARGable Filter)**:
  * Even if you build the recommended composite index `ON customer_addresses (customer_id, valid_from, valid_to)`, wrapping `valid_to` inside **`COALESCE(...)`** prevents the B-tree from seeking on `valid_to`—forcing the engine to evaluate `COALESCE()` across every historical version of that customer (or worse, across all rows in an unselective `AS OF` batch join).
* **Two SARGable Fixes**:
  * **Fix A (Explicit `OR` With Half-Open Bounds)**:
    ```sql
    WHERE customer_id = 12345
      AND valid_from <= '2023-03-15'
      AND (valid_to > '2023-03-15' OR valid_to IS NULL);
    ```
  * **Fix B (Store `'9999-12-31'` Physically Instead of `NULL`!)**:
    * Many data warehouses store `'9999-12-31'` (or `'9999-12-31 23:59:59'`) directly in `valid_to NOT NULL` for active rows instead of `NULL`.
    * That turns the query into a clean, single-range B-tree scan with zero `OR` and zero `COALESCE`:
      `WHERE customer_id = 12345 AND valid_from <= '2023-03-15' AND valid_to > '2023-03-15'`.

---

### 2. Completing Step 3: Handling Different Temporal Relationships

Your Decomposition Strategy notes *"Handle different types of temporal relationships"*, whereas `BETWEEN` only handles a single **point-in-time** check. In practice, temporal SQL relies on **three distinct patterns**:

#### A. Point-in-Interval (`AS OF` Snapshot — Half-Open `[valid_from, valid_to)`)
* **Why Half-Open (`>=` and `<`) Beats `BETWEEN`**:
  * With inclusive `BETWEEN`, if a customer moves on `'2023-03-15'` (`old.valid_to = '2023-03-15'`, `new.valid_from = '2023-03-15'`), querying `'2023-03-15'` returns **both** addresses! Using `valid_from <= ts AND valid_to > ts` eliminates boundary collisions without `- 1 day` / `- 1 second` gaps.
  * *(Watch out for timestamps)*: If `valid_from` is a `TIMESTAMP`, `'2023-03-15'` evaluates at midnight (`00:00:00`), missing changes logged at `14:00:00` that afternoon.

#### B. Interval-vs.-Interval Overlap (Allen's Overlap Law)
* Suppose you need: *"Find every address customer `12345` lived at **during Q1 2023** (`2023-01-01` through `2023-03-31`)"*—meaning an address that started in 2022 and ended Feb 10, *or* started Feb 10 and is still active, **both** qualify!
* A point check misses intervals that start before and end inside (or span across) the window. Use the universal two-interval overlap law ($A_{\text{start}} < B_{\text{end}} \land A_{\text{end}} > B_{\text{start}}$):
  ```sql
  WHERE customer_id = 12345
    AND valid_from < '2023-04-01'                        -- Started before Q1 ended
    AND (valid_to > '2023-01-01' OR valid_to IS NULL);   -- Ended after Q1 began
  ```

#### C. Application Time vs. System Time (Bitemporal History)
* **Application / Valid Time (`valid_from`, `valid_to`)**: Tracks when a fact was true in the **real world** (e.g., customer physically moved on `2023-03-10`).
* **System / Transaction Time (`sys_from`, `sys_to`)**: Tracks when the **database recorded** that fact (e.g., customer didn't update their profile until `2023-03-20`).
* A **bitemporal** table stores *both* pairs so you can answer two completely different legal/audit questions:
  * *"Where did they **actually live** on March 15?"* $\rightarrow$ filter `valid_from / valid_to` as of March 15, using the latest `sys_to IS NULL`.
  * *"What did our shipping system **believe** on March 15 when it printed the label?"* $\rightarrow$ filter **both** `valid` and `sys` timelines as of March 15!

---

### 3. Modern Temporal Modeling: PostgreSQL Range Types & `FOR SYSTEM_TIME`

* **PostgreSQL Range Types & PG 18+ `WITHOUT OVERLAPS` (Prevents Corrupt History at the DB Level!)**:
  * Storing separate `valid_from` and `valid_to` columns lets concurrent transactions accidentally insert two overlapping active addresses for the same customer.
  * In PostgreSQL, storing a single **`valid_at DATERANGE`** (or `TSTZRANGE`, which defaults to half-open `[start, end)`) lets you:
    1. Query point-in-time cleanly with the containment operator **`@>`**: `WHERE customer_id = 12345 AND valid_at @> DATE '2023-03-15'` (accelerated by a **`GiST`** index!).
    2. Enforce non-overlapping history right in the schema using **`EXCLUDE USING gist`**—or in **PostgreSQL 18+**, native SQL:2011 **`WITHOUT OVERLAPS`** constraints (`PRIMARY KEY (customer_id, valid_at WITHOUT OVERLAPS)` and `PERIOD` foreign keys, with **PostgreSQL 19** adding `UPDATE/DELETE ... FOR PORTION OF` for automatic range splitting!):
       ```sql
       -- PostgreSQL 18+ native non-overlapping timeline constraint
       CREATE EXTENSION IF NOT EXISTS btree_gist;

       CREATE TABLE customer_addresses (
           customer_id BIGINT NOT NULL,
           address     TEXT NOT NULL,
           valid_at    DATERANGE NOT NULL, -- e.g. '[2023-01-01, 2023-06-01)' or '[2023-06-01,)'
           PRIMARY KEY (customer_id, valid_at WITHOUT OVERLAPS)
       );

       -- Point-in-time query (GiST-indexed!)
       SELECT * FROM customer_addresses
       WHERE customer_id = 12345
         AND valid_at @> DATE '2023-03-15';
       ```

* **Native System-Versioned Time Travel (`FOR SYSTEM_TIME AS OF`)**:
  * **SQL Server & MariaDB**: Automatically maintain an append-only history table behind the scenes and let you query any past instant cleanly:
    `SELECT * FROM customer_addresses FOR SYSTEM_TIME AS OF '2023-03-15 12:00:00' WHERE customer_id = 12345;`
  * **BigQuery**: Built-in `FOR SYSTEM_TIME AS OF` works automatically on every table with zero setup—**but** is strictly for short-term **system-time** recovery/audits (limited to a **7-day retention window** by default, not multi-year application history).
