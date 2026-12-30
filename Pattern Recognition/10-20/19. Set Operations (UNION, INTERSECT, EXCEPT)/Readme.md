### High-Level Intuition: Set Algebra & Why Row-Level `WHERE` Fails

* **Why Can't You Just Write `WHERE oi.product_id = 'A' AND oi.product_id <> 'B'`?**
  * A classic beginner mistake is trying to solve *"bought A, not B"* in a single `WHERE` clause:
    `WHERE oi.product_id = 'A' AND oi.product_id <> 'B'`.
  * Look at what happens if Bob bought **both** Product `'A'` (row 1) and Product `'B'` (row 2): on row 1, `'A' = 'A'` is `TRUE` and `'A' <> 'B'` is **also `TRUE`**! Row 1 passes the filter, and Bob is **falsely included**!
  * Why? Because `WHERE` inspects **one line item at a time**, whereas *"not product B"* is a property of a customer's **entire set of purchases**.
* **Vertical Set Comparison vs. Horizontal `JOIN`s**:
  * `JOIN`s combine tables **horizontally** (stitching columns side-by-side).
  * **Set Operators (`UNION`, `INTERSECT`, `EXCEPT`)** compare entire result sets **vertically** using mathematical set algebra:
    * **Set $A$**: All customers who bought `'A'`.
    * **Set $B$**: All customers who bought `'B'`.
    * **`A EXCEPT B` ($A \setminus B$)**: Everything in Set $A$ after removing anything also present in Set $B$.

---

### Deep-Dive Walkthrough of the Entire Flow

Imagine our `orders` + `order_items` tables capture purchases for 4 customers (notice Alice bought `'A'` **twice** in separate orders):

| `customer_id` | Purchased Products | Should Appear in Output? |
| :---: | :--- | :--- |
| `1` *(Alice)* | Bought **`'A'` twice** (Order 101 & Order 102) | **Yes** (bought A, never B) |
| `2` *(Bob)* | Bought **`'A'`** (Order 103) and **`'B'`** (Order 104) | **No** (bought B too!) |
| `3` *(Carol)* | Bought **`'B'`** (Order 105) and **`'C'`** (Order 106) | **No** (never bought A, bought B) |
| `4` *(Dave)* | Bought **`'C'`** only (Order 107) | **No** (never bought A) |

Let's trace how the SQL engine executes the `EXCEPT` query step-by-step.

---

#### Step 1: Materializing Set $A$ (Product `'A'` Buyers)

```sql
SELECT customer_id
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
WHERE oi.product_id = 'A'
```

