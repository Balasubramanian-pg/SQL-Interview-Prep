Building on your overview of SCD Type 2, there are **four critical bugs hidden inside the provided SQL**—one that corrupts every updated customer at runtime, one syntax error, and two subtle temporal boundary traps.

Let's examine each bug, quickly contrast SCD Types 1–3, and then trace the **bulletproof, production-standard SCD Type 2 implementation**.

---

### Quick Context: Choosing the Right SCD Type (Decomposition Step 1)

| Type | Strategy | History Kept? | Best Used For |
| :--- | :--- | :--- | :--- |
| **Type 1** | Overwrite old values via `UPDATE` | ❌ None | Fixing typos (`'Nw York'` $\rightarrow$ `'New York'`) or non-historical attributes (email, phone). |
| **Type 2** | Expire old row + `INSERT` new versioned row | ✅ **Full timeline** | Attributes affecting historical metrics (`address`, `sales_territory`, `plan_tier`, `product_price`). |
| **Type 3** | Add a `previous_address` column on the same row | ⚠️ Last 1 change only | Simple "Before vs. After" comparisons (e.g., recent reorganization). |

---

### Four Critical Bugs Hidden in the Provided SQL

#### 1. Fatal Logic Bug: `INSERT` Runs *Before* `UPDATE` (Self-Expiration!)
Look closely at the order of the two write statements:
1. First, `INSERT` adds the **new** row for `customer_id = 123` with **`is_current = true`**.
2. Immediately afterward, `UPDATE ... WHERE customer_id = ... AND is_current = true` sets `is_current = false`!
* **What happens**: Because the brand-new row *already* has `is_current = true`, **`UPDATE` expires BOTH the old row AND the newly inserted row!** Every updated customer ends up with **zero active (`is_current = true`) rows**!
* **Fix**: Always **`UPDATE` (expire) the old row FIRST**, and **`INSERT` the new row SECOND**.

#### 2. Invalid `NEW.` Reference in `UPDATE` & Unconditional Duplicate Inserts
* **`NEW.customer_id` Syntax Error**: `INSERT ... SELECT ... FROM new_customer_data NEW` aliases `NEW` only for that `INSERT` statement. The standalone `UPDATE` below it has no `FROM new_customer_data NEW` clause, so `WHERE customer_id = NEW.customer_id` crashes with `"missing FROM-clause entry for table new"`.
* **Missing Change Detection**: Running `INSERT ... FROM new_customer_data` blindly inserts a brand-new duplicate row even for customers whose address **did not change**, bloating the dimension table on every ETL run! You must check **`IS DISTINCT FROM`** first.

#### 3. The `- INTERVAL '1 second'` Gap & `BETWEEN` Overlap Trap!
* Look at:
  * Write: `valid_to = CURRENT_TIMESTAMP - INTERVAL '1 second'`
  * Read: `'2023-06-15' BETWEEN valid_from AND COALESCE(valid_to, '9999-12-31')`
* **Two temporal disasters happen here**:
  1. **The 1-Second Black Hole**: If the old row ends at `11:59:59` and the new row starts at `12:00:00`, any order placed at `11:59:59.400` falls between `valid_to` and `valid_from`, matching **0 rows**! (And calling `CURRENT_TIMESTAMP` separately in `INSERT` and `UPDATE` introduces millisecond drift too).
  2. **The `BETWEEN` Double-Count**: If you set `valid_to = valid_from` (`12:00:00`) to close the gap, **`BETWEEN` (inclusive on both ends!)** matches **BOTH** the old row AND the new row at `12:00:00`, double-counting orders!
* **Gold-Standard Fix — Half-Open Intervals `[valid_from, valid_to)`**:
  * Set `old.valid_to` to the **exact same timestamp** as `new.valid_from` (zero `- 1 second` subtraction!).
  * Always query with **`>=` and `<`** (never `BETWEEN`):
    `WHERE ts >= valid_from AND (ts < valid_to OR valid_to IS NULL)`.

#### 4. The `'2023-06-15'` Midnight Boundary Bug in the Read Query
* `'2023-06-15'` implicitly casts to **`2023-06-15 00:00:00`** (midnight at the start of the day).
* If Customer `123` first signed up at **`2023-06-15 10:30:00`**, checking `2023-06-15 00:00:00 >= 2023-06-15 10:30:00` returns **`FALSE`**, missing the customer completely! Always pass the actual event timestamp (or end-of-day `'2023-06-15 23:59:59.999999'` / `< '2023-06-16'`) for point-in-time lookups.

