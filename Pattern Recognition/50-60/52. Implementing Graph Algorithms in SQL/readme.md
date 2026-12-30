### High-Level Intuition: Graphs Inside Relational Tables

* **Modeling Graphs in SQL**:
  * A directed weighted graph is modeled with two tables: `nodes(node_id, ...)` and `edges(from_node, to_node, weight)`.
  * Unlike trees (where every node has 1 parent and no loops), graphs have **multiple paths** to the same node and **cycles** (`A -> B -> C -> A`).
* **The Three Essential Ingredients of SQL Graph Traversal**:
  1. **Recursive Expansion (`WITH RECURSIVE`)**: Walks outward hop-by-hop (`JOIN edges e ON ps.node = e.from_node`).
  2. **Visited Path Array (`ARRAY[start_node]`)**: Remembers every node visited along the current branch so `e.to_node <> ALL(ps.path)` blocks infinite cycles.
  3. **Accumulated Cost (`ps.distance + e.weight`)**: Sums edge weights along each candidate path, allowing `ORDER BY distance LIMIT 1` at the end to pick the shortest weighted route (not just the fewest hops!).

---

### CRITICAL Code Review: Why the Provided Query Fails in PostgreSQL

Before tracing the graph, note that **the provided query will immediately fail to parse/execute** in PostgreSQL (and SQL Server, MySQL, and Oracle) due to one strict SQL rule—plus two subtle logical issues:

1. **Fatal Syntax Error: Recursive Self-Reference Inside a Subquery**
   * Look at the pruning `WHERE` clause:
     ```sql
     AND ps.distance + e.weight <= (
         SELECT COALESCE(MIN(distance), FLOAT 'infinity')
         FROM path_search -- ❌ ILLEGAL!
         WHERE node = ...
     )
     ```
   * PostgreSQL (along with the ANSI SQL standard) enforces strict grammar rules on recursive CTEs: **the recursive CTE name (`path_search`) may appear only ONCE in the recursive member, directly in `FROM`/`JOIN`, and NEVER inside a subquery or aggregate (`MIN`)**.
   * Running this throws: **`ERROR: recursive reference to query "path_search" must not appear within a subquery`**.
   * *Why doesn't cross-branch pruning work here anyway?* During hop $k$, `path_search` inside the recursive member **only holds the rows from hop $k-1$ (the working table)**, *not* all paths discovered in hops $1 \dots k-2$—so a subquery couldn't see an earlier best distance even if syntax allowed it.

2. **Expanding Past the Destination (`ps.node <> ps.end_node`)**:
   * Once a branch reaches destination `25`, there is no reason to keep exploring outgoing edges *out of* `25` (`25 -> 30 -> ...`, assuming positive weights). Adding `ps.node <> ps.end_node` halts finished branches early.

3. **Duplicate Hardcoded Parameters (`25`)**:
   * `params` in the anchor defines `end_node = 25`, yet the rest of the query re-hardcodes `(SELECT 25 AS end_node) p` twice instead of passing `end_node` down through `path_search` (or defining `params` in a top-level non-recursive CTE).

---

### Fixed Working SQL & Concrete Graph Trace

Here is the **valid, runnable PostgreSQL query** (using a top-level `params` CTE, early destination stop, cycle guard, and a safety hop cap):

```sql
WITH RECURSIVE params AS (
    SELECT 10 AS start_node, 25 AS end_node, 10 AS max_hops
),
path_search AS (
    -- Anchor: start at node 10
    SELECT
        p.start_node AS node,
        0 AS distance,
        ARRAY[p.start_node] AS path,
        p.end_node,
        p.max_hops
    FROM params p

    UNION ALL

    -- Recursive: expand outward while avoiding cycles, finished paths, and runaway depth
    SELECT
        e.to_node,
        ps.distance + e.weight,
        ps.path || e.to_node,
        ps.end_node,
        ps.max_hops
    FROM path_search ps
    JOIN edges e ON ps.node = e.from_node
    WHERE ps.node <> ps.end_node                  -- Stop expanding once target is reached!
      AND e.to_node <> ALL(ps.path)               -- Cycle guard (assumes non-null node IDs)
      AND array_length(ps.path, 1) <= ps.max_hops -- Safety circuit breaker
)
SELECT
    distance,
    path,
    array_length(path, 1) - 1 AS num_hops
FROM path_search
WHERE node = (SELECT end_node FROM params)
ORDER BY distance ASC, num_hops ASC
LIMIT 1;
```

