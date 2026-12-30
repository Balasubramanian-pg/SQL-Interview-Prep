# Part 1: Understanding the Question

This is a classic SQL interview problem known as **Gaps and Islands** (specifically grouping consecutive statuses into date ranges). It tests whether you can detect when a continuous streak starts and ends across rows.

### 1. The Scenario
Suppose a daily batch job or task runs every day and logs whether it ended in `'success'` or `'fail'`. Instead of viewing a long day-by-day log, you want a clean summary showing **continuous date streaks** for each state.

### 2. The Table
You are given a single table:

* **`tasks`**
  * `date_value` (date): The date the task ran (one row per day).
  * `state` (varchar): Outcome on that day (`'success'` or `'fail'`).

**Sample Input Data:**

| date_value | state |
| :--- | :--- |
| 2019-01-01 | success |
| 2019-01-02 | success |
| 2019-01-03 | success |
| 2019-01-04 | fail |
| 2019-01-05 | fail |
| 2019-01-06 | success |

### 3. The Rules & Goal
1. **Group Only *Consecutive* Streaks:**
   Notice that `'success'` appears on Jan 1–3 **and** again on Jan 6. You **cannot** just do `GROUP BY state` with `MIN(date_value)` and `MAX(date_value)`—that would wrongly merge them into `2019-01-01` to `2019-01-06`, hiding the failure streak in the middle!
2. **Start & End Dates:**
   For each uninterrupted streak of the same state, return the `state`, `start_date`, and `end_date`.
3. **Single-Day Streaks:**
   If a state only lasts 1 day (like `'success'` on `2019-01-06`), both `start_date` and `end_date` will be that same date.
4. **Order Chronologically:**
   Sort the final summary by `start_date`.

---

# Part 2: The SQL Solutions

There are two popular ways to solve this—the **Date-Subtraction Trick** and the **`LAG()` + Running Sum** method.

### Solution 1: Date-Subtraction Trick (Gaps & Islands Pattern)
```sql
WITH date_groups AS (
    SELECT
        date_value,
        state,
        DATEADD(day, -1 * ROW_NUMBER() OVER(PARTITION BY state ORDER BY date_value), date_value) AS group_date
    FROM tasks
)
SELECT
    state,
    MIN(date_value) AS start_date,
    MAX(date_value) AS end_date
FROM date_groups
GROUP BY state, group_date
ORDER BY start_date;
```

### Solution 2: `LAG()` + Running `SUM()` (Flagging State Changes)
```sql
WITH marked_dates AS (
    SELECT
        date_value,
        state,
        CASE
            WHEN LAG(state) OVER(ORDER BY date_value) = state
            THEN 0 ELSE 1
        END AS is_new_group
    FROM tasks
),
grouped_dates AS (
    SELECT
        date_value,
        state,
        SUM(is_new_group) OVER(ORDER BY date_value) AS group_id
    FROM marked_dates
)
SELECT
    state,
    MIN(date_value) AS start_date,
    MAX(date_value) AS end_date
FROM grouped_dates
GROUP BY state, group_id
ORDER BY start_date;
```

---

# Part 3: Step-by-Step Explanation of Both Answers

## How Solution 1 Works (The Math Trick)

### Step 1: `date_groups` CTE
```sql
DATEADD(day, -1 * ROW_NUMBER() OVER(PARTITION BY state ORDER BY date_value), date_value) AS group_date
```
* **Core Idea:** As you move day-by-day through a continuous streak, **both** the calendar date (`date_value`) and the row number (`ROW_NUMBER()`) increase by `+1` at the exact same rate.
* Because both increase by `+1` each day, subtracting `ROW_NUMBER()` from `date_value` produces a **constant anchor date (`group_date`)** for every day in that streak!
* The moment the streak breaks (because another state occurred in between), `date_value` jumps forward by multiple days while `ROW_NUMBER()` only increases by `1`—forcing `group_date` to jump to a **new** anchor date.

**Visual Trace of `date_groups`:**

| date_value | state | `ROW_NUMBER` (by state) | Calculation (`date - rn`) | `group_date` |
| :--- | :--- | :--- | :--- | :--- |
| 2019-01-01 | success | 1 | Jan 1 - 1 day | **2018-12-31** *(Streak 1)* |
| 2019-01-02 | success | 2 | Jan 2 - 2 days | **2018-12-31** *(Streak 1)* |
| 2019-01-03 | success | 3 | Jan 3 - 3 days | **2018-12-31** *(Streak 1)* |
| 2019-01-06 | success | 4 | Jan 6 - 4 days | **2019-01-02** *(New Streak!)* |
| 2019-01-04 | fail | 1 | Jan 4 - 1 day | **2019-01-03** *(Streak 2)* |
| 2019-01-05 | fail | 2 | Jan 5 - 2 days | **2019-01-03** *(Streak 2)* |

