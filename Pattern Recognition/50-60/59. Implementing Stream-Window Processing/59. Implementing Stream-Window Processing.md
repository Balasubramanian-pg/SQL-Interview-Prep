### High-Level Intuition: Tumbling vs. Sliding Windows & Late Data

* **Tumbling vs. Sliding Windows**:
  * **Tumbling Window (Non-Overlapping Buckets)**: Chops the timeline into fixed, disjoint intervals (`[10:00–10:05)`, `[10:05–10:10)`). Every reading belongs to **exactly one** bucket—ideal for downsampling high-frequency IoT telemetry into 5-minute rollups (`AVG`, `MIN`, `MAX`).
  * **Sliding Window (Overlapping Lookback)**: Evaluates a trailing 5-minute frame (`[t - 5m, t]`) **for every single event**—ideal for real-time anomaly detection where you can't wait until the end of a 5-minute bucket to trigger an alert.
* **Handling Late-Arriving Data (Decomposition Step 3)**:
  * Network dropouts mean a reading with **Event Time** (`reading_time = 10:04:10`) might reach the database at **Processing Time** (`10:07:30`).
  * In dedicated streaming SQL engines (like Apache Flink or RisingWave), you define a **Watermark** (`WATERMARK FOR reading_time AS reading_time - INTERVAL '5 minutes'`) to tell the engine how long to keep a window open before finalizing it. In batch/warehouse SQL (PostgreSQL), you widen your `WHERE` lookback buffer (e.g., re-computing the last 2 hours rather than the last 5 minutes) and upsert the updated window aggregates.

---

### Concrete Trace: Tumbling vs. Sliding on a Real Anomaly

Suppose Sensor `S1` emits 5 readings (`10:00` to `10:07`), ending with a sudden spike to **`90`**:
`[(10:00, 20), (10:02, 22), (10:04, 24), (10:06, 26), (10:07, 90)]`

* **Tumbling 5-Minute Buckets** (`FLOOR(epoch / 300)`):
  * `[10:00, 10:05)`: `[20, 22, 24]` $\rightarrow$ `avg = 22.0`, `count = 3`
  * `[10:05, 10:10)`: `[26, 90]` $\rightarrow$ `avg = 58.0`, `count = 2`
* **Sliding 5-Minute Window (`[t - 5m, t]`)**:
  * `10:00`: `[20]` $\rightarrow$ `avg = 20.0`
  * `10:02`: `[20, 22]` $\rightarrow$ `avg = 21.0`
  * `10:04`: `[20, 22, 24]` $\rightarrow$ `avg = 22.0`
  * `10:06`: `[22, 24, 26]` *(10:00 dropped out)* $\rightarrow$ `avg = 24.0`
  * `10:07`: `[22, 24, 26, 90]` $\rightarrow$ `avg = 40.5`

---

### CRITICAL Code Review: 5 Bugs & Performance Traps in the Provided SQL

#### 1. `time_windows` Is Unreferenced AND Fails `GROUP BY` in PostgreSQL!
* First, `time_windows` is defined at the top and **never referenced** by `sliding_windows` or the final `SELECT`.
* Second, inside `time_windows`, `GROUP BY sensor_id, window_id` groups by the alias `window_id`, **yet `window_start` and `window_end` re-use raw `reading_time`** (`TO_TIMESTAMP(FLOOR(EXTRACT(EPOCH FROM reading_time) / 300) * 300)`), which fails in PostgreSQL (`column "sensor_readings.reading_time" must appear in the GROUP BY clause`), MySQL `ONLY_FULL_GROUP_BY`, and SQL Server!
* **Clean PostgreSQL 14+ Fix (`date_bin`)**: Replace epoch division math with **`date_bin('5 minutes', reading_time, TIMESTAMP '2023-06-15 00:00:00')`** in a base CTE, then add `+ INTERVAL '5 minutes'` in the outer query.

#### 2. The `sliding_windows` Self-Join Bug ($O(N \cdot W)$ Cost + Duplicate Collapse!)
* `sliding_windows` joins `sensor_readings` to itself (`sr1 JOIN sr2`) and runs `GROUP BY sr1.sensor_id, sr1.reading_time, sr1.reading_value`.
  * **Data Bug**: If a sensor logs two readings with the same `(sensor_id, reading_time, reading_value)`, `GROUP BY` **silently collapses them into 1 row**!
  * **Performance Bottleneck**: Self-joining high-frequency telemetry explodes intermediate row counts!
* **Fix (`RANGE BETWEEN INTERVAL '5 minutes' PRECEDING`)**: PostgreSQL, MySQL 8+, Oracle, and DuckDB natively support **time-based `RANGE` window frames**—computing the exact 5-minute sliding window in a **single linear pass** with zero self-joins!