#### Step-by-Step Trace on a 5-Node Weighted Graph

Suppose `edges` contains:
* `(10 -> 15, weight=4)`, `(10 -> 20, weight=10)`
* `(15 -> 20, weight=2)`, `(15 -> 25, weight=9)`
* `(20 -> 25, weight=3)`, **`(20 -> 10, weight=1)`** *(cycle!)*, **`(25 -> 30, weight=5)`** *(beyond target)*

| Hop | Working Table Input | Candidate Edge | Outcome | New State `(node, distance, path)` |
| :---: | :--- | :--- | :--- | :--- |
| **0** | *(Anchor)* | — | Seed | `(10, 0, [10])` |
| **1** | `(10, 0, [10])` | `10 -> 15 (4)` | ✅ Explore | `(15, 4, [10, 15])` |
| **1** | `(10, 0, [10])` | `10 -> 20 (10)` | ✅ Explore | `(20, 10, [10, 20])` |
| **2** | `(15, 4, [10,15])` | `15 -> 20 (2)` | ✅ Explore | `(20, 6, [10, 15, 20])` |
| **2** | `(15, 4, [10,15])` | `15 -> 25 (9)` | 🎯 **Reached 25!** | `(25, 13, [10, 15, 25])` |
| **2** | `(20, 10, [10,20])` | `20 -> 25 (3)` | 🎯 **Reached 25!** | `(25, 13, [10, 20, 25])` |
| **2** | `(20, 10, [10,20])` | `20 -> 10 (1)` | ⛔ **Cycle blocked!** (`10 = ANY([10,20])`) | *(dropped)* |
| **3** | `(20, 6, [10,15,20])` | `20 -> 25 (3)` | 🎯 **Better path found!** | **`(25, 9, [10, 15, 20, 25])`** |
| **3** | `(25, 13, ...)` | `25 -> 30 (5)` | 🛑 **Stopped** (`ps.node = end_node`) | *(dropped)* |
| **4** | `(25, 9, ...)` | `25 -> 30 (5)` | 🛑 **Stopped** (`ps.node = end_node`) | *(Working table empty $\rightarrow$ Done!)* |

* **Final `ORDER BY distance ASC LIMIT 1` Output**:
  * `distance` = **`9`** | `path` = **`[10, 15, 20, 25]`** | `num_hops` = **`3`**
  * *(Notice how the 3-hop route `10 -> 15 -> 20 -> 25` (`4+2+3 = 9`) beats both 2-hop routes (`13`), proving why weighted shortest path must keep exploring until hop limits or all simple paths finish!)*

---

### Scaling Traps & Production Graph Alternatives

* **1. The Exponential / Factorial Path Explosion ($O(V!)$)**:
  * Because `WITH RECURSIVE` cannot share a global `best_distance[node]` table across parallel branches, a graph with 100 interconnected nodes can generate **millions of valid simple paths** before terminating—crashing memory or timing out!
  * **Always** enforce `max_hops` on general graphs, and add an index on `edges(from_node, to_node, weight)` so each hop avoids full table scans.

* **2. Negative Edge Weights & `NULL` Traps**:
  * If `edges` allows negative weights, `ps.node <> ps.end_node` could stop early if visiting a negative edge after `25` reduced cost (though simple graphs rarely have negative cycles).
  * If `e.to_node` can ever be `NULL`, `NULL <> ALL(ps.path)` returns `UNKNOWN`—always ensure `from_node` and `to_node` are `NOT NULL`.

* **3. PostgreSQL 14+ Native `CYCLE` Clause**:
  * Instead of maintaining `ARRAY[...]` manually for cycle detection, PostgreSQL 14+ supports ANSI `CYCLE node SET is_cycle USING path_col` directly on `WITH RECURSIVE` (though keeping `ARRAY[node]` is still super convenient when you also want the path array in the output!).

* **4. When to Leave Pure Recursive SQL Behind**:
  * **Unweighted Shortest Path (Fewest Hops)**: Keep `max_hops` small, or use a procedural PL/pgSQL **Breadth-First Search** keeping a visited `SET`/temp table so each node is visited **once** ($O(V + E)$ instead of $O(V!)$).
  * **Large Weighted Graphs (True Dijkstra / A\*)**: In PostgreSQL, install **`pgRouting`** (`pgr_dijkstra(...)`), run Dijkstra inside a lightweight PL/pgSQL function with a temp table, or offload massive multi-million-edge traversals to a dedicated graph engine (Neo4j, Memgraph, or SQL/PGQ extensions like DuckPGQ).
