# ScoutAI — AI Football Scouting & Player Recruitment Agent

> **Execution plan v2.1** · MLOps course · 5 members · 6 weeks
> This plan supersedes the earlier EA FC/FIFA plan. The source of truth is the submitted proposal plus the actual StatsBomb Open Data audit.
> v2.1 adds the measured Wikidata age enrichment (87.59% coverage, confidence tiers, review queue), the `scoutai/identity` module and the age data contracts.

---

## 0. Decisions Locked for v1

These are the defaults this plan executes. Changing any of them requires team agreement because they affect data, UI, tests and evaluation.

| Decision | v1 choice | Reason |
|---|---|---|
| Data source | StatsBomb Open Data | Matches the proposal; real event data; no licensing cost for research |
| Data pools | Two separate pools: `men_club_2015_16` and `women_club_2023_24` | The only complete, full-season club data in the open dataset |
| Cross-pool ranking | Never | Comparing players across genders/eras/competition levels is not fair |
| Minimum minutes | 900 minutes per player per pool-season | Proposal requirement; stabilises per-90 metrics |
| Age | Wikidata DOB enrichment, filter/context only | StatsBomb has no DOB; every accepted age is traceable to a Wikidata QID and never used in ranking |
| Position model | 4 groups → 9 specialised roles | GK; CB, FB, WB; DM, CM, AM; W, ST |
| Ranking | Deterministic weighted percentile engine | Explainable, testable, no fabricated ground truth |
| LLM role | Parse requests, call tools, write reports | The LLM never computes or invents a number |
| Trained ML ranking model | Out of scope for v1 | Proposal explicitly lists it as future work |
| Deployment | Free tier: Render or Hugging Face Spaces | Proposal requirement; public URL for demo |

**Fallback if the timeline slips:** keep `men_club_2015_16` as the only pool and ship the full MLOps loop. The women's pool is the first scope cut, not CI/CD, tests or deployment.

---

## 1. Product Definition

ScoutAI is a web application that helps football scouts search, rank, compare and evaluate players using real match-event data. The user does not browse thousands of raw rows; they describe what they need, and the system returns an explainable shortlist and a cited report.

### User-facing features

| # | Feature | What the user sees |
|---|---|---|
| F1 | **Player Explorer** | Search and filter by pool, competition, team, position group, role, minutes and age (where known) |
| F2 | **Role Ranking** | Rank players in a role using adjustable priorities; see score and metric contributions |
| F3 | **Compare** | Compare 2–5 players in the same pool and role side by side |
| F4 | **AI Scouting Report** | Natural-language request → ranked table + narrative + citations to data and definitions |
| F5 | **Data & Method** | Pool/season coverage, metric definitions, data limitations and current data version |

### What the system will not do in v1

- No video analysis.
- No live data feed.
- No user accounts or multi-tenancy.
- No transfer-market value prediction.
- No trained ML ranking model.
- No cross-gender or cross-era player comparison.

---

## 2. Data Reality and Scope

### 2.1 What is actually in the repository

| Item | Count |
|---|---:|
| Competitions in `competitions.json` | 24 |
| Competition-seasons | 80 |
| Matches in `matches/*/*.json` | 3,961 |
| Event files | 4,235 |
| Lineup files | 4,235 |
| Unique player IDs in lineups | 11,794 |
| Events inside the two selected pools | 8,006,696 across 2,288 matches |
| Event data size | ~12.54 GiB |
| 360 data size | ~3.10 GiB (426 matches) |

Data audit finding: **274 event files (and their 274 lineup twins) have no matching row in the `matches` metadata.** They are excluded from ingestion and listed in the manifest; their competition cannot be proven, so it is never inferred from an id range. All 2,288 selected matches have events and lineups (100%).

The full raw-layer audit —file schemas, position vocabulary, event payloads, minutes rules, metric availability and known quirks— is in `docs/statsbomb_level0.md` and is reproducible with `make audit` (`scripts/audit_raw_data.py` → `data/processed/raw_audit.json`).

Raw data is never committed to Git. `configs/source.yaml` pins the upstream commit; `make raw-data` restores only the in-scope files (4,586 files, 6.80 GiB, no 360, no orphans) from that commit. Repository size stays ~1 MB; see `docs/data_setup.md`.

`make manifest` builds and validates `data/manifest.json` (72.6 KiB): 2,288 selected matches, 274 orphan files with no metadata, and 1,673 valid matches from other competition-seasons that are out of scope. Ingestion reads the manifest and never globs the raw folder. Minutes are implemented in `scoutai/features/minutes.py`: lineup intervals are merged on the absolute match clock, extra time is included, shootouts are excluded, and permanent substitutions cap later intervals. Validated on all 2,288 matches: 87,722 player-match rows, 22,134 unused substitutes with zero minutes, and no team exceeding eleven players on the pitch.

