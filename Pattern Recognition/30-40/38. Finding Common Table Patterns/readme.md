### High-Level Intuition: Querying Metadata as Data ("Schema Fingerprinting")

* **What Is `information_schema`?**
  * Every major SQL database maintains a standardized set of read-only metadata views called **`information_schema`**.
  * Instead of storing business data (orders, users), `information_schema.columns` stores **one row per column of every table and view** in your database (`table_schema`, `table_name`, `column_name`, `ordinal_position`, `data_type`).
* **Why Mine Patterns Across Table Schemas?**
  * **Detecting Date-Sharded Tables**: Spotting `orders_2024`, `orders_2025`, `orders_2026` (or `logs_jan`, `logs_feb`) that should be merged into one partitioned table.
  * **Finding Forgotten Backup Clones**: Surfacing leftover `users`, `users_bak`, `users_old` tables from past migrations.
  * **Discovering Standardized Entities**: Identifying lookup tables (`countries`, `currencies`, `languages`) that share an identical `(id, code, name)` structure, or verifying that all tables include standard audit columns (`created_at`, `updated_at`).
* **The Core Mechanism ("Schema Fingerprinting")**:
  1. Collapse each table's list of columns into a single canonical string **fingerprint** (`STRING_AGG`).
  2. Apply **Pattern #6 (Duplicate Detection: `GROUP BY ... HAVING COUNT(*) > 1`)** onto those fingerprints!

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `'public'` schema contains **6 tables**, whose columns appear as individual rows inside `information_schema.columns`:

* `orders_2024`: `id` (1), `user_id` (2), `amount` (3), `created_at` (4)
* `orders_2025`: `id` (1), `user_id` (2), `amount` (3), `created_at` (4)
* `orders_2026`: `id` (1), `user_id` (2), `amount` (3), `created_at` (4)
* `countries`: `id` (1), `code` (2), `name` (3)
* `currencies`: `id` (1), `code` (2), `name` (3)
* `customers`: `id` (1), `email` (2), `signup_date` (3)

Let's trace the three steps.

---

#### Step 1: Generating Each Table's Column Fingerprint (`table_columns` CTE)

```sql
WITH table_columns AS (
    SELECT
        table_name,
        STRING_AGG(column_name, ',' ORDER BY ordinal_position) AS column_pattern
    FROM information_schema.columns
    WHERE table_schema = 'public'
    GROUP BY table_name
)
```

* **Scoping the Metadata (`WHERE table_schema = 'public'`)**:
  * Filters out internal system catalogs (`pg_catalog`, `information_schema` itself) and other namespaces.
* **Canonical Ordering (`ORDER BY ordinal_position` inside `STRING_AGG`)**:
  * `ordinal_position` is the 1-based column definition order (`1, 2, 3...`).
  * Placing `ORDER BY` **inside** `STRING_AGG(...)` guarantees the columns are concatenated deterministically in table-definition order (without `ORDER BY`, parallel scans could scramble columns randomly!).
* **Result of `table_columns` (6 Fingerprints)**:
  * `orders_2024` $\rightarrow$ `'id,user_id,amount,created_at'`
  * `orders_2025` $\rightarrow$ `'id,user_id,amount,created_at'`
  * `orders_2026` $\rightarrow$ `'id,user_id,amount,created_at'`
  * `countries` $\rightarrow$ `'id,code,name'`
  * `currencies` $\rightarrow$ `'id,code,name'`
  * `customers` $\rightarrow$ `'id,email,signup_date'`

---

#### Step 2 & 3: Grouping Fingerprints & Filtering Matches (`pattern_counts` $\rightarrow$ Output)

```sql
pattern_counts AS (
    SELECT
        column_pattern,
        COUNT(*) AS frequency,
        STRING_AGG(table_name, ', ') AS matching_tables
    FROM table_columns
    GROUP BY column_pattern
    HAVING COUNT(*) > 1
)
```

* **Grouping & Filtering**:
  * `GROUP BY column_pattern` collapses identical fingerprints; `HAVING COUNT(*) > 1` discards unique tables (`customers`, `frequency = 1`).
  * The second `STRING_AGG(table_name, ', ')` lists every table sharing that pattern side-by-side *(Tip: add `ORDER BY table_name` inside it for deterministic output!)*.

* **Final Output (`ORDER BY frequency DESC`)**:

| `column_pattern` | `frequency` | `matching_tables` |
| :--- | :---: | :--- |
| `id,user_id,amount,created_at` | `3` | `orders_2024, orders_2025, orders_2026` |
| `id,code,name` | `2` | `countries, currencies` |

---

### Edge Cases, Subtle Bugs, and Dialect Traps

#### 1. Column Order Sensitivity (`ORDER BY ordinal_position` vs. `ORDER BY column_name`)
* Suppose `orders_2025` has `(id, user_id, amount)` and `orders_2026` had `amount` added *before* `user_id` (`(id, amount, user_id)`).
* With `ORDER BY ordinal_position`, their signatures are `'id,user_id,amount'` vs. `'id,amount,user_id'`—so **they fail to match**, even though they contain the exact same columns!
* **Fix**: Unless physical column order strictly matters, sort alphabetically: `STRING_AGG(column_name, ',' ORDER BY column_name)`.

