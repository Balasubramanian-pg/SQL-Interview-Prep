Building on your overview of **UPSERT**, let's trace **how the database engine actually handles index probing and row merging**, uncover **six major production traps** (including deprecated MySQL syntax, a fatal PostgreSQL batch crash, and sequence ID burnout), and compare **`ON CONFLICT` vs. modern `MERGE`**.

---

### Deep-Dive Execution Trace (Under the Hood)

Suppose `inventory` has a composite unique constraint `UNIQUE (product_id, warehouse_id)` and currently holds **2 rows**:

| `product_id` | `warehouse_id` | `quantity` | `last_updated` |
| :---: | :---: | :---: | :--- |
| `101` | `1` | `20` | `2026-12-28 08:00:00` |
| `102` | `1` | `10` | `2026-12-28 08:00:00` |

Now your upsert arrives with **3 incoming rows**: `(101, 1, 50)`, `(102, 1, 75)`, and `(103, 1, 100)`.

1. **Step 1 — Speculative Insert & Index Probe**:
   * For each incoming row, the engine prepares the candidate tuple (called **`EXCLUDED`** in PostgreSQL/SQLite, or the row alias in MySQL) and probes the unique B-tree index on `(product_id, warehouse_id)`:
     * `(101, 1)`: **Collision!** Existing row found (`quantity = 20`).
     * `(102, 1)`: **Collision!** Existing row found (`quantity = 10`).
     * `(103, 1)`: **No collision.** Inserted cleanly as a brand-new row (`quantity = 100`).
2. **Step 2 — Conflict Resolution (`DO UPDATE`)**:
   * For `(101, 1)` and `(102, 1)`, instead of throwing a duplicate-key error, execution branches to `DO UPDATE SET`:
     * `(101, 1)`: `inventory.quantity (20) + EXCLUDED.quantity (50)` = **`70`**
     * `(102, 1)`: `inventory.quantity (10) + EXCLUDED.quantity (75)` = **`85`**
3. **Final State of `inventory`**:
   * `(101, 1, 70)`, `(102, 1, 85)`, `(103, 1, 100)`.

---

### Six Critical Production Traps & Dialect Quirks

#### 1. MySQL 8.0.20+ Deprecated `VALUES(quantity)`!
* Look at the MySQL query: `quantity = inventory.quantity + VALUES(quantity)`.
* Starting in **MySQL 8.0.20** (and continuing through MySQL 8.4 LTS and 9.x), using **`VALUES(col)` inside `ON DUPLICATE KEY UPDATE` is deprecated** and raises warnings—subject to removal in future releases.
* **Modern MySQL 8.0.19+ / 8.4+ / 9.x Syntax (Row Alias)**:
  ```sql
  INSERT INTO inventory (product_id, warehouse_id, quantity, last_updated)
  VALUES
      (101, 1, 50, CURRENT_TIMESTAMP),
      (102, 1, 75, CURRENT_TIMESTAMP),
      (103, 1, 100, CURRENT_TIMESTAMP) AS new_row
  ON DUPLICATE KEY UPDATE
      quantity = inventory.quantity + new_row.quantity,
      last_updated = CURRENT_TIMESTAMP;
  ```
  *(Note: the alias `AS new_row` sits immediately after the `VALUES` list—not after each individual row tuple!)*

#### 2. PostgreSQL's Same-Batch Duplicate Crash!
* Suppose your incoming staging batch accidentally contains `(101, 1)` **twice** (e.g., two shipment receipts for product `101` in warehouse `1` on the same day):
  `VALUES (101, 1, 50, ...), (101, 1, 30, ...)`.
* **MySQL**: Updates `(101, 1)` twice sequentially (`20 + 50 = 70`, then `70 + 30 = 100`).
* **PostgreSQL**: **Crashes the entire statement!**
  `ERROR: ON CONFLICT DO UPDATE command cannot affect row a second time`!
* **Fix in PostgreSQL**: Pre-aggregate the incoming batch by `(product_id, warehouse_id)` (`SELECT product_id, warehouse_id, SUM(quantity) ... GROUP BY 1, 2`) inside a CTE or subquery *before* feeding it into `INSERT ... ON CONFLICT`.

