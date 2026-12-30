### High-Level Intuition: Grid Discretization vs. Direct Interval Checking

* **Two Ways to Solve Scheduling in SQL**:
  1. **Direct Interval Check (`NOT EXISTS` + Overlap Math)**: When you already know the exact requested meeting time (`14:00` to `16:00`), simply check whether any confirmed booking overlaps `[14:00, 16:00)`.
  2. **Time-Slot Grid Discretization (Shown Here)**: Chop the day into fixed 30-minute tiles (`generate_series`), `CROSS JOIN` every room against every tile, mark which tiles are blocked, and look for **4 consecutive free tiles** (`4 × 30 min = 2 hours`).
* **When the Grid Approach Shines (vs. When It's Overkill)**:
  * For a **single known time (`14:00`–`16:00`)**, building an all-day grid is overkill.
  * Where the grid pattern *truly* shines is **UI calendar rendering** and **slot discovery**: *"Show me EVERY open 2-hour window across all rooms today."*

---

### Deep-Dive Execution Trace

Suppose `rooms` has **3 rooms**, and we want a **2-hour meeting starting at `14:00` (`14:00–16:00`)** for **8 people**:
* **`R1` (`Focus Pod`, `capacity = 4`)**: Completely free all day.
* **`R2` (`Boardroom`, `capacity = 12`)**: Has a 30-min confirmed booking **`15:00` – `15:30`**.
* **`R3` (`Studio`, `capacity = 10`)**: Has confirmed bookings **`13:00` – `14:00`** and **`16:00` – `17:00`** (back-to-back on both sides of our 2–4 PM window!).

#### Step 1: `time_slots` CTE (`generate_series(0, 20)`)
* Generates 30-minute intervals:
  * `n = 0`: `08:00` – `08:30`
  * `n = 12`: `14:00` – `14:30`
  * ...
  * `n = 19`: `17:30` – `18:00`
  * `n = 20`: **`18:00` – `18:30`** *(Watch out—off-by-one bug! See below).*

#### Step 2: `room_availability` $\rightarrow$ `available_slots`
* Evaluates `(b.start_time, b.end_time) OVERLAPS (ts.slot_start, ts.slot_end)` for every `(room, slot)`:
  * **Back-to-Back Safety on `R3`**: PostgreSQL's `OVERLAPS` treats standard intervals (`start < end`) as half-open at boundaries, so `(13:00, 14:00) OVERLAPS (14:00, 14:30)` evaluates to **`FALSE`**—back-to-back meetings at `14:00` do **not** collide!
  * **Status Across the 4 Target Slots (`14:00, 14:30, 15:00, 15:30`)**:
    * `R1`: All 4 free (`4` rows in `available_slots`).
    * `R2`: `15:00` is booked (`is_booked = true`) $\rightarrow$ only **`3`** rows (`14:00, 14:30, 15:30`) survive into `available_slots`.
    * `R3`: All 4 free (`4` rows in `available_slots`).

#### Step 3: Outer Query Filtering (`slot_start = 14:00` + `HAVING COUNT(*) = 4` + `capacity >= 8`)
* `R1`: Has `4` slots, **dropped** by `capacity >= 8` (`4 < 8`).
* `R2`: Has `capacity = 12 >= 8` and `14:00` is free, **dropped** by `HAVING COUNT(*) = 4` (`3 != 4`).
* **`R3`**: Passes `slot_start = 14:00`, `COUNT(*) = 4`, and `capacity = 10 >= 8` $\rightarrow$ **Returned!**

---

### Five Subtle Bugs, Performance Traps & Missing Pieces

#### 1. Off-by-One Slot Boundary (`generate_series(0, 20)` Includes `18:00–18:30`!)
* `08:00 + 20 * 30 minutes = 18:00`, meaning `n = 20` creates the slot **`18:00–18:30`** (extending past 6:00 PM!).
* For `8:00 AM` to `6:00 PM`, use **`generate_series(0, 19)`** (`20` slots total).

#### 2. `OVERLAPS` Is Non-Indexable & Non-Portable (Plus `0`-Duration Edge Case)
* **`OVERLAPS` disables B-tree and GiST indexes** in PostgreSQL—forcing a scan of `bookings` for every `(room, slot)` pair! It also doesn't exist in MySQL, SQL Server, SQLite, BigQuery, or Snowflake.
* **Fix**: Replace `(b.start_time, b.end_time) OVERLAPS (ts.slot_start, ts.slot_end)` with the universal, indexable **half-open overlap law**:
  `b.start_time < ts.slot_end AND b.end_time > ts.slot_start`.

#### 3. Huge Overkill for Fixed-Time Queries (`14:00–16:00`)
* Notice the outer query hardcodes `slot_start = '14:00'` and `14:00..15:30`, meaning **17 of the 21 generated slots (`08:00–13:30`, `16:00–18:30`) were computed and thrown away**!
* **When you know the exact requested time**, skip `generate_series`, `CROSS JOIN`, and `GROUP BY` completely:
  ```sql
  -- 20x faster for checking a specific [14:00, 16:00) window!
  SELECT r.room_id, r.room_name, r.capacity
  FROM rooms r
  WHERE r.capacity >= 8
    AND NOT EXISTS (
        SELECT 1
        FROM bookings b
        WHERE b.room_id = r.room_id
          AND b.status = 'confirmed'
          AND b.start_time < TIMESTAMP '2023-06-15 16:00:00'
          AND b.end_time   > TIMESTAMP '2023-06-15 14:00:00'
    )
  ORDER BY r.capacity ASC;
  ```

#### 4. Missing Database-Level Double-Booking Protection (`EXCLUDE USING gist`)
* Checking availability with a `SELECT` **cannot prevent two concurrent users from double-booking `R3`** at the exact same millisecond!
* In PostgreSQL, enforce non-overlapping bookings **at the database constraint level** using `btree_gist`:
  ```sql
  CREATE EXTENSION IF NOT EXISTS btree_gist;

  ALTER TABLE bookings
  ADD CONSTRAINT no_double_booking
  EXCLUDE USING gist (
      room_id WITH =,
      tsrange(start_time, end_time) WITH && -- Half-open [start, end)
  )
  WHERE (status = 'confirmed');
  ```
  If two requests race for `R3` at `14:00`, the second `INSERT` is physically rejected with a constraint violation!

#### 5. Completing Step 4: Handling Recurring Meetings
* Your Decomposition Strategy lists *"4. Handle recurring patterns"*, which isn't in the SQL yet.
* If `recurring_bookings` stores `(room_id, start_time, duration_minutes, interval_days, repeat_until)`, expand active occurrences for the target day inside a CTE (`generate_series`) and `UNION ALL` them into `all_bookings` *before* checking overlaps!

---

### Upgraded Pattern: Finding *All* Available 2-Hour Windows Today (Sliding Frame + Recurring Rules)

When you genuinely want the grid pattern to discover **every open 2-hour block across the day**, replace the `IN (SELECT ... GROUP BY)` subquery with a **4-row forward sliding window (`ROWS BETWEEN CURRENT ROW AND 3 FOLLOWING`)**:

```sql
WITH time_slots AS (
    SELECT
        TIMESTAMP '2023-06-15 08:00:00' + (n * INTERVAL '30 minutes') AS slot_start,
        TIMESTAMP '2023-06-15 08:00:00' + ((n + 1) * INTERVAL '30 minutes') AS slot_end
    FROM generate_series(0, 19) AS n -- Exact 08:00 to 18:00 (20 slots)
),
all_confirmed_bookings AS (
    -- Single bookings
    SELECT room_id, start_time, end_time
    FROM bookings
    WHERE status = 'confirmed'
      AND start_time < TIMESTAMP '2023-06-15 18:00:00'
      AND end_time   > TIMESTAMP '2023-06-15 08:00:00'

    UNION ALL

    -- Step 4: Expanded weekly recurring bookings matching today's weekday
    SELECT
        rb.room_id,
        DATE '2023-06-15' + rb.start_time_of_day AS start_time,
        DATE '2023-06-15' + rb.start_time_of_day + rb.duration AS end_time
    FROM recurring_bookings rb
    WHERE rb.status = 'confirmed'
      AND EXTRACT(ISODOW FROM DATE '2023-06-15') = rb.day_of_week
      AND DATE '2023-06-15' BETWEEN rb.effective_from AND COALESCE(rb.effective_to, DATE '9999-12-31')
),
slot_grid AS (
    SELECT
        r.room_id,
        r.room_name,
        r.capacity,
        ts.slot_start,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM all_confirmed_bookings b
                WHERE b.room_id = r.room_id
                  AND b.start_time < ts.slot_end
                  AND b.end_time   > ts.slot_start
            ) THEN 0
            ELSE 1
        END AS is_free
    FROM rooms r
    CROSS JOIN time_slots ts
    WHERE r.capacity >= 8
),
windowed AS (
    SELECT
        room_id,
        room_name,
        capacity,
        slot_start AS window_start,
        slot_start + INTERVAL '2 hours' AS window_end,
        -- Count how many of [current + next 3] slots are free (automatically drops <4 at 16:30+!)
        SUM(is_free) OVER (
            PARTITION BY room_id
            ORDER BY slot_start
            ROWS BETWEEN CURRENT ROW AND 3 FOLLOWING
        ) AS consecutive_free_slots
    FROM slot_grid
)
SELECT room_id, room_name, capacity, window_start, window_end
FROM windowed
WHERE consecutive_free_slots = 4
ORDER BY window_start, capacity;
```