#### 2. Views Polluting `information_schema.columns` (False Positives!)
* `information_schema.columns` contains **both physical base tables AND views**!
* If you have `CREATE VIEW active_orders AS SELECT * FROM orders`, `active_orders` has the **exact same columns** as `orders`, falsely flagging every view-table pair as a duplicate!
* **Fix**: Join `information_schema.tables` and restrict to physical tables:
  ```sql
  FROM information_schema.columns c
  JOIN information_schema.tables t
    ON c.table_schema = t.table_schema
   AND c.table_name = t.table_name
  WHERE c.table_schema = 'public'
    AND t.table_type = 'BASE TABLE'
  ```

#### 3. Exact Match Only vs. "Similar" Schemas + Ignoring Data Types
* **Type Blindness**: Two tables both having `(id, value)` match even if one `value` is `INT` and the other is `TEXT`! Concatenate types if strict equivalence matters: `STRING_AGG(column_name || ':' || data_type, ',' ORDER BY column_name)`.
* **1-Column Difference Breaks Exact Match**: If `orders_2026` adds a single new column (`discount_code`), `GROUP BY column_pattern` stops matching `orders_2024` / `orders_2025` completely! *(See the Jaccard Similarity upgrade below to catch near-matches!)*

#### 4. String Truncation & Dialect Variations (`STRING_AGG`)
The prompt's `STRING_AGG(col, ',' ORDER BY pos)` syntax is **PostgreSQL / DuckDB / BigQuery**. Other engines require different syntax or have sneaky length limits:

| SQL Engine | String Aggregation Syntax | Critical Gotchas |
| :--- | :--- | :--- |
| **PostgreSQL / DuckDB** | `STRING_AGG(column_name, ',' ORDER BY ordinal_position)` | Better yet in Postgres: use **`ARRAY_AGG(column_name ORDER BY column_name)`** (immune to comma-in-name edge cases and string limits!). |
| **SQL Server (2017+)** | `STRING_AGG(CAST(column_name AS NVARCHAR(MAX)), ',') WITHIN GROUP (ORDER BY ordinal_position)` | Uses **`WITHIN GROUP`**! Without `NVARCHAR(MAX)`, wide tables crash at the 8,000-byte limit! |
| **MySQL 8+** | `GROUP_CONCAT(column_name ORDER BY ordinal_position SEPARATOR ',')` | **Silently truncates at `1024` bytes** by default (`SET SESSION group_concat_max_len = 100000;`), and uses `table_schema = DATABASE()`. |
| **Oracle** | `LISTAGG(column_name, ',') WITHIN GROUP (ORDER BY ordinal_position)` | Uses `ALL_TAB_COLUMNS`; errors above 4,000 bytes unless `ON OVERFLOW TRUNCATE` is added. |
| **SQLite** | `GROUP_CONCAT(name, ',')` *(no `ORDER BY` inside `GROUP_CONCAT` until SQLite 3.44!)* | **No `information_schema`!** Query `FROM pragma_table_list t JOIN pragma_table_info(t.name) c WHERE t.type = 'table'`. |

---

### Extension: Finding *Near-Similar* Tables (80%+ Column Overlap)

To find tables that are **similar** (not just 100% identical)—e.g., `orders_2026` added 1 extra column—combine `information_schema.columns` with **Pattern #16 (Co-Occurrence Self-Join)** to compute **Jaccard Similarity** ($\frac{|A \cap B|}{|A \cup B|}$):

```sql
WITH base_cols AS (
    SELECT c.table_name, c.column_name
    FROM information_schema.columns c
    JOIN information_schema.tables t
      ON c.table_schema = t.table_schema AND c.table_name = t.table_name
    WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE'
),
table_sizes AS (
    SELECT table_name, COUNT(*) AS total_cols
    FROM base_cols
    GROUP BY table_name
),
shared AS (
    SELECT
        a.table_name AS table_a,
        b.table_name AS table_b,
        COUNT(*) AS shared_cols
    FROM base_cols a
    JOIN base_cols b
      ON a.column_name = b.column_name
     AND a.table_name < b.table_name
    GROUP BY a.table_name, b.table_name
)
SELECT
    s.table_a,
    s.table_b,
    s.shared_cols,
    ROUND(100.0 * s.shared_cols / (ta.total_cols + tb.total_cols - s.shared_cols), 1) AS jaccard_similarity_pct
FROM shared s
JOIN table_sizes ta ON s.table_a = ta.table_name
JOIN table_sizes tb ON s.table_b = tb.table_name
WHERE 1.0 * s.shared_cols / (ta.total_cols + tb.total_cols - s.shared_cols) >= 0.75
ORDER BY jaccard_similarity_pct DESC;
```
*(Catches `orders_2025` vs. `orders_2026` at `80%` overlap even when new columns were added over time!)*
