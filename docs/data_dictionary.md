# Data dictionary

Every number the product shows must trace back to one of these definitions.
If a metric is not defined here, it does not exist in the product, and the
agent must not invent it.

## Tables

| Table | Grain | Key | Built by |
|---|---|---|---|
| `player_match` | one player in one match, including unused substitutes | `(match_id, player_id)` | `scripts/build_player_match.py` |
| `player_season` | one player in one pool | `(player_id, pool)` | `scripts/build_player_season.py` |
| `ranking` | one eligible player in one pool and role | `(pool, role, player_id)` | `scripts/build_ranking.py` |

`player_match` is derived only from matches listed in `data/manifest.json`.
The 274 orphan files and the 1,673 matches outside the pools are never read.

## Scope columns

| Column | Type | Definition |
|---|---|---|
| `match_id` | int | StatsBomb match id from the manifest |
| `pool` | str | `men_club_2015_16` or `women_club_2023_24`; rankings never cross pools |
| `competition_id`, `season_id` | int | StatsBomb competition-season ids |
| `competition_name`, `season_name` | str | Human-readable competition-season |
| `match_date` | ISO date | From the match metadata |
| `data_version` | str | StatsBomb event-data version from the match metadata |
| `team_id`, `team_name` | int / str | The player's team in this match |
| `is_home` | bool | True when the player's team is the home team |
| `opponent_id`, `opponent_name` | int / str | The other team |
| `team_score`, `opponent_score` | int | Final score from the team's point of view |
| `player_id` | int | StatsBomb player id; the identity key, never the name |
| `player_name` | str | Name as recorded in the lineup; may contain data-entry noise |

## Time columns

| Column | Type | Definition |
|---|---|---|
| `seconds` | int | On-pitch seconds from lineup intervals |
| `minutes` | float | `seconds / 60`, rounded to two decimals |
| `started` | bool | True when a lineup interval has `start_reason == "Starting XI"` |
| `position_seconds` | JSON object | Seconds per StatsBomb `position_id`, merged so overlapping intervals count once |

Minutes rules (implemented in `scoutai/features/minutes.py`):

- The match ends at the last regulation `Half End` (periods 1-4), not at
  `90:00`, so stoppage time and extra time are included.
- A penalty shootout (period 5+) is not playing time.
- A player who was substituted out cannot return; later lineup intervals
  caused by the known 2023/24 data bug are capped at the substitution clock.
- A substitute whose lineup interval starts before the substitution event is
  trimmed to the event clock.
- An unused substitute keeps a row with `seconds = 0`; it is not an
  appearance and never enters a per-90 denominator.
- 24 reversed intervals in 7 women's matches are normalised by swapping the
  clocks and merging overlaps.

## Event metric columns

All metrics count events in periods 1-4 with a `player`. Team-level events
without a player are never attributed to anyone.

### Attacking

| Column | Definition |
|---|---|
| `goals` | `Shot` events with `shot.outcome.name == "Goal"` |
| `own_goals` | `Own Goal Against` events by this player; credited to the opponent's score |
| `shots` | All `Shot` events, including penalties and free kicks |
| `shots_on_target` | Shots with outcome `Goal`, `Saved`, `Saved Off Target` or `Saved to Post` |
| `xg` | Sum of `shot.statsbomb_xg` over all shots; penalties included |
| `key_passes` | A pass whose event id equals a shot's `shot.key_pass_id` |
| `xa` | Sum of `shot.statsbomb_xg` for shots whose `shot.key_pass_id` points at this player's pass |

### Passing and carrying

