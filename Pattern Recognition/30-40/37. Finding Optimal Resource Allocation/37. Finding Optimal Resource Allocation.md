### High-Level Intuition: Building a Cost Matrix & Greedily Picking Rank #1

* **What Problem Is This Pattern Solving?**
  * In supply chain and cloud resource allocation, you have **demand nodes** (regions needing inventory, jobs needing compute) and **supply nodes** (warehouses with limited stock, servers with limited CPU).
  * Every `(demand, supply)` pairing carries a different **efficiency cost** (`cost_per_unit`).
* **The Three-Stage Greedy Allocation Strategy**:
  1. **Aggregate Demand (`product_demand`)**: Collapse individual orders to total units needed per `(region, product)`.
  2. **Build the Cost Matrix (`CROSS JOIN` + Cost Function)**: Pair every demand need against every available warehouse and score each pairing's shipping cost.
  3. **Rank & Pick Winner (`ROW_NUMBER()` + `WHERE cost_rank = 1`)**: For each demand, pick the single cheapest warehouse (`cost_rank = 1`) and allocate up to the minimum of what's needed and what's available (`LEAST(demand, available_capacity)`).

---

### Deep-Dive Walkthrough of the Entire Flow

Suppose we have **2 regions** ordering Product `P1` and **3 warehouses** holding inventory:

* **`customer_orders`**:
  * `North`: two orders for `P1` (`60` + `40` = **`100`** units needed)
  * `South`: one order for `P1` (**`80`** units needed)
* **`warehouses`**:
  * `W1` (`North`): `available_capacity = 70`
  * `W2` (`South`): `available_capacity = 200`
  * `W3` (`West`): `available_capacity = 150`
* **`calculate_shipping_cost(warehouse_region, dest_region)`**:
  * Same region = `$2/unit`, West $\leftrightarrow$ North/South = `$5/unit`, North $\leftrightarrow$ South = `$6/unit`.

Let's trace all 4 CTEs and the final allocation.

---

#### Step 1 & 2: Preparing Demand (`product_demand`) and Supply (`warehouse_capacity`)

* `product_demand` collapses orders via `GROUP BY region_id, product_id`:
  * `(North, P1, demand = 100)`
  * `(South, P1, demand = 80)`
