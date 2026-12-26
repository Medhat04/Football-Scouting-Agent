# Agent and qualitative RAG

The agent answers scouting questions in plain Egyptian Arabic using the finished
tables only. It does **not** compute scores, ranks, percentiles or ages, and it
never invents players or numbers.

## What the LLM is allowed to do

- write a short Arabic explanation from tool output;
- use the qualitative knowledge base for definitions and limits.

## What the LLM is not allowed to do

- do arithmetic or create any number;
- compare players across pools;
- rank or compare players who do not meet the 900-minute rule;
- guess an unknown age;
- answer unsupported requests such as market value, salary, contract, or
  current-season / 2026 players.

## Workflow

The workflow is deterministic code in `scoutai/agent/workflow.py`:

1. **Parse** the question (`scoutai/agent/parser.py`): detect intent, pool and
   role. Unsupported filters are refused. Missing pool/role asks for
   clarification instead of guessing.
2. **Call a deterministic tool** (`scoutai/tools/`): `rank_role`,
   `search_players`, `compare_players` or `get_player_profile`.
3. **Retrieve qualitative knowledge** (`scoutai/agent/knowledge.py`): small
   local markdown documents with role definitions, metric definitions, data
   limits and report rules. No player numbers live in this knowledge base.
4. **Draft** with Gemini (`scoutai/agent/llm.py`): the prompt contains the tool
   JSON and the qualitative chunks. The model is told to use only numbers that
   appear in the tool output.
5. **Verify** (`scoutai/agent/verifier.py`): every number in the draft must be
   traceable to the tool payload (or frozen config values such as 900/10/200).
   If a number is not traceable, the agent regenerates once in strict no-number
   mode; if it still fails, it returns `verification_failed` and gives back the
   tool table only.

## Qualitative knowledge base

Files in `scoutai/agent/knowledge/`:

- `pools.md` - the two pools, the 900-minute rule, age-as-context rule.
- `roles.md` - the 9 roles and their plain meaning.
- `metrics.md` - per-90/percentile meaning and data limits (no aerial win rate,
  no 360, no market value, no current-season data).
- `report_rules.md` - traceability and small-group / comparison rules.

Retrieval is deterministic keyword scoring over these local files, so it needs no
vector database and no network. It can be swapped for a vector retriever later
behind the same `retrieve_knowledge(...)` function.

## Gemini setup (free tier)

- Provider: Google AI Studio / Gemini Developer API (`google-genai`).
- Default model: `gemini-3.8-flash` (override with `GEMINI_MODEL`).
- Put the key in `.env` as `GEMINI_API_KEY=...` (or copy `.env.example`).
- `.env` is gitignored and must never be committed.
- No billing/card is required for the free tier; it is rate-limited.

## CLI

```powershell
$env:PYTHONIOENCODING='utf-8'

# Offline: deterministic tool + RAG, no Gemini call
python scripts/run_agent.py --offline "مين أحسن مهاجم في الرجالة؟"

# Real Gemini call (needs GEMINI_API_KEY in .env)
python scripts/run_agent.py "مين أحسن مهاجم في الرجالة؟"
python scripts/run_agent.py --model gemini-3.8-flash "رشحلي DM في الرجالة"
```

## Result statuses

- `ok` - tool ran; report passed number verification (or offline mode returned tool data).
- `needs_clarification` - missing pool/role or ambiguous player.
- `unsupported_filter` - request needs data we do not have (market value, 2026, etc.).
- `tool_refused` - a deterministic guardrail blocked the request (small group, cross-pool, not ranked...).
- `verification_failed` - draft contained untraceable numbers; tool table returned without narrative.
