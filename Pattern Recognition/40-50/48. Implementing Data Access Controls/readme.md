Building on your overview of Views vs. native Row-Level Security (RLS), let's go under the hood into **five notorious multi-tenant RLS bypasses and performance traps** (that silently leak data or tank latency in real PostgreSQL deployments), and also fill in **Column-Level Security** and **Auditing** from your decomposition strategy.

---

### Five Silent RLS Bypasses & Production Pitfalls

#### 1. The Table-Owner Bypass (`ENABLE` vs. `FORCE ROW LEVEL SECURITY`)
* Look at `ALTER TABLE customers ENABLE ROW LEVEL SECURITY;`.
* **Dangerous PostgreSQL Default**: Superusers, roles with `BYPASSRLS`, **and the table owner** silently skip all RLS policies by default!
* If your web application connects with the same database user that ran your schema migrations (the table owner), **`ENABLE ROW LEVEL SECURITY` does nothing—every tenant sees every other tenant's data!**
* **Fix**:
  1. Connect your app using a dedicated non-owner role created with `NOBYPASSRLS`.
  2. Always run **`ALTER TABLE customers FORCE ROW LEVEL SECURITY;`** so even the table owner is bound by the policy.

#### 2. Views Silently Bypass RLS Without `security_invoker = true`
* Notice your example defines *both* `CREATE VIEW secure_customer_data` and an RLS policy on `customers`.
* By default in PostgreSQL, views execute under the privileges of the **view owner** (not the caller). If an admin/migration role owns `secure_customer_data`, any non-admin role querying that view **bypasses `customers`'s RLS policies completely**!
* **Fix (PostgreSQL 15+)**: Always attach `WITH (security_invoker = true)` to views over RLS tables so RLS evaluates against the actual caller:
  ```sql
  CREATE VIEW secure_customer_data
  WITH (security_invoker = true, security_barrier = true) AS
  SELECT customer_id, tenant_id, customer_name FROM customers;
  ```
  *(Adding `security_barrier = true` prevents clever attackers from smuggling `WHERE 1 / (customer_id - 42) = 0` to leak hidden rows via error messages before the policy runs!)*

#### 3. Connection Pooling Leaks (`SET` vs. `SET LOCAL`) & Empty-String Crashes
* In modern apps using connection pools (PgBouncer, Prisma, SQLAlchemy), `CURRENT_USER_ID()` typically reads a session variable via `current_setting('app.user_id', true)`.
* **Two classic pooled-connection bugs**:
  1. **Cross-Tenant Bleed**: If Request A runs `SET app.user_id = '42'` (session-level) and returns the connection to the pool, Request B inherits `'42'`! Always set tenant/user context **inside a transaction** with **`SELECT set_config('app.user_id', $1, true)`** (or `SET LOCAL`, which clears automatically on `COMMIT`/`ROLLBACK`).
  2. **The `''::int` Crash**: When a pooled connection resets a variable, `current_setting('app.user_id', true)` often returns an **empty string `''`** instead of `NULL`, causing `::int` to crash with `invalid input syntax for type integer: ""`! Always wrap with **`NULLIF(current_setting('app.user_id', true), '')::int`**.

#### 4. `FOR SELECT` Doesn't Protect Writes—And `WITH CHECK` Matters!
* Your policy only specifies `FOR SELECT`. With RLS enabled and no `INSERT`/`UPDATE`/`DELETE` policies, writes fail; conversely, if you widen to `FOR ALL`, remember:
  * **`USING (...)`** filters which **existing** rows are visible to `SELECT`, `UPDATE`, and `DELETE`.
  * **`WITH CHECK (...)`** validates **newly written** values on `INSERT` and `UPDATE`—preventing Tenant A from running `INSERT INTO customers (tenant_id, ...) VALUES (999, ...)` to plant data inside Tenant B! *(If `WITH CHECK` is omitted on `FOR ALL`, PostgreSQL mirrors `USING` automatically, though writing it explicitly makes intent clear).*

