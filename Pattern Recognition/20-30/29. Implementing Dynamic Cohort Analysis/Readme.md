### High-Level Intuition: Aligning Users by "Age" Instead of Calendar Date

* **Why Period-over-Period Retention Isn't Enough**:
  * Standard Month-over-Month retention mixes brand-new signups together with 3-year veterans. If your onboarding improved dramatically in March, that signal gets buried inside the overall blended average.
* **The Core Idea of Cohort Analysis (Switching from *Calendar Time* to *Relative Age*)**:
  * Group users by their **acquisition birth period** (`cohort_month` = the month of their first purchase or signup).
  * Then track every subsequent action along a **relative age axis** (`month_number = 0, 1, 2, 3...` months since joining), rather than absolute calendar dates.
  * This lets you compare **January Cohort's Month 1** directly against **February Cohort's Month 1** and **March Cohort's Month 1** on equal footing—revealing whether newer product versions retain users better than older ones.

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `orders` table records purchases across 3 months (`Jan`, `Feb`, `Mar` 2026) for 5 users (notice `U1` orders twice in Jan, and `U2` skips Feb and returns in Mar):

| `user_id` | Order Dates |
| :---: | :--- |
| `U1` | `2026-01-05`, `2026-01-20`, `2026-02-10`, `2026-03-15` |
| `U2` | `2026-01-12`, *(skipped Feb)*, `2026-03-08` |
| `U3` | `2026-01-28` *(churned after Month 0)* |
| `U4` | `2026-02-04`, `2026-03-22` |
| `U5` | `2026-03-19` |

Let's trace all four CTEs and the final join step-by-step.

---

#### Step 1: Assigning Each User to a Permanent Cohort (`user_cohorts`)

```sql
WITH user_cohorts AS (
    SELECT
        user_id,
        DATE_TRUNC('month', MIN(order_date)) AS cohort_month
    FROM orders
    GROUP BY user_id
)
```

* **Finding the Birth Month**:
  * `MIN(order_date)` locates each user's **first-ever order**; `DATE_TRUNC('month', ...)` snaps it to the 1st of that month.
  * Every user receives **one permanent `cohort_month`**:
    * `Jan Cohort ('2026-01-01')`: `U1`, `U2`, `U3`
    * `Feb Cohort ('2026-02-01')`: `U4`
    * `Mar Cohort ('2026-03-01')`: `U5`

---

#### Step 2: Calculating Relative Cohort Age (`user_activity`)

```sql
user_activity AS (
    SELECT
        o.user_id,
        uc.cohort_month,
        DATE_TRUNC('month', o.order_date) AS activity_month,
        DATEDIFF('month', uc.cohort_month, DATE_TRUNC('month', o.order_date)) AS month_number
    FROM orders o
    JOIN user_cohorts uc ON o.user_id = uc.user_id
)
```

* **Tagging Every Order With Its Age (`month_number`)**:
  * Joining `orders` back to `user_cohorts` attaches each user's permanent `cohort_month` onto every order they ever placed.
  * `DATEDIFF('month', cohort_month, activity_month)` computes how many calendar months elapsed since that user's first purchase:
    * `U1` (`Jan 05` & `Jan 20`): `Jan - Jan` = **`0`** *(both in Month 0!)*
    * `U1` (`Feb 10`): `Feb - Jan` = **`1`**
    * `U2` (`Mar 08`): `Mar - Jan` = **`2`** *(even though `U2` skipped Month 1!)*
    * `U4` (`Feb 04`): `Feb - Feb` = **`0`**; (`Mar 22`): `Mar - Feb` = **`1`**

---

#### Step 3: Counting Cohort Baselines (`cohort_size`) & Period Actives (`retention`)

```sql
cohort_size AS (
    SELECT cohort_month, COUNT(DISTINCT user_id) AS users
    FROM user_cohorts
    GROUP BY cohort_month
),
retention AS (
    SELECT cohort_month, month_number, COUNT(DISTINCT user_id) AS active_users
    FROM user_activity
    GROUP BY cohort_month, month_number
)
```

* **Why `COUNT(DISTINCT user_id)` Is Mandatory in `retention`**:
  * `U1` placed **two** orders in January (`month_number = 0`). Without `DISTINCT`, `U1` would be counted twice, inflating Month 0 `active_users` above `cohort_size`!
  * `cohort_size` captures the fixed denominators: `Jan = 3`, `Feb = 1`, `Mar = 1`.

---

#### Step 4: Joining & Computing Retention Rates (Final `SELECT`)

* **Output Produced (Long Format)**:

| `cohort_month` | `cohort_size` | `month_number` | `active_users` | `retention_rate` |
| :--- | :---: | :---: | :---: | :---: |
| `2026-01-01` | `3` | `0` | `3` | **`100.0%`** |
| `2026-01-01` | `3` | `1` | `1` *(U1)* | **`33.3%`** |
| `2026-01-01` | `3` | `2` | `2` *(U1, U2 returned!)* | **`66.7%`** |
| `2026-02-01` | `1` | `0` | `1` *(U4)* | **`100.0%`** |
| `2026-02-01` | `1` | `1` | `1` *(U4)* | **`100.0%`** |
| `2026-03-01` | `1` | `0` | `1` *(U5)* | **`100.0%`** |

* **Key Analytical Observation**:
  * Notice `Jan Cohort` went from `33.3%` in Month 1 **up to `66.7%` in Month 2** because `U2` took a month off and came back! Unlike strict consecutive-streak retention, cohort retention measures *"active during Month $N$"*, so curves can rebound if users resurrect.

---

### Completing Step 3: Pivoting Into a Cohort Triangle Grid

