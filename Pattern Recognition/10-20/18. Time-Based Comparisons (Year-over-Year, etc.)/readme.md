### High-Level Intuition: Seasonality & Aligning Separate Rows Side-by-Side

* **Why Year-over-Year (YoY) Matters More Than Month-over-Month (MoM)**:
  * Most businesses are heavily seasonal: retail surges every December and drops every January. Comparing January 2026 directly against December 2025 makes normal post-holiday normalization look like a business collapse.
  * Comparing **January 2026 vs. January 2025** isolates true underlying growth from seasonal cycles.
* **The Structural Challenge in SQL**:
  * A `GROUP BY year, month` aggregation places `(2025, 1)` and `(2026, 1)` on **two separate rows**.
  * SQL cannot subtract a value on Row 1 from a value on Row 5 directly unless you bring both values onto the **same row**.
* **The Two-Stage Solution (Pre-Aggregate $\rightarrow$ Offset Self-Join)**:
  1. **Pre-aggregate** millions of raw transactions down to one tiny summary row per `(year, month)` inside a CTE.
  2. **Self-join** that summary CTE to itself using a **time-offset predicate** (`curr.month = prev.month AND curr.year = prev.year + 1`), placing `current_sales` and `previous_sales` side-by-side for horizontal arithmetic.

---

### Deep-Dive Walkthrough of the Entire Flow

Suppose after aggregating `sales` by `(year, month)`, our `monthly_sales` CTE holds these 6 rows (notice `2025-02` had no sales, and `2025-03` was a newly added month with no `2024-03` baseline):

| `year` | `month` | `total_sales` |
| :---: | :---: | :---: |
| `2024` | `1` | `100` |
| `2024` | `2` | `200` |
| `2025` | `1` | `125` |
| — | *(2025-02 missing)* | — |
| `2025` | `3` | `300` |
| `2026` | `1` | `150` |
| `2026` | `2` | `250` |

Let's trace how the engine executes each phase.

---

#### Step 1: Extracting Time Components & Pre-Aggregating (`WITH monthly_sales AS (...)`)

```sql
WITH monthly_sales AS (
    SELECT
        EXTRACT(YEAR FROM sale_date) AS year,
        EXTRACT(MONTH FROM sale_date) AS month,
        SUM(amount) AS total_sales
    FROM sales
    GROUP BY year, month
)
```

* **Why Pre-Aggregate *Before* Self-Joining?**
  * Never self-join raw transactional tables directly (`sales curr JOIN sales prev`)! If January 2026 has 100,000 orders and January 2025 has 80,000 orders, self-joining raw orders creates a **Cartesian explosion** of $100,000 \times 80,000 = 8\text{ billion rows}$!
  * Pre-aggregating first collapses millions of raw orders into just **12 rows per year**, so the subsequent self-join runs in microseconds.
* **Dialect Note on `GROUP BY year, month`**:
  * PostgreSQL, MySQL, SQLite, DuckDB, and BigQuery allow referencing the `SELECT` aliases `year, month` in `GROUP BY`.
  * **SQL Server and Oracle** require repeating the expressions (`GROUP BY YEAR(sale_date), MONTH(sale_date)` or `EXTRACT(...)`).

---

#### Step 2: Self-Joining with a Time-Offset Condition (`curr LEFT JOIN prev`)

```sql
FROM monthly_sales curr
LEFT JOIN monthly_sales prev
    ON curr.month = prev.month
    AND curr.year = prev.year + 1
```

* **How the Two Aliases Work**:
  * Think of `curr` and `prev` as two identical copies of the 6-row `monthly_sales` table laid next to each other.
  * For every row in `curr`, SQL searches `prev` for a row with:
    1. **Same season**: `curr.month = prev.month`
    2. **Exactly 1 year earlier**: `curr.year = prev.year + 1` (e.g., if `curr.year` is `2025`, `prev.year` must be `2024`, since $2025 = 2024 + 1$).
* **Intermediate Result Immediately After `LEFT JOIN` (Before `WHERE`)**:

