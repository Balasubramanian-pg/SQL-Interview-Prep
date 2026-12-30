### High-Level Intuition: Schema-Agnostic Field-Level Auditing

* **Why Use `row_to_json` + `json_each_text` Inside a Trigger?**
  * Hardcoding `IF OLD.email IS DISTINCT FROM NEW.email THEN INSERT ...` for 25 columns creates fragile boilerplate—and whenever someone runs `ALTER TABLE customers ADD COLUMN ...`, they forget to update the trigger, leaving the new column unaudited!
  * Converting `OLD` and `NEW` rows dynamically via `row_to_json()` + `json_each_text()` unpivots *every* column into `(key, value)` pairs at runtime—making the audit trigger **automatically adapt to future schema changes**.
* **Why `AFTER` Triggers Inside the Transaction?**
  * Because `customer_audit_trigger` runs **`AFTER INSERT OR UPDATE OR DELETE`** inside the exact same ACID transaction:
    * If the customer `UPDATE` rolls back, the audit row rolls back too (no phantom audit entries).
    * If the audit insert fails, the customer change fails too (no silent unaudited edits).

---

### CRITICAL Code Review: 2 Runtime Bugs That Crash the Provided Trigger

Before deploying this trigger, note that **every `INSERT`, `UPDATE`, and `DELETE` on `customers` will currently crash** due to two column/operator errors in the `json_each_text` calls:

1. **Bug #1 (`INSERT` and `DELETE` Branches): Wrong Column Names From `json_each_text()`**
   * `json_each_text(json)` returns columns strictly named **`(key, value)`**—*not* `(column_name, column_value)`!
   * Because no column alias `AS t(column_name, column_value)` was provided, any `INSERT` or `DELETE` immediately throws **`ERROR: column "column_name" does not exist`** and aborts the user's transaction!

2. **Bug #2 (`UPDATE` Branch): Applying `->>` to a Table Alias (`old_value->>key`)**
   * Look at the subquery in `UPDATE`:
     `FROM json_each_text(row_to_json(OLD)) old_value ...`
   * Here `old_value` is a **row/record alias** with columns `(key, value)`—*not* a `JSON` object! Writing `old_value->>key` throws **`ERROR: operator does not exist: record ->> text`**.
   * It should simply reference **`old_value.value`** and **`new_value.value`** (and since `OLD` and `NEW` come from the same table, a plain `JOIN` or `FULL OUTER JOIN` on `key` works cleanly).

---

### Fixed Production Trigger & Step-by-Step Execution Trace

Here is the **working, bug-free** trigger function (upgraded to `BIGSERIAL` and `to_jsonb`, plus app-user context fallback):

```sql
CREATE TABLE customer_audit (
    audit_id    BIGSERIAL PRIMARY KEY, -- BIGINT prevents 2.1B overflow on EAV rows!
    customer_id INT NOT NULL,
    field_name  VARCHAR(100) NOT NULL,
    old_value   TEXT,
    new_value   TEXT,
    change_type VARCHAR(10) NOT NULL,  -- INSERT, UPDATE, DELETE
    changed_by  VARCHAR(100) NOT NULL,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_customer_audit_lookup ON customer_audit (customer_id, changed_at DESC);

CREATE OR REPLACE FUNCTION audit_customer_changes()
RETURNS TRIGGER
SECURITY DEFINER -- Runs with owner privileges so app_user can't tamper with audit table!
SET search_path = public, pg_temp
AS $$
DECLARE
    v_actor TEXT := COALESCE(
        NULLIF(current_setting('app.actor_id', true), ''),
        current_user
    );
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO customer_audit (customer_id, field_name, old_value, new_value, change_type, changed_by)
        SELECT
            NEW.customer_id,
            t.key,
            NULL,
            t.value,
            'INSERT',
            v_actor
        FROM jsonb_each_text(to_jsonb(NEW)) AS t(key, value);

    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO customer_audit (customer_id, field_name, old_value, new_value, change_type, changed_by)
        SELECT
            NEW.customer_id,
            COALESCE(o.key, n.key),
            o.value,
            n.value,
            'UPDATE',
            v_actor
        FROM jsonb_each_text(to_jsonb(OLD)) AS o(key, value)
        FULL OUTER JOIN jsonb_each_text(to_jsonb(NEW)) AS n(key, value)
            ON o.key = n.key
        WHERE o.value IS DISTINCT FROM n.value;

    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO customer_audit (customer_id, field_name, old_value, new_value, change_type, changed_by)
        SELECT
            OLD.customer_id,
            t.key,
            t.value,
            NULL,
            'DELETE',
            v_actor
        FROM jsonb_each_text(to_jsonb(OLD)) AS t(key, value);
    END IF;

    RETURN NULL; -- Safe ONLY because this is an AFTER trigger!
END;
$$ LANGUAGE plpgsql;
```