`make player-match` builds `data/processed/player_match.csv` with 87,722 rows and the 60 documented columns; every metric reconciles exactly with a raw event count (see `docs/data_dictionary.md`).

`make player-season` aggregates that table to one row per player per pool: 4,286 players, 3,712 with an appearance, 2,194 eligible at 900 minutes (men 1,359, women 835), with per-90 metrics, position exposure and the age left join. 143 eligible players keep an unknown age.

`make ranking` maps the 25 StatsBomb position ids to 9 roles in `configs/roles.yaml` and writes `data/processed/ranking.csv`: 2,194 rows in 18 `(pool, role)` groups, with percentiles, contributions, sample-size flags and age as context only. `configs/ranking/weights.yaml` freezes equal weights for v1; `make sensitivity` perturbs every weight by 0.8x/1.2x. Full definition: `docs/ranking.md`.

### 2.2 Selected pools

#### Pool A — `men_club_2015_16`

| Competition | Matches | Player entries |
|---|---:|---:|
| Premier League | 380 | 644 |
| La Liga | 380 | 601 |
| Serie A | 380 | 699 |
| Ligue 1 | 377 | 649 |
| **Total** | **1,517** | **2,547 unique players** |

- Full seasons, four major leagues.
- Bundesliga 2015/16 is **excluded from the core pool** because only 34 matches are present; it is not a complete season.
- This is the richest complete men's club pool in the open dataset.

#### Pool B — `women_club_2023_24`

| Competition | Matches | Player entries |
|---|---:|---:|
| Liga F | 240 | 456 |
| NWSL | 137 | 347 |
| FA Women's Super League | 132 | 336 |
| Frauen Bundesliga | 132 | 324 |
| Serie A Women | 130 | 298 |
| **Total** | **771** | **1,739 unique players** |

- Complete recent seasons across five leagues.
- This is the most recent complete club data in the open dataset.
- Rankings are always within Pool B; the UI labels the pool clearly.

#### Excluded from v1 ranking

| Data | Why excluded |
|---|---|
| Men's international tournaments 2022–2024 | 3–7 matches per team; the 900-minute filter would remove most players |
| Partial recent men's club seasons | 26–35 matches per season; not a clean full-season pool |
| Old single-match competitions | Too few matches; would distort normalisation |
| StatsBomb 360 | Useful for future spatial analysis; not needed for v1 |

### 2.3 Data gaps

| Available in StatsBomb | Added by enrichment | Not available |
|---|---|---|
| `player_id`, name, team, country | Date of birth / age (Wikidata `P569`) | Market value / contract |
| Competition, season, match date | Wikidata QID and confidence tier | Height / weight |
| Detailed positions with `from`/`to` intervals | Age at season start | Preferred foot as a verified field (only inferable) |
| Event actions: passes, shots, carries, pressures, duels, GK events | | Current club after the season, injuries |
| Minutes derived from lineups | | |

**Age decision:** StatsBomb Open Data has no date of birth, so age is enriched from Wikidata and joined on `player_id` through an explicit identity table. Age is a filter and report context, **never a ranking metric**: it cannot be used to compare or reward players. Unknown ages are kept as unknown and shown as such.

#### Identity resolution rules

The enrichment job is `scripts/wikidata_age_map.py`; the reusable, tested logic lives in `scoutai/identity/`.

1. **Identity key.** StatsBomb `player_id` is the primary key. A Wikidata QID is attached to it, never a name alone.
2. **Candidate lookup.** Labels and aliases are queried in batches. Players with no candidate get a full-text `wbsearchentities` fallback.
3. **Evidence.** Each candidate is scored on three independent signals:
   - **Club history** (`P54`) overlaps a team the player appeared for in the pool-season.
   - **Nationality** (`P27`) matches the StatsBomb country, with a documented alias table (for example England → United Kingdom).
   - **Name.** The StatsBomb full name must match a Wikidata label/alias. A nickname-only match is never accepted.
4. **Confidence tiers.**
   - `high` — a unique candidate whose club history matches.
   - `medium` — no club evidence, but an exact full-name match and matching nationality.
   - `review` — ambiguous DOB, multiple eligible candidates, name-only or nickname-only matches, country mismatch, or no candidate.
5. **No guessing.** A player is only accepted when the evidence rule passes. Everything else stays in `age_review.csv` with the candidate list and the reason.
6. **Provenance.** Accepted rows carry `wikidata_id`, `dob`, `dob_precision`, `club_match`, `country_match`, `direct_full_name`, `search_full_name` and `confidence`.
7. **Caching.** Wikidata responses are cached in `data/processed/wikidata_cache.json`; `--offline` rebuilds the table without network access.
8. **Verification.** A stratified manual sample (`age_validation_sample.csv`) is checked by a team member; precision and coverage are reported before the feature ships.

#### Measured coverage

Measured on the full StatsBomb player list (4,286 players) with the evidence rules above:

