### High-Level Intuition: Measuring Lift & Separating Signal From Random Noise

* **Why You Can't Just Compare Raw Percentages**:
  * Suppose `treatment` converts at `13%` and `control` converts at `10%`. Is the new feature genuinely better, or did random coin-flip luck happen to favor `treatment`?
  * With 20 users, a 3% gap is meaningless noise; with 10,000 users, it is strong proof. **Statistical significance testing** quantifies how confident we can be that the difference is real.
* **The Three-Stage Experiment Pipeline**:
  1. **`experiment_metrics` CTE**: Collapse raw user records down to sample size ($n$) and conversions ($c$) per test variant (`control`, `treatment`).
  2. **`conversion_rates` CTE**: Compute each group's conversion proportion ($p = c / n$) and **Standard Error** ($\text{SE} = \sqrt{\frac{p(1 - p)}{n}}$), which measures uncertainty based on sample size.
  3. **Outer `CROSS JOIN` Comparison**: Place `control` (`a`) and `treatment` (`b`) side-by-side on a single row to compute:
     * **Absolute Lift** ($p_B - p_A$, in percentage points)
     * **Relative Lift** ($\frac{p_B - p_A}{p_A} \times 100$, in %)
     * **Two-Sample Z-Score** ($\frac{p_B - p_A}{\sqrt{\text{SE}_A^2 + \text{SE}_B^2}}$): Tells you how many standard errors separate the two groups ($|Z| \ge 1.96$ crosses the classic $95\%$ confidence / $p < 0.05$ threshold!).

---

### Deep-Dive Walkthrough of the Entire Flow

Suppose `ab_test_results` records **1,000 users** in `control` and **1,000 users** in `treatment` (with 1 row per user). Let's trace every calculation *(assuming decimal division so we can follow the math cleanly—see Bug #2 below for why the raw SQL needs `1.0 *`)*.

---

#### Step 1: Summarizing Sample Sizes & Conversions (`WITH experiment_metrics`)

```sql
WITH experiment_metrics AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT user_id) AS users,
        SUM(CASE WHEN converted = 1 THEN 1 ELSE 0 END) AS conversions
    FROM ab_test_results
    GROUP BY experiment_group
)
```

* **Aggregating by Variant (`GROUP BY experiment_group`)**:
  * Collapses 2,000 individual user rows into 2 summary rows:

| `experiment_group` | `users` ($n$) | `conversions` ($c$) |
| :--- | :---: | :---: |
| `'control'` | `1000` | `100` |
| `'treatment'` | `1000` | `130` |

---

#### Step 2: Computing Proportions & Standard Errors (`conversion_rates`)

```sql
conversion_rates AS (
    SELECT
        experiment_group,
        users,
        conversions,
        conversions / users AS conversion_rate,
        SQRT((conversion_rate * (1 - conversion_rate)) / users) AS standard_error
    FROM experiment_metrics
)
```