#### 3. MySQL's Hidden Second-Unique-Key Trap
* PostgreSQL forces you to name the target index: `ON CONFLICT (product_id, warehouse_id)`. If a *different* unique constraint (like `UNIQUE (sku)`) collides unexpectedly, PostgreSQL throws an error so you catch the bug immediately.
* MySQL's `ON DUPLICATE KEY UPDATE` has **no target specification**—it silently triggers on **whichever unique index or primary key collides first**! If `inventory` has multiple unique keys, a surprise collision on another key silently updates the wrong row!

#### 4. Silent `AUTO_INCREMENT` / `SERIAL` ID Burnout & Dead-Tuple Bloat
* **Sequence Burnout**: If `inventory` has a surrogate `id SERIAL / AUTO_INCREMENT` primary key, **both PostgreSQL and MySQL reserve and burn the next sequence ID *before* checking whether a conflict occurs**! If 95% of your daily 1M upserts are updates, you still burn 950,000 IDs/day—causing `INT` overflow (`2.14B`) years prematurely (always use `BIGINT`!).
* **MVCC Dead-Tuple Bloat (PostgreSQL)**: Updating a row even when nothing changed (e.g., incoming `quantity = 0`, or overwrite mode where `price` didn't change) writes a brand-new row version, triggers update triggers, and creates bloat for `VACUUM`.
  * **Fix**: Append a `WHERE` guard to `DO UPDATE`:
    ```sql
    ON CONFLICT (product_id, warehouse_id)
    DO UPDATE SET
        quantity = inventory.quantity + EXCLUDED.quantity,
        last_updated = CURRENT_TIMESTAMP
    WHERE EXCLUDED.quantity <> 0; -- Skip useless no-op writes!
    ```

#### 5. `NULL` Poisoning in Arithmetic & Nullable Conflict Keys
* **`NULL` Quantity**: If existing `inventory.quantity` or incoming `EXCLUDED.quantity` is `NULL`, `NULL + 50` evaluates to **`NULL`**, wiping out inventory! Always guard: `COALESCE(inventory.quantity, 0) + COALESCE(EXCLUDED.quantity, 0)`.
* **Nullable Conflict Columns**: If `warehouse_id` allows `NULL`, standard SQL treats `NULL != NULL`, so two upserts for `(101, NULL)` will **never trigger `ON CONFLICT`** and will insert duplicate rows unless you define `UNIQUE NULLS NOT DISTINCT (product_id, warehouse_id)` (PostgreSQL 15+)!

#### 6. `MERGE` Concurrency & Modern PostgreSQL `MERGE`
* **`SQL Server` `MERGE` Trap**: In SQL Server (which uses `MERGE` instead of `ON CONFLICT`), running `MERGE INTO inventory` without `WITH (HOLDLOCK)` on the target table suffers from a famous race condition under high concurrency where two sessions both see "not matched" and one crashes with a primary key violation.
* **Modern PostgreSQL `MERGE` (PG 15+ / 17+ / 18+)**: PostgreSQL added standard `MERGE` in PG 15, **`RETURNING` + `merge_action()`** in PG 17 (letting you audit `'INSERT'` vs `'UPDATE'` per row!), and **`OLD`/`NEW` `RETURNING` aliases** in PG 18. Still, for straightforward single-target upserts backed by a unique index, **`ON CONFLICT` remains the safest choice under concurrent writes**, while `MERGE` shines for complex syncs involving `WHEN NOT MATCHED BY SOURCE THEN DELETE`.

---

### Quick Cross-Dialect Reference

| Database | Idiomatic Upsert Syntax |
| :--- | :--- |
| **PostgreSQL / SQLite (3.24+)** | `INSERT ... ON CONFLICT (col1, col2) DO UPDATE SET ... WHERE ...` |
| **MySQL (8.0.19+ / 8.4+)** | `INSERT ... VALUES (...) AS new_row ON DUPLICATE KEY UPDATE col = new_row.col` |
| **SQL Server / Oracle / Snowflake / BigQuery** | `MERGE INTO target USING source ON ... WHEN MATCHED THEN UPDATE ... WHEN NOT MATCHED THEN INSERT ...` *(use `WITH (HOLDLOCK)` in SQL Server!)* |