| `curr.year` | `curr.month` | `curr.total_sales` | Match in `prev`? | `prev.total_sales` |
| :---: | :---: | :---: | :--- | :---: |
| `2024` | `1` | `100` | No (`2023-01` doesn't exist) | `NULL` |
| `2024` | `2` | `200` | No (`2023-02` doesn't exist) | `NULL` |
| `2025` | `1` | `125` | **Yes** (`2024-01`) | **`100`** |
| `2025` | `3` | `300` | No (`2024-03` missing) | `NULL` |
| `2026` | `1` | `150` | **Yes** (`2025-01`) | **`125`** |
| `2026` | `2` | `250` | No (`2025-02` missing!) | `NULL` |

---

#### Step 3: Filtering, Calculating Growth, & Ordering

```sql
SELECT
    curr.year,
    curr.month,
    curr.total_sales AS current_sales,
    prev.total_sales AS previous_sales,
    (curr.total_sales - prev.total_sales) / prev.total_sales * 100 AS growth_percent
...
WHERE prev.total_sales IS NOT NULL
ORDER BY curr.year, curr.month;
```

* **Notice What `WHERE prev.total_sales IS NOT NULL` Does**:
  * It discards every row where `prev` didn't match (`2024-01`, `2024-02`, `2025-03`, and `2026-02`).
  * *(Subtle point)*: Writing `LEFT JOIN ... WHERE prev.col IS NOT NULL` actually turns the `LEFT JOIN` into an **`INNER JOIN`**! If you *wanted* to keep `2026-02` in the report (showing `previous_sales = NULL` and `growth_percent = NULL`), you would omit `WHERE prev.total_sales IS NOT NULL` (or filter `WHERE curr.year >= 2025` instead).
* **Computing Growth**:
  * `2025-01`: $(125 - 100) / 100 \times 100 = \mathbf{25.0\%}$
  * `2026-01`: $(150 - 125) / 125 \times 100 = \mathbf{20.0\%}$
* **Final Output**:

| `year` | `month` | `current_sales` | `previous_sales` | `growth_percent` |
| :---: | :---: | :---: | :---: | :---: |
| `2025` | `1` | `125` | `100` | `25` |
| `2026` | `1` | `150` | `125` | `20` |

---

### Edge Cases, Subtle Bugs, and Production Gotchas

* **1. The Division-by-Zero Crash (`prev.total_sales = 0`)**:
  * `WHERE prev.total_sales IS NOT NULL` only protects against `NULL`—it does **not** protect against **`0`**!
  * If `2025-02` had `$0` net sales (e.g., `$500` sales minus `$500` refunds), `prev.total_sales` is `0`, `0 IS NOT NULL` is `TRUE`, and `/ prev.total_sales` **crashes the entire query** with a `Division by zero` error!
  * **Fix**: Always wrap the denominator in **`NULLIF(..., 0)`**:
    ```sql
    100.0 * (curr.total_sales - prev.total_sales) / NULLIF(prev.total_sales, 0)
    ```

* **2. The Integer Division Truncation Bug (`* 100` vs. `100.0 *`)**:
  * If `amount` in `sales` is an integer type (`INT` / `BIGINT`, common when storing cents), then in **PostgreSQL, SQL Server, and SQLite**:
    `(125 - 100) / 100 * 100` $\rightarrow$ `25 / 100` truncates via integer division to **`0`** $\rightarrow$ `0 * 100 = 0`!
  * Any growth between `-99%` and `+99%` silently rounds down to **`0%`**!
  * **Fix**: Multiply by **`100.0`** (decimal literal) **before** dividing, as shown in the `NULLIF` snippet above.

* **3. Incomplete Current Month Bias (MTD vs. Full-Month Trap)**:
  * Imagine running this query mid-month (e.g., on **December 15th** or **December 29th**):
    * `curr` (`2026-12`) only has **15 or 29 days** of sales.
    * `prev` (`2025-12`) has all **31 days** of sales!
    * Comparing partial Dec 2026 against full Dec 2025 falsely shows negative growth.
  * **Fix**: For live reports, either exclude the incomplete current month (`WHERE sale_date < DATE_TRUNC('month', CURRENT_DATE)`) or cap previous years to the same day-of-month (`EXTRACT(DAY FROM sale_date) <= EXTRACT(DAY FROM CURRENT_DATE)` for the current month).

* **4. Negative Baselines (When Computing Profit Growth Instead of Revenue)**:
  * If the metric can be negative (e.g., `prev_profit = -100`, `curr_profit = +50`), `(50 - (-100)) / (-100) = -150%`—reporting *negative* growth even though profit improved by `$150`! Use `ABS(prev.total_sales)` in the denominator if negative baselines are possible.

---

### Alternative Approach: Self-Join vs. `LAG()` Window Functions

Many tutorials replace the self-join with `LAG()`. Understand **exactly when `LAG()` is faster—and when it silently breaks**:

* **1. Why Naive `LAG(..., 12)` Breaks on Missing Months**:
  * Writing `LAG(total_sales, 12) OVER (ORDER BY year, month)` avoids the self-join, **but only works if every single month has at least one sale**!
  * Look at our trace: `2025-02` had no row! Counting `12` physical rows backward from `2026-03` skips over the missing row and accidentally compares `2026-03` against `2025-02` or `2025-01`—corrupting every subsequent month!
  * Even `LAG(total_sales) OVER (PARTITION BY month ORDER BY year)` **still breaks** on our trace: for `2026-02`, the immediately preceding February row in `monthly_sales` is **`2024-02`**, silently comparing 2026 against 2 years ago instead of 1 year ago!
  * **Key Takeaway**: The **Self-Join (`curr.year = prev.year + 1`) is immune to missing-month gaps**, whereas `LAG()` requires first joining onto a complete, gapless calendar spine!

* **2. The Single-Pass `RANGE` Window Alternative (PostgreSQL / DuckDB / Oracle)**:
  * If your database supports numeric `RANGE` frames, you can get both **single-pass speed** *and* **exact 1-year gap safety** without a self-join:
    ```sql
    WITH monthly_sales AS (
        SELECT
            EXTRACT(YEAR FROM sale_date)::int AS year,
            EXTRACT(MONTH FROM sale_date)::int AS month,
            SUM(amount) AS total_sales
        FROM sales
        GROUP BY 1, 2
    ),
    yoy AS (
        SELECT
            year,
            month,
            total_sales AS current_sales,
            MAX(total_sales) OVER (
                PARTITION BY month
                ORDER BY year
                RANGE BETWEEN 1 PRECEDING AND 1 PRECEDING
            ) AS previous_sales
        FROM monthly_sales
    )
    SELECT
        year,
        month,
        current_sales,
        previous_sales,
        100.0 * (current_sales - previous_sales) / NULLIF(previous_sales, 0) AS growth_percent
    FROM yoy
    WHERE previous_sales IS NOT NULL
    ORDER BY year, month;
    ```
  * Because `RANGE BETWEEN 1 PRECEDING AND 1 PRECEDING` checks the *value* `year - 1` (not row position), `2026-02` cleanly gets `NULL` when `2025-02` is missing, rather than grabbing `2024-02`!
