### High-Level Intuition: Stopping "Lost Updates" Without Holding Locks

* **The Concurrency Problem (The Lost Update Anomaly)**:
  * Suppose `inventory` has `quantity = 20`. Two concurrent workers (A and B) both read `quantity = 20`, subtract `10` in application code, and write `SET quantity = 10`.
  * Both orders ship (`20` units gone), yet the database ends up with `quantity = 10` instead of `0`!
* **Pessimistic Locking vs. Optimistic Concurrency Control (OCC)**:
  * **Pessimistic (`SELECT ... FOR UPDATE`)**: Locks the row while you read, think, and write. Simple, **but** holds locks across network/UI delays, hurting throughput and risking deadlocks.
  * **Optimistic (`WHERE version = 42`)**: Reads the row *with zero locks* alongside a `version` token (`42`). When writing back, the `UPDATE` atomically checks `AND version = 42` and increments `version = version + 1`. If someone else modified the row in between, `version` is now `43`, so your `UPDATE` affects **`0` rows**, alerting your app to re-read and retry!

---

### Deep-Dive Race Condition Trace (Snippet 1 Under Concurrent Load)

Suppose `(product_id = 123, warehouse_id = 5)` currently sits at **`quantity = 20, version = 42`**. Two checkout requests (**Tx A** and **Tx B**) arrive simultaneously under default `READ COMMITTED` isolation:

| Time | Transaction A | Transaction B | Row State in `inventory` |
| :---: | :--- | :--- | :--- |
| **`T0`** | Reads `(qty=20, version=42)` | Reads `(qty=20, version=42)` | `(qty=20, version=42)` |
| **`T1`** | Runs `UPDATE ... SET qty=qty-10, version=version+1 WHERE ... AND version=42` $\rightarrow$ Acquires internal row write-lock for the duration of the statement | Starts identical `UPDATE ... WHERE ... AND version=42` $\rightarrow$ **Waits** briefly for Tx A's commit | `(qty=20, version=42)` *(locked by Tx A)* |
| **`T2`** | **Commits!** `ROW_COUNT() = 1` $\rightarrow$ `'Update successful'` | Wakes up, re-reads newly committed row (`version=43`). Checks `43 = 42` $\rightarrow$ **`FALSE`!** | **`(qty=10, version=43)`** |
| **`T3`** | Done! | `UPDATE` modifies **`0` rows**. `ROW_COUNT() = 0` $\rightarrow$ **`'Conflict detected - retry operation'`** | `(qty=10, version=43)` |

* **Why No Explicit Lock Was Held Between `T0` and `T1`**: Tx A held zero locks while reading or thinking; the database only synchronized for microseconds during the atomic `UPDATE` statement itself.

---

### Critical Code Review: 4 Hidden Bugs & Contradictions in Both Snippets

#### 1. Snippet 2 Contradicts "Without Explicit Locks" (`FOR UPDATE` IS Pessimistic Locking!)
* Look closely at the "CAS alternative" CTE:
  ```sql
  WITH current_values AS (
      SELECT product_id, warehouse_id, quantity, version
      FROM inventory
      WHERE product_id = 123 AND warehouse_id = 5
      FOR UPDATE -- ❌ Explicit pessimistic row lock!
  )
  ```
* **`FOR UPDATE` is literally an explicit pessimistic lock!** Locking the row in `current_values` prevents any other writer from changing `version` before `UPDATE` runs—making `AND i.version = cv.version` redundant!
* Also note: writable CTEs (`WITH ... UPDATE ... RETURNING`) work **only in PostgreSQL** (SQL Server, MySQL, and Oracle reject `UPDATE` inside a CTE).

#### 2. Snippet 2 Bumps `version` Even When the Order Fails!
* Look at what happens in Snippet 2 when `cv.quantity = 4` (insufficient stock for an order of `10`):
  * `quantity` stays `4` (`ELSE cv.quantity`),
  * **Yet `version` STILL increments from `42` to `43`**, `last_updated` is overwritten, and PostgreSQL writes a new MVCC dead row tuple!
  * Worse, that phantom `version` bump causes **false conflicts** for legitimate concurrent transactions (e.g., someone ordering `2` units who read `version = 42`)!

