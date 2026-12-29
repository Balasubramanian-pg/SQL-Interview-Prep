While the **sweep-line concept** in your breakdown (`+1` at `start`, `-1` at `end + 1 day`, running `SUM`) is the gold-standard approach for overlapping intervals, **there are three critical bugs hidden in the pasted SQL query**—two that break it at runtime/logically, and one subtle edge case.

Let's trace the exact data flow to see **why** those bugs happen, and then look at the **fixed, cleaner Sweep-Line SQL** that actually takes *fewer* CTEs!

---

### Deep-Dive Critique: 3 Bugs Hidden in the Provided SQL

Suppose 6 employees take these vacations in January 2026:

* **`E1`**: `Jan 01` – `Jan 10`
* **`E2`**: `Jan 02` – `Jan 10`
* **`E3`**: `Jan 03` – `Jan 10`
* **`E4`**: `Jan 04` – `Jan 05` *(ends Jan 05)*
* **`E5`**: `Jan 06` – `Jan 10` *(starts Jan 06—exact day after E4 returns!)*
* **`E6`**: `Jan 08` – `Jan 08` *(1-day vacation)*

So >3 employees are out continuously from **`Jan 04` through `Jan 10`**:
* `Jan 04 – Jan 07`: **4** employees
* `Jan 08 – Jan 08`: **5** employees
* `Jan 09 – Jan 10`: **4** employees

Now watch what happens if you run the pasted query on this data:

#### Bug 1: Fatal Syntax Error (Nested Window Functions)
* Look at `consecutive_periods`:
  ```sql
  SUM(CASE
      WHEN LAG(overlap_count) OVER (ORDER BY date) = overlap_count THEN 0
      ELSE 1
  END) OVER (ORDER BY date) AS period_id
  ```
* **Every major SQL engine** (PostgreSQL, MySQL, SQL Server, Oracle, DuckDB, BigQuery, Snowflake, SQLite) **rejects nesting one window function (`LAG`) inside another (`SUM() OVER`)** with `ERROR: window function calls cannot be nested`. `LAG` must be calculated in its own CTE *before* `SUM() OVER`.

#### Bug 2: `period_end` Is Always Before `period_start`! (The Sparse Boundary Trap)
* Even after splitting `LAG` into its own CTE, look at what `daily_counts` contains: **only dates where vacations start or end** (`Jan 01, 02, 03, 04, 06, 08, 09, 11`), **not** every calendar day!
* Because `Jan 11` has `overlap_count = 0`, `WHERE overlap_count > 3` **deletes `Jan 11` (and `Jan 08`, `Jan 09` belong to different `period_id`s)**!
* Look at what the pasted query computes for `Jan 04` (`overlap_count = 4`):
  * Only one date (`Jan 04`) is in that `period_id`!
  * `MIN(date)` = **`Jan 04`**
  * `MAX(date) - INTERVAL '1 day'` = `Jan 04 - 1 day` = **`Jan 03`**!
  * **Output: `period_start = Jan 04`, `period_end = Jan 03`** — every interval ends **before it even begins**!
* *Why?* On a sparse timeline of boundary points, the end of a period isn't `MAX(date)` of *that* row—it is **`LEAD(date) - 1 day`** (the *next* boundary row where the count changes)!

#### Bug 3: Unaggregated Same-Day Boundaries (`UNION ALL` Without `GROUP BY date`)
* On `Jan 06`, `E4` leaves (`-1`) and `E5` starts (`+1`), and on `Jan 11`, four people leave (`-1, -1, -1, -1`).
* Without grouping `date_boundaries` by `date` (`SUM(change)`), `daily_counts` holds **multiple rows for the same `date`**. That breaks `LEAD(date)` (which would see `Jan 11` $\rightarrow$ `Jan 11` instead of the next distinct date) and creates redundant rows for `Jan 06` even though the net change was `0`.

---

### The Fixed, Clean Sweep-Line Pattern (Step-by-Step Trace)

By **summing net changes per `date` first** (`HAVING SUM(change) <> 0`) and using **`LEAD(date)`**, we fix all three bugs and eliminate the `consecutive_periods` CTE entirely!

```sql
WITH date_boundaries AS (
    -- 1. Emit +1 on start, -1 on day after end, then collapse to 1 row per net change date
    SELECT
        date,
        SUM(change) AS net_change
    FROM (
        SELECT vacation_start AS date, 1 AS change FROM employee_vacations
        UNION ALL
        SELECT vacation_end + INTERVAL '1 day' AS date, -1 AS change FROM employee_vacations
    ) raw_events
    GROUP BY date
    HAVING SUM(change) <> 0 -- Drops zero-net days (e.g., 1 leaves & 1 enters same day!)
),

segments AS (
    -- 2. Running sum gives overlap count; LEAD(date) gives the boundary where that count ends!
    SELECT
        date AS period_start,
        LEAD(date) OVER (ORDER BY date) - INTERVAL '1 day' AS period_end,
        SUM(net_change) OVER (ORDER BY date) AS overlap_count
    FROM date_boundaries
)

-- 3. Filter to periods exceeding 3 simultaneous vacations
SELECT
    period_start,
    period_end,
    overlap_count
FROM segments
WHERE overlap_count > 3
ORDER BY period_start;
```