| Pool | Players | Accepted | `high` | `medium` | Review | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| `men_club_2015_16` | 2,547 | 2,356 | 2,255 (88.54%) | 101 (3.97%) | 191 | **92.50%** |
| `women_club_2023_24` | 1,739 | 1,398 | 454 (26.11%) | 944 (54.28%) | 341 | **80.39%** |
| **Both pools** | **4,286** | **3,754** | **2,709 (63.21%)** | **1,045 (24.38%)** | **532** | **87.59%** |

Accepted evidence: 2,709 by unique club match, 1,031 by unique full name + nationality, 14 by unique nationality + direct full name. 3,751 of the 3,754 accepted DOBs have day precision; 3 have year precision and are flagged. Age at season start ranges 15–42 (median 25). Structural validation reports zero errors.

Review reasons: 255 unmatched, 106 no eligible candidate (no DOB, ambiguous DOB or implausible age), 99 name match without club/nationality support, 49 nationality mismatch, 23 multiple eligible candidates. Every rejected row in `age_review.csv` keeps its reason and candidate list.

Two earlier false positives are now correctly rejected: **Joaquín Sánchez Rodríguez** (previously matched a footballer born 1999) and **José Vicente Gómez Umpiérrez** (previously matched a footballer born 1971). Both sit in review with `unsupported_name_match`.

The **`medium` tier dominates the women's pool** (54.28% vs 3.97% for men) because Wikidata holds far less club history for women's football. This is reported as a data-quality caveat, not hidden: `medium` rows carry club history absent, and the UI must show the confidence tier next to any age.

The precision sample (`age_validation_sample.csv`, 60 rows stratified by pool and tier) has been checked against live Wikidata claims (`P569`, `P27`, `P641`, `P54`): 60 accept, 0 reject, 0 uncertain = 100% sample precision, summarised in `age_review_result.json`. This is an agent-assisted source cross-check, not a human sign-off, so `verified` stays `false` for every row until a team member confirms it.

Age coverage is measured on the full StatsBomb player list for the two pools. Players who fail the 900-minute filter are still enriched, because the Explorer can surface them as "insufficient minutes". Coverage on the 900-minute ranked pool is reported separately once the minutes pipeline lands.

**Licence:** StatsBomb requires attribution and use of its logo in published research or presentations. Add the attribution to the README, F5 and final slides.

---

## 3. Data Contract

### 3.1 `player_match` — one row per player per match

Implemented in `scoutai/features/player_match.py` and built by
`scripts/build_player_match.py` (`make player-match`, also the first step of
`make data`). The table is `data/processed/player_match.csv` (gitignored).

```text
match_id, pool, competition_id, season_id, competition_name, season_name,
match_date, data_version,
team_id, team_name, is_home, opponent_id, opponent_name,
team_score, opponent_score,
player_id, player_name,
minutes, seconds, started, position_seconds,
goals, own_goals, shots, shots_on_target, xg,
key_passes, xa, passes, passes_completed, progressive_passes,
passes_final_third, passes_into_box, crosses, crosses_completed,
carries, progressive_carries, dribbles_completed,
touches, touches_in_box,
tackles, tackles_won, aerial_losses, interceptions, blocks,
clearances, head_clearances, head_passes,
pressures, recoveries, fouls_committed, fouls_won,
gk_shot_faced, gk_saves, gk_goals_conceded, gk_claims,
gk_punches, gk_smothers, gk_sweeper, gk_penalties_conceded
```

Built on all 2,288 in-scope matches: **87,722 rows**, 65,588 with minutes,
22,134 unused substitutes kept at zero, zero duplicate `(match_id, player_id)`
keys, and exactly two teams per match. Every event total was reconciled
against a raw event count, and `goals + own_goals` equals the sum of match
scores (6,364 = 6,364). Full definitions and limitations are in
`docs/data_dictionary.md`.

### 3.2 `player_identity` — one row per StatsBomb player

```text
player_id, player_name, country, pools, teams, positions,
wikidata_id, wikidata_label, dob, dob_precision, age_at_season_start,
wikidata_countries, wikidata_positions,
club_match, country_match, direct_full_name, search_full_name,
confidence, confidence_reason, source, verified
```

Rules:

- `player_id` remains the key; `wikidata_id` is the external identifier used for tracing.
- Only accepted rows live here. `confidence` is `high` or `medium`; rejected or unresolved players stay in `age_review.csv`.
- A player without an accepted row has **unknown age**, not a guessed age. The left join in `player_season` must not invent a value.
- `verified` becomes `true` only after a team member checks the row against the source.

### 3.3 `player_season` — one row per player per pool

Implemented in `scoutai/features/player_season.py` and built by
`scripts/build_player_season.py` (`make player-season`). The grain is
`(player_id, pool)`: a player who appears in more than one competition inside
the same pool gets one ranking row, while the competitions and teams stay as
context.

