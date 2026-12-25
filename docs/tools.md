# Deterministic tool layer

The tools are the **only** interface between the finished tables and the LLM agent.
They live in `scoutai/tools/` and are callable via `scripts/run_tool.py`.

Every tool reads `data/processed/player_season.csv` and `data/processed/ranking.csv`
plus the frozen configs (`configs/pools.yaml`, `configs/roles.yaml`,
`configs/ranking/weights.yaml`). They never open raw match files, never compute a
percentile, rank or score, and never invent an age. Every number returned is copied
from a table column (or, in `compare_players`, a difference of two table values).

## The four tools

| Tool | Required args | Optional args | What it returns |
|---|---|---|---|
| `rank_role` | `pool`, `role` | `top_n` (1–50, default 10) | Top players of one `(pool, role)` group in `rank` order, with `score`, per-metric percentiles and contributions |
| `search_players` | `pool` | `name`, `team`, `role`, `age_min`, `age_max`, `limit` (1–100, default 25) | Matching players in one pool, sorted by `minutes ↓, player_id ↑`, including below-threshold players explicitly marked unranked |
| `compare_players` | `pool`, `player_ids` (2–5 ids) | `role` | Side-by-side eligible players from one `(pool, primary_role)`, with `deltas` for exactly two players |
| `get_player_profile` | `pool`, `player_id` | — | One player's season context, `position_seconds`, `per90_*` numbers, eligibility context, age context and rank (if eligible) |

`python scripts/run_tool.py contracts` prints the JSON contracts of all four tools.

## Guardrails

Enforced in code before any data is returned (`scoutai/tools/guards.py`):

- **Single pool:** `pool` is mandatory and must exist in `configs/pools.yaml`.
  `cross_pool_comparison` is raised if an id belongs to a different pool.
- **Single role:** `rank_role` requires one configured role; `compare_players`
  requires all players to share the same `primary_role` (`cross_role_comparison`).
- **Eligibility floor:** `compare_players` rejects players below 900 minutes
  (`not_ranked`). `search_players` and `get_player_profile` never hide them; they
  return `min_minutes_met=false`, `minutes_to_threshold` and a warning. Players
  within 200 minutes of the threshold get `near_minutes_threshold=true`.
- **Small-group guard:** `rank_role` refuses groups where `display_top_allowed`
  is false (`display_not_allowed`, min group size 10). Comparisons and profiles
  in small groups carry an explicit warning.
- **Age is context only:** age filters never drop unknown ages silently —
  `search_players` reports how many were excluded and warns that unknown ages
  must not be inferred. `age_at_season_start`, `dob`, `age_confidence` and
  `age_verified` are carried as context only and never enter a score.
- **Table values only:** no tool recomputes a score, percentile or rank.

Errors are structured as `{"error": {"code": ..., "message": ..., "details": ...}}`
and the CLI exits with status 2 on a refused call.

## CLI examples

```bash
python scripts/run_tool.py rank-role --pool men_club_2015_16 --role ST --top-n 5
python scripts/run_tool.py search-players --pool men_club_2015_16 --name Aguero
python scripts/run_tool.py compare-players --pool men_club_2015_16 --player-ids 5246 6766
python scripts/run_tool.py get-player-profile --pool men_club_2015_16 --player-id 5246
```

On Windows PowerShell, set `$env:PYTHONIOENCODING='utf-8'` before running these.

## Tests

`tests/tools/` uses small synthetic CSV fixtures (no raw data needed) and covers
all four tools, the guardrails, table validation and the CLI: **74 tests, 96%
coverage of `scoutai.tools`**.

One additional fix in this branch: `check_manifest` normalises CRLF on read so a
Windows Git checkout of `data/manifest.json` passes `python scripts/build_manifest.py --check`
without rewriting the committed file (`tests/ingest/test_manifest.py` covers it).