#### Step-by-Step Trace on Our 6 Employees (`E1`–`E6`)

1. **`date_boundaries` (Collapsed Net Changes)**:
   * `Jan 06` had `E4` exit (`-1`) and `E5` enter (`+1`), summing to `0` $\rightarrow$ dropped by `HAVING SUM(change) <> 0`, keeping `[Jan 04 .. Jan 07]` seamlessly unbroken!

| `date` | Events Firing on This Date | `net_change` |
| :--- | :--- | :---: |
| `Jan 01` | E1 starts (`+1`) | `+1` |
| `Jan 02` | E2 starts (`+1`) | `+1` |
| `Jan 03` | E3 starts (`+1`) | `+1` |
| `Jan 04` | E4 starts (`+1`) | `+1` |
| *(Jan 06)* | *E4 exits (`-1`) + E5 enters (`+1`) = `0` (dropped!)* | — |
| `Jan 08` | E6 starts (`+1`) | `+1` |
| `Jan 09` | E6 exits (`-1`) | `-1` |
| `Jan 11` | E1, E2, E3, E5 exit (`-1, -1, -1, -1`) | `-4` |

2. **`segments` (`SUM` Running Total + `LEAD(date)`)**:

| `period_start` | `LEAD(date)` | `period_end` (`LEAD - 1 day`) | `overlap_count` | Passes `> 3`? |
| :--- | :--- | :--- | :---: | :---: |
| `Jan 01` | `Jan 02` | `Jan 01` | `1` | No |
| `Jan 02` | `Jan 03` | `Jan 02` | `2` | No |
| `Jan 03` | `Jan 04` | `Jan 03` | `3` | No |
| **`Jan 04`** | `Jan 08` | **`Jan 07`** | **`4`** | **Yes!** |
| **`Jan 08`** | `Jan 09` | **`Jan 08`** | **`5`** | **Yes!** |
| **`Jan 09`** | `Jan 11` | **`Jan 10`** | **`4`** | **Yes!** |
| `Jan 11` | `NULL` | `NULL` | `0` | No |

3. **Final Output**:
   * `Jan 04` – `Jan 07`: `4` employees
   * `Jan 08` – `Jan 08`: `5` employees
   * `Jan 09` – `Jan 10`: `4` employees

---

### Two Real-World Extensions & Dialect Notes

* **1. What If You Want `Jan 04 – Jan 10` Merged Into ONE Single Range (Ignoring `4` vs. `5`)?**
  * Notice the output above splits `Jan 04–07 (4)`, `Jan 08 (5)`, and `Jan 09–10 (4)` because the *exact* headcount changed.
  * If the business question strictly means *"Return contiguous blocks where `overlap_count > 3`"* (one merged range `Jan 04 – Jan 10`, with `peak_overlap = 5`), add one lightweight island step on top of `segments`:
    ```sql
    WITH ... -- (date_boundaries & segments from above)
    flagged AS (
        SELECT
            *,
            CASE WHEN overlap_count > 3 THEN 1 ELSE 0 END AS is_over
        FROM segments
    ),
    grouped AS (
        SELECT
            *,
            SUM(CASE WHEN is_over = 0 THEN 1 ELSE 0 END) OVER (ORDER BY period_start) AS grp
        FROM flagged
    )
    SELECT
        MIN(period_start) AS period_start,
        MAX(period_end) AS period_end,
        MAX(overlap_count) AS peak_overlap
    FROM grouped
    WHERE is_over = 1
    GROUP BY grp
    ORDER BY period_start;
    ```
    *(Every `is_over = 0` row increments `grp`, cleanly separating disconnected `> 3` streaks while merging consecutive `4, 5, 4` segments into `Jan 04 – Jan 10` with `peak_overlap = 5`!)*

* **2. Inclusive Dates vs. Continuous Timestamps**:
  * For **inclusive calendar dates** (`Jan 04` to `Jan 05` means the employee is off all of Jan 05), adding `+ INTERVAL '1 day'` to `vacation_end`—and subtracting `- INTERVAL '1 day'` from `LEAD(date)`—is mandatory.
  * For **half-open timestamps** (e.g., server downtime or meeting rooms `[10:00:00, 11:00:00)`), do **not** add or subtract `1 day`—simply emit `end_time` as `-1` and `LEAD(event_time)` directly as `period_end`!

* **3. Dialect Notes (`+ INTERVAL '1 day'`)**:
  * In PostgreSQL, if `vacation_end` is a pure `DATE`, `vacation_end + INTERVAL '1 day'` returns a `TIMESTAMP`, which works fine as long as `vacation_start` in the first branch is also cast or both use pure integer math (`vacation_end + 1` and `LEAD(date) OVER (...) - 1`!).
  * In SQL Server, use `DATEADD(day, 1, vacation_end)` and `DATEADD(day, -1, LEAD(...) OVER (...))`. In MySQL, `DATE_ADD(vacation_end, INTERVAL 1 DAY)`.
