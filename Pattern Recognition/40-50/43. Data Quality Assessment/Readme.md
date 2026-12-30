Building on your data quality overview, let's trace **exact numbers through the query**—because doing so exposes a **sneaky `WHERE`-clause bug in the `duplication` CTE that silently hides real duplicates**, plus a **`3x` table-scan inefficiency** and **division-by-zero risks**.

---

### Deep-Dive Execution Trace (Exposing the Hidden `duplication` Bug)

Suppose our `customers` table has **4 rows** with realistic quality issues:

| `id` | `email` | `phone` | `address` | `postal_code` | Actual Quality Issues |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `C1` | `'alice@x.com'` | `'1111111111'` | `'1 Main'` | `'10001'` | Clean |
| `C2` | `'alice@x.com'` | **`NULL`** | `'2 Oak'` | `'10002'` | **Duplicate email**, Missing phone |
| `C3` | `'bad_email'` | `'2222222222'` | **`NULL`** | `'10003'` | Invalid email, Missing address |
| `C4` | **`NULL`** | `'2222222222'` | `'4 Pine'` | `'ABCDE'` | Missing email, **Duplicate phone**, Invalid postal |

Let's watch what each CTE computes:

#### 1. `completeness` CTE
* `total_records` = `4`
* `missing_email` = `1` (`C4`) $\rightarrow$ **`25.0%`**
* `missing_phone` = `1` (`C2`) $\rightarrow$ **`25.0%`**
* `missing_address` = `1` (`C3`) $\rightarrow$ **`25.0%`**

#### 2. `format_validity` CTE
* Notice why `NULL` doesn't get counted as invalid: `NULL NOT LIKE '%@%.%'` evaluates to `UNKNOWN`, so `CASE` falls into `ELSE 0`.
* `invalid_email_format` = `1` (`C3`: `'bad_email'`) $\rightarrow$ `1 * 100.0 / (4 - 1) =` **`33.33%`** *(out of 3 existing emails)*
* `invalid_phone_format` = `0` (`C1, C3, C4` are 10 digits; `C2` is `NULL`) $\rightarrow$ **`0.0%`**
* `invalid_postal_format` = `1` (`C4`: `'ABCDE'`) *(Calculated here, though omitted in the outer `SELECT`!)*

#### 3. `duplication` CTE — **WHERE THE BUG HAPPENS!**
Look closely at the `WHERE` filter in `duplication`:
```sql
WHERE email IS NOT NULL AND phone IS NOT NULL
```
* Because it requires **BOTH** `email` AND `phone` to be non-`NULL` on the same row:
  * **`C2` is dropped** (because `phone` is `NULL`)!
  * **`C4` is dropped** (because `email` is `NULL`)!
* Only `C1` and `C3` survive into `duplication`:
  * `COUNT(*) - COUNT(DISTINCT email)` = `2 - 2 =` **`0` (`0%`)** ❌ *(Completely missed `C2 == C1`!)*
  * `COUNT(*) - COUNT(DISTINCT phone)` = `2 - 2 =` **`0` (`0%`)** ❌ *(Completely missed `C4 == C3`!)*
* Even worse, if `duplication` *had* found duplicates, dividing by `(c.total_records - c.missing_email)` uses the count of **all** non-null emails as the denominator, mismatched against a smaller `AND phone IS NOT NULL` numerator!

---

### Four Technical Bugs & Dialect Traps in the Provided SQL

#### 1. Cross-Column `WHERE` Bug in `duplication` (And the Clean Fix!)
* Why did the query use `WHERE email IS NOT NULL AND phone IS NOT NULL`? Because `COUNT(*) - COUNT(DISTINCT email)` would count `NULL`s in `COUNT(*)` if `NULL`s weren't filtered.
* **The Clean SQL Trick**: Replace `COUNT(*)` with **`COUNT(email)`** (and **`COUNT(phone)`**)!
  * `COUNT(email)` automatically counts **only non-`NULL` emails** (`3`), and `COUNT(DISTINCT email)` counts **unique non-`NULL` emails** (`2`).
  * `COUNT(email) - COUNT(DISTINCT email)` = `3 - 2 =` **`1` duplicate** (`33.33%`)!
  * `COUNT(phone) - COUNT(DISTINCT phone)` = `3 - 2 =` **`1` duplicate** (`33.33%`)!
  * No `WHERE` filter needed—each column evaluates independently!

#### 2. Three Full Table Scans (`3x` I/O)
* Because `completeness`, `format_validity`, and `duplication` each run `FROM customers`, the database scans `customers` **3 separate times** and `CROSS JOIN`s them!
* Once you drop the `WHERE` inside `duplication`, **all three CTEs collapse into ONE single scan of `customers`** (cutting I/O by 67%)!