#### 5. The `InitPlan` Subquery Trick & The `LEAKPROOF` Index Trap
* **Per-Row Function Overhead**: If `CURRENT_USER_ID()` is a `PL/pgSQL` function (or `SECURITY DEFINER` function) called directly inside `USING`, PostgreSQL may execute the function **once per row** instead of once per query! Wrapping the lookup in a scalar sub-select **`(SELECT NULLIF(current_setting('app.user_id', true), '')::int)`** forces the planner to cache it once per statement as an **`InitPlan`**.
* **`LEAKPROOF` Index Blocking**: For security, PostgreSQL enforces the RLS policy **before** evaluating non-leakproof user filters like `LIKE` or full-text `@@`—which can occasionally prevent `LIKE`/`GIN` indexes from being used alongside RLS unless accounted for. Always index `(tenant_id)` (and composite keys like `(tenant_id, created_at)`).

---

### Implementing Column-Level Security & Auditing (Steps 1–4 Complete)

Since your example covered row-level isolation, here are the two standard SQL patterns for **Column-Level Security** (e.g., hiding or masking `ssn` / `email`):

* **1. Native Column-Level `GRANT` (Strict Access Denial)**:
  * Works in PostgreSQL, MySQL, and SQL Server without needing views—any query referencing `ssn` (including `SELECT *`) fails with a permission error for `app_support`:
    ```sql
    REVOKE SELECT ON customers FROM app_support;
    GRANT SELECT (customer_id, tenant_id, customer_name, city) ON customers TO app_support;
    ```

* **2. Conditional Masking via Secure View (Partial Redaction)**:
  * When support staff still need `SELECT *` to work—but must see masked PII—combine `security_invoker` with a role check:
    ```sql
    CREATE VIEW customers_masked
    WITH (security_invoker = true, security_barrier = true) AS
    SELECT
        customer_id,
        tenant_id,
        customer_name,
        CASE
            WHEN pg_has_role(current_user, 'compliance_admin', 'MEMBER') THEN ssn
            ELSE '***-**-' || RIGHT(ssn, 4)
        END AS ssn
    FROM customers;
    ```
    *(SQL Server also provides native Dynamic Data Masking: `ALTER TABLE customers ALTER COLUMN ssn ADD MASKED WITH (FUNCTION = 'partial(0,"***-**-",4)');`).*

* **3. Hardened Multi-Tenant RLS Policy + Audit Hook (Step 4)**:
  ```sql
  -- Harden table and connect app as a NOBYPASSRLS non-owner role
  ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
  ALTER TABLE customers FORCE ROW LEVEL SECURITY;

  -- Index for fast policy evaluation
  CREATE INDEX idx_tenant_access_user ON tenant_access (user_id, tenant_id);
  CREATE INDEX idx_customers_tenant   ON customers (tenant_id);

  -- Enforce isolation on reads AND writes with InitPlan caching
  CREATE POLICY tenant_isolation ON customers
  FOR ALL
  TO app_user
  USING (
      tenant_id IN (
          SELECT ta.tenant_id
          FROM tenant_access ta
          WHERE ta.user_id = (SELECT NULLIF(current_setting('app.user_id', true), '')::int)
      )
  )
  WITH CHECK (
      tenant_id IN (
          SELECT ta.tenant_id
          FROM tenant_access ta
          WHERE ta.user_id = (SELECT NULLIF(current_setting('app.user_id', true), '')::int)
      )
  );
  ```
  * **Auditing (Step 4)**: Note that PostgreSQL does not log blocked RLS attempts natively as errors (blocked `SELECT`s simply return 0 rows, while blocked writes throw a policy violation error). Combine RLS with **`pgaudit`** (`SET pgaudit.log = 'read, write'`) or `log_statement` + application request IDs to trace who queried what.
  * **One Final Multi-Tenant Gotcha**: Foreign keys and `UNIQUE` constraints **ignore RLS**—always include `tenant_id` inside composite `UNIQUE (tenant_id, email)` constraints so Tenant A cannot probe whether an email already exists in Tenant B!
