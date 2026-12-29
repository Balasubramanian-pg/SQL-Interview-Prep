Building on your step-by-step breakdown, let's trace the **exact numbers through every CTE**, clarify a subtle contradiction in the text (**Top X% vs. Bottom X%**), and uncover **three subtle math/SQL bugs** in `PERCENT_RANK()` bucketing and division that commonly trip up Pareto queries.

---

### Deep-Dive Execution Trace (5-Customer Pareto Example)

Suppose after aggregating `orders` per customer, we have **5 customers** generating **$1,000** in total revenue (`C1` through `C5`):

#### Step 1: `customer_revenue` CTE (`GROUP BY` + `PERCENT_RANK()`)
* Notice why `SUM(amount)` and `PERCENT_RANK() OVER (ORDER BY SUM(amount) DESC)` work in the same `SELECT`: SQL evaluates **`GROUP BY` first**, collapsing raw orders into 5 customer totals, and **then** runs the window function `PERCENT_RANK()`.
* `PERCENT_RANK()` computes $\frac{\text{rank} - 1}{N - 1}$:

| `customer_id` | `total_spent` | Rank (`DESC`) | `PERCENT_RANK()` $\left(\frac{\text{rank}-1}{5-1}\right)$ | `FLOOR(p * 10) * 10` (`percentile_bucket`) |
| :---: | :---: | :---: | :---: | :---: |
| `C1` *(Top spender)* | `$500` | `1` | `0 / 4 =` **`0.00`** | **`0`** |
| `C2` | `$300` | `2` | `1 / 4 =` **`0.25`** | **`20`** |
| `C3` | `$100` | `3` | `2 / 4 =` **`0.50`** | **`50`** |
| `C4` | `$60` | `4` | `3 / 4 =` **`0.75`** | **`70`** |
| `C5` *(Lowest spender)* | `$40` | `5` | `4 / 4 =` **`1.00`** | **`100`** *(11th bucket!)* |

#### Step 2 & 3: `revenue_distribution` $\rightarrow$ `running_totals` $\rightarrow$ Final Output
* `revenue_distribution` sums `total_spent` per `percentile_bucket`, and `running_totals` runs two window functions simultaneously:
  * `SUM(revenue) OVER (ORDER BY percentile_bucket)`: cumulative sum from bucket `0` up to the current bucket.
  * `SUM(revenue) OVER ()`: empty `OVER ()` sums across **all** buckets (`$1,000`), stamping the grand total onto every row.

| `customer_percentile` | `revenue` | `cumulative_revenue` | `total_revenue` | `cumulative_percentage` |
| :---: | :---: | :---: | :---: | :---: |
| `0` | `$500` | `$500` | `$1,000` | **`50.0%`** |
| `20` | `$300` | `$800` | `$1,000` | **`80.0%`** |
| `50` | `$100` | `$900` | `$1,000` | **`90.0%`** |
| `70` | `$60` | `$960` | `$1,000` | **`96.0%`** |
| `100` | `$40` | `$1,000` | `$1,000` | **`100.0%`** |

---

### Crucial Clarification & 3 Subtle Bugs in the Query

#### 1. Clarification: This Measures **Top X%**, NOT Bottom X%!
* Look at Step 4 of the pasted explanation: it states *"Shows what % of total revenue comes from **bottom** X% of customers."*
* In reality, because Step 1 specifies **`ORDER BY SUM(amount) DESC`**, the **highest** spender (`$500`) gets `percentile = 0.0` (bucket `0`), and `ORDER BY percentile_bucket` accumulates from `0` upward—so this query **correctly answers the prompt's question (*"top X% of customers"*)**, not bottom X%!

#### 2. The `PERCENT_RANK() = 1.0` Bug (11 Buckets & Off-by-10% Labels!)
* Look closely at two issues with `FLOOR(PERCENT_RANK() * 10) * 10`:
  1. **The Orphan `100` Bucket**: Because `PERCENT_RANK()` spans **`0.0` to `1.0` inclusive**, the single lowest spender gets `1.0`, and `FLOOR(1.0 * 10) * 10` creates an extra **11th bucket (`100`)** holding *only* the bottom-most customer(s)!
  2. **Shifted Bucket Labels**: With 100 customers, the top 10% (`0.00` to `0.09`) land in bucket **`0`**, the top 10%–20% (`0.10` to `0.19`) land in bucket **`10`**, etc. So row `0` actually represents **"Top 10%"**, and row `10` represents **"Top 20%"**—which confuses stakeholders!
