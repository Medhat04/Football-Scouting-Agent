# MLOps, Docker and deployment

This project **does not train a predictive model in v1**. Ranking v1 is a
deterministic equal-weight mean of within-group percentiles. CI/CD, monitoring
and evaluation therefore track **data/config versions, correctness and
latency**, not model training or accuracy claims.

## What happens, step by step

1. **Pinned runtime snapshot (`data/runtime/`)**
   - `player_season.csv` (4,286 rows) and `ranking.csv` (2,194 rows) are the
     only two tables the API reads (~2.5 MB total).
   - `data/runtime/snapshot.json` stores their SHA256 hashes, row counts and
     the pinned StatsBomb commit from `configs/source.yaml`
     (`4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`).
   - Raw data (6.80 GiB) stays uncommitted; `make raw-data` + `make data`
     reproduce everything. `make runtime` refreshes this small snapshot from
     `data/processed/`, and `make runtime-check` verifies its hashes.
   - On clean checkouts, CI and Docker use `data/runtime/` directly.

2. **CI (`.github/workflows/ci.yml`)** — runs on every push and PR, free:
   - `ruff check scoutai tests scripts`
   - `pytest --cov=scoutai --cov-fail-under=80`
   - `python scripts/build_manifest.py --check-committed`
   - `python scripts/sync_runtime.py --check`
   - FastAPI smoke test on the pinned snapshot (`/health`, `/metadata`, `/rank`)

3. **Docker (`docker/Dockerfile.api`, `docker/Dockerfile.web`, `docker-compose.yml`)**
   - Two slim Python 3.11 images running as a non-root user.
   - The API image sets `SCOUTAI_SEASON_CSV` / `SCOUTAI_RANKING_CSV` to the
     pinned runtime snapshot and exposes port 8000 with a healthcheck.
   - The UI image exposes port 8501 and points `SCOUTAI_API_URL` at `http://api:8000`.
   - `.env` is excluded by `.dockerignore` and never baked into an image.
     `docker-compose.yml` passes `GEMINI_API_KEY` at runtime only, from the
     local `.env` (empty by default; `/ask` offline mode needs no key).

   Run locally (Docker Desktop must be running):

   ```bash
   make up
   # API: http://127.0.0.1:8000   UI: http://localhost:8501
   ```

4. **CD (`.github/workflows/cd.yml`)** — runs only after a merge to `main`, free:
   - Re-runs CI first.
   - Builds and pushes `ghcr.io/<owner>/scoutai-api:latest` and
     `ghcr.io/<owner>/scoutai-web:latest` (also tagged with the commit SHA)
     using GitHub Container Registry and the built-in `GITHUB_TOKEN`.
   - No Docker Hub account, card or paid hosting required.
   - Deploying those two images is one `docker compose up` on any free host;
     if you later pick a free hosting service, add a deploy step with its token.

5. **Drift & evaluation (`.github/workflows/drift.yml`)** — weekly + manual (F5):
   - `scripts/sync_runtime.py --check` verifies snapshot integrity.
   - `scripts/log_eval.py` writes a JSON evaluation ledger with the pinned
     commit, table hashes, ranking sensitivity summary, age validation summary
     and the project's honesty claims.
   - On a runner that has `data/processed/` from `make data`,
     `scripts/check_drift.py` compares live tables with the pinned snapshot
     (hashes, row counts, top-10 Jaccard per `(pool, role)`) and exits 1 on drift.

6. **Monitoring in the API**
   - Structured JSON log line per request (`method`, `path`, `status`,
     `duration_ms`, `deterministic`) via the `scoutai.api` logger.
   - `GET /metrics` returns request/error counts, by-path/by-status counters,
     p50/p95 latency **separately for deterministic endpoints and LLM
     endpoints** (targets: 300 ms deterministic p95, 10 s LLM p95).
   - No paid monitoring service or external telemetry is used; Streamlit usage
     stats are disabled in Docker.

7. **MLflow (optional)**
   - `python scripts/log_eval.py --mlflow` logs the config hashes and evaluation
     JSON to MLflow **if** `mlflow` is installed (`pip install mlflow`).
   - MLflow is not a default dependency and tracks configs/evaluation runs,
     not a neural network.