#### 3. Self-Masking Anomaly Bug (`CURRENT ROW` Poisoning Its Own Baseline!)
* Look at our trace on **`10:07:00`** (`reading_value = 90`, `[22, 24, 26, 90]`):
  * **If `90` is INCLUDED in `mean` and `STDDEV`**: `mean = 40.5`, `stddev_samp = 33.04`, so `Z = (90 - 40.5) / 33.04 =` **`+1.50`**! Because `1.50 <= 3`, **the spike completely masks itself (`is_anomaly = false`)!**
  * **Also**, the outer `SELECT` mixed a **5-minute time window** for `moving_avg` with an **11-row count window** (`ROWS BETWEEN 10 PRECEDING`) for `STDDEV`—two incompatible window definitions!
* **Fix (`EXCLUDE CURRENT ROW` in PostgreSQL 11+)**:
  * Compute **both** `AVG` and `STDDEV_SAMP` over the **exact same 5-minute baseline excluding the current reading** (`RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW EXCLUDE CURRENT ROW`):
  * On `10:07:00`, the baseline is `[22, 24, 26]`: `mean = 24.0`, `stddev = 2.0`, so `Z = (90 - 24.0) / 2.0 =` **`+33.0`** $\rightarrow$ **Caught immediately!**

#### 4. The `BETWEEN ... 23:59:59` Boundary & Lookback Cut-Off Bug
* `BETWEEN '2023-06-15 00:00:00' AND '2023-06-15 23:59:59'` drops sub-second readings at `23:59:59.500` **and** starves `00:00–00:04` of its 5-minute lookback into `23:55–23:59` of `2023-06-14`!
* **Fix**: Filter the source CTE with a **5-minute pre-buffer** (`>= '2023-06-14 23:55:00' AND < '2023-06-16 00:00:00'`), compute the sliding windows, and filter to `>= '2023-06-15 00:00:00'` in the outer query!

#### 5. Duplicate `STDDEV` Window Expressions
* Writing the entire `STDDEV(...) OVER (...)` expression twice (once for `z_score`, once inside `ABS(...)`) duplicates work. Compute `baseline_avg` and `baseline_stddev` once in a CTE using a shared `WINDOW w` clause.

---

### Clean, Single-Pass Production Rewrites (PostgreSQL)

#### A. Fixed Tumbling Window Rollup (Using `date_bin`)
```sql
WITH binned AS (
    SELECT
        sensor_id,
        date_bin('5 minutes', reading_time, TIMESTAMP '2023-06-15 00:00:00') AS window_start,
        reading_value
    FROM sensor_readings
    WHERE reading_time >= TIMESTAMP '2023-06-15 00:00:00'
      AND reading_time <  TIMESTAMP '2023-06-16 00:00:00'
)
SELECT
    sensor_id,
    window_start,
    window_start + INTERVAL '5 minutes' AS window_end,
    AVG(reading_value) AS avg_value,
    COUNT(*)           AS reading_count,
    MIN(reading_value) AS min_value,
    MAX(reading_value) AS max_value
FROM binned
GROUP BY sensor_id, window_start
ORDER BY sensor_id, window_start;
```

#### B. Fixed Single-Pass Sliding Anomaly Detection (`RANGE` + `EXCLUDE CURRENT ROW`)
```sql
WITH window_stats AS (
    SELECT
        sensor_id,
        reading_time,
        reading_value,
        -- Include current row for standard smoothed moving average
        AVG(reading_value) OVER w_incl AS moving_avg_5m,
        -- Exclude current row so a spike cannot inflate its own Z-score denominator!
        AVG(reading_value)         OVER w_prior AS prior_5m_avg,
        STDDEV_SAMP(reading_value) OVER w_prior AS prior_5m_stddev,
        COUNT(reading_value)       OVER w_prior AS prior_5m_count
    FROM sensor_readings
    WHERE reading_time >= TIMESTAMP '2023-06-14 23:55:00' -- 5-min pre-buffer for midnight accuracy!
      AND reading_time <  TIMESTAMP '2023-06-16 00:00:00'
    WINDOW
        w_incl  AS (PARTITION BY sensor_id ORDER BY reading_time RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW),
        w_prior AS (PARTITION BY sensor_id ORDER BY reading_time RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW EXCLUDE CURRENT ROW)
),
scored AS (
    SELECT
        sensor_id,
        reading_time,
        reading_value,
        moving_avg_5m,
        (reading_value - prior_5m_avg) / NULLIF(prior_5m_stddev, 0) AS z_score
    FROM window_stats
    WHERE reading_time >= TIMESTAMP '2023-06-15 00:00:00' -- Trim buffer after window math!
      AND prior_5m_count >= 3                             -- Require minimum baseline sample size
)
SELECT
    sensor_id,
    reading_time,
    reading_value,
    moving_avg_5m,
    ROUND(z_score::numeric, 2) AS z_score,
    COALESCE(ABS(z_score) > 3, false) AS is_anomaly
FROM scored
ORDER BY sensor_id, reading_time;
```
*(Note: If you use a count-based window like `ROWS` instead of `RANGE` for ultra-high throughput, prefer `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` over `EXCLUDE CURRENT ROW`, as PostgreSQL optimizes `1 PRECEDING` faster than `EXCLUDE`; for time-based `RANGE`, `EXCLUDE CURRENT ROW` cleanly avoids microsecond subtraction hacks).*