| Column | Definition |
|---|---|
| `passes` | All `Pass` events |
| `passes_completed` | A pass with no `pass.outcome` key |
| `progressive_passes` | Completed pass where `end_x - start_x >= 10` or the end point is inside the penalty box |
| `passes_final_third` | Completed pass ending at `x >= 80` |
| `passes_into_box` | Completed pass ending inside the penalty box |
| `crosses` | Delivery starting wide (`y <= 18` or `y >= 62`) and ending inside the box (`x >= 102`, `18 <= y <= 62`), excluding corners, throw-ins and goal kicks |
| `crosses_completed` | A cross with no `pass.outcome` |
| `head_passes` | Passes with `pass.body_part.name == "Head"` |
| `carries` | All `Carry` events |
| `progressive_carries` | Carry where `end_x - start_x >= 10` or the end point is inside the box |
| `dribbles_completed` | `Dribble` with `dribble.outcome.name == "Complete"` |
| `touches` | Any player event carrying a `location`; the shootout is excluded |
| `touches_in_box` | Those touches whose location is inside the box |

Pitch coordinates are StatsBomb's 120 x 80 grid. The penalty box is
`x >= 102`, `18 <= y <= 62`. The `Cross` technique flag is empty in this
snapshot, so crosses are geometric by design.

### Defending and discipline

| Column | Definition |
|---|---|
| `tackles` | `Duel` events with `duel.type.name == "Tackle"` |
| `tackles_won` | Tackles with outcome `Won`, `Success In Play` or `Success Out` |
| `aerial_losses` | `Duel` events with `duel.type.name == "Aerial Lost"` |
| `interceptions` | `Interception` events |
| `blocks` | `Block` events |
| `clearances` | `Clearance` events |
| `head_clearances` | Clearances with `clearance.body_part.name == "Head"` or `clearance.head == true` |
| `pressures` | `Pressure` events; the snapshot records no pressure outcome |
| `recoveries` | `Ball Recovery` events |
| `fouls_committed` | `Foul Committed` events |
| `fouls_won` | `Foul Won` events |

**There is no aerial win rate.** The open data records only `Aerial Lost`;
aerial duels won are not a separate event, so a "win %" would be invented.
Use `aerial_losses` per 90 and the head-action proxies (`head_passes`,
`head_clearances`) instead.

### Goalkeeping

| Column | Definition |
|---|---|
| `gk_shot_faced` | `Goal Keeper` events with type `Shot Faced` |
| `gk_saves` | `Goal Keeper` events with type `Shot Saved`, `Penalty Saved` or `Save` |
| `gk_goals_conceded` | `Goal Keeper` events with type `Goal Conceded` |
| `gk_claims` | `Goal Keeper` events with type `Collected` |
| `gk_punches` | `Goal Keeper` events with type `Punch` |
| `gk_smothers` | `Goal Keeper` events with type `Smother` |
| `gk_sweeper` | `Goal Keeper` events with type `Keeper Sweeper` |
| `gk_penalties_conceded` | `Goal Keeper` events with type `Penalty Conceded` |

The `Goal Keeper` payload key in StatsBomb is `goalkeeper` (one word); every
other payload key is the event name lower-cased with underscores.

## `player_season`

One row per `(player_id, pool)`. A player who appears for more than one team,
or in more than one competition inside the same pool, still gets one ranking
row, because the pool is the population every comparison is made inside.
Built by `scripts/build_player_season.py` (`make player-season`).

| Column | Definition |
|---|---|
| `player_id`, `player_name` | Identity key and the name from the player's highest-minute match |
| `pool` | The pool the row belongs to; never merged with the other pool |
| `competitions`, `seasons` | Every competition/season the player appeared in, ordered by minutes, joined with ` \| ` |
| `team` | Team with the most minutes |
| `teams` | All teams, ordered by minutes, joined with ` \| ` |
| `matches` | Matches with at least one second on the pitch |
| `starts` | Matches where the player was in the starting XI |
| `minutes` | Total seconds / 60, rounded to two decimals |
| `played` | True when `matches > 0` |
| `min_minutes_met` | True when `minutes >= configs/pools.yaml:min_minutes` (900) |
| `position_seconds` | Seconds per `position_id`, summed across matches |
| `primary_position_id` | Position with the most seconds |
| `secondary_position_ids` | Other positions with at least 15% of the player's minutes, joined with ` \| ` |
| `primary_role` | Role owning `primary_position_id` in `configs/roles.yaml` |
| `secondary_roles` | Unique roles of `secondary_position_ids`, in the same order, joined with ` \| ` |
| `per90_<metric>` | `total_metric / total_minutes * 90` for every `player_match` metric |
| `dob`, `age_at_season_start`, `age_confidence`, `age_verified` | Left join from `player_identity.csv` |
| `data_versions` | Distinct StatsBomb event versions seen, joined with ` \| ` |

