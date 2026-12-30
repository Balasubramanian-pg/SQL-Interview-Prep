## Deep-Dive Execution Trace

Suppose our `orders` table contains **7 orders** (including a decimal `$99.50`, an exact boundary `$100.00`, and **zero orders between `$200` and `$299`**):

| `order_id` | `order_amount` | `order_amount / 100.0` | `FLOOR(...)` | `bucket_floor` (`* 100`) |
| :---: | :---: | :---: | :---: | :---: |
| `O1` | `$25.00` | `0.25` | `0` | **`0`** |
| `O2` | `$99.50` | `0.995` | `0` | **`0`** |
| `O3` | `$100.00` | `1.00` | `1` | **`100`** *(Exact boundary!)* |
| `O4` | `$145.00` | `1.45` | `1` | **`100`** |
| `O5` | `$180.00` | `1.80` | `1` | **`100`** |
| `O6` | `$199.99` | `1.9999` | `1` | **`100`** |
| `O7` | `$350.00` | `3.50` | `3` | **`300`** |

#### Step 1: Quantizing & Grouping (`buckets` CTE)
* Dividing by `100`, flooring down, and multiplying back by `100` maps every continuous dollar amount to its `$100` lower bound.
* `GROUP BY` collapses the 7 rows into **3 buckets**:
  * `0`: `count = 2` (`O1, O2`)
  * `100`: `count = 4` (`O3, O4, O5, O6`) $\leftarrow$ *Largest bucket (`MAX = 4`)*
  * *(Notice `$200` has 0 orders, so it vanishes completely!)*
  * `300`: `count = 1` (`O7`)

#### Step 2: Scaling & Rendering the Histogram (Outer `SELECT`)
* `(SELECT MAX(count) FROM buckets)` finds `4`.
* Each bar length scales proportionally relative to `100` characters (`CEIL(count * 100.0 / 4)`):

| `bucket_floor` | `bucket_ceiling` | `count` | Scaled Bar Length (`CEIL`) | `histogram` *(condensed scale)* |
| :---: | :---: | :---: | :---: | :--- |
| `0` | `99` | `2` | `CEIL(50.0)` = `50` | `██████████` *(50%)* |
| `100` | `199` | `4` | `CEIL(100.0)` = `100` | `████████████████████` *(100%)* |
| `300` | `399` | `1` | `CEIL(25.0)` = `25` | `██████` *(25%)* |

---

### Five Subtle Bugs & Dialect Traps in the Example Query

#### 1. Missing Empty Buckets Distort the Distribution (`$200–$299` Vanished!)
* Look at the output table above: `$100–$199` sits immediately next to `$300–$399` as if `$200–$299` doesn't exist!
* On a real histogram, **omitting zero-count buckets hides gaps and outliers** (e.g., making a `$5,000` outlier sit right next to `$400`!).
* **Fix**: Combine this with **Pattern #10 (Sequence Generation)**—generate every `$100` step from `0` (or `MIN`) to `MAX` via `generate_series` or a recursive CTE, and `LEFT JOIN` `buckets` onto it with `COALESCE(count, 0)`.

#### 2. The `$99.50` Label Bug (`bucket_floor + 99`) & Integer Division on Negatives
* Look at Row `O2` (`$99.50`): `FLOOR(99.50 / 100) * 100` places it in `bucket_floor = 0`, yet the ceiling prints **`99`** (`$0 - $99`), making it look like `$99.50` doesn't fit in *any* bucket!
  * *Fix*: Use half-open range labels (`CONCAT('[', bucket_floor, ', ', bucket_floor + 100, ')')`) or `bucket_floor + 99.99`.
* **Integer Division Bug on Refunds (`-$50`)**: If `order_amount` is an `INT` column in PostgreSQL, SQL Server, or SQLite, `order_amount / 100` performs **integer division**, truncating `-50 / 100` toward zero to **`0`** (`FLOOR(0) = 0`)—dumping negative refunds into the `$0–$99` positive bucket! Always divide by **`100.0`** (`FLOOR(order_amount / 100.0) * 100`).

