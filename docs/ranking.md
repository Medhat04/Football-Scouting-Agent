# Ranking v1

The ranking engine is deterministic. It reads numbers from
`player_season.csv`, computes percentiles inside one pool and one role, and
writes `ranking.csv`. The LLM never computes a number: it will only read this
file and quote its `score`, `rank` and `pct_*` columns.

## Grain and fairness

- One ranked row per `(pool, player_id, role)`, built only from players with
  `min_minutes_met = True` (at least 900 minutes in that pool).
- A percentile is computed **within one `(pool, primary_role)` group**. A
  women's winger is never compared with a men's winger, and a striker is never
  compared with a goalkeeper.
- `primary_role` comes from the position with the most minutes; secondary
  roles are context only and do not enter the score.
- The final sort is `score` descending, then `minutes` descending, then
  `player_id` ascending, so ties are stable and reproducible.
- `group_size`, `sample_sufficient` and `display_top_allowed` are carried in the
  output. A group below `min_group_size_for_display` (10) is still ranked for
  completeness, but must not be shown as a "top 10".

## Roles (`configs/roles.yaml`)

| Role | Position ids |
|---|---|
| GK | 1 |
| CB | 3, 4, 5 |
| FB | 2, 6 |
| WB | 7, 8 |
| DM | 9, 10, 11 |
| CM | 13, 14, 15 |
| W | 12, 16, 17, 21 |
| AM | 18, 19, 20 |
| ST | 22, 23, 24, 25 |

**Decision on Right/Left Midfield (12, 16):** they are grouped with wingers
(`W`), not central midfield. In this data their on-pitch width and event
profile (crosses, carries, wide duels) match 17/21. It is a v1 decision and
can be changed in `configs/roles.yaml` only.

**Decision on strikers (22, 23, 24, 25):** one `ST` role. Splitting center and
secondary strikers leaves too few players in some pools for a stable
percentile.

The loader rejects a position id in two roles, a missing label and an
unmapped id, so a config edit cannot silently distort the comparison.

## Score (`configs/ranking/weights.yaml`)

For each role, the config lists `per90_*` metrics and a direction. v1 uses
equal weights (`1.0`) for every metric; `weight_overrides` is empty.

```text
score = sum(contribution_i)
contribution_i = weight_i * pct_i / sum(weight_i)
```

Because contributions are normalised, the config does not have to force
`sum(weight_i) = 1`; v1 uses equal weights of `1.0` anyway. Every output row
stores `contribution_<metric>`, so the UI can explain exactly where the score
came from without recomputing it.

`pct_i` is the percentile of that player's per-90 value among eligible peers
in the same `(pool, role)` group:

```text
pct = (count_strictly_below + 0.5 * count_equal) / group_size * 100
```

Lower-is-better metrics (`aerial_losses`, `gk_goals_conceded`,
`gk_penalties_conceded`, `fouls_committed`, `own_goals`) are inverted as
`100 - pct`. With one peer the percentile is 50, so a small group is not
pushed to an artificial extreme. Percentiles are rank-based and already bound
the influence of extreme values, so v1 applies no separate winsorisation.

Metric sets are role-specific. For example `ST` uses goals, xG, shots,
shots on target, touches in box, key passes, xA, completed dribbles and
progressive carries; `GK` uses saves, conceded goals, claims, punches,
smothers, sweeper actions, penalties conceded, completed passes, progressive
passes and clearances. Full lists are in the config file.

## What is not in the score

- Age (`dob`, `age_at_season_start`, `age_confidence`, `age_verified`) is
  carried into the CSV as context only. A test changes age and asserts the
  score is unchanged.
- Name, nationality, team, league prestige, transfer value, minutes played
  and match count are not scoring metrics.
- No aerial win rate, no 360 metrics, no pressure success: the raw data does
  not contain them (see `docs/data_dictionary.md`).

## Output

`data/processed/ranking.csv` has 2,194 rows and 81 columns: pool, role, label,
rank, identity/team, minutes, score, the three sample-size flags, one `pct_*`
and one `contribution_*` column per configured metric (blank for metrics not
used by that role), and the age context columns.

Built groups: 18 (9 roles × 2 pools). Ranks are contiguous `1..n` in every
group, with no duplicate player keys. All 18 groups currently meet the 10-player
display threshold; the smallest are men's WB (`n=21`) and women's WB (`n=28`).

## Sensitivity

`make sensitivity` runs `python scripts/ranking_sensitivity.py --all-weights`.
It perturbs every configured metric weight by `0.8x` and `1.2x`, one metric at
a time, and reports for each of the 178 runs:

- mean and max absolute rank change,
- Spearman rank correlation (group-local, with a deterministic tie-break),
- Jaccard overlap of each group's top-N,
- the override used.

On the current data the mean Spearman is `0.9998` (minimum `0.9994`), the
mean top-10 overlap is `0.9917`, and the largest mean rank change in any single
run is `0.6162` places. A custom check is also available:
`python scripts/ranking_sensitivity.py --overrides '{"ST":{"goals":2.0}}'`
gives a mean rank change of `0.5178`, max `22`, Spearman `0.9989`, and
mean top-10 overlap `0.9899`; only the `ST` groups move. This shows the
baseline is not dominated by a single weight while staying auditable when
weights change. The configured v1 baseline is already the equal-weight expert
baseline, so there is no second "configured vs equal" run to make.

## Verification commands

```powershell
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ranking tests/data/test_roles.py -q
python scripts/build_ranking.py
python scripts/ranking_sensitivity.py --all-weights
python -m ruff check scoutai tests scripts
```
