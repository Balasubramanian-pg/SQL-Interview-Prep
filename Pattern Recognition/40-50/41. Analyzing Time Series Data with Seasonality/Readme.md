Building on your overview of seasonal decomposition, let's trace **how the baselines and ratios evaluate step-by-step**, uncover **four subtle traps** (including missing zero-sale days, `EXTRACT(DOW)` dialect incompatibility, and trend distortion), and rewrite the query into a **single-pass Window Function pattern** that eliminates both extra CTEs and both `JOIN`s.

---

### Deep-Dive Execution Trace (Real 2026 Calendar Dates)

Suppose `sales` records orders across two consecutive Fridays and Saturdays spanning November and December 2026:

* `2026-11-27` *(Fri)*: two orders `$60 + $40` = **`$100`**
* `2026-11-28` *(Sat)*: `$200`
* `2026-12-04` *(Fri)*: `$140`
* `2026-12-05` *(Sat)*: `$300`

#### Step 1: `daily_sales` CTE (Daily Rollup + Component Extraction)
* Collapses same-day orders (`$60 + $40` $\rightarrow$ `$100`) and extracts `day_of_week` (`5 = Fri`, `6 = Sat` in PostgreSQL) and `month` (`11`, `12`).

#### Step 2: `day_of_week_avg` & `month_avg` CTEs (Computing Baselines)
* **`day_of_week_avg`**:
  * Friday (`5`): $(100 + 140) / 2 = \mathbf{\$120}$
  * Saturday (`6`): $(200 + 300) / 2 = \mathbf{\$250}$
* **`month_avg`**:
  * November (`11`): $(100 + 200) / 2 = \mathbf{\$150}$
  * December (`12`): $(140 + 300) / 2 = \mathbf{\$220}$

#### Step 3: Joining Baselines & Computing Ratios (Final Output)

