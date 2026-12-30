### High-Level Intuition: Discretizing Time Series Into Symbolic Sequences

* **Why Convert Prices Into `'UP'`, `'DOWN'`, `'FLAT'`?**
  * Raw stock prices (`$100.25`, `$95.80`, `$105.10`) vary continuously, making direct pattern rules hard to write.
  * By comparing each row against its predecessor via `LAG(price)` and discretizing the change into symbolic states (`'UP'`, `'DOWN'`, `'FLAT'`), a complex numeric chart turns into a clean **sequence of symbols**—letting you scan for shapes like reversals (`DOWN, UP, DOWN`), double-tops, or consecutive winning streaks.
* **The Core Pipeline**:
  1. **Encode Transitions**: Map consecutive price deltas to state labels (`price_movements`).
  2. **Align Sliding History**: Pull prior states onto the current row via `LAG(movement, k)` (`movement_patterns`).
  3. **Match Sequence Criteria**: Filter rows where the trailing window matches the target pattern.

---

### CRITICAL Code Review: 3 Major Bugs Hidden in the Provided SQL

Before tracing the data, look closely at the `EXISTS` block in the outer query—it contains a **sneaky logic bug that makes the query check only 3 days instead of 5 (and break completely over weekends!)**:

#### 1. The `EXISTS` Subqueries Re-Check `prev_1` and `prev_2` (Never Checking Day `-3` or `-4`!)
Look at the date bounds inside the nested `EXISTS` when evaluating **`Dec 10`** (assuming daily trading):
* The outer `WHERE` already checked:
  * `prev_2` (`Dec 08`) = `'DOWN'`
  * `prev_1` (`Dec 09`) = `'UP'`
  * `movement` (`Dec 10`) = `'DOWN'`
* Now look at **`mp2`**:
  `mp2.price_date < 'Dec 10' AND mp2.price_date > 'Dec 10' - INTERVAL '2 days'` (`'Dec 08'`)
  * The **only** date strictly between `Dec 08` and `Dec 10` is **`Dec 09` (`prev_1`)**! So `mp2.movement = 'UP'` just re-verified `prev_1`!
* Now look at **`mp3`**:
  `mp3.price_date < 'Dec 09' AND mp3.price_date > 'Dec 09' - INTERVAL '2 days'` (`'Dec 07'`)
  * The **only** date strictly between `Dec 07` and `Dec 09` is **`Dec 08` (`prev_2`)**! So `mp3.movement = 'DOWN'` just re-verified `prev_2`!
* **Result**: Days `t-3` (`Dec 07`) and `t-4` (`Dec 06`) were **never checked at all**—the query actually matched any 3-day `(DOWN, UP, DOWN)` sequence!
* **Weekend Crash**: Worse, if `Dec 08` fell on a **Monday** (market closed Sat `Dec 06` & Sun `Dec 07`), `mp3` looks strictly between `Dec 05` and `Dec 07`, finds **0 trading days**, and misses valid patterns every Monday/Tuesday!

#### 2. Day 1 Falsely Labeled `'FLAT'` (`prev_price IS NULL`)
* On each stock's very first date, `LAG(price)` returns **`NULL`**.
* `price > NULL` is `UNKNOWN`, `price < NULL` is `UNKNOWN`, so the `CASE` falls into **`ELSE 'FLAT'`**, pretending the stock had zero movement on Day 1!

