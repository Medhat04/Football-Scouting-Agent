# AI Football Scouting & Player Recruitment Agent

A deterministic, explainable scouting assistant built on **StatsBomb open event data**.
It turns raw match events into role-aware, pool-aware player rankings, and provides a
data layer that an LLM agent can query **without ever computing or inventing a number**.

> **Source of truth:** `Proposal - AI Football Scouting Agent.docx` and
> `Plan - Football Scouting Agent.md`. Earlier FIFA / EA FC ideas are superseded.

## Current status

| Phase | Status | Branch |
|---|---|---|
| Data pipeline, identity/age enrichment, roles, ranking v1 + sensitivity | ✅ Done, merged to `main` | `feat/data-pipeline` |
| Deterministic tool layer over the ranking tables | ✅ Done, merged to `main` | `feat/tool-layer` |
| LLM agent + qualitative RAG (Gemini free tier, guardrails, number verifier) | ✅ Done, merged to `main` | `feat/llm-agent-rag` |
| FastAPI backend + Streamlit UI | ✅ Done, on `feat/app-api-ui` | `feat/app-api-ui` |
| Docker, CI/CD, deployment | ✅ Done, on `feat/mlops-deploy` | `feat/mlops-deploy` |

## Quick start

Requires Python 3.11+ and `make`.

```bash
make install          # pip install -e ".[dev]"
make raw-data         # restore 4,586 in-scope files (6.80 GiB) from the pinned StatsBomb commit
make data             # rebuild player_match, player_season and ranking from data/manifest.json
make test             # pytest with 80% coverage gate
make lint             # ruff check scoutai tests scripts
make up               # Docker Compose: API + UI (free, no key needed offline)
```

Optional:

```bash
make manifest                       # maintainer-only, run on the full upstream checkout
make sensitivity                    # weight-perturbation robustness check (178 runs)
make runtime-check                  # verify the pinned 2.5 MB runtime snapshot
make drift                          # compare processed tables with the pinned snapshot
make eval                           # write the evaluation ledger
python scripts/fetch_raw_data.py --check   # verify the raw snapshot is complete
python scripts/run_tool.py contracts       # the four deterministic tool contracts
```

## Tools

The LLM agent only calls the four deterministic tools in `scoutai/tools/`,
which read `ranking.csv` and `player_season.csv` and never compute a score or
invent a number: `rank_role`, `search_players`, `compare_players`,
`get_player_profile`. See `docs/tools.md` for contracts, guardrails and CLI examples.

## Agent (Gemini + qualitative RAG)

The agent in `scoutai/agent/` takes an Arabic/English question, parses it
deterministically, calls one tool, retrieves qualitative knowledge (roles/metrics/limits
only, no player numbers), drafts a plain Egyptian Arabic report with Gemini, then
verifies that every number in the report came from tool output. If verification fails,
it fails closed and returns the table only.

```powershell
$env:PYTHONIOENCODING='utf-8'
copy .env.example .env   # put your free GEMINI_API_KEY (no card)

python scripts/run_agent.py --offline "مين أحسن مهاجم في الرجالة؟"   # no API call
python scripts/run_agent.py "مين أحسن مهاجم في الرجالة؟"             # uses Gemini
```

See `docs/agent_rag.md`.

## API and UI

```powershell
python scripts/run_api.py                 # FastAPI at http://127.0.0.1:8000
python scripts/run_ui.py                  # Streamlit UI (API must be running)
```

Endpoints: `/health`, `/metadata`, `/players`, `/rank`, `/compare`, `/report`,
`/ask`. The UI has five pages (Player Explorer, Role Ranking, Compare,
AI Scouting Report, Data & Method) and always shows the active pool, season,
900-minute rule and data version. See `docs/api_ui.md`.

On Windows PowerShell, set `$env:PYTHONIOENCODING='utf-8'` before running Python
commands that print non-ASCII player names.

## Data

Two **separate** pools. Players are never compared across pools.

| Pool | Competition / season | Matches | Teams | Players | Ranked (≥900 min) |
|---|---|---:|---:|---:|---:|
| `men_club_2015_16` | Men's club competitions, 2015/16 | 1,517 | 80 | 2,547 | 1,359 |
| `women_club_2023_24` | Women's club competitions, 2023/24 | 771 | 62 | 1,739 | 835 |

- Upstream: `https://github.com/statsbomb/open-data`, pinned to commit
  `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb` (`configs/source.yaml`).
- In-scope events: **8,006,696** across 2,288 matches. `three-sixty/` has 0 coverage
  in these pools and is not fetched.
- `data/manifest.json` is committed and is the **only** ingestion contract: it pins
  2,288 valid matches and explicitly separates 274 orphan files and 1,673 valid
  out-of-scope matches. Ingestion never globs raw files.