### Step 2: Main Query
* Groups by `state` and `group_date`.
* Uses `MIN(date_value)` for `start_date` and `MAX(date_value)` for `end_date`.
* Orders by `start_date` to restore chronological order.

---

## How Solution 2 Works (Detecting Transitions)

### Step 1: `marked_dates` CTE (Flagging Changes with `LAG()`)
```sql
CASE
    WHEN LAG(state) OVER(ORDER BY date_value) = state THEN 0 
    ELSE 1
END AS is_new_group
```
* `LAG(state) OVER(ORDER BY date_value)` looks at the **previous day's state**.
* If today's `state` equals yesterday's `state`, we are still in the same streak → flag `0`.
* If it changed (or it's the very first row, where `LAG()` returns `NULL`), a new streak has started → flag `1`.

### Step 2: `grouped_dates` CTE (Creating Group IDs via Running `SUM()`)
```sql
SUM(is_new_group) OVER(ORDER BY date_value) AS group_id
```
* Including `ORDER BY date_value` inside `SUM(...) OVER(...)` turns it into a **running total**.
* Every time `is_new_group = 0`, the running sum stays the same. Every time `is_new_group = 1`, it increments by `+1`, giving each continuous streak a unique `group_id`.

**Visual Trace of `marked_dates` & `grouped_dates`:**

| date_value | state | `LAG(state)` | `is_new_group` | `group_id` (Running Sum) |
| :--- | :--- | :--- | :--- | :--- |
| 2019-01-01 | success | `NULL` | 1 | **1** |
| 2019-01-02 | success | success | 0 | **1** |
| 2019-01-03 | success | success | 0 | **1** |
| 2019-01-04 | fail | success | 1 | **2** |
| 2019-01-05 | fail | fail | 0 | **2** |
| 2019-01-06 | success | fail | 1 | **3** |

### Step 3: Main Query
* Groups by `state, group_id` and takes `MIN(date_value)` and `MAX(date_value)`, then sorts by `start_date`.

---

# Part 4: Understanding the Expected Output

| state | start_date | end_date |
| :--- | :--- | :--- |
| success | 2019-01-01 | 2019-01-03 |
| fail | 2019-01-04 | 2019-01-05 |
| success | 2019-01-06 | 2019-01-06 |

* **Row 1:** `2019-01-01` to `2019-01-03` was a 3-day uninterrupted `'success'` streak.
* **Row 2:** `2019-01-04` to `2019-01-05` was a 2-day `'fail'` streak.
* **Row 3:** `2019-01-06` started a new `'success'` streak lasting 1 day (so `start_date` and `end_date` are equal).

---

# Part 5: Crucial Differences, Edge Cases & Interview Tips

1. **Huge Difference When Calendar Dates Are Missing (Gaps in Data):**
   Suppose `2019-01-04` was **missing completely** from the `tasks` table (task didn't run on a holiday), and both `Jan 3` and `Jan 5` were `'success'`:
   * **Solution 1 (`DATEADD` - `ROW_NUMBER`)** checks for **strictly consecutive calendar days**. Because `Jan 4` is missing, it treats `Jan 1–3` and `Jan 5` as **two separate streaks**.
   * **Solution 2 (`LAG` + `SUM`)** checks **consecutive logged rows**. Since the row before `Jan 5` in the table is `Jan 3` (`'success'`), it **merges** `Jan 1–3` and `Jan 5` into a single streak (`Jan 1` to `Jan 5`).
   * *In an interview, clarify with the interviewer how missing dates should behave—choosing Solution 1 vs Solution 2 depends directly on that requirement!*

2. **SQL Dialect Syntax for Solution 1 (`DATEADD`):**
   `DATEADD(day, -1 * ..., date_value)` is **SQL Server (T-SQL)** syntax. If you are using another database:
   * **PostgreSQL:** `date_value - (ROW_NUMBER() OVER(PARTITION BY state ORDER BY date_value))::int`
   * **MySQL:** `DATE_SUB(date_value, INTERVAL ROW_NUMBER() OVER(PARTITION BY state ORDER BY date_value) DAY)`

3. **Duplicate Dates:**
   Both queries assume at most **one row per `date_value`**. If the table could contain duplicate dates, deduplicate first (or use `DENSE_RANK()` instead of `ROW_NUMBER()` in Solution 1).