*(Note: See Bug #1 below regarding referencing `conversion_rate` inside the same `SELECT`!)*

* **How the Math Evaluates**:
  * **Conversion Rate ($p$)**:
    * `control`: $p_A = \frac{100}{1000} = \mathbf{0.10}$ ($10\%$)
    * `treatment`: $p_B = \frac{130}{1000} = \mathbf{0.13}$ ($13\%$)
  * **Standard Error ($\text{SE} = \sqrt{\frac{p(1 - p)}{n}}$)**:
    * Because conversion is binary (`0` or `1`, a Bernoulli trial), its variance is $p(1 - p)$. Dividing by $n$ shrinks uncertainty as sample size grows:
    * `control`: $\text{SE}_A = \sqrt{\frac{0.10 \times 0.90}{1000}} = \sqrt{0.00009} \approx \mathbf{0.00949}$
    * `treatment`: $\text{SE}_B = \sqrt{\frac{0.13 \times 0.87}{1000}} = \sqrt{0.0001131} \approx \mathbf{0.01063}$

---

#### Step 3: Side-by-Side Comparison (`CROSS JOIN` + Z-Score)

```sql
FROM conversion_rates a
CROSS JOIN conversion_rates b
WHERE a.experiment_group = 'control' AND b.experiment_group = 'treatment';
```

* **How `CROSS JOIN` + `WHERE` Pivots 2 Rows Into 1 Comparison Row**:
  * `conversion_rates` has 2 rows, so `a CROSS JOIN b` produces $2 \times 2 = 4$ combinations: `(control, control)`, `(control, treatment)`, `(treatment, control)`, `(treatment, treatment)`.
  * `WHERE a.experiment_group = 'control' AND b.experiment_group = 'treatment'` keeps **only `(control, treatment)`**, putting `rate_a` and `rate_b` on the same row.
  * *(Why this generalizes well)*: If your experiment has multiple variants (`'control'`, `'treatment_v1'`, `'treatment_v2'`), filtering `WHERE a.experiment_group = 'control' AND b.experiment_group <> 'control'` automatically compares every test variant against control!
* **Calculating Lift & Z-Score**:
  * **`absolute_difference`**: $0.13 - 0.10 = \mathbf{0.03}$ *(+3.0 percentage points)*.
  * **`percent_difference` (Relative Lift)**: $\frac{0.03}{0.10} \times 100 = \mathbf{30.0\%}$ *(Always report both! Stakeholders confuse "+3 percentage points" with "+30% relative increase" constantly).*
  * **Combined Standard Error**: By statistical variance addition ($\text{Var}(B - A) = \text{Var}(B) + \text{Var}(A) = \text{SE}_B^2 + \text{SE}_A^2$):
    $$\text{SE}_{\text{diff}} = \sqrt{0.00949^2 + 0.01063^2} = \sqrt{0.00009 + 0.0001131} \approx \mathbf{0.01425}$$
  * **`z_score`**:
    $$Z = \frac{0.13 - 0.10}{0.01425} \approx \mathbf{+2.105}$$
  * **Decision**: Since $|2.105| \ge 1.96$, the `+30%` relative lift is **statistically significant at 95% confidence** ($p \approx 0.035 < 0.05$).

---

### CRITICAL Bugs & Statistical Traps in the Example Query

If you paste the example query directly into PostgreSQL, MySQL, SQL Server, Oracle, or BigQuery, **it will fail or crash** due to three subtle SQL bugs:

#### 1. Same-Level `SELECT` Alias Bug (`conversion_rate` Inside `SQRT`)
* Look at `conversion_rates`: it defines `AS conversion_rate` and immediately uses `conversion_rate` inside `SQRT(...)` on the very next line!
* In standard SQL (**PostgreSQL, MySQL, SQL Server, Oracle, SQLite, BigQuery**), all expressions in a `SELECT` list evaluate in parallel—meaning **a column alias cannot be referenced by another expression in the same `SELECT`**! It throws `column "conversion_rate" does not exist`. *(Only a few engines like Snowflake and DuckDB support lateral alias reuse).*
* **Fix**: Compute `conversion_rate` in `experiment_metrics` (or inline `(1.0 * conversions / users)` inside `SQRT`).

#### 2. Integer Division Crash (`conversions / users`)
* Both `COUNT(...)` and `SUM(1/0)` return **integers**.
* In **PostgreSQL, SQL Server, and SQLite**, `100 / 1000` evaluates via integer division to **`0`**!
* That turns `conversion_rate` into `0`, `standard_error` into `0`, and crashes the outer query with **`Division by zero`** when computing `percent_difference` and `z_score`!
* **Fix**: Multiply by `1.0 *` (or `CAST(... AS FLOAT)`) before dividing, and wrap denominators in `NULLIF(..., 0)`.

#### 3. Unit-of-Analysis Mismatch (`COUNT(DISTINCT user_id)` vs. `SUM(CASE ...)`)
* Using `COUNT(DISTINCT user_id)` implies a user might appear **multiple times** in `ab_test_results` (e.g., multiple sessions or repeat purchases).
* If a single user has **2 rows** with `converted = 1`, `COUNT(DISTINCT)` counts **1 user**, while `SUM(CASE ...)` counts **2 conversions**!
* That can push `conversion_rate > 1.0`, making `(1 - conversion_rate)` **negative**, which causes **`SQRT(negative)` to crash the entire query!**
* **Fix**: Use **`COUNT(DISTINCT CASE WHEN converted = 1 THEN user_id END)`** so both numerator and denominator strictly count **unique users**.

#### 4. Experiment Integrity & Statistical Nuances
* **Sample Ratio Mismatch (SRM)**: Before trusting any Z-score, check if `users` in `control` vs. `treatment` matches your intended split (e.g., 50/50). If `control` has `10,000` users and `treatment` has `8,200`, your randomization or logging is broken!
* **Crossover Users**: Check that no `user_id` appears in *both* `'control'` and `'treatment'` (`COUNT(DISTINCT experiment_group) > 1`), which contaminates independence.
* **Unpooled vs. Pooled Standard Error**: Notice `SQRT(SE_a^2 + SE_b^2)` uses the **unpooled** SE (standard for confidence intervals). Strict two-proportion Z-tests under $H_0: p_A = p_B$ often use the **pooled** proportion $p_{\text{pool}} = \frac{c_A + c_B}{n_A + n_B}$ with $\text{SE}_{\text{pool}} = \sqrt{p_{\text{pool}}(1 - p_{\text{pool}})\left(\frac{1}{n_A} + \frac{1}{n_B}\right)}$. For normal sample sizes, both give nearly identical Z-scores (`2.105` vs. `2.103` in our trace).

---

### Production-Ready, Bug-Free Version

Here is the corrected query fixing the lateral alias error, integer division, unit-of-analysis mismatch, and zero-division guards—ready to run cleanly in PostgreSQL, MySQL, SQL Server, BigQuery, Snowflake, and DuckDB:

```sql
WITH experiment_metrics AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT user_id) AS users,
        COUNT(DISTINCT CASE WHEN converted = 1 THEN user_id END) AS conversions,
        1.0 * COUNT(DISTINCT CASE WHEN converted = 1 THEN user_id END)
            / NULLIF(COUNT(DISTINCT user_id), 0) AS conversion_rate
    FROM ab_test_results
    GROUP BY experiment_group
),

conversion_rates AS (
    SELECT
        experiment_group,
        users,
        conversions,
        conversion_rate,
        SQRT((conversion_rate * (1.0 - conversion_rate)) / NULLIF(users, 0)) AS standard_error
    FROM experiment_metrics
)

SELECT
    a.experiment_group AS group_a,
    b.experiment_group AS group_b,
    a.users AS users_a,
    b.users AS users_b,
    a.conversion_rate AS rate_a,
    b.conversion_rate AS rate_b,
    (b.conversion_rate - a.conversion_rate) AS absolute_difference,
    100.0 * (b.conversion_rate - a.conversion_rate)
        / NULLIF(a.conversion_rate, 0) AS percent_difference,
    (b.conversion_rate - a.conversion_rate)
        / NULLIF(SQRT(POWER(a.standard_error, 2) + POWER(b.standard_error, 2)), 0) AS z_score
FROM conversion_rates a
CROSS JOIN conversion_rates b
WHERE a.experiment_group = 'control'
  AND b.experiment_group = 'treatment';
```
