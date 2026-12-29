Building on your breakdown, let's trace **all three statistics (`AVG`, `MIN`, `MAX`) sliding together** on a real spike-and-dip timeline, uncover **two subtle traps with `RANGE` windows and missing days** (often missed even by senior analysts), and refactor the repeated `OVER` clauses into a clean **`WINDOW` block**.

---

### Deep-Dive Execution Trace: Watching `AVG`, `MIN`, and `MAX` Slide Together

Suppose `daily_sales` has 10 consecutive days of normal `$100` sales, except for **a `$500` spike on `Dec 03`** and **a `$20` dip on `Dec 05`**:

| `sale_date` | `daily_total` | Active 7-Row Frame (`6 PRECEDING AND CURRENT ROW`) | `rolling_7day_avg` | `rolling_7day_min` | `rolling_7day_max` |
| :--- | :---: | :--- | :---: | :---: | :---: |
| `Dec 01` | `$100` | `[100]` *(1 row)* | `$100.00` | `$100` | `$100` |
| `Dec 02` | `$100` | `[100, 100]` *(2 rows)* | `$100.00` | `$100` | `$100` |
| `Dec 03` | **`$500`** | `[100, 100, 500]` *(3 rows)* | `$233.33` | `$100` | **`$500`** |
| `Dec 04` | `$100` | `[100, 100, 500, 100]` *(4 rows)* | `$200.00` | `$100` | `$500` |
| `Dec 05` | **`$20`** | `[100, 100, 500, 100, 20]` *(5 rows)* | `$164.00` | **`$20`** | `$500` |
| `Dec 06` | `$100` | `[100, 100, 500, 100, 20, 100]` *(6 rows)* | `$153.33` | `$20` | `$500` |
| `Dec 07` | `$100` | `[100, 100, 500, 100, 20, 100, 100]` *(Full 7)* | `$145.71` | `$20` | `$500` |
| `Dec 08` | `$100` | `[100, 500, 100, 20, 100, 100, 100]` *(drops Dec 01)* | `$145.71` | `$20` | `$500` |
| `Dec 09` | `$100` | `[500, 100, 20, 100, 100, 100, 100]` *(drops Dec 02)* | `$145.71` | `$20` | `$500` |
| **`Dec 10`** | `$100` | `[100, 20, 100, 100, 100, 100, 100]` *(drops Dec 03 `$500`!)* | **`$88.57`** 📉 | `$20` | **`$100`** 📉 |

* **Notice the "Window Echo" Effect on `Dec 10`**:
  * Sales on `Dec 06, 07, 08, 09, 10` were completely flat (`$100` every day), yet on `Dec 10` **`rolling_7day_avg` suddenly plunges from `$145.71` to `$88.57` and `rolling_7day_max` drops from `$500` to `$100`**—not because anything happened on `Dec 10`, but because the `Dec 03` spike finally aged out of the 7-day trailing window!

---

### Deeper Engineering Nuances Beyond Basic Window Syntax

#### 1. Why `RANGE BETWEEN INTERVAL '6 days'` Still Fails on Missing Zero-Sale Days!
* Your counterpoint rightly noted switching from `ROWS` to `RANGE BETWEEN INTERVAL '6 day' PRECEDING` when dates have gaps—**but there are two subtle traps here**:
  1. **It Doesn't Fix Missing `$0` Days (`AVG` & `MIN` Bias!)**:
     Suppose your store had `$0` sales on Sunday (`Dec 06`), so Sunday has **no row** in `daily_sales`. Even with `RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW`, `RANGE` only looks at *existing rows* inside the 7-day span—meaning it averages **6 rows (`$100`) instead of 7 (`$85.71`)**, and reports **`rolling_7day_min = $100` instead of `$0`**!
     * **True Fix**: Always `LEFT JOIN` `daily_sales` onto a gapless calendar spine with `COALESCE(daily_total, 0)` *first*, and then `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` is both fast and exact!
  2. **Dialect Limits on `RANGE` + `INTERVAL`**:
     `RANGE BETWEEN INTERVAL '6 day' PRECEDING` works in **PostgreSQL, MySQL 8+, Oracle, and DuckDB**—**but fails** in **SQL Server, SQLite, and Snowflake** (and BigQuery requires converting dates to integer `UNIX_DATE(sale_date)` first).

#### 2. Under-the-Hood Performance: Why `MIN`/`MAX` Scale Differently From `AVG`
* **`AVG` (`SUM / COUNT`) is invertible**: As the frame slides 1 step, the engine adds the entering value and subtracts the exiting value in $O(1)$ constant time, regardless of whether the window is 7 days or 365 days!
* **`MIN` and `MAX` are non-invertible**: You cannot subtract a departing `$500` to discover the new maximum! Unless the engine implements a monotonic deque/segment tree, wide `MIN`/`MAX` frames (`ROWS BETWEEN 364 PRECEDING`) have to scan inside the frame—so keep rolling `MIN`/`MAX` windows reasonably sized (or avoid unnecessary duplicate window definitions).

#### 3. Avoiding Copy-Paste Frame Drift With the `WINDOW` Clause
* Look at the example SQL: it duplicates `OVER (ORDER BY sale_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)` **three separate times**.
* If a developer updates the query from a 7-day window (`6 PRECEDING`) to a 30-day window (`29 PRECEDING`) and accidentally forgets to update `MAX(...)`, `rolling_30day_max` will silently remain a 7-day max!
* **Fix**: Define the window **once** using a named **`WINDOW w AS (...)`** clause *(supported in PostgreSQL, MySQL 8+, SQLite 3.25+, BigQuery, and DuckDB; note SQL Server does not support `WINDOW` yet)*!

---

### Production-Hardened Rewrite (Named `WINDOW` + Full-Window Guard + Breakout Flag)

```sql
SELECT
    sale_date,
    daily_total,
    -- Suppress misleading partial averages during Days 1–6 (optional)
    CASE WHEN COUNT(*) OVER w = 7 THEN ROUND(AVG(daily_total) OVER w, 2) END AS rolling_7day_avg,
    CASE WHEN COUNT(*) OVER w = 7 THEN MIN(daily_total) OVER w           END AS rolling_7day_min,
    CASE WHEN COUNT(*) OVER w = 7 THEN MAX(daily_total) OVER w           END AS rolling_7day_max,
    -- True out-of-sample breakout check (strictly prior 7 days, excluding today!)
    CASE
        WHEN COUNT(*) OVER w_prior = 7
         AND daily_total > MAX(daily_total) OVER w_prior
        THEN '7-Day High Breakout'
        ELSE 'Normal'
    END AS anomaly_flag
FROM daily_sales
WINDOW
    w       AS (ORDER BY sale_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),
    w_prior AS (ORDER BY sale_date ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING)
ORDER BY sale_date;
```
*(Notice how cleanly `w` and `w_prior` share the exact same `ORDER BY sale_date` sort, while `w_prior` excludes `CURRENT ROW` so today's spike can be tested cleanly against the prior 7-day ceiling without biasing itself!)*