```text
player_id, player_name, pool, competitions, seasons,
team (team with most minutes), teams (all teams),
matches, starts, minutes, played, min_minutes_met,
position_seconds, primary_position_id, secondary_position_ids,
per90_* (all event metrics),
data_versions,
dob, age_at_season_start, age_confidence, age_verified
```

Rules:

- One row per player per pool, even if the player appeared for more than one team.
- `team` is the team with the most minutes; `teams` keeps the full list.
- A player must have at least **900 minutes** in the pool to enter the ranking table.
- Players below the threshold remain available for search only if needed, clearly flagged as "insufficient minutes".
- Age is carried as `dob`, `age_at_season_start`, `age_confidence` and `age_verified`; players with unknown age stay ranked and searchable.
- Age must never enter the percentile calculation, the score or the weights.
- Roles are assigned in `configs/roles.yaml` from `primary_position_id` (most minutes); `secondary_position_ids` produce context-only `secondary_roles`. All 25 position ids map to exactly one of 9 roles.

Built on the full table: **4,286 players**, 3,712 with an appearance,
**2,194 eligible** (men 1,359, women 835), no duplicate keys, and 143 eligible
players whose age stays unknown. `pct_*` columns arrive with the ranking step.

### 3.4 Minutes and position rules

- Derive minutes from the `positions` intervals in `lineups`, using `from` and `to` on the absolute match clock. `from_period`/`to_period` are not used because the raw data contradicts itself.
- A player substituted out cannot return: later intervals from the known 2023/24 data bug are capped at the substitution clock. A substitute whose interval starts early is trimmed to the substitution event.
- `to: null` means the final whistle; use the match end, including stoppage time and extra time.
- Exclude penalty shootouts from minutes and event metrics.
- `primary_position_id` = position with the most minutes; `configs/roles.yaml` maps it to `primary_role`.
- `secondary_position_ids` = any other position with at least 15% of the player's minutes.
- Reconcile every player's minutes against the match duration and every team's total against 11 players × match duration.
- Store the reconciliation report as a test artifact.

### 3.5 Event metric rules

- All event metrics are documented in `docs/data_dictionary.md`.
- `per90 = total_metric / total_minutes * 90`.
- `progressive_pass` is not a native StatsBomb flag. Freeze one documented rule for v1: a completed pass that moves the ball at least 10 coordinate units closer to the opponent goal line, or any completed pass into the penalty area.
- `progressive_carry` uses the same principle on carry start/end locations.
- `xa` is computed by attributing the `statsbomb_xg` of a shot to the player who made the key pass.
- Lower-is-better metrics (for example, goals conceded per 90) are inverted before percentile scoring.
- The data dictionary records: name, definition, event filter, unit, direction and role applicability.

---

## 4. Role Model and Metric Priorities

### 4.1 Role taxonomy

| Group | Roles |
|---|---|
| GK | Goalkeeper (GK) |
| DEF | Centre Back (CB), Full Back (FB), Wing Back (WB) |
| MID | Defensive Midfield (DM), Central Midfield (CM), Attacking Midfield (AM) |
| FWD | Winger (W), Striker (ST) |

StatsBomb's 25 position ids are mapped **exactly once** to these nine roles in
`configs/roles.yaml`. Right/Left Midfield (12, 16) are grouped with wingers,
not central midfield; all four forward position ids (22-25) form one `ST` role.
The loader rejects an unmapped or duplicated id, and the decisions are recorded
in the config.

### 4.2 Initial metric priorities

These are expert priors, not learned weights. They live in `configs/ranking/*.yaml` and are versioned.

| Role | Priority metrics |
|---|---|
| GK | Save %, goals conceded/90, claims/90, sweeper actions/90, pass completion % |
| CB | Tackles/90, interceptions/90, blocks/90, clearances/90, aerial losses/90 (inverse; wins are not recorded), duel win %, progressive passes/90, pass completion % |
| FB/WB | Tackles/90, interceptions/90, progressive passes/90, progressive carries/90, crosses/90, duel win %, pass completion % |
| DM | Tackles/90, interceptions/90, pressures/90, recoveries/90, progressive passes/90, pass completion % |
| CM | Progressive passes/90, progressive carries/90, passes into final third/90, xG+xA/90, pressures/90, pass completion % |
| AM | xG+xA/90, key passes/90, progressive passes/90, dribbles completed/90, touches in box/90 |
| W | Dribbles completed/90, progressive carries/90, crosses/90, xG+xA/90, touches in box/90 |
| ST | Shots/90, xG/90, goals/90, xA/90, touches in box/90, aerial losses/90 (inverse; wins are not recorded), pressures/90 |

Two data limits are visible in the metric list:

- **Aerial duels**: StatsBomb records only `Aerial Lost`, i.e. the player who lost the header. The winner is not tagged as a duel. "Aerial win %" is therefore not computable; the plan uses aerial losses/90 (inverse) and reports the limitation in the UI.
- **Crosses**: the `Cross` technique flag is not populated in either pool. Crosses are derived geometrically (wide-area pass ending in the penalty area); the rule is frozen in `docs/data_dictionary.md` and the metric is listed per role in `configs/ranking/weights.yaml`.

### 4.3 Normalisation

- Compute percentile ranks **within the same pool and role**.
- Use only players who meet the 900-minute threshold.
- Percentiles are rank-based and bound extreme values, so v1 applies no separate winsorisation.
- Store the raw per-90 value, the percentile and the normalised contribution so the UI can explain the score without recomputing it.
- A group below 10 eligible players is still ranked but `display_top_allowed = false`; do not display a top-10 ranking for it. All 18 current groups pass this check.

---

## 5. Ranking, Comparison and Sensitivity

### 5.1 Scoring

```text
contribution_i = weight_i × percentile_i / Σ weight_i
score = Σ contribution_i
0 ≤ percentile_i ≤ 100
```

- The score is 0–100 and is explainable; weights need not sum to 1 because they are normalised.
- Each result returns `contribution_i` in `ranking.csv`; contributions sum to `score` within rounding.
- The UI shows the top positive and negative contributions for every player.
- The LLM receives the structured tool output; it does not calculate the score.

### 5.2 Comparison

- Compare only players in the same pool and same role.
- Show per-90 values, percentiles, contributions and minutes.
- Warn when a player is close to the 900-minute threshold.
- Never compare a player from Pool A with a player from Pool B.

### 5.3 Sensitivity analysis

- `make sensitivity` perturbs each configured weight by 0.8x and 1.2x, one metric at a time (178 runs).
- Measure rank stability with group-local Spearman correlation and top-K Jaccard overlap.
- Show whether the shortlist is robust or weight-sensitive; a custom single override is also supported.
- The configured v1 baseline **is** the equal-weight expert baseline, so no separate comparison run is needed.
- Do not claim "accuracy": there is no labelled ground truth for scouting quality.

---

## 6. RAG and Agent

### 6.1 RAG knowledge base

The vector store contains **qualitative knowledge only**, never player statistics:

- Role definitions and tactical responsibilities.
- Metric definitions and interpretation.
- Data dictionary and limitations.
- Scouting checklist and report structure.
- Competition/league context.
- Known biases and sample-size warnings.

Player numbers always come from the player store through tools. This avoids stale or duplicated statistics in ChromaDB.

### 6.2 LangGraph workflow

```text
Parse request
  → Validate intent and filters
  → Select tool(s)
  → Retrieve tactical context
  → Draft report from tool output
  → Verify every number against tool output
  → Return or fail closed
```

### 6.3 Agent tools

- `search_players`
- `rank_players`
- `compare_players`
- `get_player_profile`
- `retrieve_knowledge`

### 6.4 Request example

User:

> "رشحلي DM في La Liga 2015/16 قوي في progressive passes وpressures، 900+ دقيقة."

Parsed request:

```json
{
  "role": "DM",
  "pool": "men_club_2015_16",
  "filters": { "competition": "La Liga", "min_minutes": 900 },
  "priorities": { "progressive_passes": 0.6, "pressures": 0.4 }
}
```

The ranking tool returns the top players with values and contributions; the RAG retrieves the DM role definition; the report is drafted; the verifier checks every number against the tool JSON.

### 6.5 Guardrails

- Unsupported filter (for example, market value): say it is unavailable and offer alternatives.
- Age filter: use only players with a resolved DOB, state the coverage and never present an unknown age as known.
- Unknown player: ask for clarification; do not invent a profile.
- Insufficient minutes: show the warning and the sample size.
- No result: return an empty state with a suggestion to relax filters.
- Number verification failure: return the table without narrative, or regenerate once; never ship a report with untraceable numbers.

---

## 7. API and UI

### 7.1 FastAPI endpoints

| Endpoint | Purpose |
|---|---|
| `/health` | Liveness and version |
| `/metadata` | Pools, seasons, data version, role list |
| `/players` | Search/filter players |
| `/rank` | Rank players by role and priorities |
| `/compare` | Compare 2–5 players |
| `/report` | Generate a cited scouting report |
| `/ask` | Natural-language agent entry point |

### 7.2 Streamlit pages

1. Player Explorer
2. Role Ranking
3. Compare
4. AI Scouting Report
5. Data & Method

The UI always displays the active pool, season, minimum-minutes rule and data version. It never hides the data limitation.

### 7.3 Latency targets

- `/players`, `/rank`, `/compare`: **p95 < 300 ms** on warm requests.
- `/ask` and `/report`: separate target because they call an LLM; aim for **< 10 s** with a loading state and timeout handling.
- Do not mix LLM latency into the 300 ms target; that would make the evaluation unrealistic.

