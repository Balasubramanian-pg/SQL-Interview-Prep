### High-Level Intuition: Soft Deletes vs. Hard Deletes

* **Why Not Just Run `DELETE FROM products`?**
  * A physical **Hard Delete** permanently erases rows from disk. In real-world systems, hard deletes cause three major problems:
    1. **Broken Foreign Keys & Receipts**: If `order_items` references `product_id = 42`, hard-deleting product `42` either fails with a foreign-key error or wipes out what customers bought on historical invoices.
    2. **Lost Audit Trails**: Compliance, accounting, and debugging require knowing *what* existed and *when* it was removed.
    3. **No "Undo / Trash Bin"**: Accidental deletions require restoring an entire database snapshot.
* **Why `deleted_at` (Timestamp) Beats `is_deleted` (Boolean)**:
  * A boolean (`is_deleted = true`) only tells you **if** a record was deleted.
  * A nullable timestamp (`deleted_at TIMESTAMP NULL`) answers **both** *"Is it deleted?"* (`IS NOT NULL`) **and** *"When was it deleted?"*—enabling 30-day recovery windows, audit logs, and automated cold-storage purging.

---

### Deep-Dive Walkthrough of the Entire Flow

Assuming today (`CURRENT_DATE`) is **`2026-12-29`**, `CURRENT_DATE - INTERVAL '30 days'` evaluates to **`2026-11-29 00:00:00`**. Imagine our `products` table holds these 5 rows:

| `product_id` | `product_name` | `price` | `deleted_at` | Logical State |
| :---: | :--- | :---: | :--- | :--- |
| `P1` | `Wireless Mouse` | `$25` | `NULL` | **Active** |
| `P2` | `USB-C Hub` | `$40` | `NULL` | **Active** |
| `P3` | `Mechanical Keyboard` | `$120` | `2026-12-20 14:30:00` | Deleted 9 days ago |
| `P4` | `HD Webcam` | `$60` | `2026-11-29 10:00:00` | Deleted 30 days ago (10 AM) |
| `P5` | `CRT Monitor` | `$15` | `2026-08-01 09:00:00` | Deleted ~5 months ago |

Let's trace both queries (and how to unify them).

---

#### Query 1: Finding Active Products (`WHERE deleted_at IS NULL`)

```sql
SELECT product_id, product_name, price
FROM products
WHERE deleted_at IS NULL;
```

* **Three-Valued Logic Reminder**:
  * You must use **`IS NULL`** (never `deleted_at = NULL`, which always returns `UNKNOWN` and outputs 0 rows).
* **Result**: Returns **`P1`** (`Wireless Mouse`) and **`P2`** (`USB-C Hub`).

---

#### Query 2: Finding Recently Deleted Products (Last 30 Days)

```sql
SELECT product_id, product_name, price, deleted_at
FROM products
WHERE
    deleted_at IS NOT NULL AND
    deleted_at > CURRENT_DATE - INTERVAL '30 days';
```

* **Why `deleted_at IS NOT NULL` Is Technically Redundant (Yet Helpful)**:
  * If `deleted_at` is `NULL`, `NULL > '2026-11-29'` evaluates to `UNKNOWN`, which `WHERE` automatically discards anyway. Still, keeping `deleted_at IS NOT NULL` explicitly communicates intent to readers and helps some query planners match a partial index (`WHERE deleted_at IS NOT NULL`).
* **Tracing Each Row Against `> '2026-11-29 00:00:00'`**:
  * `P1`, `P2`: `deleted_at IS NULL` $\rightarrow$ `FALSE` *(Active, skipped)*
  * **`P3`** (`2026-12-20 14:30:00`): `> '2026-11-29 00:00:00'` $\rightarrow$ **`TRUE` *(Kept!)***
  * **`P4`** (`2026-11-29 10:00:00`): `> '2026-11-29 00:00:00'` $\rightarrow$ **`TRUE` *(Kept!)*** *(Note: if `P4` were a pure `DATE` `'2026-11-29'` instead of a timestamp, strict `>` would exclude it—use `>=` if exact 30-day midnight should be included!)*
  * `P5` (`2026-08-01 09:00:00`): `FALSE` *(Too old—expired from the 30-day recovery bin)*

* **Combined Unified Query (If Both Are Needed in One Admin View)**:
  ```sql
  SELECT
      product_id,
      product_name,
      price,
      deleted_at,
      CASE WHEN deleted_at IS NULL THEN 'Active' ELSE 'Recently Deleted' END AS status
  FROM products
  WHERE deleted_at IS NULL
     OR deleted_at >= CURRENT_DATE - INTERVAL '30 days';
  ```