* **Clean Fix (`CEIL(CUME_DIST() * 10) * 10` or `NTILE(10) * 10`)**:
  * **`CUME_DIST()`** spans **`(0, 1.0]`** (never `0.0`!), so **`CEIL(CUME_DIST() OVER (ORDER BY SUM(amount) DESC) * 10) * 10`** produces exact deciles **`10, 20, 30, ..., 100`**!
  * On our 5 customers (`CUME_DIST = 0.2, 0.4, 0.6, 0.8, 1.0`):
    * `20` *(Top 20%)* $\rightarrow$ `50%` of revenue
    * `40` *(Top 40%)* $\rightarrow$ **`80%` of revenue** (exact Pareto 80/20!)
    * `100` *(Top 100%)* $\rightarrow$ `100%` of revenue.

#### 3. Integer Division Truncation (`cumulative_revenue / total_revenue * 100`)
* If `orders.amount` is an integer (`INT` / `BIGINT`), both `cumulative_revenue` and `total_revenue` are integers.
* In **PostgreSQL, SQL Server, and SQLite**, `500 / 1000 * 100` evaluates `500 / 1000 = 0` $\rightarrow$ **`0%`** for every row except `100%`!
* **Fix**: Multiply by `100.0` first and guard with `NULLIF`:
  `100.0 * cumulative_revenue / NULLIF(total_revenue, 0)`.

#### 4. PostgreSQL & Oracle `NULLS FIRST` Trap on `SUM(amount) DESC`
* If any customer has only `NULL` order amounts (`SUM(amount) IS NULL`), **PostgreSQL and Oracle** sort `NULL`s **FIRST** under `DESC`—giving `NULL`-spend customers `percentile = 0.0` (**Top VIP bucket**)! Always filter `WHERE amount IS NOT NULL AND amount > 0` before grouping.

---

### Bonus: Cleaner Rewrite (Fixed Decile Labels + Exact Customer-Level Pareto)

* **Fixed Decile Pareto Query (No 11th Bucket, Exact `10..100` Top-X% Labels)**:
  ```sql
  WITH customer_revenue AS (
      SELECT
          customer_id,
          SUM(amount) AS total_spent,
          CEIL(CUME_DIST() OVER (ORDER BY SUM(amount) DESC) * 10) * 10 AS top_x_pct_bucket
      FROM orders
      WHERE amount IS NOT NULL AND amount > 0
      GROUP BY customer_id
  ),
  bucket_totals AS (
      SELECT
          top_x_pct_bucket,
          SUM(total_spent) AS revenue
      FROM customer_revenue
      GROUP BY top_x_pct_bucket
  )
  SELECT
      top_x_pct_bucket AS top_x_percent_customers,
      revenue,
      SUM(revenue) OVER (ORDER BY top_x_pct_bucket) AS cumulative_revenue,
      100.0 * SUM(revenue) OVER (ORDER BY top_x_pct_bucket)
          / NULLIF(SUM(revenue) OVER (), 0) AS cumulative_revenue_pct
  FROM bucket_totals
  ORDER BY top_x_pct_bucket;
  ```

* **Alternative: Exact Customer-Level Pareto Curve (Without `FLOOR` Buckets)**:
  * If you want to pinpoint the exact threshold (e.g., *"Top `18.4%` of customers = `80.0%` of revenue"*), skip bucketing altogether and compute both cumulative customer % and cumulative revenue % in one window stage:
    ```sql
    WITH customer_revenue AS (
        SELECT customer_id, SUM(amount) AS total_spent
        FROM orders
        WHERE amount IS NOT NULL AND amount > 0
        GROUP BY customer_id
    )
    SELECT
        customer_id,
        total_spent,
        100.0 * ROW_NUMBER() OVER (ORDER BY total_spent DESC, customer_id)
            / COUNT(*) OVER () AS top_customer_pct,
        100.0 * SUM(total_spent) OVER (
            ORDER BY total_spent DESC, customer_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) / NULLIF(SUM(total_spent) OVER (), 0) AS cumulative_revenue_pct
    FROM customer_revenue
    ORDER BY total_spent DESC, customer_id;
    ```
  * *(Notice **`ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`** + `customer_id` tie-breaker: without `ROWS`, tied spenders get pooled together under default `RANGE`, making the cumulative curve jump in uneven blocks instead of stepping customer by customer!)*