---

### Production-Standard SCD Type 2 Implementation (With Trace)

Suppose at **`2026-06-01 09:00:00`**, `customer_dimensions` holds `customer_id = 123` in **Austin, TX** (`sk = 1`) and `456` in **Chicago, IL** (`sk = 2`). Now `new_customer_data` arrives with:
* `123`: Moved to **Seattle, WA** *(Changed!)*
* `456`: Still **Chicago, IL** *(Unchanged!)*
* `789`: New customer in **Boston, MA** *(Brand new!)*

#### Clean Atomic Write Pattern (`UPDATE` First, Then `INSERT` Inside One Transaction)

```sql
BEGIN;

-- Step 1: Expire ONLY existing current rows whose attributes actually changed
-- (Capture one consistent timestamp, e.g. TRANSACTION_TIMESTAMP() / NOW() in Postgres)
UPDATE customer_dimensions d
SET
    valid_to   = TRANSACTION_TIMESTAMP(),
    is_current = false
FROM new_customer_data n
WHERE d.customer_id = n.customer_id
  AND d.is_current = true
  AND (d.address, d.city, d.state, d.postal_code)
      IS DISTINCT FROM
      (n.address, n.city, n.state, n.postal_code);

-- Step 2: Insert rows for BOTH newly expired customers AND brand-new customers
-- (Unchanged customers still have is_current = true, so NOT EXISTS skips them!)
INSERT INTO customer_dimensions (
    customer_id, address, city, state, postal_code,
    valid_from, valid_to, is_current
)
SELECT
    n.customer_id, n.address, n.city, n.state, n.postal_code,
    TRANSACTION_TIMESTAMP(), NULL, true
FROM new_customer_data n
WHERE NOT EXISTS (
    SELECT 1
    FROM customer_dimensions d
    WHERE d.customer_id = n.customer_id
      AND d.is_current = true
);

COMMIT;
```

*(Note: In PostgreSQL, `TRANSACTION_TIMESTAMP()` / `NOW()` returns the exact same timestamp for the entire transaction, guaranteeing `old.valid_to = new.valid_from` to the microsecond! In SQL Server, declare `DECLARE @ts DATETIME2 = SYSDATETIME();` and use `UPDATE d ... FROM customer_dimensions d JOIN new_customer_data n ...`).*

#### Resulting `customer_dimensions` Table State

| `customer_sk` *(PK)* | `customer_id` | `city, state` | `valid_from` | `valid_to` | `is_current` |
| :---: | :---: | :--- | :--- | :--- | :---: |
| `1` | `123` | `Austin, TX` | `2025-01-01 00:00:00` | **`2026-06-01 09:00:00`** | `false` |
| `2` | `456` | `Chicago, IL` | `2025-03-10 12:00:00` | `NULL` | `true` |
| **`3`** | **`123`** | **`Seattle, WA`** | **`2026-06-01 09:00:00`** | **`NULL`** | **`true`** |
| **`4`** | **`789`** | **`Boston, MA`** | **`2026-06-01 09:00:00`** | **`NULL`** | **`true`** |

*Notice `456` didn't generate a duplicate row, `123` has seamless zero-gap boundaries, and `customer_sk` serves as the unique primary key!*

---

### Read Strategy & Essential Schema Guardrails

* **1. Point-in-Time Analytical Join (Orders $\rightarrow$ Customer State at Order Time)**:
  ```sql
  SELECT
      o.order_id,
      o.order_date,
      d.city,
      d.state,
      o.amount
  FROM orders o
  JOIN customer_dimensions d
    ON o.customer_id = d.customer_id
   AND o.order_date >= d.valid_from
   AND (o.order_date < d.valid_to OR d.valid_to IS NULL);
  ```
  * An order placed at `2026-06-01 08:59:59` maps strictly to **Austin (`sk=1`)**.
  * An order placed at the exact cutover `2026-06-01 09:00:00` fails `< valid_to` on Austin and maps strictly to **Seattle (`sk=3`)**—zero gaps, zero duplicates!

* **2. Guarding Integrity With a Partial Unique Index**:
  * Add a constraint ensuring a customer can **never** accidentally have two `is_current = true` rows (PostgreSQL / SQLite / SQL Server):
    ```sql
    CREATE UNIQUE INDEX uq_customer_dim_current
    ON customer_dimensions (customer_id)
    WHERE is_current = true;
    ```
  * Plus an index on `(customer_id, valid_from, valid_to)` so historical range joins remain fast even as the table grows to millions of versions.