| `sale_date` | Day / Month | `daily_total` | `typical_dow` | `typical_month` | `dow_ratio` | `month_ratio` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-11-27` | Fri / Nov | `$100` | `$120` | `$150` | **`0.83`** | **`0.67`** |
| `2026-11-28` | Sat / Nov | `$200` | `$250` | `$150` | **`0.80`** | **`1.33`** |
| `2026-12-04` | Fri / Dec | `$140` | `$120` | `$220` | **`1.17`** | **`0.64`** |
| `2026-12-05` | Sat / Dec | `$300` | `$250` | `$220` | **`1.20`** | **`1.36`** |

* Notice what the two ratios immediately reveal:
  * **Every Saturday** beats its monthly daily average (`1.33x` and `1.36x`), confirming weekend lift.
  * **Every December day** beats its day-of-week average (`1.17x` and `1.20x`), confirming holiday-month lift.

---

### Four Subtle Pitfalls & Dialect Traps

#### 1. Missing Zero-Sale Days & Timestamp Granularity (`daily_sales`)
* **Missing Days Inflate `AVG`**: If your store was open all 4 Sundays in November and had `$0` orders on 3 of them (and `$400` on 1 Sunday), `FROM sales GROUP BY sale_date` omits the 3 zero-sale Sundays—falsely reporting Sunday's average as **`$400`** instead of **`$100`**!
  * *Fix*: `LEFT JOIN` `sales` onto a gapless calendar spine (Pattern #10) with `COALESCE(SUM(amount), 0)` for operating days.
* **Timestamp Trap**: If `sale_date` is actually a `TIMESTAMP` (with hours/minutes/seconds), `GROUP BY sale_date` fails to aggregate to daily totals, making `AVG(daily_total)` average *per order* rather than *per day*! Always group by `CAST(sale_date AS DATE)`.

#### 2. `EXTRACT(DOW FROM ...)` Dialect & Day-Numbering Chaos
The prompt uses `EXTRACT(DOW FROM sale_date)`, which only works in **PostgreSQL and DuckDB** (`0 = Sun .. 6 = Sat`). Every major database uses different syntax and starting numbers:

| SQL Engine | Day-of-Week Function | Numbering (`Sun` – `Sat`) |
| :--- | :--- | :--- |
| **PostgreSQL / DuckDB** | `EXTRACT(DOW FROM d)` *(or `ISODOW`)* | `0`–`6` *(ISODOW: `1=Mon..7=Sun`)* |
| **MySQL 8+** | `DAYOFWEEK(d)` *(or `WEEKDAY(d)`)* | `1`–`7` *(WEEKDAY: `0=Mon..6=Sun`)* |
| **BigQuery** | `EXTRACT(DAYOFWEEK FROM d)` | `1`–`7` |
| **SQL Server** | `DATEPART(weekday, d)` | `1`–`7` *(Depends on `SET DATEFIRST`!)* |
| **Oracle** | `TO_CHAR(d, 'D')` | `1`–`7` *(Depends on `NLS_TERRITORY`!)* |
| **SQLite** | `CAST(STRFTIME('%w', d) AS INTEGER)` | `0`–`6` |

*(Pro tip: Also project a readable day label like `TO_CHAR(sale_date, 'Dy')` so nobody mistakes `0` vs `1` for Monday vs Sunday!)*

#### 3. Integer Division Truncation & Zero-Division (`NULLIF`)
* In **SQL Server**, if `amount` is an `INT`, `AVG(daily_total)` truncates decimals, and `daily_total / dow.avg_daily_total` performs integer division—turning `140 / 120` into **`1`** and `100 / 120` into **`0`**!
* **Fix**: Multiply by `1.0 *` and wrap denominators in `NULLIF(..., 0)`:
  `1.0 * ds.daily_total / NULLIF(dow.avg_daily_total, 0)`.

#### 4. De-Trending Growth Bias in Pure SQL (The 28-Day Rolling Baseline)
* As your overview noted, if revenue grew $5\times$ over 3 years, averaging all historical Fridays mixes 2024's `$100` Fridays with 2026's `$500` Fridays—making *every* recent day look `> 1.5x` seasonal simply because of company growth!
* **SQL Fix (28-Day De-Trended Baseline)**: Compare each day against its **local 28-day rolling average** (`ROWS BETWEEN 27 PRECEDING AND CURRENT ROW`). Why `28` days? Because `28 = 4 × 7` contains **4 complete Mondays, 4 Tuesdays, ..., 4 Sundays**, so day-of-week effects cancel out of the rolling baseline while removing multi-year growth trends!

---

### Modern Single-Pass Upgrade (Window Functions + Interaction Effects)

You can eliminate **`day_of_week_avg`**, **`month_avg`**, and **both `JOIN`s** using window functions—and simultaneously compute a **Seasonal Index** (`dow_avg / overall_avg`) and **Interaction Baseline** (`PARTITION BY month, day_of_week`):

```sql
WITH daily_sales AS (
    SELECT
        CAST(sale_date AS DATE) AS sale_date,
        EXTRACT(ISODOW FROM sale_date) AS iso_dow, -- 1=Mon .. 7=Sun (Postgres/DuckDB)
        EXTRACT(MONTH FROM sale_date) AS month,
        SUM(amount) AS daily_total
    FROM sales
    GROUP BY 1, 2, 3
)
SELECT
    sale_date,
    iso_dow,
    month,
    daily_total,
    -- Single-pass seasonal baselines (zero extra CTEs or JOINs!)
    AVG(daily_total) OVER (PARTITION BY iso_dow)        AS typical_for_dow,
    AVG(daily_total) OVER (PARTITION BY month)          AS typical_for_month,
    AVG(daily_total) OVER (PARTITION BY month, iso_dow) AS typical_month_dow_interaction,
    -- Pure seasonal multiplier (e.g., 1.25 = Fridays are 25% above overall average day)
    1.0 * AVG(daily_total) OVER (PARTITION BY iso_dow)
        / NULLIF(AVG(daily_total) OVER (), 0)           AS dow_seasonal_index,
    -- De-trended local 28-day ratio (4 full weeks)
    1.0 * daily_total / NULLIF(
        AVG(daily_total) OVER (ORDER BY sale_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW),
        0
    ) AS detrended_28d_ratio
FROM daily_sales
ORDER BY sale_date;
```
*(Note: Keep `sale_date` gapless via a calendar spine first if you use `ROWS BETWEEN 27 PRECEDING` so 28 rows truly equals 28 calendar days!)*