* **Restoring & Permanently Purging (Decomposition Step 3)**:
  * **Restore from Trash**: `UPDATE products SET deleted_at = NULL WHERE product_id = 'P3';`
  * **Scheduled Hard Purge (GDPR / Cold Storage)**: `DELETE FROM products WHERE deleted_at < CURRENT_DATE - INTERVAL '90 days';` *(Deletes `P5` after archiving).*

---

### Deep Production Challenges, Subtle Bugs & Best Practices

Soft deletes look deceptively simple (`WHERE deleted_at IS NULL`), yet they introduce **four notorious database engineering traps**:

#### 1. The `UNIQUE` Constraint Collision Trap (Most Infamous Soft-Delete Bug!)
* Suppose `products` enforces `UNIQUE (sku)` (or `users` enforces `UNIQUE (email)`).
* You create SKU `'KB-100'`, soft-delete it (`deleted_at = '2026-12-20'`), and later try to create a new active product with SKU `'KB-100'`.
* **Crash!** The database rejects the `INSERT` with a unique-key violation because the soft-deleted row is still sitting in the index!
* And changing the constraint to `UNIQUE (sku, deleted_at)` does **NOT** work either—because in SQL, `NULL != NULL`, so two *active* rows (`deleted_at = NULL`) could share the exact same `'KB-100'` SKU!
* **How Production Databases Solve It**:
  * **PostgreSQL / SQLite / SQL Server (Partial / Filtered Unique Index — Cleanest!)**:
    ```sql
    CREATE UNIQUE INDEX uq_active_product_sku
    ON products (sku)
    WHERE deleted_at IS NULL;
    ```
    Allows unlimited soft-deleted history rows with `'KB-100'`, while strictly enforcing uniqueness among active (`NULL`) rows! *(PostgreSQL 15+ also offers `UNIQUE NULLS NOT DISTINCT (sku, deleted_at)`).*
  * **MySQL 8+ (Which Lacks Partial Indexes)**: Add a generated column that is `1` when active and `NULL` when deleted, then put a `UNIQUE` index on `(sku, is_active_marker)`:
    ```sql
    is_active TINYINT GENERATED ALWAYS AS (IF(deleted_at IS NULL, 1, NULL)) VIRTUAL,
    UNIQUE KEY uq_active_sku (sku, is_active)
    ```

#### 2. The `LEFT JOIN` Soft-Delete Leak Trap!
* Suppose you want *"All categories and their count of active products"* and write:
  ```sql
  SELECT c.category_name, COUNT(p.product_id)
  FROM categories c
  LEFT JOIN products p ON c.category_id = p.category_id
  WHERE p.deleted_at IS NULL; -- ❌ BUG!
  ```
* Look at what happens if Category `'Audio'` has **1 product**, and that product was **soft-deleted** (`deleted_at = '2026-12-01'`):
  * `LEFT JOIN` matches `('Audio', deleted_product)`.
  * Then `WHERE p.deleted_at IS NULL` sees `'2026-12-01' IS NULL` = `FALSE`, **wiping out the entire `'Audio'` category** instead of showing `'Audio': 0`!
* **Fix**: Always place the right-table soft-delete filter **inside the `ON` clause**:
  `LEFT JOIN products p ON c.category_id = p.category_id AND p.deleted_at IS NULL`.

#### 3. Historical Invoices vs. Active Views (The "Forgotten Filter" Risk)
* Remembering `WHERE deleted_at IS NULL` on every query is error-prone. Teams often create a view (`CREATE VIEW active_products AS SELECT * FROM products WHERE deleted_at IS NULL`) or ORM global scopes.
* **Critical Warning**: Never hide soft-deleted rows indiscriminately from **historical joins**! When a customer views an invoice from 6 months ago (`orders JOIN order_items JOIN products`), that join *must* hit the base `products` table (including soft-deleted rows) so old orders still show `'Mechanical Keyboard'` instead of breaking or showing `NULL`!

#### 4. Table Bloat & Partial Index Optimization
* Over years, 80%–95% of rows in a high-churn table can become soft-deleted tombstones, bloating indexes and slowing down active queries.
* **Fixes**:
  * **Index Only Active Rows** (Postgres/SQLite/SQL Server): `CREATE INDEX idx_active_products_cat ON products (category_id) WHERE deleted_at IS NULL;` — keeps the working index tiny even if 90% of the table is deleted.
  * **Archive & Purge Pattern**: Periodically move rows where `deleted_at < CURRENT_DATE - INTERVAL '90 days'` into a separate cold `products_archive` table (or data lake) and hard-delete them from the hot transactional table.

* **Dialect Note (`CURRENT_DATE - INTERVAL '30 days'`)**:
  * Works natively in **PostgreSQL** and **DuckDB** (and **MySQL** without quotes: `INTERVAL 30 DAY`).
  * In **SQL Server**, use `DATEADD(day, -30, CAST(GETDATE() AS DATE))`; in **SQLite**, `DATETIME('now', '-30 days')`; in **BigQuery**, `DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)`.
