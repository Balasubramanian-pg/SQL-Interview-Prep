# Part 1: Understanding the Question

### 1. The Scenario
Imagine a tournament where players are divided into different **groups** (`group_id`). Players play 1-on-1 matches against each other, and both players earn points in every match. Your task is to find the **winner of each group**.

### 2. The Tables
You are given two tables:

* **`players`**
  * `player_id`: Unique ID of each player.
  * `group_id`: The group the player belongs to.
* **`matches`**
  * `match_id`: Unique ID of each match.
  * `first_player`: `player_id` of the first participant.
  * `second_player`: `player_id` of the second participant.
  * `first_score`: Points scored by `first_player`.
  * `second_score`: Points scored by `second_player`.

### 3. The Rules
1. **Total Points Decide the Winner (Not Match Wins):**
   A player's ranking is based on the **sum of all points** they scored across all matches—even in matches they lost.
2. **Players Appear in Two Different Columns:**
   A player might be `first_player` in Match 1 and `second_player` in Match 2. You must gather their points from *both* columns.
3. **One Winner Per Group:**
   You are finding the top player within each `group_id`, not one overall winner for the entire tournament.
4. **Tie-Breaker Rule:**
   If two or more players in the same group have the exact same highest total score, the player with the **lowest `player_id`** wins.

---

# Part 2: The SQL Solution

```sql
WITH player_scores AS (
    -- Step 1: Unpivot scores from both player columns into a single list
    SELECT first_player AS player_id, first_score AS score FROM matches
    UNION ALL
    SELECT second_player AS player_id, second_score AS score FROM matches
),
player_totals AS (
    -- Step 2: Attach group_id and sum each player's total points
    SELECT
        p.group_id,
        ps.player_id,
        SUM(ps.score) AS total_score
    FROM player_scores ps
    INNER JOIN players p ON ps.player_id = p.player_id
    GROUP BY p.group_id, ps.player_id
),
group_rankings AS (
    -- Step 3: Rank players within each group (highest score, then lowest ID)
    SELECT
        group_id,
        player_id,
        total_score,
        RANK() OVER(
            PARTITION BY group_id 
            ORDER BY total_score DESC, player_id ASC
        ) AS rank_in_group
    FROM player_totals
)
-- Step 4: Keep only the #1 ranked player per group
SELECT
    group_id,
    player_id AS winner_id,
    total_score
FROM group_rankings
WHERE rank_in_group = 1
ORDER BY group_id;
```

---

# Part 3: Step-by-Step Explanation of the Answer

Because the `matches` table stores two players per row, you can't immediately run a `SUM()` or `GROUP BY`. The query solves this cleanly in 4 stages using CTEs (Common Table Expressions):

### Step 1: `player_scores` CTE (Unpivoting the Data)
```sql
SELECT first_player AS player_id, first_score AS score FROM matches
UNION ALL
SELECT second_player AS player_id, second_score AS score FROM matches
```
* **What it does:** Each row in `matches` is split into **two rows**—one for `first_player` and one for `second_player`—putting all player IDs into one column (`player_id`) and all their points into one column (`score`).
* **Why `UNION ALL` instead of `UNION`?**  
  `UNION` automatically removes duplicate rows. If a player scored `2` points as `first_player` in one match and `2` points as `second_player` in another match, `UNION` would see two identical `(player_id, 2)` rows and delete one! `UNION ALL` keeps every single match record intact.

---

### Step 2: `player_totals` CTE (Joining & Aggregating)
```sql
SELECT
    p.group_id,
    ps.player_id,
    SUM(ps.score) AS total_score
FROM player_scores ps
INNER JOIN players p ON ps.player_id = p.player_id
GROUP BY p.group_id, ps.player_id
```
* **What it does:** 
  1. Joins `player_scores` with `players` on `player_id` so we know which `group_id` each player belongs to.
  2. Groups by `p.group_id` and `ps.player_id` and runs `SUM(ps.score)` to get each player's total points across the entire tournament.
* **Result at this stage:** One row per player, showing `(group_id, player_id, total_score)`.

---

### Step 3: `group_rankings` CTE (Ranking & Tie-Breaking)
```sql
RANK() OVER(
    PARTITION BY group_id 
    ORDER BY total_score DESC, player_id ASC
) AS rank_in_group
```
* **What it does:** Assigns a rank (`1, 2, 3...`) to every player inside their own group.
* **How the window function works:**
  * `PARTITION BY group_id`: Restarts the ranking from `1` for every separate group.
  * `ORDER BY total_score DESC`: Puts the highest total score at the top (`rank = 1`).
  * `, player_id ASC`: **The tie-breaker.** If two players have the exact same `total_score`, SQL looks at `player_id` in ascending order, giving the smaller ID `rank = 1` and the larger ID `rank = 2`.
* **Note:** Because `player_id` is unique, there can never be a true tie after applying both sorting conditions. So `RANK()`, `DENSE_RANK()`, and `ROW_NUMBER()` all produce the exact same result here.

---

### Step 4: Final `SELECT` (Filtering the Winners)
```sql
SELECT
    group_id,
    player_id AS winner_id,
    total_score
FROM group_rankings
WHERE rank_in_group = 1
ORDER BY group_id;
```
* **What it does:** Filters out everyone except the top player (`rank_in_group = 1`) in each group, renames `player_id` to `winner_id`, and sorts the output cleanly by `group_id`.

---

# Part 4: Understanding the Expected Output

| group_id | winner_id | total_score |
| :--- | :--- | :--- |
| 1 | 15 | 5 |
| 2 | 35 | 1 |
| 3 | 40 | 5 |

* **Group 1:** Player `15` accumulated `5` total points, beating everyone else in Group 1.
* **Group 2:** Player `35` tied at `1` point with another player in Group 2 (with a higher ID, such as `50`). Because of `player_id ASC`, Player `35` got `rank_in_group = 1` and won the tie-breaker.
* **Group 3:** Player `40` had the highest total score in Group 3 with `5` points.

---

# Part 5: Bonus Edge Case (Good to Know for Interviews!)

What if a player is listed in the `players` table, **never played any match**, and everyone else in their group scored `0` points (or nobody in that group played any match)?

* In the query above, `player_scores` comes from `matches` and uses an `INNER JOIN` to `players`. A player with 0 matches won't appear in `matches`, so they'd be ignored.
* **How to handle that edge case:** Start from `players` and use a `LEFT JOIN` to `player_scores` with `COALESCE(SUM(ps.score), 0)` in Step 2:
  ```sql
  SELECT
      p.group_id,
      p.player_id,
      COALESCE(SUM(ps.score), 0) AS total_score
  FROM players p
  LEFT JOIN player_scores ps ON p.player_id = ps.player_id
  GROUP BY p.group_id, p.player_id
  ```
  That ensures even players with 0 matches are included with `0` points!