#### 3. Division-by-Zero Crashes (`NULLIF`) & Blank Strings (`''`)
* **Crash Trap**: If `customers` is empty (`total_records = 0`), or if 100% of records are missing an email (`total_records - missing_email = 0`), dividing without **`NULLIF(..., 0)`** crashes the query!
* **Empty String Trap**: Dirty CSV imports often insert `''` or `'   '` instead of `NULL`. `email IS NULL` reports `0%` missing, while `'' NOT LIKE '%@%.%'` misclassifies blank fields as *invalid formats*! Normalize with `NULLIF(TRIM(email), '')`.
* **Case Sensitivity on Duplicates**: In PostgreSQL, Oracle, and SQLite, `'Alice@x.com'` and `'alice@x.com'` count as **2 distinct emails** unless normalized with `LOWER(TRIM(email))`.

#### 4. `NOT REGEXP` Dialect Mismatch
* `NOT REGEXP` is **MySQL / SQLite** syntax. Other engines fail on it:
  * **PostgreSQL**: `email !~ '...'` (or `NOT (phone ~ '^[0-9]{10}$')`)
  * **BigQuery**: `NOT REGEXP_CONTAINS(phone, r'^[0-9]{10}$')`
  * **Oracle**: `NOT REGEXP_LIKE(phone, '^[0-9]{10}$')`
  * **SQL Server**: Lacks native regex (`NOT LIKE '[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'` for fixed-length digits).

---

### Single-Pass Production Rewrite (Completing Steps 3 & 4: Thresholds & Flagging)

Here is the unified **1-scan** version (PostgreSQL regex syntax) that fixes the `duplication` bug, catches empty strings/case duplicates, guards every division with `NULLIF`, and adds **threshold pass/fail flags** (Decomposition Steps 3 & 4):

```sql
WITH cleaned AS (
    SELECT
        NULLIF(TRIM(email), '')       AS email,
        NULLIF(TRIM(phone), '')       AS phone,
        NULLIF(TRIM(address), '')     AS address,
        NULLIF(TRIM(postal_code), '') AS postal_code
    FROM customers
),
metrics AS (
    SELECT
        COUNT(*) AS total_records,
        -- Completeness
        COUNT(*) - COUNT(email)   AS missing_email,
        COUNT(*) - COUNT(phone)   AS missing_phone,
        COUNT(*) - COUNT(address) AS missing_address,
        -- Format Validity (ignores NULLs cleanly)
        COUNT(CASE WHEN email !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' THEN 1 END) AS invalid_email,
        COUNT(CASE WHEN phone !~ '^[0-9]{10}$'                THEN 1 END) AS invalid_phone,
        COUNT(CASE WHEN postal_code !~ '^[0-9]{5}(-[0-9]{4})?$' THEN 1 END) AS invalid_postal,
        -- Uniqueness (independent per column—no cross-column WHERE drop!)
        COUNT(email) - COUNT(DISTINCT LOWER(email)) AS duplicate_emails,
        COUNT(phone) - COUNT(DISTINCT phone)        AS duplicate_phones,
        COUNT(email)       AS valid_present_emails,
        COUNT(phone)       AS valid_present_phones,
        COUNT(postal_code) AS valid_present_postals
    FROM cleaned
),
percentages AS (
    SELECT
        total_records,
        ROUND(100.0 * missing_email    / NULLIF(total_records, 0), 2)        AS pct_missing_email,
        ROUND(100.0 * missing_phone    / NULLIF(total_records, 0), 2)        AS pct_missing_phone,
        ROUND(100.0 * invalid_email    / NULLIF(valid_present_emails, 0), 2) AS pct_invalid_email,
        ROUND(100.0 * invalid_postal   / NULLIF(valid_present_postals, 0), 2) AS pct_invalid_postal,
        ROUND(100.0 * duplicate_emails / NULLIF(valid_present_emails, 0), 2) AS pct_duplicate_email,
        ROUND(100.0 * duplicate_phones / NULLIF(valid_present_phones, 0), 2) AS pct_duplicate_phone
    FROM metrics
)
SELECT
    *,
    -- Decomposition Steps 3 & 4: Thresholds & Automated Alert Flags
    CASE WHEN pct_missing_email   > 5.0 THEN 'FAIL' ELSE 'PASS' END AS email_completeness_status,
    CASE WHEN pct_invalid_email   > 1.0 THEN 'FAIL' ELSE 'PASS' END AS email_validity_status,
    CASE WHEN pct_duplicate_email > 0.5 THEN 'FAIL' ELSE 'PASS' END AS email_uniqueness_status
FROM percentages;
```

*(Notice also how `COUNT(*) - COUNT(email)` cleanly computes `missing_email` without even needing a `CASE` statement!)*
