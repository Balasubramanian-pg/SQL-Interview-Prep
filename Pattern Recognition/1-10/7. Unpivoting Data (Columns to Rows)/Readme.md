### High-Level Intuition: Wide-to-Long ("Melting" / Unpivoting)

* **The Structural Problem (Spreadsheet Format vs. Analytical Format)**:
  * External data sources (Excel exports, CSV reports, survey results, legacy denormalized tables) frequently arrive in **wide format**: `(product, Q1, Q2, Q3, Q4)`, where values like `Q1`–`Q4` are baked directly into column headers.
  * While wide tables are easy for humans to read, they are terrible for SQL analytics: you can't easily run a `GROUP BY quarter`, compute a moving average across quarters with `OVER (ORDER BY quarter)`, filter `WHERE quarter IN ('Q1', 'Q3')`, or join against a calendar dimension table.
* **The Solution (Unpivoting / Melting)**:
  * Unpivoting is the **exact inverse** of the previous Pivoting pattern: it transforms **column headers into row values**, converting a wide table into a **long (normalized / tidy) table**: `(product, quarter, sales)`.
  * Instead of collapsing rows via `GROUP BY`, unpivoting **multiplies rows**: every 1 input row with $K$ target columns expands into $K$ output rows.
* **The Core Mechanism**:
  * Split the wide table into $K$ separate vertical slices (one `SELECT` per column), stamp each slice with a **hardcoded string literal** representing the old column header (`'Q1'`, `'Q2'`, etc.), and stack all slices vertically using **`UNION ALL`**.

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `quarterly_sales` table looks like this (notice `Laptop` has a `NULL` in `Q4`, and `Phone` has `0` in `Q3`):

| `product` | `Q1` | `Q2` | `Q3` | `Q4` |
| :--- | :---: | :---: | :---: | :---: |
| `Laptop` | `1500` | `0` | `1200` | `NULL` |
| `Phone` | `800` | `600` | `0` | `900` |

Let's trace how the database executes the `UNION ALL` unpivot step-by-step.

---

#### Step 1: Projecting Each Column Slice with a Literal Identifier

```sql
SELECT product, 'Q1' AS quarter, Q1 AS sales FROM quarterly_sales
```

* **Anatomy of Each `SELECT` Branch**:
  * **1. Identifier / Key Columns (`product`)**: Columns that should remain unchanged and repeat across every unpivoted row.
  * **2. Synthetic Label Column (`'Q1' AS quarter`)**: A hardcoded string literal capturing the *name* of the column being extracted. This turns metadata (the column header) into actual queryable data.
  * **3. Value Column (`Q1 AS sales`)**: The actual metric stored in that column, aliased to a unified name (`sales`).
* **What Each Branch Produces Independently**:
  * **Branch 1 (`'Q1'`)**:
    * `('Laptop', 'Q1', 1500)`
    * `('Phone', 'Q1', 800)`
  * **Branch 2 (`'Q2'`)**:
    * `('Laptop', 'Q2', 0)`
    * `('Phone', 'Q2', 600)`
  * **Branch 3 (`'Q3'`)**:
    * `('Laptop', 'Q3', 1200)`
    * `('Phone', 'Q3', 0)`
  * **Branch 4 (`'Q4'`)**:
    * `('Laptop', 'Q4', NULL)`
    * `('Phone', 'Q4', 900)`

---

#### Step 2: Vertical Stacking (`UNION ALL`)

```sql
SELECT product, 'Q1' AS quarter, Q1 AS sales FROM quarterly_sales
UNION ALL
SELECT product, 'Q2' AS quarter, Q2 AS sales FROM quarterly_sales
UNION ALL
SELECT product, 'Q3' AS quarter, Q3 AS sales FROM quarterly_sales
UNION ALL
SELECT product, 'Q4' AS quarter, Q4 AS sales FROM quarterly_sales;
```

* **How `UNION ALL` Combines the Slices**:
  * `UNION ALL` requires every `SELECT` branch to have the **exact same number of columns** (here, 3) and **compatible data types** in each position (`TEXT`, `TEXT`, `NUMERIC`).
  * **Schema Inheritance**: The **first `SELECT` branch** dictates the final output column names (`product`, `quarter`, `sales`). Subsequent branches just align positionally (their aliases are ignored by SQL, though keeping them makes the query self-documenting).
* **Why `UNION ALL` (and NOT `UNION`)?**
  * **`UNION` (without `ALL`)** forces the database to perform an expensive global `SORT` or `HASH` across the entire combined result set to find and eliminate duplicate rows.
  * **`UNION ALL`** skips deduplication completely—it simply streams/appends the rows from one branch after another in $O(N)$ linear time.
  * Even more importantly: if `quarterly_sales` happened to contain two identical rows (or you omitted a distinguishing ID column), `UNION` would **silently delete legitimate data**, whereas `UNION ALL` preserves every row faithfully.

---

#### Step 3: Resulting Normalized Table (Row Multiplication)

* 2 input rows $\times$ 4 `UNION ALL` branches = **8 output rows**:

| `product` | `quarter` | `sales` |
| :--- | :---: | :---: |
| `Laptop` | `Q1` | `1500` |
| `Phone` | `Q1` | `800` |
| `Laptop` | `Q2` | `0` |
| `Phone` | `Q2` | `600` |
| `Laptop` | `Q3` | `1200` |
| `Phone` | `Q3` | `0` |
| `Laptop` | `Q4` | `NULL` |
| `Phone` | `Q4` | `900` |

* *(Notice the interleaved ordering!)* Because `UNION ALL` stacks Branch 1, then Branch 2, then Branch 3, then Branch 4, all `'Q1'` rows appear together before `'Q2'`—and in parallelized query engines, even that order isn't guaranteed. Always add an outer `ORDER BY product, quarter` if you need rows grouped by product.