The query above outputs a **long** table (`cohort_month, month_number, retention_rate`), which BI tools like Looker/Tableau pivot automatically. To produce the classic **Cohort Triangle Grid** directly in SQL, apply **Pattern #4 (Conditional Aggregation)**:

```sql
-- Append this instead of the final SELECT above
SELECT
    r.cohort_month,
    cs.users AS cohort_size,
    MAX(CASE WHEN r.month_number = 0 THEN ROUND(r.active_users * 100.0 / cs.users, 1) END) AS m0,
    MAX(CASE WHEN r.month_number = 1 THEN ROUND(r.active_users * 100.0 / cs.users, 1) END) AS m1,
    MAX(CASE WHEN r.month_number = 2 THEN ROUND(r.active_users * 100.0 / cs.users, 1) END) AS m2
FROM retention r
JOIN cohort_size cs ON r.cohort_month = cs.cohort_month
GROUP BY r.cohort_month, cs.users
ORDER BY r.cohort_month;
```

| `cohort_month` | `cohort_size` | `m0` | `m1` | `m2` |
| :--- | :---: | :---: | :---: | :---: |
| `2026-01-01` | `3` | `100.0` | `33.3` | `66.7` |
| `2026-02-01` | `1` | `100.0` | `100.0` | `NULL` |
| `2026-03-01` | `1` | `100.0` | `NULL` | `NULL` |

*(Notice the signature **upper-left triangle** shape: newer cohorts simply don't have Month 1 or Month 2 data yet, so they stay `NULL` rather than misleading `0%`!)*

---

### Edge Cases, Subtle Bugs, and Performance Optimizations

* **1. Optimizing 4 CTEs + 2 Joins Down to a Single Window Scan!**:
  * Notice the prompt's query scans `orders` **twice** (`user_cohorts` and `user_activity`) and joins `user_cohorts` twice (`user_activity` and `cohort_size`).
  * You can eliminate **both** extra joins using window functions:
    ```sql
    WITH user_activity AS (
        SELECT DISTINCT
            user_id,
            DATE_TRUNC('month', MIN(order_date) OVER (PARTITION BY user_id)) AS cohort_month,
            DATE_TRUNC('month', order_date) AS activity_month
        FROM orders
    ),
    retention AS (
        SELECT
            cohort_month,
            DATEDIFF('month', cohort_month, activity_month) AS month_number,
            COUNT(*) AS active_users
        FROM user_activity
        GROUP BY cohort_month, month_number
    )
    SELECT
        cohort_month,
        MAX(CASE WHEN month_number = 0 THEN active_users END) OVER (PARTITION BY cohort_month) AS cohort_size,
        month_number,
        active_users,
        active_users * 100.0 /
            MAX(CASE WHEN month_number = 0 THEN active_users END) OVER (PARTITION BY cohort_month) AS retention_rate
    FROM retention
    ORDER BY cohort_month, month_number;
    ```
  * *(Reads `orders` **once**, deduplicates `(user_id, activity_month)` early, and computes `cohort_size` right from Month 0!)*

* **2. Sign-Up Cohorts (`users.created_at`) vs. First-Order Cohorts (`MIN(order_date)`)**:
  * Warning: The Month-0 shortcut above works *only* when `cohort_month = MIN(order_date)` (where Month 0 is always 100%).
  * If you define cohorts by **`users.signup_date`** (common in freemium SaaS), many Jan signups may never place an order in Jan (`M0 < 100%`). In that case, you **must** keep `cohort_size` separate from the `users` table and filter out any anomalous orders dated before signup (`WHERE month_number >= 0`).

* **3. Dialect Trap: `DATEDIFF('month', ...)` Is Snowflake / DuckDB Syntax**:
  * `DATEDIFF('month', a, b)` fails in PostgreSQL, MySQL, BigQuery, and SQL Server! Use your engine's exact month-difference formula:
    * **PostgreSQL**: `(EXTRACT(YEAR FROM activity_month) - EXTRACT(YEAR FROM cohort_month)) * 12 + (EXTRACT(MONTH FROM activity_month) - EXTRACT(MONTH FROM cohort_month))` *(Avoid bare `EXTRACT(MONTH FROM AGE(...))`—for 14 months apart, `AGE()` splits into `1 year 2 months`, returning `2` instead of `14`!)*
    * **MySQL 8+**: `PERIOD_DIFF(DATE_FORMAT(o.order_date, '%Y%m'), DATE_FORMAT(uc.cohort_month, '%Y%m'))`
    * **SQL Server (2022+)**: `DATEDIFF(month, uc.cohort_month, DATETRUNC(month, o.order_date))`
    * **BigQuery**: `DATE_DIFF(DATE_TRUNC(o.order_date, MONTH), uc.cohort_month, MONTH)`

* **4. Filtering History Without Corrupting Cohorts (Classic Bug!)**:
  * Never put `WHERE order_date >= '2026-01-01'` at the very start of `user_cohorts` if your `orders` table goes back to 2024! Doing so strips out a loyal 2024 customer's old orders and **falsely classifies them as a brand-new Jan 2026 cohort user**!
  * **Fix**: Always compute `MIN(order_date)` over **all valid completed orders**, and filter `WHERE cohort_month >= '2026-01-01'` **after** assigning cohorts.

* **5. Zero-Activity Months Disappearing**:
  * If a cohort has `0` active users in Month 3, `(cohort_month, 3)` doesn't appear as a row in `retention`. When pivoting with `MAX(CASE ...)`, those cells stay `NULL` (wrap `COALESCE(..., 0)` *only* for elapsed months where `cohort_month + month_number <= current_month`, leaving future months `NULL`).
