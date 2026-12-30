### High-Level Intuition: Why Percentiles Beat Averages (and Discrete vs. Continuous)

* **Why Averages Lie on Skewed Data**:
  * In real-world distributions like API latencies, incomes, or order values, a few extreme outliers heavily distort `AVG()`.
  * If 9 requests take `20 ms` and 1 request stalls for `10,000 ms`, `AVG()` reports `1,018 ms`—a number that describes *neither* normal users nor slow users.
  * **Percentiles** (like the **50th / median**, **90th / p90**, or **99th / p99**) answer: *"What threshold are $90\%$ of requests faster than (or equal to)?"*
* **Why Percentiles Require Special Syntax (`WITHIN GROUP`)**:
  * Unlike `SUM` or `AVG` (which can process rows in any order), a percentile depends strictly on **sort order**. SQL expresses this with **Ordered-Set Aggregate syntax**:
    `PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY response_time)`.
* **Two Ways to Define a Percentile (Why the Two Queries Can Differ!)**:
  1. **`PERCENTILE_CONT` (Continuous / Interpolated)**: Treats data as a smooth continuum and **linearly interpolates** between the two nearest values when the target rank falls between rows (can return a number like `75.0` that doesn't actually exist in the table).
  2. **`PERCENTILE_DISC` / The Manual `CEILING` Query (Discrete / Exact)**: Never invents a new number—always picks the **actual observed value** at or just above the target cutoff.

---

### Deep-Dive Walkthrough of Both Approaches

Imagine our `response_logs` table contains 6 requests (already including one slow outlier):

| Log # | `response_time` (ms) |
| :---: | :---: |
| 1 | `10` |
| 2 | `20` |
| 3 | `30` |
| 4 | `40` |
| 5 | `50` |
| 6 | `100` |

Let's trace how **both** queries compute the 90th percentile ($p = 0.9$) on these 6 rows.

---

#### Approach 1: `PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY response_time)`

* **Step 1 (Sort Inside Group)**: The engine sorts `response_time` ascending: `[10, 20, 30, 40, 50, 100]` ($N = 6$).
* **Step 2 (Compute Exact Fractional Position)**:
  * Continuous interpolation maps $p \in [0, 1]$ across the $N - 1$ gaps between the 1st and $N$-th row:
    $$\text{position} = 1 + p \times (N - 1) = 1 + 0.9 \times (6 - 1) = 1 + 4.5 = \mathbf{5.5}$$
* **Step 3 (Linearly Interpolate Between Row 5 and Row 6)**:
  * Row 5 = `50`, Row 6 = `100`.
  * Position `5.5` sits **halfway (`0.5`)** between Row 5 and Row 6:
    $$50 + 0.5 \times (100 - 50) = \mathbf{75.0}$$
* **Result of Approach 1**: **`75.0`** (notice `75.0` isn't even a row in `response_logs`!).

---

#### Approach 2: The Manual Calculation (`ROW_NUMBER` + `CEILING`)

```sql
WITH ordered_times AS (
    SELECT
        response_time,
        ROW_NUMBER() OVER (ORDER BY response_time) AS row_num,
        COUNT(*) OVER () AS total_count
    FROM response_logs
)
SELECT response_time AS percentile_90
FROM ordered_times
WHERE row_num = CEILING(0.9 * total_count);
```

* **Step 1: Ordering & Numbering Inside the CTE**:
  * `ROW_NUMBER() OVER (ORDER BY response_time)` assigns `1..6`.
  * `COUNT(*) OVER ()` (empty `OVER ()` means the **entire table** is one window!) stamps `total_count = 6` onto every row:

| `response_time` | `row_num` | `total_count` | `0.9 * total_count` | `CEILING(...)` | Matches `row_num = CEILING`? |
| :---: | :---: | :---: | :---: | :---: | :--- |
| `10` | `1` | `6` | `5.4` | `6` | No |
| `20` | `2` | `6` | `5.4` | `6` | No |
| `30` | `3` | `6` | `5.4` | `6` | No |
| `40` | `4` | `6` | `5.4` | `6` | No |
| `50` | `5` | `6` | `5.4` | `6` | No |
| **`100`** | **`6`** | `6` | `5.4` | **`6`** | **Yes! $\rightarrow$ Returns `100`** |

* **Step 2: Calculating the Cutoff & Filtering**:
  * `0.9 * 6 = 5.4` $\rightarrow$ `CEILING(5.4)` rounds up to **`6`**.
  * `WHERE row_num = 6` selects Row 6: **`100`**.
* **Key Insight**:
  * Notice that the manual `CEILING(p * total_count)` query matches **`PERCENTILE_DISC(0.9)`** (`100`), *not* `PERCENTILE_CONT(0.9)` (`75.0`)!
  * *(Alternative discrete window approach)*: Many engineers use `CUME_DIST() OVER (ORDER BY response_time)` and take `MIN(response_time)` where `cume_dist >= 0.9`—which implements `PERCENTILE_DISC(0.9)` cleanly even with duplicate values.

---

### Edge Cases, Subtle Bugs, and Production Gotchas

* **1. The `NULL` Value Trap in the Manual Query (Critical Bug!)**:
  * Built-in `PERCENTILE_CONT` and `PERCENTILE_DISC` **ignore `NULL`s** automatically.
  * In the manual query, however, `COUNT(*) OVER ()` **counts `NULL` rows**, inflating `total_count`! Worse:
    * In **PostgreSQL / Oracle**, `ORDER BY response_time` puts `NULL`s **last**, so `row_num = CEILING(0.9 * total_count)` can literally land on a **`NULL`** row!
    * In **SQL Server / MySQL / SQLite**, `ORDER BY` puts `NULL`s **first**, giving `NULL`s row numbers `1, 2...` and shifting every real value's percentile downward!
  * **Fix**: Always add **`WHERE response_time IS NOT NULL`** inside the `ordered_times` CTE!

* **2. Grouping by Category (`PARTITION BY` Omission Bug)**:
  * Suppose you want the 90th percentile **per API endpoint** (`/login`, `/checkout`):
    * **With `PERCENTILE_CONT` (Postgres/Oracle/DuckDB)**: Simply add `endpoint` to `SELECT` and `GROUP BY endpoint`.
    * **With the Manual CTE**: You must add `PARTITION BY endpoint` to **both** `ROW_NUMBER() OVER (PARTITION BY endpoint ORDER BY response_time)` **and** `COUNT(*) OVER (PARTITION BY endpoint)`! If you leave `COUNT(*) OVER ()` unpartitioned, small endpoints compare their local `row_num` against the global table count and return **0 rows**!

* **3. The `p = 0` Boundary & Empty Table**:
  * If you pass `0` (0th percentile) to the manual query, `CEILING(0 * total_count) = 0`. Because `ROW_NUMBER()` starts at `1`, `WHERE row_num = 0` returns **0 rows**! (`PERCENTILE_CONT(0)` cleanly returns the minimum).

* **4. Performance at Scale ($O(N \log N)$ Full Sort vs. Approximate Percentiles)**:
  * Computing an exact percentile forces the database to **sort every single row** in memory (or spill to disk on tens of millions of rows).
  * For massive log tables (e.g., 100M+ telemetry events) where `99.9%` accuracy is plenty, modern analytical databases provide **streaming approximate quantiles** (t-digest / DDSketch) that run in a single linear pass with tiny fixed memory:
    * **BigQuery**: `APPROX_QUANTILES(response_time, 100)[OFFSET(90)]`
    * **Snowflake**: `APPROX_PERCENTILE(response_time, 0.9)`
    * **DuckDB**: `APPROX_QUANTILE(response_time, 0.9)`

---

### Dialect Support Matrix (Why This Pattern Varies So Much!)

Because SQL engines implemented percentiles in very different ways, know how your database behaves before running the prompt's query:

| SQL Engine | `PERCENTILE_CONT(0.9) WITHIN GROUP (...)` Behavior | Notes & Alternatives |
| :--- | :--- | :--- |
| **PostgreSQL / DuckDB / Oracle** | ✅ **True Aggregate** (works with `GROUP BY`) | Supports both `PERCENTILE_CONT` (interpolated) and `PERCENTILE_DISC` (exact). DuckDB also has shorthand `QUANTILE_CONT(col, 0.9)` and `MEDIAN(col)`. |
| **SQL Server (T-SQL)** | ⚠️ **Window Function ONLY** (must add `OVER (...)`) | Throws an error if used as a `GROUP BY` aggregate! You must write `SELECT DISTINCT endpoint, PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY response_time) OVER (PARTITION BY endpoint)`. |
| **MySQL 8+ / SQLite** | ❌ **Not Supported!** | Neither `PERCENTILE_CONT` nor `PERCENTILE_DISC` exists natively. **The manual CTE pattern (`ROW_NUMBER` / `CUME_DIST`) is required here!** |
| **BigQuery** | ⚠️ **Window Function Only (`OVER`)** | Syntax skips `WITHIN GROUP`: `PERCENTILE_CONT(response_time, 0.9) OVER ()`. For `GROUP BY` aggregation, use `APPROX_QUANTILES`. |
| **Snowflake** | ✅ **Supports Both** (`GROUP BY` & `OVER`) | Also supports `MEDIAN()` and fast `APPROX_PERCENTILE()`. |