* **Rows Produced by Query 1**:
  * Matches Order 101 (`1`), Order 102 (`1`), and Order 103 (`2`).
  * Raw Set $A$: **`[1, 1, 2]`** *(Notice Customer `1` appears **twice** because we didn't write `SELECT DISTINCT`!)*.

---

#### Step 2: Materializing Set $B$ (Product `'B'` Buyers)

```sql
SELECT customer_id
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
WHERE oi.product_id = 'B'
```

* **Rows Produced by Query 2**:
  * Matches Order 104 (`2`) and Order 105 (`3`).
  * Raw Set $B$: **`[2, 3]`**.

---

#### Step 3: Applying `EXCEPT` (Deduplication + Set Subtraction)

* **How `EXCEPT` Executes Internally**:
  1. **Automatic Deduplication**: Just like `UNION` (without `ALL`), bare **`EXCEPT` implies `DISTINCT`**. It sorts or hashes Set $A$ (`[1, 1, 2]` $\rightarrow$ `{1, 2}`) and Set $B$ (`[2, 3]` $\rightarrow$ `{2, 3}`) to eliminate duplicate rows automatically.
  2. **Set Subtraction ($A \setminus B$)**: Every row in `{1, 2}` is checked against `{2, 3}`:
     * `1` *(Alice)*: In $A$, **not** in $B$ $\rightarrow$ **Kept!**
     * `2` *(Bob)*: In $A$, **also** in $B$ $\rightarrow$ **Removed!**
     * `3` *(Carol)*: Only in $B$ $\rightarrow$ Ignored (`EXCEPT` is **not symmetric**; $A \setminus B \neq B \setminus A$).
* **Final Output**:

| `customer_id` |
| :---: |
| `1` |

*(Alice appears **once**, cleanly deduplicated without needing `DISTINCT` in either `SELECT`!)*

---

### The Complete Set Operator Family & Alignment Rules (Steps 2 & 3)

#### 1. Choosing the Right Set Operator (`A = [1, 1, 2]`, `B = [2, 3]`)

| Operator | Set Logic | Result on `A` & `B` | Typical Business Question |
| :--- | :--- | :---: | :--- |
| **`UNION`** | $A \cup B$ (deduplicated) | `{1, 2, 3}` | *"Bought A **or** B (unique list)"* |
| **`UNION ALL`** | $A + B$ (keeps duplicates) | `[1, 1, 2, 2, 3]` | *"Stack both lists as-is (fastest!)"* |
| **`INTERSECT`** | $A \cap B$ (deduplicated) | `{2}` | *"Bought **both** A **and** B"* |
| **`EXCEPT`** | $A \setminus B$ (deduplicated) | `{1}` | *"Bought A, **but not** B"* |
| **`EXCEPT ALL`** *(Postgres/Oracle 21c+/MySQL 8.0.31+)* | Bag difference (subtracts multiplicity 1-for-1) | `[1, 1]` | *"Audit/reconciliation keeping duplicate counts"* |

#### 2. Rules for Column Alignment & Type Compatibility

* **1. Positional Matching (Names Don't Have to Match)**:
  * Both queries must return the **exact same number of columns**.
  * Columns are paired **by position**, not by column name. Only the **first `SELECT`** sets the output column names.
* **2. Compatible Data Types**:
  * Column 1 of Query A must be implicitly compatible with Column 1 of Query B (e.g., `INT` + `BIGINT` promotes to `BIGINT`; `INT` + `VARCHAR` throws a type error).
* **3. Where `ORDER BY` Goes**:
  * You **cannot** put `ORDER BY` at the bottom of Query 1. A single `ORDER BY` at the **very end** sorts the final combined output.
* **4. Precedence Trap When Mixing Operators**:
  * In ANSI SQL (PostgreSQL, SQL Server, MySQL), **`INTERSECT` binds tighter than `UNION` and `EXCEPT`** (just like `*` binds tighter than `+` and `-`)—whereas Oracle evaluates strictly left-to-right! **Always wrap mixed set operations in parentheses `(...)`** so behavior is unambiguous everywhere.

---

### Edge Cases, Dialect Quirks & Performance Optimization

* **1. How `EXCEPT` Handles `NULL`s (Safer Than `NOT IN`!)**:
  * Remember from Pattern #12 that `WHERE id NOT IN (SELECT ...)` completely fails if the subquery contains a single `NULL`.
  * By contrast, `EXCEPT` (and `INTERSECT` / `UNION`) compares rows using **`IS NOT DISTINCT FROM`** semantics (`NULL` matches `NULL`). If `NULL` is in both Set $A$ and Set $B$, `EXCEPT` cleanly removes `NULL` without breaking the rest of the results!

* **2. Dialect Availability Gotchas (`EXCEPT` vs. `MINUS` vs. `EXCEPT DISTINCT`)**:
  * **PostgreSQL, SQL Server, SQLite, DuckDB, Snowflake**: Support `EXCEPT` natively *(Note: SQL Server supports `EXCEPT` only, not `EXCEPT ALL`)*.
  * **Oracle**: Historically required **`MINUS`** instead of `EXCEPT` (**Oracle 21c+** finally added `EXCEPT` and `EXCEPT ALL` alongside `MINUS`).
  * **MySQL**: Only added `EXCEPT` and `INTERSECT` in **MySQL 8.0.31**! Any legacy MySQL 5.7 or early 8.0.x instance will throw a syntax error and must use `NOT EXISTS` or conditional aggregation instead.
  * **BigQuery**: Requires explicitly writing **`EXCEPT DISTINCT`** (bare `EXCEPT` is invalid for set operations in BigQuery).

* **3. Performance Optimization: Avoiding the Double Table Scan!**:
  * Look closely at the example SQL: it scans and joins `orders` + `order_items` **twice** (once for `'A'`, once for `'B'`), and then runs two hash/sort operations for `EXCEPT`.
  * Also, notice that `EXCEPT` **only outputs `customer_id`**—if you also want `customer_name`, `email`, or total spend, you have to join `customers` afterward!
  * **Faster Single-Pass Alternative (`GROUP BY` + `HAVING`)**:
    Reads `orders` and `order_items` **only once**, works in **every** SQL version (including older MySQL), and easily carries customer columns or totals:
    ```sql
    SELECT o.customer_id
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE oi.product_id IN ('A', 'B')
    GROUP BY o.customer_id
    HAVING COUNT(CASE WHEN oi.product_id = 'A' THEN 1 END) > 0
       AND COUNT(CASE WHEN oi.product_id = 'B' THEN 1 END) = 0;
    ```
    * **Why `WHERE oi.product_id IN ('A', 'B')` makes this fly**: It immediately ignores the 95% of line items for products `'C'`, `'D'`, etc., aggregates only `'A'` and `'B'` buyers in a single pass, and checks `bought A (> 0)` and `not B (= 0)` in `HAVING`!
  * **When `EXCEPT` Is Still Superior**:
    * When Set $A$ and Set $B$ come from **completely unrelated tables** (e.g., `newsletter_subscribers EXCEPT unsubscribed_users` or comparing two table snapshots for data reconciliation across 20 columns at once: `SELECT * FROM table_v1 EXCEPT SELECT * FROM table_v2`).