#### 3. $O(N^3)$ Nested Correlated `EXISTS` & Redundant `LAG` Calls
* Calculating `LAG(price)` 3 times in `price_movements` (when `prev_price` isn't even used) and nesting two correlated `EXISTS` subqueries forces slow repeated lookups—when **`LAG(movement, 3)` and `LAG(movement, 4)`** solve the entire 5-day check in **one single linear window pass**!

---

### Fixed, Single-Pass SQL & Concrete Trace (Weekend-Safe!)

Replacing the buggy `EXISTS` blocks with `LAG(movement, 1..4)` fixes the 5-day window, eliminates $O(N^3)$ subqueries, and works seamlessly across weekends and market holidays:

```sql
WITH price_deltas AS (
    SELECT
        stock_id,
        price_date,
        price,
        LAG(price) OVER (PARTITION BY stock_id ORDER BY price_date) AS prev_price
    FROM stock_prices
),
price_movements AS (
    SELECT
        stock_id,
        price_date,
        price,
        CASE
            WHEN prev_price IS NULL  THEN NULL    -- Fix #2: Don't label Day 1 as 'FLAT'!
            WHEN price > prev_price  THEN 'UP'
            WHEN price < prev_price  THEN 'DOWN'
            ELSE 'FLAT'
        END AS movement
    FROM price_deltas
),
movement_patterns AS (
    SELECT
        stock_id,
        price_date,
        movement,
        LAG(movement, 1) OVER w AS prev_1,
        LAG(movement, 2) OVER w AS prev_2,
        LAG(movement, 3) OVER w AS prev_3,
        LAG(movement, 4) OVER w AS prev_4
    FROM price_movements
    WINDOW w AS (PARTITION BY stock_id ORDER BY price_date)
)
-- Exact 5-trading-day sequence: (DOWN, UP, DOWN, UP, DOWN)
SELECT
    stock_id,
    price_date AS pattern_end_date
FROM movement_patterns
WHERE prev_4   = 'DOWN'
  AND prev_3   = 'UP'
  AND prev_2   = 'DOWN'
  AND prev_1   = 'UP'
  AND movement = 'DOWN';
```

#### Step-by-Step Trace Across a Weekend (Real Dec 2026 Trading Days)

| `price_date` | Day | `price` | `prev_price` | `movement` | `(prev_4, prev_3, prev_2, prev_1, curr)` | Match? |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| `2026-12-01` | Tue | `$100` | `NULL` | `NULL` | `(NULL, NULL, NULL, NULL, NULL)` | No |
| `2026-12-02` | Wed | `$95` | `$100` | **`DOWN`** | `(NULL, NULL, NULL, NULL, D)` | No |
| `2026-12-03` | Thu | `$105` | `$95` | **`UP`** | `(NULL, NULL, NULL, D, U)` | No |
| `2026-12-04` | Fri | `$98` | `$105` | **`DOWN`** | `(NULL, NULL, D, U, D)` | No |
| *(Dec 05–06)* | *Wknd* | — | — | *(Market closed)* | — | — |
| `2026-12-07` | Mon | `$112` | `$98` | **`UP`** | `(NULL, D, U, D, U)` | No |
| **`2026-12-08`** | Tue | `$104` | `$112` | **`DOWN`** | **`(D, U, D, U, D)`** | **YES!** 🎯 |

*(Whereas the original `EXISTS` query failed on `Dec 08` because `mp3` looked between `Dec 05` and `Dec 07` during the closed weekend!)*

---

### Advanced Extensions: True Multi-Day Swings & `MATCH_RECOGNIZE`

* **1. Quantitative Nuance — Single-Day Ticks vs. Multi-Day "Head and Shoulders"**:
  * In real trading, a "Head and Shoulders" doesn't happen in 5 single-day zigzags—each `'UP'` or `'DOWN'` leg spans **multiple consecutive days** (e.g., 4 `UP` days, 3 `DOWN` days, 6 `UP` days...), and the middle peak ("Head") must exceed both side peaks ("Shoulders").
  * **How to Do Multi-Day Swings in Standard SQL**: First collapse consecutive identical `movement` rows into **swing legs** using our **Islands (`LAG` + `SUM`)** pattern (`MIN(price)`, `MAX(price)`, `start_date`, `end_date`), and *then* run `LAG(..., 1..4)` over those swing legs—adding `AND head_peak > left_shoulder_peak AND head_peak > right_shoulder_peak`!

* **2. Native Pattern Matching (`MATCH_RECOGNIZE` — Oracle, Snowflake, Trino, DuckDB)**:
  * Modern analytical engines support the **SQL:2016 `MATCH_RECOGNIZE`** clause, which turns arbitrary-length regex-like sequence matching into clean declarative SQL:
    ```sql
    SELECT *
    FROM stock_prices
    MATCH_RECOGNIZE (
        PARTITION BY stock_id
        ORDER BY price_date
        MEASURES
            FIRST(A.price_date) AS pattern_start,
            LAST(E.price_date)  AS pattern_end,
            MAX(B.price)        AS left_shoulder,
            MAX(C2.price)       AS head,
            MAX(D.price)        AS right_shoulder
        PATTERN (A+ B+ C1+ C2+ D+ E+) -- Variable-length multi-day legs!
        DEFINE
            A  AS A.price  < PREV(A.price),
            B  AS B.price  > PREV(B.price),
            C1 AS C1.price < PREV(C1.price),
            C2 AS C2.price > PREV(C2.price),
            D  AS D.price  < PREV(D.price),
            E  AS E.price  > PREV(E.price)
        -- (Plus constraints comparing MAX(C2.price) > MAX(B.price) in MEASURES/WHERE)
    );
    ```
  * *(PostgreSQL and MySQL don't natively support `MATCH_RECOGNIZE` yet, so combining **Islands + `LAG`** remains the go-to portable approach there).*

* **3. Completing Step 4 (Aggregating Matched Patterns)**:
  * Once matched, wrap in an outer query to measure pattern frequency and profitability—for example, joining forward `LEAD(price, 5)` to ask: *"Out of all `142` detected reversals, what % yielded a positive 5-day return?"*
