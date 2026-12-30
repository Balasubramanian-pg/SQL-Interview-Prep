### High-Level Intuition: Sliding Windows Without Collapsing Rows

* **Why Do We Need a Moving Average?**
  * Raw time-series data (like daily stock prices, website traffic, or sensor readings) is often noisy and spiky. A **moving average** (or *rolling average*) smooths out short-term fluctuations by replacing each day's value with the average of itself and its recent neighbors, making the underlying trend visible.
* **Why a Window Function (`OVER`) Instead of `GROUP BY`?**
  * `GROUP BY` **collapses** multiple rows into a single summary row (e.g., collapsing 30 daily rows into 1 monthly row). You lose row-level detail, and a row can only belong to *one* group.
  * A **window function** preserves **every original row**. Instead of collapsing rows, it opens a temporary "sliding magnifying glass" (a **window frame**) centered relative to *each individual row*, computes an aggregate (`AVG`) over whatever rows fall inside that glass, and attaches the result directly alongside the original row—allowing rows to belong to multiple overlapping windows simultaneously.

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `stock_prices` table holds 9 trading days (note that Saturday `Jan 10` and Sunday `Jan 11` are missing because the stock market is closed on weekends):

| Row # | `date` | Day | `price` |
| :---: | :--- | :--- | :---: |
| 1 | `2026-01-05` | Mon | `10` |
| 2 | `2026-01-06` | Tue | `12` |
| 3 | `2026-01-07` | Wed | `14` |
| 4 | `2026-01-08` | Thu | `16` |
| 5 | `2026-01-09` | Fri | `18` |
| — | *(Jan 10–11)* | *(Weekend)* | — |
| 6 | `2026-01-12` | Mon | `20` |
| 7 | `2026-01-13` | Tue | `22` |
| 8 | `2026-01-14` | Wed | `24` |
| 9 | `2026-01-15` | Thu | `26` |

Let's trace the SQL clause by clause.

---

#### Step 1: Partitioning and Ordering Chronologically (`OVER (ORDER BY date)`)

```sql
AVG(price) OVER (ORDER BY date ...)
```

* **Implicit Partition**:
  * Because there is no `PARTITION BY` clause inside `OVER (...)`, the database treats the **entire `stock_prices` table as one single partition**. (If the table held multiple stocks, you would need `PARTITION BY ticker` so Apple's prices never bleed into Microsoft's window).
* **Sorting Within the Partition (`ORDER BY date`)**:
  * Before any sliding math can happen, the engine sorts all rows chronologically by `date`.
  * This establishes a deterministic sequence (Row 1 $\rightarrow$ Row 9) so that positional keywords like `PRECEDING` ("before this row") and `FOLLOWING` ("after this row") have a clear direction.
* **Crucial Pitfall — What If You Omit the Frame Clause?**
  * If you only wrote `AVG(price) OVER (ORDER BY date)` without `ROWS BETWEEN ...`, SQL defaults to `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`.
  * That would compute a **cumulative (expanding) running average** from the very beginning of time, *not* a 7-day moving average! Explicitly specifying the window frame is mandatory for sliding windows.

---

#### Step 2: Defining and Sliding the Frame (`ROWS BETWEEN 6 PRECEDING AND CURRENT ROW`)

```sql
ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
```

* **Breaking Down the Frame Syntax**:
  * **`ROWS`**: Tells the engine to count **physical rows** relative to the current row's position in the sorted list (not calendar days—more on this critical distinction below!).
  * **`6 PRECEDING`**: The lower boundary of the frame starts **6 rows before** the current row.
  * **`CURRENT ROW`**: The upper boundary stops at the **current row itself**.
  * **Why `6` instead of `7`?** Because the frame is inclusive of both boundaries: $6\text{ preceding rows} + 1\text{ current row} = \mathbf{7\text{ rows total}}$.
* **How the Frame Slides Row by Row**:
  * For Rows 1 through 6, there aren't 6 rows behind them yet. SQL does **not** error out or return `NULL`—it simply clips the lower boundary at the start of the partition (Row 1) and averages however many rows are available ("warm-up" phase).
  * Starting at Row 7, the frame reaches its full width of 7 rows.
  * At Row 8, the frame shifts forward by 1 row: Row 1 (`10`) falls out of the back of the window, and Row 8 (`24`) enters the front.

---

#### Step 3: Computing `AVG()` Per Frame & Projecting Original Columns

```sql
SELECT
    date,
    price,
    AVG(price) OVER (...) AS moving_avg
FROM stock_prices;
```

* **Row-by-Row Execution Trace**:

| Row | `date` | `price` | Rows Included in `6 PRECEDING AND CURRENT ROW` | Frame Size | Calculation (`SUM / COUNT`) | `moving_avg` |
| :---: | :--- | :---: | :--- | :---: | :--- | :---: |
| 1 | `2026-01-05` | `10` | `[10]` | 1 *(partial)* | `10 / 1` | **`10.00`** |
| 2 | `2026-01-06` | `12` | `[10, 12]` | 2 *(partial)* | `22 / 2` | **`11.00`** |
| 3 | `2026-01-07` | `14` | `[10, 12, 14]` | 3 *(partial)* | `36 / 3` | **`12.00`** |
| 4 | `2026-01-08` | `16` | `[10, 12, 14, 16]` | 4 *(partial)* | `52 / 4` | **`13.00`** |
| 5 | `2026-01-09` | `18` | `[10, 12, 14, 16, 18]` | 5 *(partial)* | `70 / 5` | **`14.00`** |
| 6 | `2026-01-12` | `20` | `[10, 12, 14, 16, 18, 20]` | 6 *(partial)* | `90 / 6` | **`15.00`** |
| 7 | `2026-01-13` | `22` | `[10, 12, 14, 16, 18, 20, 22]` | **7 (Full)** | `112 / 7` | **`16.00`** |
| 8 | `2026-01-14` | `24` | `[12, 14, 16, 18, 20, 22, 24]` *(drops `10`)* | **7 (Full)** | `126 / 7` | **`18.00`** |
| 9 | `2026-01-15` | `26` | `[14, 16, 18, 20, 22, 24, 26]` *(drops `12`)* | **7 (Full)** | `140 / 7` | **`20.00`** |