#### 3. Snippet 1 Allows Negative Stock & `ROW_COUNT()` Dialect Traps
* **Negative Inventory**: Snippet 1 runs `SET quantity = quantity - 10` without checking `AND quantity >= 10`. If stock was `5`, it silently sets `quantity = -5`! (Always add a schema guardrail: `CHECK (quantity >= 0)`).
* **`ROW_COUNT()` Doesn't Exist in PostgreSQL**:
  * `ROW_COUNT()` is **MySQL** syntax (and SQL Server uses `@@ROWCOUNT`, Oracle uses `SQL%ROWCOUNT`).
  * In **PostgreSQL** and **SQLite (3.35+)**, skip the second `SELECT` round-trip completely and append **`RETURNING quantity, version`** right onto the `UPDATE`! (And in MySQL/SQL Server, your app driver already returns `affectedRows` from the `UPDATE` directly).

#### 4. PostgreSQL `REPEATABLE READ` Serialization Error (`40001`)
* Under `READ COMMITTED`, Tx B silently updates `0` rows when Tx A commits first.
* Under PostgreSQL's **`REPEATABLE READ`** (or `SERIALIZABLE`), Tx B does **not** return `0` rows—PostgreSQL aborts Tx B with **`ERROR: could not serialize access due to concurrent update` (SQLSTATE `40001`)**! Your application retry loop must catch *both* `0 rows affected` **and** `40001` serialization errors.

---

### Choosing the Right Lock-Free Pattern in Production

There is a massive scalability difference between **Overwrite OCC** and **Atomic Conditional Delta**:

#### Pattern A: True Versioned OCC (Use for Admin Forms / State Overwrites)
* **When to use**: An admin loads a record in a UI (`version = 42`), edits multiple fields (`price`, `description`, `quantity`), and saves 30 seconds later. Here you **must** check `version = 42` so you don't overwrite someone else's edits:
  ```sql
  -- PostgreSQL / SQLite 3.35+ (Zero locks, 1 round-trip!)
  UPDATE inventory
  SET
      quantity     = $new_quantity,
      version      = version + 1,
      last_updated = CURRENT_TIMESTAMP
  WHERE product_id   = 123
    AND warehouse_id = 5
    AND version      = 42
  RETURNING product_id, quantity, version;
  -- If 0 rows returned -> Conflict (or deleted) -> Re-read and retry!
  ```

#### Pattern B: Lock-Free Atomic Conditional Update (Use for Flash Sales & Counters!)
* **The "Thundering Herd" Trap of `version = 42`**:
  * Suppose `inventory` has **`50,000` units** (`version = 42`), and 100 shoppers click "Buy 10" at the exact same millisecond.
  * Using `WHERE version = 42` lets **only 1 shopper succeed** and forces **99 shoppers to fail and retry**—even though `49,990` units are sitting on the shelf!
* **The High-Concurrency Fix (Drop `version` From `WHERE`, Check `quantity >= 10` Atomically!)**:
  ```sql
  -- All 100 shoppers succeed cleanly with ZERO retries while stock lasts!
  UPDATE inventory
  SET
      quantity     = quantity - 10,
      version      = version + 1,
      last_updated = CURRENT_TIMESTAMP
  WHERE product_id   = 123
    AND warehouse_id = 5
    AND quantity    >= 10
  RETURNING quantity AS remaining_quantity, version;
  ```
  * **Why this flies**: Each transaction only locks the row for microseconds during its own `UPDATE`, decrements relative to the latest committed balance, never goes negative (`quantity >= 10` + table `CHECK (quantity >= 0)`), and **returns `0` rows only when stock is genuinely exhausted** (or product doesn't exist)—eliminating 99% of retry storms!
  * *(Note for Eventual Consistency — Step 4)*: Under extreme hot-key contention (e.g., 10,000 writes/sec on one viral SKU), split stock across **sharded inventory buckets** (`bucket_id = random 1..16`, `SUM(quantity)` for total) or process reservations asynchronously via an append-only ledger/queue!