#### Concrete Execution Trace on `customers (customer_id, name, email, city)`

1. **`INSERT INTO customers VALUES (101, 'Alice', 'a@x.com', 'NYC')`**:
   * `TG_OP = 'INSERT'`. `jsonb_each_text(to_jsonb(NEW))` unpivots `NEW` into 4 rows.
   * Writes **4 rows** into `customer_audit`:
     * `(101, 'customer_id', NULL, '101', 'INSERT', ...)`
     * `(101, 'name', NULL, 'Alice', 'INSERT', ...)`
     * `(101, 'email', NULL, 'a@x.com', 'INSERT', ...)`
     * `(101, 'city', NULL, 'NYC', 'INSERT', ...)`

2. **`UPDATE customers SET city = 'LA' WHERE customer_id = 101`**:
   * `TG_OP = 'UPDATE'`. `o` and `n` join on `key`.
   * `WHERE o.value IS DISTINCT FROM n.value` discards `customer_id`, `name`, and `email` (where old == new, **even if both are `NULL`**!).
   * Writes **only 1 row** into `customer_audit`:
     * `(101, 'city', 'NYC', 'LA', 'UPDATE', ...)`
   * *(Bonus)*: If an app runs a no-op `UPDATE customers SET city = 'NYC' WHERE customer_id = 101`, `0` audit rows are written!

3. **`DELETE FROM customers WHERE customer_id = 101`**:
   * `TG_OP = 'DELETE'`. Captures all 4 final values (`new_value = NULL`) before the row vanishes so the deleted record can be fully inspected or restored.

---

### Production Architecture, Security & Design Gotchas

* **1. The `current_user` Attribution Blind Spot**:
  * In web apps using a shared DB pool (`app_service`), `current_user` logs **`'app_service'`** for every single change—you lose *which* human user clicked "Edit"!
  * **Fix**: Have your backend set `SELECT set_config('app.actor_id', $user_id, true)` per transaction, and read `NULLIF(current_setting('app.actor_id', true), '')` with a fallback to `current_user`.

* **2. Tamper-Proofing & The `TRUNCATE` Bypass**:
  * Never let `app_service` hold `UPDATE` or `DELETE` privileges on `customer_audit`! Using **`SECURITY DEFINER`** lets the trigger write to `customer_audit` while revoking direct `INSERT/UPDATE/DELETE` from the application role.
  * Also remember: row triggers (`FOR EACH ROW`) **do NOT fire on `TRUNCATE customers;`**! Revoke `TRUNCATE` from non-admin roles or attach an `AFTER TRUNCATE` statement-level trigger.

* **3. Row-Per-Field (`EAV`) vs. `JSONB` Snapshot Audit Tables**:
  * **EAV (`field_name, old_value, new_value`)**: Great for column-level queries (`WHERE field_name = 'email'`), **but** multiplies table size by $K$ columns on `INSERT`/`DELETE` (burning `SERIAL` IDs fast—hence `BIGSERIAL`!) and converts numbers/dates into `TEXT`.
  * **Alternative (`old_row JSONB, new_row JSONB, changed_fields TEXT[]`)**: Writes **1 audit row per statement-row** ($10\times$ less storage on wide tables), preserves original JSON types, and lets you index `USING GIN (changed_fields)` for fast `WHERE 'email' = ANY(changed_fields)` lookups.

* **4. Triggers vs. Log-Based Capture (CDC — Step 2 Trade-Off)**:
  * **Triggers**: Synchronous, atomic, captures `app.actor_id`, easy to set up—**but** adds write latency to every OLTP transaction and bloats database storage.
  * **Log-Based CDC (e.g., Debezium reading PostgreSQL WAL / MySQL Binlog)**: Zero OLTP write overhead and scales to massive throughput—**but** runs asynchronously and cannot read session variables like `app.actor_id` unless stored directly as a column (`updated_by`) on `customers`.

---

### Completing Step 4: Queries to Analyze Change History

* **1. View Full Audit Timeline for a Customer**:
  ```sql
  SELECT changed_at, changed_by, change_type, field_name, old_value, new_value
  FROM customer_audit
  WHERE customer_id = 101
  ORDER BY changed_at DESC, audit_id DESC;
  ```

* **2. Security Anomaly Detection (Flagging Mass Edits or Deletions)**:
  ```sql
  SELECT
      changed_by,
      change_type,
      COUNT(DISTINCT customer_id) AS affected_customers,
      MIN(changed_at) AS first_action,
      MAX(changed_at) AS last_action
  FROM customer_audit
  WHERE changed_at >= NOW() - INTERVAL '1 hour'
    AND change_type IN ('UPDATE', 'DELETE')
  GROUP BY changed_by, change_type
  HAVING COUNT(DISTINCT customer_id) > 100
  ORDER BY affected_customers DESC;
  ```
