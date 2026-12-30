Building on the overview you included, let's trace **how all three ranking functions actually behave side-by-side on real data with ties**, and uncover **four subtle bugs** hidden inside the example queries that trip up even experienced engineers in SQL interviews.

---

### Deep-Dive Execution Trace: `ROW_NUMBER()` vs. `RANK()` vs. `DENSE_RANK()`

Suppose our `employees` table has **6 employees** with two pairs of tied salaries (`100k` twice and `80k` twice):

| `emp_id` | `salary` | `ROW_NUMBER()` | `RANK()` *(Olympic)* | `DENSE_RANK()` *(Distinct)* |
| :---: | :---: | :---: | :---: | :---: |
| `E1` | `100,000` | `1` | `1` | `1` |
| `E2` | `100,000` | `2` | `1` | `1` |
| `E3` | `90,000` | **`3`** *(Picks E3!)* | **`3`** *(Picks E3!)* | `2` |
| `E4` | `80,000` | `4` | `4` | **`3`** *(Picks E4!)* |
| `E5` | `80,000` | `5` | `4` | **`3`** *(Picks E5 too!)* |
| `E6` | `70,000` | `6` | `6` | `4` |

Look at what **`WHERE rnk = 3`** returns on the exact same table:

* **`ROW_NUMBER()` (`WHERE rnk = 3`) $\rightarrow$ Returns `90,000` (`E3`)**:
  * Assigns sequential integers `1, 2, 3...` regardless of ties.
  * *Notice the catch*: `90,000` is actually the **2nd** highest *distinct* salary, not the 3rd! `E3` got rank `3` only because two people (`E1, E2`) tied at `100,000`.
* **`RANK()` (`WHERE rnk = 3`) $\rightarrow$ Returns `90,000` (`E3`)**:
  * Works like **Olympic medals**: if two athletes tie for Gold (`1, 1`), Silver (`2`) is skipped, and the next athlete gets Bronze (`3`).
  * *Watch out*: If **three** employees tied at `100,000` (`1, 1, 1`), `90,000` would get rank `4`, and `WHERE rnk = 3` would return **0 rows**!
* **`DENSE_RANK()` (`WHERE rnk = 3`) $\rightarrow$ Returns `80,000` (`E4`) AND `80,000` (`E5`)**:
  * Never skips rank numbers (`1, 1, 2, 3, 3, 4`), so `rnk = 3` accurately finds the **3rd highest distinct salary (`80,000`)**—**but** returns **two rows**!

---

### Four Subtle Bugs & Edge Cases Hidden in the Example Queries

#### 1. The `DENSE_RANK()` Duplicate Row Bug!
* Look closely at the second query in your prompt:
  `SELECT salary FROM (... DENSE_RANK() ...) ranked WHERE rnk = 3;`