- Raw data and processed CSVs are **not committed** (`.gitignore`). Cloning the repo
  stays ~1 MB; `make raw-data` + `make data` reproduce everything.

### Age enrichment

Wikidata-based enrichment covers **3,754 / 4,286 players (87.59%)**: 2,709 `high`
confidence, 1,045 `medium`, 532 left in review. Unknown ages stay unknown — never
guessed and never silently dropped. The 60-row stratified validation sample was
cross-checked against live Wikidata claims: **60 accept / 0 reject (100% sample
precision)**; `verified` remains `false` until human sign-off. Coverage is never
presented as precision. See `docs/age_enrichment.md`.

## Fairness and correctness rules

1. **No cross-pool or cross-role comparison.** Percentiles are computed inside
   `(pool, primary_role)` only.
2. **900-minute minimum** per player per pool to enter the ranking.
3. **Age is filter/context only**, never a ranking metric; `player_id` is the
   identity key (names can collide).
4. **Minutes come only from lineup `positions` intervals**, ending at the last
   regulation `Half End` (periods 1–4; shootout period 5 excluded).
5. **The LLM never computes a number.** Every figure in a generated report must
   trace back to a tool output from the deterministic tables.
6. **Stable ties:** `score ↓`, `minutes ↓`, `player_id ↑`.
7. **Small-group guard:** `display_top_allowed` (min group size 10) prevents
   showing a "top 10" from a tiny group.

## Ranking v1

- 25 StatsBomb `position_id` values → 9 roles (`GK`, `CB`, `FB`, `WB`, `DM`, `CM`,
  `W`, `AM`, `ST`) in `configs/roles.yaml`.
- Equal-weight weighted mean of within-group percentiles in
  `configs/ranking/weights.yaml`, with lower-is-better metrics inverted.
- Output: `ranking.csv` (2,194 rows × 81 columns, 18 groups), carrying `score`,
  `rank`, per-metric percentiles, `contribution_*`, `group_size`,
  `sample_sufficient` and `display_top_allowed`.
- Sensitivity: 178 perturbation runs (0.8x / 1.2x per weight) → mean Spearman
  **0.9998** (min 0.9994), mean top-10 Jaccard **0.9917**.

## Repository layout

```text
configs/      pools, source pin, roles, ranking weights
data/manifest.json   committed match/events/lineups contract
scoutai/
  data/       pool, source and role config loaders
  ingest/     manifest indexing and validation
  identity/   name/country/club normalisation and Wikidata candidate scoring
  features/   minutes, player_match, player_season
  ranking/    percentile scoring, contributions, sensitivity helpers
  tools/      deterministic tool contracts, guardrails and implementations
  agent/      grounded Gemini workflow, qualitative RAG, number verifier
  api/        FastAPI endpoints, structured logs, metrics and deterministic cited report
  ui/         HTTP client used by the Streamlit UI
  monitoring/ metrics, drift report and evaluation ledger
ui/           Streamlit app (five pages)
docker/       API and UI containerfiles; docker-compose.yml runs both
.github/workflows/  CI (lint/tests), CD (GHCR images on main), weekly drift/eval
data/runtime/ pinned 2.5 MB runtime snapshot with SHA256 hashes
scripts/      reproducible CLI build/validation/fetch/tool/API/UI/deploy steps
tests/        offline fixture test suite (80% coverage gate)
docs/         setup, data dictionary, ranking, tools, agent, API/UI, MLOps, age enrichment, level-0 audit
assets/       proposal diagrams and deck generators
```

## Documentation

- `docs/data_setup.md` — what is committed vs ignored, restoring raw data
- `docs/data_dictionary.md` — metric definitions and table schemas
- `docs/age_enrichment.md` — Wikidata matching, confidence tiers, validation
- `docs/ranking.md` — ranking v1 rules, roles, sensitivity
- `docs/tools.md` — deterministic tools, guardrails and CLI
- `docs/agent_rag.md` — Gemini agent, qualitative RAG, and number verification
- `docs/api_ui.md` — FastAPI endpoints, Streamlit UI and offline tests
- `docs/mlops.md` — runtime snapshot, CI/CD, Docker, drift, metrics and evaluation
- `docs/statsbomb_level0.md` — raw data audit
- `Plan - Football Scouting Agent.md` — full engineering plan and decisions

## Verification

Full offline suite: **368 tests passed, ≥80% coverage gate**, `ruff` clean,
`python scripts/build_manifest.py --check` passes, and `player_match`
reconciliation passes (`goals + own_goals` = match scores = 6,364).
Exact test count and coverage are printed by `make test`.

## Attribution

This project uses **StatsBomb open data**. StatsBomb requires attribution and use
of its logo in published research or presentations; add both to any public deck,
report or deployed UI.