---

## 8. Architecture

```mermaid
flowchart LR
    SB["StatsBomb Open Data<br/>pinned commit"] --> ING["Ingest + manifest"]
    ING --> PM["player_match"]
    PM --> PS["player_season"]
    PS --> PF["role percentiles"]
    PF --> STORE[("SQLite / Parquet")]
    PF --> RANK["Ranking engine"]
    STORE --> API["FastAPI"]
    RANK --> API
    API --> AGENT["LangGraph agent"]
    KB[("ChromaDB<br/>qualitative knowledge")] --> AGENT
    AGENT --> API
    API --> UI["Streamlit"]
    GH["GitHub + Actions"] --> CI["CI: lint + tests"]
    CI --> CD["CD: Docker Hub + deploy"]
    CD --> API
    CD --> UI
    API --> MLF["MLflow<br/>configs + evaluations"]
    API --> MON["Monitoring<br/>drift + latency + answer checks"]
```

### Request flow

```text
Streamlit → FastAPI → LangGraph agent → tools
          → ranking engine + player store
          → verification
          → cited report
```

---

## 9. Repository Structure

```text
scout-ai/
├── data/
│   ├── raw/                 # not committed: restored by `make raw-data`
│   ├── manifest.json        # committed: pinned source + 2,288 match IDs
│   ├── processed/           # player_match.csv, player_season.csv (gitignored, DVC)
│   └── reference/           # drift reference snapshot
├── configs/
│   ├── source.yaml          # pinned StatsBomb commit
│   ├── pools.yaml
│   ├── roles.yaml
│   └── ranking/             # per-role weights
├── docs/
│   ├── data_dictionary.md    # player_match columns + metric definitions (implemented)
│   ├── statsbomb_level0.md   # raw-layer audit (implemented)
│   ├── data_setup.md         # what is committed, fetch, DVC, CI (implemented)
│   ├── age_enrichment.md
│   ├── model_card.md
│   └── demo_script.md
├── scoutai/
│   ├── data/                # pool scope from configs/pools.yaml (implemented)
│   ├── ingest/              # manifest, validation (manifest implemented)
│   ├── features/            # minutes + player_match + player_season (implemented)
│   ├── identity/            # StatsBomb -> Wikidata identity and age (implemented)
│   ├── ranking/             # scoring, comparison, sensitivity
│   ├── agent/               # LangGraph, tools, verification
│   ├── api/                 # FastAPI
│   ├── web/                 # Streamlit
│   └── monitoring/          # drift, structured logs
├── scripts/                 # raw-data fetch, audit, extraction and enrichment jobs
├── tests/
│   ├── identity/            # implemented: StatsBomb -> Wikidata identity and age
│   ├── data/                # pool config tests
│   ├── ingest/              # manifest tests
│   ├── features/            # minutes, player_match, player_season tests
│   ├── ranking/
│   ├── api/
│   ├── agent/
│   └── integration/
├── .github/workflows/       # ci.yml, cd.yml, drift.yml
├── docker/                  # api, web
├── docker-compose.yml
├── Makefile                 # data, test, up, eval
├── pyproject.toml
└── README.md
```

---

## 10. MLOps Practices

| Practice | Tool | How it is used | Artifact |
|---|---|---|---|
| Version control | GitHub | Feature branches, protected `main`, reviewed PRs | PR history, tagged release |
| Data versioning | DVC + pinned source commit | Raw files restored from `configs/source.yaml` via `make raw-data`; DVC tracks manifest and processed artifacts | `dvc.yaml`, remote, reproducible checkout |
| Code quality | pre-commit + Ruff/Black | Format and lint before commit and in CI | Clean CI log |
| Testing | pytest + coverage | Data, features, ranking, API, agent, RAG | Coverage report |
| CI | GitHub Actions | Lint + tests on every PR, blocking merge | Green checks |
| CD | GitHub Actions + Docker Hub | Build, push and deploy on merge to `main` | Automated deployment |
| Containers | Docker + compose | `api` and `web`; compose for local parity | Images on Docker Hub |
| Serving | FastAPI | Pydantic validation, OpenAPI docs | `/docs` |
| UI | Streamlit | Calls the API, never the store directly | Five pages |
| Tracking | MLflow | Logs ranking configs, weights, evaluation runs, RAG eval | Experiment history |
| Monitoring | Structured logs + drift job | Player-table drift, latency, error rate, verification failures | Drift report on F5 |
| Reproducibility | Manifest + DVC + Makefile | One-command data rebuild | `make data` |

**Important framing:** this project does not train a predictive model in v1. MLflow tracks ranking configurations and evaluation runs, not a neural network. State this explicitly in the presentation so the MLOps story is honest.

---

## 11. Testing and Evaluation

### 11.1 Test matrix