* On our table above, because both `E4` and `E5` earn `80,000`, both receive `rnk = 3`, so `SELECT salary` outputs **`80,000` twice**!
* **Fix**:
  * If the question asks for *"the 3rd highest **salary**"* (a single number), use **`SELECT DISTINCT salary`** (or `SELECT MAX(salary)`—see Bug #4!).
  * If the question asks for *"all **employees** earning the 3rd highest salary"*, omit `DISTINCT` and select `emp_id, name, salary` so you get both `E4` and `E5`.

#### 2. The PostgreSQL & Oracle `NULLS FIRST` Catastrophe!
* Your overview rightly noted `NULL` sorting—here is why it is an active bug in **PostgreSQL** and **Oracle**:
  * In PostgreSQL and Oracle, `ORDER BY salary DESC` defaults to **`NULLS FIRST`**!
  * If just **3 employees** have `salary IS NULL` (e.g., unpaid interns or missing HR records), Postgres ranks `[NULL, NULL, NULL, 100k, 90k...]` as Ranks **`1, 2, 3`**, `4`, `5`!
  * Running `WHERE rnk = 3` then silently returns **`NULL`** instead of a real salary! (And with `DENSE_RANK()`, all `NULL`s share Rank `1`, shifting every real salary down by 1!).
* **Fix**: Always filter **`WHERE salary IS NOT NULL`** inside the inner query, **and/or** specify `ORDER BY salary DESC NULLS LAST`.

#### 3. Non-Deterministic Tie-Breaking in `ROW_NUMBER()`
* Suppose `E4` (`80k`) and `E5` (`80k`) are tied, and you select `emp_id, salary` using `ROW_NUMBER() OVER (ORDER BY salary DESC) WHERE rnk = 4`.
* Because `salary` is tied, the database can arbitrarily assign `4` to `E4` on one run and `E5` on the next!
* **Fix**: Always add a unique tie-breaker when using `ROW_NUMBER()` for deterministic output: `ORDER BY salary DESC, emp_id ASC`.

#### 4. Fewer Than $N$ Distinct Salaries (`0 rows` vs. Returning `NULL`)
* If the company only has 2 distinct salaries (`[100k, 90k]`), `WHERE rnk = 3` returns **0 rows**.
* In many SQL coding interviews (and reporting APIs expecting 1 row), returning `NULL` is required when the 3rd rank doesn't exist.
* **Trick**: Wrapping the outer `SELECT` in **`MAX(salary)`** forces SQL to return **1 row containing `NULL`** when `WHERE rnk = 3` matches 0 rows (and naturally deduplicates `DENSE_RANK()` ties cleanly too!):
  ```sql
  SELECT MAX(salary) AS third_highest_salary
  FROM (
      SELECT
          salary,
          DENSE_RANK() OVER (ORDER BY salary DESC) AS rnk
      FROM employees
      WHERE salary IS NOT NULL
  ) ranked
  WHERE rnk = 3;
  ```

---

### Real-World Extensions & Performance Comparisons

* **1. Per-Group Ranking (`PARTITION BY` — Why Window Functions Beat `LIMIT / OFFSET`)**:
  * For a **single global** 3rd highest salary with an index on `(salary DESC)`, `SELECT DISTINCT salary FROM employees WHERE salary IS NOT NULL ORDER BY salary DESC LIMIT 1 OFFSET 2` can actually be faster than a window function (it stops scanning after reading just 3 distinct index entries instead of ranking the whole table!).
  * **However**, the moment an interviewer asks *"Find the 3rd highest salary **in each department**"* (or *"Top 3 products per category"*), `LIMIT / OFFSET` breaks completely—whereas the window pattern scales effortlessly by adding **`PARTITION BY department_id`**:
    ```sql
    SELECT department_id, emp_id, salary
    FROM (
        SELECT
            department_id,
            emp_id,
            salary,
            DENSE_RANK() OVER (
                PARTITION BY department_id
                ORDER BY salary DESC
            ) AS rnk
        FROM employees
        WHERE salary IS NOT NULL
    ) ranked
    WHERE rnk = 3;
    ```

* **2. Modern `QUALIFY` Shorthand (Snowflake, BigQuery, DuckDB, Databricks)**:
  * Eliminates the subquery/CTE wrapper completely:
    ```sql
    SELECT DISTINCT salary
    FROM employees
    WHERE salary IS NOT NULL
    QUALIFY DENSE_RANK() OVER (ORDER BY salary DESC) = 3;
    ```
  * *(Remember: PostgreSQL, MySQL, SQL Server, and SQLite do not support `QUALIFY`, so the subquery/CTE pattern remains the universal standard).*

* **3. Older Correlated Subquery Alternative (Pre-Window SQL)**:
  * Occasionally interviewers ask *"Solve this without window functions or `LIMIT`"*:
    `SELECT DISTINCT e1.salary FROM employees e1 WHERE 2 = (SELECT COUNT(DISTINCT e2.salary) FROM employees e2 WHERE e2.salary > e1.salary)` *(finds the salary that has exactly **2** distinct salaries strictly greater than it = 3rd highest!)*.
  * While clever for interviews, it runs in $O(N^2)$ time and should be avoided in production in favor of `DENSE_RANK()` ($O(N \log N)$).
