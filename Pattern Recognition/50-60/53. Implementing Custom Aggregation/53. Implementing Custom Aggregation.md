### High-Level Intuition: Extending SQL Beyond Built-In Aggregates

* **Why Custom Aggregations Are Needed**:
  * Standard SQL gives you `SUM`, `AVG`, `MIN`, `MAX`, and `COUNT`—but real-world analytics regularly demands metrics SQL either computes **unweighted** or lacks natively in certain dialects:
    1. **Weighted Averages** (e.g., weighting price by units sold, or portfolio return by dollar size—something plain `AVG()` ignores).
    2. **Median / Custom Quantiles** (available via `PERCENTILE_CONT(0.5)` in Postgres/Oracle/DuckDB, `MEDIAN()` in Snowflake/Oracle/DuckDB, **missing entirely** in MySQL and SQLite).
* **The Two Architectural Patterns Shown Here**:
  * **Ratio-of-Sums (`SUM(x * w) / SUM(w)`)**: Computes a weighted aggregate in a single `GROUP BY` scan.
  * **Sort-Index-and-Pick (`ROW_NUMBER` + Position Math)**: Computes order-dependent statistics by numbering sorted rows inside each group and selecting the middle row(s).

---

### Part 1: Deep-Dive Into Weighted Average

#### Concrete Execution Trace
Suppose `Cat_A` in `product_sales` sells 2 products:
* **Product 1**: `price = $10`, `sales_quantity = 90` (`$10 × 90 = $900`)
* **Product 2**: `price = $100`, `sales_quantity = 10` (`$100 × 10 = $1,000`)

* **Why Naive `AVG(price)` Misleads**: $\frac{10 + 100}{2} = \mathbf{\$55.00}$ (treats the rare `$100` item equally with the high-volume `$10` item).
* **Weighted Average (`SUM(price * sales_quantity) / SUM(sales_quantity)`)**:
  $$\frac{900 + 1000}{90 + 10} = \frac{1900}{100} = \mathbf{\$19.00}$$

#### Three Hidden Bugs in the Weighted Average Snippet
1. **The `NULL` Price / Weight Asymmetry Trap (Critical!)**:
   * Suppose Product 3 enters `Cat_A` with **`price = NULL` and `sales_quantity = 50`**.
   * `SUM(price * sales_quantity)`: `NULL * 50 = NULL` $\rightarrow$ **ignored** by the numerator (`1900`).
   * `SUM(sales_quantity)`: **`50` is NOT `NULL`** $\rightarrow$ **added** to the denominator (`100 + 50 = 150`)!
   * Output drops to `1900 / 150 =` **`$12.67`**! Numerator and denominator operated on **different sets of rows**!
   * **Fix**: Always exclude rows missing *either* value: `WHERE price IS NOT NULL AND sales_quantity IS NOT NULL` (or sum `CASE WHEN price IS NOT NULL THEN sales_quantity END` in the denominator).
2. **Division by Zero (`SUM(sales_quantity) = 0`)**:
   * If a category only has unsold stock (`sales_quantity = 0`) or equal sales and returns (`+10` and `-10`), `/ SUM(sales_quantity)` crashes! Wrap with **`NULLIF(SUM(sales_quantity), 0)`**.
3. **Integer Division Truncation**:
   * If `price` (e.g., stored in cents) and `sales_quantity` are both `INT`/`BIGINT`, `1950 / 100` truncates to `19` in PostgreSQL, SQL Server, and SQLite. Always multiply by **`1.0 *`** in the numerator.

---

### Part 2: Deep-Dive Into Custom Median

#### How the Odd/Even Position Trick Works
Look at the two boundary formulas inside `median_positions`:
* `median_pos_1 = CEILING(total_count / 2.0)`
* `median_pos_2 = CEILING(total_count / 2.0) + (1 - total_count % 2)`

Watch how `(1 - total_count % 2)` handles **both** odd and even group sizes cleanly without an `IF`/`CASE`:

| Category | Sorted Prices | `total_count` ($N$) | `N % 2` | `median_pos_1` | `median_pos_2` | `(o1.price + o2.price) / 2.0` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`Cat_A` (Odd)** | `[10, 20, 100]` | `3` | `1` | `CEILING(1.5) =` **`2`** | `2 + (1 - 1) =` **`2`** | `(20 + 20) / 2.0 =` **`$20.00`** |
| **`Cat_B` (Even)** | `[10, 20, 40, 100]` | `4` | `0` | `CEILING(2.0) =` **`2`** | `2 + (1 - 0) =` **`3`** | `(20 + 40) / 2.0 =` **`$30.00`** |

* When **$N$ is odd**, `pos_1` and `pos_2` both point to the exact same middle row (`2`), so averaging them with itself returns that exact value.
* When **$N$ is even**, `pos_1` and `pos_2` point to the two center rows (`2` and `3`), averaging them cleanly.

#### Three Hidden Bugs & Performance Improvements in the Custom Median Query
1. **`NULL` Prices Corrupt `COUNT(*)` and `ROW_NUMBER()`**:
   * `COUNT(*) OVER (...)` counts rows even when `price IS NULL`, and `ORDER BY price` pushes `NULL`s to the start (MySQL/SQL Server) or end (Postgres/Oracle)—shifting `row_num` and poisoning `(o1.price + o2.price)`.
   * **Fix**: Always add **`WHERE price IS NOT NULL`** inside `ordered_values`.
2. **The Double Self-Join Overhead (Can Be Eliminated Completely!)**:
   * Notice the query computes `ordered_values`, collapses it into `median_positions`, and then **joins `ordered_values` back TWICE** (`o1` and `o2`)!
   * You can remove `median_positions`, the `%` modulo operator (which fails in Oracle!), and **both `JOIN`s** using **`AVG(price)` over the middle 1–2 rows** (`FLOOR` + `CEILING` of `(N + 1) / 2.0`):

```sql
-- Much faster & cleaner Custom Median (Works in MySQL, SQLite, Postgres, SQL Server, Oracle!)
WITH ordered_values AS (
    SELECT
        category_id,
        price,
        ROW_NUMBER() OVER (PARTITION BY category_id ORDER BY price) AS row_num,
        COUNT(*)     OVER (PARTITION BY category_id)                 AS total_count
    FROM product_sales
    WHERE price IS NOT NULL
)
SELECT
    category_id,
    AVG(1.0 * price) AS median_price -- 1.0 * prevents integer truncation in SQL Server!
FROM ordered_values
WHERE row_num IN (
    FLOOR((total_count + 1) / 2.0),
    CEILING((total_count + 1) / 2.0)
)
GROUP BY category_id;
```
* **Verify the `FLOOR` / `CEILING` Shortcut**:
  * Odd ($N = 3$): `(3 + 1) / 2.0 = 2.0` $\rightarrow$ `IN (2, 2)` selects row `2` $\rightarrow$ `AVG(price)` = `$20.00`.
  * Even ($N = 4$): `(4 + 1) / 2.0 = 2.5` $\rightarrow$ `IN (2, 3)` selects rows `2` & `3` $\rightarrow$ `AVG(price)` = `($20 + $40) / 2 = $30.00`.
  * Single pass over `ordered_values`, zero joins, zero modulo operator!

3. **Native Dialect Equivalents (When Supported)**:
   * **PostgreSQL / DuckDB / Oracle**: `PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)` *(or `MEDIAN(price)` in Oracle, Snowflake, and DuckDB)*.
   * **SQL Server**: `PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price) OVER (PARTITION BY category_id)` *(requires `DISTINCT` since T-SQL only supports it as a window function)*.
   * **MySQL & SQLite**: Lack native `PERCENTILE_CONT` / `MEDIAN`, making the `ROW_NUMBER` + `FLOOR/CEILING` pattern above the exact go-to solution!