| Area | Tests |
|---|---|
| Data | Schema validation, orphan-match check, duplicate match/player check, minutes reconciliation, per-90 maths, role mapping, pool separation |
| Identity | Name/nationality/club normalisation, candidate scoring, confidence tiers, Joaquín/Vicente Gómez regressions, age precision and plausibility |
| Ranking | Weights sum to 1, score in [0, 100], contribution sum equals score, deterministic output, sensitivity bounds |
| API | Contract tests, invalid filters, empty results, error handling, warm p95 latency |
| Agent | Tool selection, unsupported-filter handling, unknown-player handling, number traceability, fail-closed behaviour |
| RAG | Fixed question set, top-3 relevance, citation presence |
| Integration | Explorer → rank → compare → report end to end |

Target: **≥ 80% coverage on `scoutai/`** (excluding the Streamlit presentation layer, which is covered by integration tests).

### 11.2 Evaluation metrics

| Layer | Metric | Target |
|---|---|---|
| Ranking | Agreement with an expert equal-weight baseline (Spearman / top-K overlap) | Report honestly; no accuracy claim |
| Ranking | Weight sensitivity (±20%) | Rank stability reported per role |
| RAG | Top-3 retrieval relevance on a fixed question set | ≥ 80% |
| Reports | Claims backed by tool output | 100% |
| API | Warm p95 latency for deterministic endpoints | < 300 ms |
| Agent | `/ask` end-to-end latency | < 10 s, with timeout |
| Quality | Test coverage on `scoutai/` | ≥ 80% |
| Process | CI green on `main`, deploy on merge, one-command reproducibility | 100% |

---

## 12. Team Roles

| Member | Owns | Supports |
|---|---|---|
| **Ahmed Medhat** | StatsBomb pipeline, DVC, per-90 aggregation, position tagging, role feature profiles, data dictionary | Data tests, drift reference |
| **Ramez Emad** | Weighted scoring engine, comparison, sensitivity analysis, MLflow tracking | Ranking UI data, evaluation |
| **Abdulrahman Ismail** | LangGraph workflow, agent tools, LLM integration, ChromaDB retrieval, answer-quality tests | API contract for `/ask` |
| **Omar Amr** | FastAPI, Streamlit dashboard, integration tests, demo script | UI polish, error states |
| **Youssef Helmy** | CI/CD, Docker images, deployment, secrets, monitoring and drift checks | Repo setup, local compose |

Team rules:

1. Weekly 30-minute sync; each member explains one other member's component.
2. Rotating PR reviewers.
3. Final demo rotation: each member narrates a different pipeline stage.
4. Any scope change is recorded in this plan before implementation.

---

## 13. Six-Week Execution Plan

### Week 1 — Data audit, scope freeze and foundations

| Owner | Tasks |
|---|---|
| Ahmed | Resolve the 274 orphan event files (exclude + report); build `manifest.json`; EDA on selected pools; document missing fields and metric availability (`docs/statsbomb_level0.md`, `make audit`) |
| Ramez | Draft role/metric catalogue v0; equal-weight baseline; ranking config schema |
| Abdulrahman | Draft agent contract; RAG document list; question set for retrieval evaluation |
| Omar | API/UI skeleton; page map; error-state design |
| Youssef | Repo structure, pre-commit, CI v0, DVC init, branch protection |

**Milestone:** scope frozen; data audit committed; manifest reproducible; CI v0 green.

**Quality gate:** every selected match has events + lineups + metadata; pool counts documented; no unresolved orphan matches.

### Week 2 — Data pipeline and scoring v1 (MID first)

| Owner | Tasks |
|---|---|
| Ahmed | `player_match` and `player_season` pipelines; minutes reconciliation; data tests; data dictionary v1; age enrichment table (`player_identity`) with confidence tiers and review queue |
| Ramez | MID ranking v1; score contributions; sensitivity script; MLflow logging |
| Abdulrahman | ChromaDB ingestion; retrieval evaluation harness |
| Omar | Player Explorer + MID Ranking page against the local store |
| Youssef | CI v1 blocking; DVC remote; Docker dev skeleton |

**Milestone:** `make data` rebuilds the processed dataset; MID ranking works end to end.

**Quality gate:** data tests green; per-90 maths verified; no duplicate player-season rows; age identity validation has zero structural errors and every rejected row carries a review reason; MID has enough eligible players for a top-10 list.

### Week 3 — All roles, RAG and agent

| Owner | Tasks |
|---|---|
| Ahmed | Map all eight roles; add Pool B (`women_club_2023_24`); role coverage report |
| Ramez | All role presets; compare engine; sensitivity outputs |
| Abdulrahman | LangGraph workflow; tools; number verification; answer-quality tests |
| Omar | Compare and AI Report pages |
| Youssef | MLflow integration; container images v1 |

**Milestone:** all roles rank correctly; agent produces a cited report from tool output.