* `warehouse_capacity` passes through the 3 warehouses:
  * `(W1, North, 70)`, `(W2, South, 200)`, `(W3, West, 150)` *(Note: currently passes through all rows without filtering out empty warehouses—see Gotcha #1 below!)*.

---

#### Step 3: Generating the Full Cost Matrix (`shipping_costs` CTE)

```sql
FROM product_demand pd
CROSS JOIN warehouse_capacity w
```

* **Cartesian Pairing (`2 demands × 3 warehouses = 6 candidate routes`)**:
  * Every demand evaluates its shipping cost from every possible warehouse:

| `pd.region_id` | `pd.product_id` | `pd.demand` | `w.warehouse_id` | `w.available_capacity` | `cost_per_unit` |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `North` | `P1` | `100` | `W1` (`North`) | `70` | **`$2`** |
| `North` | `P1` | `100` | `W3` (`West`) | `150` | `$5` |
| `North` | `P1` | `100` | `W2` (`South`) | `200` | `$6` |
| `South` | `P1` | `80` | `W2` (`South`) | `200` | **`$2`** |
| `South` | `P1` | `80` | `W3` (`West`) | `150` | `$5` |
| `South` | `P1` | `80` | `W1` (`North`) | `70` | `$6` |

---

#### Step 4: Ranking & Capping Allocation (`ranked_options` $\rightarrow$ Final `SELECT`)

```sql
ROW_NUMBER() OVER (PARTITION BY product_id, region_id ORDER BY cost_per_unit) AS cost_rank
...
WHERE cost_rank = 1
```

* **Partitioning by Demand (`PARTITION BY product_id, region_id`)**:
  * Ranks the 3 candidate warehouses inside each `(product, region)` bucket from cheapest (`cost_rank = 1`) to most expensive (`3`).
* **Capping With `LEAST(demand, available_capacity)`**:
  * Prevents allocating `100` units from a warehouse that only holds `70`:

| `warehouse_id` | `region_id` | `product_id` | `demand` | `available_capacity` | `allocation_quantity` (`LEAST`) | `cost_per_unit` | `total_cost` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `W1` | `North` | `P1` | `100` | `70` | **`70`** | `$2` | `$140` |
| `W2` | `South` | `P1` | `80` | `200` | **`80`** | `$2` | `$160` |

* *(Notice carefully what just happened in `North`: `100` units were needed, `W1` only supplied `70`, and the remaining **`30` units were dropped** even though `W3` had 150 units sitting idle!)*

---

### Critical Algorithmic Limitations & Hidden Bugs in This Pattern

While this query is great as a **first-pass greedy heuristic** (or interview warm-up), relying on `WHERE cost_rank = 1` in production introduces **five major real-world pitfalls**:

#### 1. Zero-Capacity Warehouses Still Win `cost_rank = 1`!
* Suppose `W1` (`North`, `$2/unit`) is completely out of stock (`available_capacity = 0`).
* Because `warehouse_capacity` doesn't filter `WHERE available_capacity > 0`, `ROW_NUMBER()` still assigns `W1` **`cost_rank = 1`**, and `LEAST(100, 0)` allocates **`0` units** to `North` while ignoring `W3` (`150` units in stock)!
* **Fix**: Always add **`WHERE available_capacity > 0`** inside `warehouse_capacity`.

#### 2. Unmet Overflow Demand (`cost_rank = 2` Is Ignored!)
* As seen in our trace, when `North` needs `100` and `W1` only holds `70`, `WHERE cost_rank = 1` stops at `70` instead of spilling the remaining `30` units over to `W3` (`cost_rank = 2`). *(See the SQL Waterfall upgrade below to fix this!)*

#### 3. Shared Warehouse Oversubscription (The Multi-Demand Contention Bug!)
* **Biggest production flaw**: `ROW_NUMBER()` partitions independently by `(product_id, region_id)`—it does **not** track or decrement `W1`'s shared `available_capacity` across different regions or products!
* If `East` (`50` units of `P1`) and `North` (`60` units of `P2`) *also* happen to find `W1` (`available_capacity = 70`) as their cheapest warehouse, all three rows independently read `available_capacity = 70` and collectively allocate **`70 + 50 + 60 = 180` units from a warehouse that only has `70`!**
* **Why Pure SQL Struggles Here**: Globally optimal multi-source/multi-destination allocation is the **Linear Programming Transportation Problem**. In production systems, SQL builds the exact `(demand, capacity, cost_matrix)` tables above, and an LP/MIP solver (Python `SciPy`, `OR-Tools`, `PuLP`) computes the globally optimal allocation without oversubscribing shared capacity. *(For simple priority order, a recursive CTE can also decrement remaining capacity sequentially).*

#### 4. Performance Trap: Scalar UDF Inside `CROSS JOIN`
* Calling `calculate_shipping_cost(w.region_id, pd.region_id)` inside a `CROSS JOIN` executes a user-defined function for every `(demand × warehouse)` pair—which disables parallel execution and causes severe row-by-row overhead in SQL Server and PostgreSQL.
* **Fix**: Precompute a tiny `region_shipping_costs(origin_region, dest_region, cost_per_unit)` lookup table and `JOIN` on it instead!

#### 5. Tie-Breaking & Dialect Note on `LEAST()`
* **Deterministic Ties**: If two warehouses tie on `cost_per_unit`, add tie-breakers: `ORDER BY cost_per_unit ASC, available_capacity DESC, warehouse_id ASC`.
* **`LEAST()` Dialect Support**: Works in PostgreSQL, MySQL, Oracle, BigQuery, Snowflake, DuckDB, SQLite 3.39+, and **SQL Server 2022+** (on SQL Server 2019 or earlier, use `CASE WHEN demand < available_capacity THEN demand ELSE available_capacity END`).

---

### Upgrade: Multi-Warehouse "Waterfall" Spillover in Pure SQL

When a single region's demand exceeds the #1 warehouse's stock (fixing **Pitfall #2** above), replace `WHERE cost_rank = 1` with **cumulative capacity (`SUM() OVER`)** so remaining demand automatically spills to `W3`, `W2`, etc.:

```sql
WITH product_demand AS (
    SELECT region_id, product_id, SUM(quantity) AS demand
    FROM customer_orders
    GROUP BY region_id, product_id
),
warehouse_capacity AS (
    SELECT warehouse_id, region_id, available_capacity
    FROM warehouses
    WHERE available_capacity > 0 -- Fix #1: Exclude empty warehouses!
),
shipping_costs AS (
    SELECT
        w.warehouse_id, pd.region_id, pd.product_id, pd.demand, w.available_capacity,
        calculate_shipping_cost(w.region_id, pd.region_id) AS cost_per_unit
    FROM product_demand pd
    CROSS JOIN warehouse_capacity w
),
waterfall AS (
    SELECT
        *,
        SUM(available_capacity) OVER (
            PARTITION BY product_id, region_id
            ORDER BY cost_per_unit ASC, warehouse_id ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cum_capacity
    FROM shipping_costs
)
SELECT
    warehouse_id,
    region_id,
    product_id,
    GREATEST(0, LEAST(demand, cum_capacity) - (cum_capacity - available_capacity)) AS allocation_quantity,
    cost_per_unit
FROM waterfall
WHERE LEAST(demand, cum_capacity) - (cum_capacity - available_capacity) > 0
ORDER BY region_id, cost_per_unit;
```

* **Trace on `North` (`demand = 100`)**:
  * `W1` (`cap=70, cum=70, prev=0`): `LEAST(100, 70) - 0 =` **`70` units** (`$2/unit`)
  * `W3` (`cap=150, cum=220, prev=70`): `LEAST(100, 220) - 70 =` **`30` units** (`$5/unit`)
  * `W2` (`cap=200, cum=420, prev=220`): `LEAST(100, 420) - 220 = -120` $\rightarrow$ `0` *(dropped!)*
  * Total allocated = **`70 + 30 = 100` units** (100% of `North`'s demand fulfilled at minimum cost!).
