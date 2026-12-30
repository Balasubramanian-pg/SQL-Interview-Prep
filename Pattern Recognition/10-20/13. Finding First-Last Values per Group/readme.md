### High-Level Intuition: Boundary Extraction & The Window Frame Trap

* **What Does This Pattern Accomplish?**
  * It finds the **chronologically first** and **chronologically last** values within each logical group (`customer_id`) using window functions (`FIRST_VALUE()` and `LAST_VALUE()`).
* **Important Reality Check: `FIRST_VALUE` / `LAST_VALUE` vs. `MIN` / `MAX`**:
  * In this specific example, we are ordering by `order_date` and also returning `order_date`. For *dates alone*, `SELECT customer_id, MIN(order_date), MAX(order_date) FROM orders GROUP BY customer_id` is actually shorter and faster!
  * **When `FIRST_VALUE()` / `LAST_VALUE()` become indispensable**:
    1. When you sort by **one column** (`ORDER BY order_date`) to extract a **different column** from that first/last row (e.g., *"What was the **amount** or **payment_method** of each customer's first and last order?"*—which `MIN`/`MAX` cannot tell you!).
    2. When you want to keep **every individual order row** intact while attaching `first_order` / `last_order` alongside each row (e.g., calculating `order_date - first_order` for cohort retention analysis).
* **The #1 Reason People Fail This Pattern**:
  * Writing `LAST_VALUE(...) OVER (PARTITION BY ... ORDER BY ...)` **without** specifying `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING`. Without that explicit frame, `LAST_VALUE()` silently returns the wrong answer on almost every row!

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `orders` table contains these 6 rows across 3 customers:

| `order_id` | `customer_id` | `order_date` |
| :---: | :---: | :--- |
| `101` | `C1` | `2026-01-05` |
| `102` | `C1` | `2026-02-14` |
| `103` | `C1` | `2026-04-01` |
| `104` | `C2` | `2026-03-10` |
| `105` | `C2` | `2026-03-22` |
| `106` | `C3` | `2026-05-01` |

Let's trace the execution inside the CTE and outer query step-by-step.

---

#### Step 1: Partitioning and Ordering (`PARTITION BY customer_id ORDER BY order_date`)

```sql
OVER (
    PARTITION BY customer_id
    ORDER BY order_date
    ...
)
```

* **Splitting into Isolated Groups (`PARTITION BY customer_id`)**:
  * The engine divides the table into three independent mini-tables (partitions):
    * **Partition `C1`**: `[101 (Jan 05), 102 (Feb 14), 103 (Apr 01)]`
    * **Partition `C2`**: `[104 (Mar 10), 105 (Mar 22)]`
    * **Partition `C3`**: `[106 (May 01)]`
  * Calculations inside `C1` can never see rows from `C2` or `C3`.
* **Ordering Within Each Partition (`ORDER BY order_date`)**:
  * Sorts rows chronologically inside each customer's partition so that "first" means earliest and "last" means latest.

---

#### Step 2: Locking the Window Frame to the Full Partition

```sql
ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
```

* **What This Frame Specification Means**:
  * **`UNBOUNDED PRECEDING`**: The frame starts at the **very first row** of the current customer's partition.
  * **`UNBOUNDED FOLLOWING`**: The frame extends all the way to the **very last row** of the current customer's partition.
  * Consequently, **every single row** in `C1`'s partition sees the **entire 3-row partition** as its window frame—not just the rows up to itself!
* **Why You MUST Include This (The Default Frame Trap)**:
  * In SQL, whenever `ORDER BY` is present inside `OVER (...)` *without* an explicit frame, SQL defaults to:
    **`RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`**.
  * Look at what happens to `C1` **with** vs. **without** the explicit frame:

| Row (`C1`) | Default Frame (`... AND CURRENT ROW`) | `LAST_VALUE` (Default — **BUGGY!**) | Explicit Frame (`... AND UNBOUNDED FOLLOWING`) | `LAST_VALUE` (Explicit — **CORRECT!**) |
| :--- | :--- | :--- | :--- | :--- |
| `101` (`Jan 05`) | `[Jan 05]` | `Jan 05` ❌ | `[Jan 05, Feb 14, Apr 01]` | **`Apr 01`** ✅ |
| `102` (`Feb 14`) | `[Jan 05, Feb 14]` | `Feb 14` ❌ | `[Jan 05, Feb 14, Apr 01]` | **`Apr 01`** ✅ |
| `103` (`Apr 01`) | `[Jan 05, Feb 14, Apr 01]` | `Apr 01` | `[Jan 05, Feb 14, Apr 01]` | **`Apr 01`** ✅ |

* Notice why `FIRST_VALUE()` appears to work even without the explicit frame (because `UNBOUNDED PRECEDING` is already the first row), which fools many developers into thinking `LAST_VALUE()` works the same way—until they check rows `101` and `102`!

---

#### Step 3: Evaluating `FIRST_VALUE` & `LAST_VALUE` Inside the CTE

* **Intermediate `customer_orders` CTE Result (All 6 Rows Preserved)**:
  * Window functions never collapse rows—all 6 input rows come out of the CTE, each stamped with its partition's first and last order dates:

| `customer_id` | *(original row)* | `first_order` | `last_order` |
| :---: | :--- | :--- | :--- |
| `C1` | *(101: Jan 05)* | `2026-01-05` | `2026-04-01` |
| `C1` | *(102: Feb 14)* | `2026-01-05` | `2026-04-01` |
| `C1` | *(103: Apr 01)* | `2026-01-05` | `2026-04-01` |
| `C2` | *(104: Mar 10)* | `2026-03-10` | `2026-03-22` |
| `C2` | *(105: Mar 22)* | `2026-03-10` | `2026-03-22` |
| `C3` | *(106: May 01)* | `2026-05-01` | `2026-05-01` |

---

#### Step 4: Collapsing to One Row Per Customer (`SELECT DISTINCT`)

```sql
SELECT DISTINCT customer_id, first_order, last_order
FROM customer_orders;
```

* **Deduplicating Identical Output Rows**:
  * Because `customer_orders` didn't select `order_id` or individual `order_date`s, all 3 rows for `C1` are now completely identical: `('C1', '2026-01-05', '2026-04-01')`.
  * `SELECT DISTINCT` collapses those duplicates down to **1 summary row per customer**:

| `customer_id` | `first_order` | `last_order` |
| :---: | :--- | :--- |
| `C1` | `2026-01-05` | `2026-04-01` |
| `C2` | `2026-03-10` | `2026-03-22` |
| `C3` | `2026-05-01` | `2026-05-01` |

---

### Edge Cases, Subtle Bugs, and Production Gotchas

* **1. Non-Deterministic Ties (Two Orders on the Same Day)**:
  * Suppose `C1` placed two orders on `2026-04-01`: `order_id = 103` (`$50`) and `order_id = 104` (`$900`).
  * If you extract `LAST_VALUE(amount) OVER (PARTITION BY customer_id ORDER BY order_date ROWS BETWEEN ...)`, SQL has no tie-breaker for `2026-04-01`—it could return `$50` today and `$900` tomorrow!
  * **Fix**: Always add a unique tie-breaker column to `ORDER BY`:
    `ORDER BY order_date ASC, order_id ASC`.

* **2. `NULL` Values (`RESPECT NULLS` vs. `IGNORE NULLS`)**:
  * By default, `FIRST_VALUE()` and `LAST_VALUE()` use `RESPECT NULLS`: if the customer's very last order has `promo_code = NULL`, `LAST_VALUE(promo_code)` returns **`NULL`** (even if earlier orders had a promo code).
  * If you want *"the last **non-null** value"*, modern SQL engines support **`IGNORE NULLS`** (e.g., `LAST_VALUE(promo_code) IGNORE NULLS OVER (...)` in **PostgreSQL 19+**, **SQL Server 2022+**, **Oracle**, **Snowflake**, **BigQuery**, and **DuckDB**). *(Older PostgreSQL $\le 18$, MySQL, and SQLite do not support `IGNORE NULLS` natively and require `FILTER` / conditional sorting workarounds).*

* **3. Repeating the Window Definition (`WINDOW` Clause)**:
  * Notice the query writes out the exact same `OVER (...)` specification twice. In PostgreSQL, MySQL 8+, SQLite, BigQuery, and DuckDB, you can declare it once cleanly with `WINDOW`:
    ```sql
    SELECT DISTINCT
        customer_id,
        FIRST_VALUE(order_date) OVER w AS first_order,
        LAST_VALUE(order_date)  OVER w AS last_order
    FROM orders
    WINDOW w AS (
        PARTITION BY customer_id
        ORDER BY order_date
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    );
    ```

* **4. The Performance Cost of `SELECT DISTINCT` (And Cleaner Ways to Get 1 Row Per Group)**:
  * Running window functions over 10 million rows and then immediately throwing away 9 million rows with `SELECT DISTINCT` forces the database to **sort/hash twice** (once for `OVER`, once for `DISTINCT`).
  * **Alternative A (Avoid `LAST_VALUE` Frame Complexity Altogether)**:
    Use `FIRST_VALUE(...) OVER (PARTITION BY customer_id ORDER BY order_date DESC)`! Flipping `ORDER BY ... DESC` turns the last row into the first row, so you don't even need `UNBOUNDED FOLLOWING`. *(Though note: reversing the sort order inside the same query causes two separate sorts, whereas `WINDOW w` with `UNBOUNDED FOLLOWING` shares one sort).*
  * **Alternative B (`ROW_NUMBER()` for Multi-Column First/Last Summary — Faster Than `DISTINCT`)**:
    When you only want **1 row per customer** and need multiple columns from their first/last order (`first_date`, `first_amount`, `last_date`, `last_amount`), rank ascending and descending once, then aggregate conditionally with `WHERE rn_asc = 1 OR rn_desc = 1`:
    ```sql
    WITH ranked AS (
        SELECT
            customer_id, order_date, amount,
            ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date ASC,  order_id ASC)  AS rn_first,
            ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC, order_id DESC) AS rn_last
        FROM orders
    )
    SELECT
        customer_id,
        MAX(CASE WHEN rn_first = 1 THEN order_date END) AS first_order,
        MAX(CASE WHEN rn_first = 1 THEN amount     END) AS first_amount,
        MAX(CASE WHEN rn_last  = 1 THEN order_date END) AS last_order,
        MAX(CASE WHEN rn_last  = 1 THEN amount     END) AS last_amount
    FROM ranked
    WHERE rn_first = 1 OR rn_last = 1
    GROUP BY customer_id;
    ```
    *(Only passes the two surviving boundary rows per customer into `GROUP BY` instead of `DISTINCT`-ing millions of intermediate rows!)*