Rules:

- Per-90 uses the exact total seconds, so it can differ in the last decimal
  from dividing by the two-decimal `minutes` column.
- A player below 900 minutes stays in the table with `min_minutes_met = False`
  and is excluded from the ranking table, not deleted.
- A player with no accepted identity row has `age_confidence = "unknown"`,
  empty `dob` and empty `age_at_season_start`. Age is never inferred from a
  name, a teammate or an average.
- `age_at_season_start` comes from `player_identity.csv`, which computes age at
  the pool reference date (`2015-08-01` for the men's pool, `2023-08-01` for
  the women's pool). The women's pool contains NWSL 2023, which starts in
  March; the offset is at most five months and age is context only.
- Age is never a percentile, a score input or a weight.

Built on the full table: **4,286 players**, 3,712 with at least one
appearance, **2,194 eligible** at 900 minutes (men 1,359, women 835). Of the
eligible players, **2,051 have an age** and 143 stay unknown. There are no
duplicate `(player_id, pool)` rows.

## `ranking`

One row per eligible player in one `(pool, role)` group, built by
`scripts/build_ranking.py` (`make ranking`). Full definition in
`docs/ranking.md`.

| Column | Definition |
|---|---|
| `pool`, `role`, `role_label` | The closed comparison group |
| `rank` | 1..n inside the group, by score, minutes then `player_id` |
| `player_id`, `player_name`, `team` | Identity and context |
| `primary_position_id`, `secondary_roles` | Position/role context from `player_season` |
| `matches`, `starts`, `minutes` | Volume context, never scoring inputs |
| `score` | Sum of normalised contributions, 0-100 |
| `group_size` | Number of eligible players in this `(pool, role)` group |
| `sample_sufficient`, `display_top_allowed` | `true` when `group_size >= min_group_size_for_display` (10); otherwise the group is ranked but must not be shown as a top-10 |
| `pct_<metric>` | Percentile of that player's `per90_<metric>` inside the group; empty for metrics not used by the role |
| `contribution_<metric>` | `weight × pct / sum(weights)`; sums to `score` (within rounding); empty for metrics not used by the role |
| `dob`, `age_at_season_start`, `age_confidence`, `age_verified` | Context only, never in `score` |
| `data_versions` | Source versions from `player_season` |

Built on the full table: 2,194 rows across 18 groups (9 roles × 2 pools),
ranks contiguous in every group, no duplicate player keys.

## Known limitations

- No 360 freeze-frame coverage in either pool, so no off-ball or spacing metrics.
- No post-shot xG, no pressure success, no passing-lane data.
- No aerial win rate (see above).
- No cross technique flag; crosses are geometric.
- Penalty shootout events are excluded from every metric.
- Scores, goals and own goals are reconciled against the match metadata:
  `sum(goals) + sum(own_goals) == sum(home_score + away_score)`.
- Player names are dirty; join on `player_id`. Age comes only from
  `player_identity.csv` and stays unknown when no accepted row exists.

## Reconciliation performed on the 2,288 in-scope matches

| Check | Result |
|---|---|
| `player_match` rows | 87,722 |
| Unused substitutes with zero minutes | 22,134 |
| Duplicate `(match_id, player_id)` | 0 |
| Teams per match | exactly 2 |
| Team minutes over eleven players | 0 |
| Event totals vs raw event counts | exact for every metric |
| `goals + own_goals` vs match scores | 6,364 = 6,364 |