**Quality gate:** 100% of numbers in a 20-case report test trace to tool output; every role has enough players for a top-10 list; Pool A and Pool B never mix.

### Week 4 — API integration and deployment v1

| Owner | Tasks |
|---|---|
| Omar | Full API + Streamlit integration; integration tests; demo script v1 |
| Abdulrahman | `/ask` endpoint, timeouts, retries, graceful degradation |
| Ramez | Ranking metadata exposed to UI; evaluation dashboard data |
| Ahmed | Store optimisation; data version surfaced in `/metadata` |
| Youssef | CD pipeline; Docker Hub; Render/HF deployment; secrets |

**Milestone:** public URL with the full flow working.

**Quality gate:** deploy-on-merge works; API contract tests pass; warm latency target met for deterministic endpoints.

### Week 5 — Monitoring, evaluation and hardening

| Owner | Tasks |
|---|---|
| Youssef | Drift job; structured logs; latency/error monitoring; F5 status |
| Ahmed | Freeze drift reference data; final data dictionary; model card equivalent |
| Ramez | Final ranking evaluation; sensitivity artifacts in MLflow |
| Abdulrahman | RAG evaluation; agent hardening; failure cases |
| Omar | UI polish; accessibility/empty states; demo script v2 |

**Milestone:** monitoring live with a real drift artifact; evaluation report complete.

**Quality gate:** coverage ≥ 80% on `scoutai/`; RAG top-3 ≥ 80%; claim traceability 100%; no unresolved P1 bugs.

### Week 6 — Polish, documentation and delivery

| Owner | Tasks |
|---|---|
| All | Feature freeze; bug bash; final rehearsal |
| Omar | Final demo script; recorded backup demo |
| Youssef | Deployment stability; deployment docs |
| Ahmed/Ramez | Final data/evaluation docs |
| Abdulrahman | Final agent/RAG docs |
| All | Tag `v1.0.0`; final presentation |

**Milestone:** final presentation + live demo + recorded backup + tagged release.

**Quality gate:** every member can run the pipeline from a clean checkout; every member can explain one stage they did not own.

### Critical path

```text
Week 1 data audit → Week 2 pipeline + MID ranking → Week 3 all roles + agent
→ Week 4 deploy → Week 5 evaluation/monitoring → Week 6 delivery
```

### Scope-cut order if the timeline slips

1. Drop Pool B (`women_club_2023_24`); keep Pool A and ship the full MLOps loop.
2. Reduce specialised roles to the four groups (GK/DEF/MID/FWD) while keeping all positions covered.
3. Limit RAG to role definitions + metric glossary.
4. Simplify the sensitivity UI; keep the script and artifacts.
5. Reduce monitoring to the drift job + basic latency/error logs.

**Never cut:** tests, CI/CD, Docker, deployment, number verification.

---

## 14. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Orphan event files contaminate the dataset | Resolve in Week 1; fail ingestion on unmatched IDs |
| Age enrichment attaches the wrong person | Evidence-based acceptance (club + nationality + exact name); nickname-only matches rejected; confidence tiers; manual review sample; unknown stays unknown |
| 900-minute filter removes tournament players | Do not rank tournament pools in v1; use club pools only |
| Cross-pool comparison is unfair | Separate pool IDs; UI blocks cross-pool compare; test enforces separation |
| Metric definitions are ambiguous | Freeze definitions in the data dictionary; test the calculations |
| LLM hallucinates a number | Tool-only numbers; verification step; fail closed |
| LLM latency and cost | Small model, caching, timeout, separate p95 target, loading state |
| Free-tier cold starts | Warm-up request, local compose fallback, recorded demo |
| Scope overload | Use the scope-cut order; protect the MLOps loop |
| No ground truth for scouting quality | Expert baseline + sensitivity analysis; no accuracy claims |

---

## 15. Deliverables

1. GitHub repository with PR history, CI/CD workflows and tagged release.
2. DVC-versioned selected raw data, manifest and processed datasets.
3. Documented role profiles, metric definitions and data dictionary.
4. MLflow experiment history for ranking configurations and evaluations.
5. Dockerised `api` and `web` images on Docker Hub.
6. Deployed web application with a public URL.
7. Test suite with coverage report.
8. Drift/monitoring report surfaced in the app.
9. Documentation: README, data dictionary, model card equivalent, demo script.
10. Final presentation with a recorded backup demo.

---

## 16. Definition of Done

- `make data` rebuilds the processed dataset from the pinned manifest.
- `make test` passes with ≥ 80% coverage on `scoutai/`.
- `make up` runs the full stack locally with Docker Compose.
- The public URL serves F1–F5.
- The agent report passes the number-traceability test.
- CI is green on `main`; merging to `main` deploys automatically.
- A drift report and an evaluation report are available as artifacts.
- Every team member can explain the data pipeline, ranking engine, agent, API and deployment.