---

### Edge Cases, Subtle Bugs, and Production Gotchas

* **1. The `NULL` Row Retention Behavior (`UNION ALL` vs. `UNPIVOT`)**:
  * Look at row 7 above: `('Laptop', 'Q4', NULL)`.
  * Because `UNION ALL` blindly stacks every row from every branch, **`NULL` values become explicit rows** in your output.
  * In contrast, native `UNPIVOT` operators (in SQL Server, Oracle, Snowflake) **automatically drop `NULL` rows by default**!
  * *Fix if you want to drop `NULL`s in `UNION ALL`*: Either add `WHERE Q1 IS NOT NULL` to each branch (best, allows index filtering), or wrap the `UNION ALL` in a CTE/subquery and filter `WHERE sales IS NOT NULL` (or `WHERE sales > 0` if zeroes are also unwanted).

* **2. Data Type Mismatches Across Columns**:
  * If `Q1` is stored as `INT`, `Q2` as `DECIMAL(10,2)`, and `Q3` accidentally as `VARCHAR`, `UNION ALL` must reconcile them into a single `sales` column type.
  * Mixing `INT` and `DECIMAL` silently promotes everything to `DECIMAL`, but mixing `INT` and `VARCHAR` causes a runtime crash (or implicit string conversion in lenient engines like SQLite, breaking downstream `SUM()` math!).
  * **Best Practice**: Explicitly `CAST(Q1 AS DECIMAL(12,2))` if column types aren't guaranteed identical.

* **3. The Hidden Performance Trap: $K$ Full Table Scans!**:
  * Look closely at the `FROM` clauses: `FROM quarterly_sales` is written **4 separate times**.
  * Most SQL optimizers execute each `UNION ALL` branch independently, meaning this query reads `quarterly_sales` from disk/memory **4 times**.
  * For 4 quarters on a small table, that's harmless. But if you unpivot **52 weekly columns** or **365 daily columns** on a 50-million-row table—or worse, if `quarterly_sales` is a **complex, slow CTE or View**—running it 52 times multiplies your execution cost by $52\times$!
  * *(See the Single-Pass Alternatives below to fix this!)*

* **4. Unpivoting Multiple Paired Metrics Simultaneously**:
  * Suppose your wide table has *both* sales and units: `(product, Q1_sales, Q1_units, Q2_sales, Q2_units, ...)`.
  * Unlike native `UNPIVOT` (which struggles with paired columns), the `UNION ALL` pattern (and the `LATERAL`/`VALUES` pattern below) handles paired columns effortlessly:
    ```sql
    SELECT product, 'Q1' AS quarter, Q1_sales AS sales, Q1_units AS units FROM quarterly_sales
    UNION ALL ...
    ```

---

### Modern Single-Pass Alternatives (Avoiding Multiple Table Scans)

When performance matters—or when you have many columns to unpivot—replace `UNION ALL` with one of these **single-scan ($1\times$ I/O)** techniques:

* **1. `CROSS APPLY` / `CROSS JOIN LATERAL` with `VALUES` (Best Portable Single-Pass Pattern)**:
  * Reads `quarterly_sales` **only once** and uses an inline virtual `VALUES` table to explode each row into 4 rows in memory!
  * **SQL Server (`CROSS APPLY`)**:
    ```sql
    SELECT q.product, v.quarter, v.sales
    FROM quarterly_sales AS q
    CROSS APPLY (
        VALUES
            ('Q1', q.Q1),
            ('Q2', q.Q2),
            ('Q3', q.Q3),
            ('Q4', q.Q4)
    ) AS v(quarter, sales)
    WHERE v.sales IS NOT NULL; -- optional NULL filter
    ```
  * **PostgreSQL / DuckDB (`CROSS JOIN LATERAL`)**:
    * Exact same `VALUES` block—just change `CROSS APPLY` to `CROSS JOIN LATERAL`, and add `ON TRUE` if required by older dialect rules (PostgreSQL accepts `CROSS JOIN LATERAL (...) AS v(...)` directly).
  * *Why engineers love this*: It scans the table **once**, supports paired metrics (`('Q1', q.Q1_sales, q.Q1_units)`), gives you total control over `NULL` handling, and works cleanly even if `quarterly_sales` is a heavy CTE.

* **2. Native `UNPIVOT` Operator (SQL Server, Oracle, Snowflake, BigQuery, DuckDB)**:
  ```sql
  SELECT product, quarter, sales
  FROM quarterly_sales
  UNPIVOT (
      sales FOR quarter IN (Q1, Q2, Q3, Q4)
  ) AS unpvt;
  ```
  * **Key Behaviors to Remember**:
    * Scans the source table **only once**.
    * Automatically turns the unquoted column identifiers (`Q1, Q2, Q3, Q4`) into string values in the `quarter` column.
    * **Drops rows where `sales IS NULL` automatically** (to keep `NULL` rows, you must add `INCLUDE NULLS` in Oracle/Snowflake/BigQuery; SQL Server's `UNPIVOT` *cannot* keep `NULL`s without wrapping in `COALESCE` beforehand).

* **3. `UNNEST` with Parallel Arrays (PostgreSQL / BigQuery)**:
  * **PostgreSQL**:
    ```sql
    SELECT
        product,
        u.quarter,
        u.sales
    FROM quarterly_sales
    CROSS JOIN LATERAL UNNEST(
        ARRAY['Q1', 'Q2', 'Q3', 'Q4'],
        ARRAY[Q1, Q2, Q3, Q4]
    ) AS u(quarter, sales);
    ```
  * Ultra-concise, executes in a single pass, and preserves `NULL`s by default.