* **How the Engine Computes This Fast ($O(N)$ Sliding)**:
  * A naive implementation would re-sum 7 rows for every row ($O(N \times W)$). Modern database engines instead maintain a **running state** as the window slides: when moving from Row 7 to Row 8, they subtract the departing row (`10`), add the entering row (`24`), and divide by `7` in constant $O(1)$ time per row!

---

### Deep Dive: `ROWS` vs. `RANGE` (The "7 Trading Days" vs. "7 Calendar Days" Trap)

Look closely at Row 7 (`2026-01-13`) in our trace above:
* Because the weekend (`Jan 10–11`) had no rows, `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` reached all the way back to **`2026-01-05`** (which is **9 calendar days** ago!) to gather 7 physical rows.
* This exposes the single most common conceptual bug in SQL sliding windows: confusing **`ROWS`** with **`RANGE`**:

* **`ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` (Row-Count Window)**:
  * Counts **7 physical rows** regardless of how many calendar days separate them.
  * *When it's right*: When you mean **"7-trading-day moving average"** (standard in finance, where weekends don't exist as trading periods).
  * *When it's wrong*: If your data has random missing dates (e.g., an IoT sensor offline for 2 weeks) and you still need a true **7-calendar-day** window.

* **`RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW` (Value-Based Window)**:
  * Looks at the **value** of `date` rather than row count, including every row where `date >= current_date - 6 days` and `date <= current_date`.
  * On Tuesday `2026-01-13`, `RANGE` looks back to Wednesday `2026-01-07`, averaging only the **5** trading days in that 7-calendar-day span (`[14, 16, 18, 20, 22]`).
  * *Dialect Note*: Interval-based `RANGE` is supported in **PostgreSQL**, **MySQL 8+**, **Oracle**, and **DuckDB** (SQL Server does *not* support `INTERVAL` in `RANGE`; BigQuery requires converting dates to integer offsets like `UNIX_DATE(date)`).

---

### Edge Cases, Subtle Bugs, and Production Gotchas

* **1. Suppressing Partial "Warm-Up" Windows (Rows 1–6)**:
  * In our trace, Row 1's "7-day moving average" is just `10.00` (a 1-day average!), which can mislead downstream analysts or charts.
  * **Fix**: Require a full count of 7 rows before outputting an average (using a `WINDOW` clause to avoid repeating the frame definition):
    ```sql
    SELECT
        date,
        price,
        CASE
            WHEN COUNT(*) OVER w = 7 THEN AVG(price) OVER w
            ELSE NULL
        END AS moving_avg
    FROM stock_prices
    WINDOW w AS (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW);
    ```

* **2. `NULL` Values in `price`**:
  * SQL's `AVG()` automatically **ignores `NULL`s**. If one of the 7 rows in the window has `price = NULL`, `AVG(price)` sums the 6 non-null prices and divides by `6`, not `7`.
  * Also note: `COUNT(*) OVER w` counts rows *including* `NULL` prices, whereas `COUNT(price) OVER w` counts only non-null prices! Choose intentionally depending on whether missing prices should shrink the denominator or invalidate the window.

* **3. Multiple Entities (`PARTITION BY`) & Duplicate Dates**:
  * **Multiple Stocks**: Always add `PARTITION BY ticker` inside `OVER (...)` if the table holds multiple stocks.
  * **Duplicate Dates**: If `stock_prices` has two rows with the same `date` (e.g., intraday ticks or accidental duplicates), `ORDER BY date` with `ROWS` makes the frame **non-deterministic** (two runs might order the tied rows differently, yielding slightly different moving averages on boundary rows). Aggregate to one row per day first or add a tie-breaker column (`ORDER BY date, id`).

* **4. Variations of Frame Boundaries (Trailing vs. Centered vs. Strict Past)**:
  * **Trailing (Standard Forecasting / Dashboards)**: `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` *(today + past 6 days)*.
  * **Strictly Prior (Anomaly Detection / Lagging Baseline)**: `ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING` *(excludes today! Useful when comparing today's price against the prior 7-day baseline without today's spike biasing its own baseline)*.
  * **Centered (Historical Trend Smoothing)**: `ROWS BETWEEN 3 PRECEDING AND 3 FOLLOWING` *(averages 3 days before, today, and 3 days after—can only be computed retrospectively)*.

* **5. Performance & Output Ordering**:
  * Just like `GROUP BY`, `OVER (ORDER BY date)` is *not* guaranteed by the SQL standard to preserve the final query output order if another operation occurs (always add an outer `ORDER BY date` if sorted output is required, especially with `PARTITION BY`).
  * Creating a B-tree index on `(date)`—or `(ticker, date)` when partitioned—allows the query optimizer to read rows already sorted, completely eliminating the memory-intensive `Sort` step before sliding the window.
