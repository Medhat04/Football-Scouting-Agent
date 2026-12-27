# API and UI

The API and UI are thin clients over the four deterministic tools in
`scoutai/tools/`. Neither computes a score, rank, percentile or metric.
Every number shown in the UI comes from `ranking.csv` / `player_season.csv`
via the API.

## FastAPI backend

Start locally:

```powershell
python scripts/run_api.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive OpenAPI docs.

| Endpoint | Method | Purpose |
|---|---|---|
| `/health` | GET | Liveness and version |
| `/metadata` | GET | Pools, seasons, roles, min-minutes rule, data version, sources |
| `/players` | POST | Search/filter players in one pool (`pool`, optional `name`, `team`, `role`, `age_min`, `age_max`, `limit`) |
| `/rank` | POST | Rank players in one `(pool, role)` (`pool`, `role`, `top_n`) |
| `/compare` | POST | Compare 2–5 players from the same pool and primary role |
| `/report` | POST | Fast deterministic cited report (no LLM) |
| `/ask` | POST | Natural-language agent entry point (`question`, `offline`) |

Example:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/rank -Method Post `
  -ContentType 'application/json' -Body '{"pool":"men_club_2015_16","role":"ST","top_n":5}'
```

Error contract: tool guardrail errors become structured `400` responses
(`{"error": {"code": ..., "message": ..., "details": ...}}`), missing processed
tables become `503`, missing Gemini config becomes `503`, and upstream LLM
failures become `502`. The small-group guard, pool isolation and 900-minute
rule are enforced by the tools, not bypassed by the API.

### `/report` vs `/ask`

- `/report` is deterministic and fast: it calls `rank_role`, copies values into
  a cited narrative, and checks every number with `verify_numbers`.
  On verification failure it returns `status="verification_failed"` and
  `narrative=null`, never an untraceable report.
- `/ask` runs the grounded Gemini workflow from `scoutai/agent/`.
  With `offline=true` it returns the tool table only and needs no API key.
  With `offline=false` it uses `GEMINI_API_KEY` from `.env` (free tier, no card).

## Streamlit UI

Start the API first, then:

```powershell
python scripts/run_ui.py
```

Or set `SCOUTAI_API_URL` if the API runs elsewhere:

```powershell
$env:SCOUTAI_API_URL='http://127.0.0.1:8000'
python scripts/run_ui.py
```

Five pages:

1. **Player Explorer** — search by name, team, role and resolved age.
2. **Role Ranking** — top N inside one `(pool, role)`.
3. **Compare** — 2–5 StatsBomb player IDs from the same pool and primary role.
4. **AI Scouting Report** — fast cited report, plus an Arabic question tab
   (with an offline checkbox).
5. **Data & Method** — the active limits and data sources.

The sidebar always shows the active pool, season(s), the ≥900-minute rule and
data version. Data limitations (market value, transfer fees, current 2026
players, pool separation, age as context only) are shown on the Data & Method
page and never hidden.

## Tests

`tests/api/`, `tests/ui/` run entirely offline: FastAPI `TestClient` and a
synchronous httpx transport backed by the fixture `ToolContext`, plus Streamlit
`AppTest` for the headless UI. No server, no network, no API key needed:

```powershell
python -m pytest tests/api tests/ui -q
```