#### 3. Dialect Crashes on `REPEAT()` and `CEIL()`!
The outer `REPEAT(..., CEIL(...))` expression breaks in multiple major SQL engines:
* **PostgreSQL**: `CEIL(numeric)` returns **`NUMERIC`**, and PostgreSQL's `REPEAT(text, integer)` strictly requires an **`INTEGER`**—throwing **`ERROR: function repeat(unknown, numeric) does not exist`**! You *must* cast `CAST(CEIL(...) AS INT)` (or `::int`).
* **SQL Server**: Has neither `REPEAT()` nor `CEIL()`! It requires **`REPLICATE('█', CAST(CEILING(...) AS INT))`**.
* **Oracle**: Uses **`RPAD('█', CEIL(...), '█')`** (returns `NULL` if length is `0`).
* **SQLite**: Has **no built-in `REPEAT()`** function.
* *(Tip: Even where `REPEAT` works, scaling bars to `20` or `30` characters max instead of `100` prevents ugly line wrapping in SQL terminals).*

#### 4. `NULL` Values Creating a `NULL` Bucket
* If any row has `order_amount IS NULL`, `FLOOR(NULL / 100.0) * 100` evaluates to **`NULL`**, creating a bogus row with `bucket_floor = NULL` and `bucket_ceiling = NULL`.
* **Fix**: Filter `WHERE order_amount IS NOT NULL` inside `buckets`.

#### 5. Redundant Subquery Scan (`(SELECT MAX(count) FROM buckets)`)
* Instead of running a scalar subquery `(SELECT MAX(count) FROM buckets)` inside `SELECT`, replace it with **`MAX(count) OVER ()`**! It computes the max bar count in the exact same single pass—and wrap with `NULLIF(..., 0)` so zero-count spines never divide by zero.

---

### Production Upgrades (Gapless Spine + Outlier Tail Clipping + Built-In `WIDTH_BUCKET`)

* **1. Gapless Histogram With Outlier Capping (PostgreSQL Example)**:
  In real e-commerce datasets with long right tails (e.g., 99% of orders under `$1,000`, plus one `$15,000` corporate order), cap everything above `$1,000` into a single **`$1000+`** overflow bucket while keeping empty buckets visible:
  ```sql
  WITH bounds AS (
      SELECT 0 AS min_b, 1000 AS cap_b, 100 AS step
  ),
  spine AS (
      SELECT gs AS bucket_floor
      FROM bounds, generate_series(min_b, cap_b, step) AS gs
  ),
  counts AS (
      SELECT
          LEAST(FLOOR(order_amount / 100.0) * 100, 1000)::int AS bucket_floor,
          COUNT(*) AS cnt
      FROM orders
      WHERE order_amount IS NOT NULL AND order_amount >= 0
      GROUP BY 1
  ),
  merged AS (
      SELECT
          s.bucket_floor,
          COALESCE(c.cnt, 0) AS cnt,
          MAX(COALESCE(c.cnt, 0)) OVER () AS max_cnt
      FROM spine s
      LEFT JOIN counts c ON s.bucket_floor = c.bucket_floor
  )
  SELECT
      CASE
          WHEN bucket_floor = 1000 THEN '$1000+'
          ELSE CONCAT('$', bucket_floor, '–<', bucket_floor + 100)
      END AS bucket_label,
      cnt,
      REPEAT('█', COALESCE(CEIL(cnt * 20.0 / NULLIF(max_cnt, 0))::int, 0)) AS histogram
  FROM merged
  ORDER BY bucket_floor;
  ```

* **2. Built-in `WIDTH_BUCKET()` & Log-Scale Buckets**:
  * **PostgreSQL, Oracle, Snowflake, and DuckDB** offer **`WIDTH_BUCKET(order_amount, 0, 1000, 10)`**, which assigns values into `10` equal buckets between `0` and `1000` (putting `< 0` in bucket `0` and `>= 1000` in bucket `11` automatically!).
  * For **heavily right-skewed monetary data** spanning orders of magnitude (`$5` to `$50,000`), consider **logarithmic buckets** (`FLOOR(LOG10(order_amount))` $\rightarrow$ `$1–$9`, `$10–$99`, `$100–$999`, `$1,000–$9,999`) or **`NTILE()`** quantiles as you noted.
