.PHONY: install test coverage lint audit raw-data manifest player-match validate-player-match player-season ranking sensitivity data age-players age-enrich age-offline age-validate runtime runtime-check drift eval up clean

PYTHON ?= python

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest --cov=scoutai --cov-fail-under=80

coverage:
	$(PYTHON) -m pytest --cov=scoutai --cov-report=term-missing --cov-report=html

lint:
	$(PYTHON) -m ruff check scoutai tests scripts

audit:
	$(PYTHON) scripts/audit_raw_data.py

raw-data:
	$(PYTHON) scripts/fetch_raw_data.py

manifest:
	$(PYTHON) scripts/build_manifest.py

player-match:
	$(PYTHON) scripts/build_player_match.py

validate-player-match:
	$(PYTHON) scripts/validate_player_match.py

player-season: player-match
	$(PYTHON) scripts/build_player_season.py

ranking: player-season
	$(PYTHON) scripts/build_ranking.py

sensitivity: ranking
	$(PYTHON) scripts/ranking_sensitivity.py --all-weights

data: validate-player-match ranking

age-players:
	$(PYTHON) scripts/extract_age_players.py

age-enrich:
	$(PYTHON) scripts/wikidata_age_map.py

age-offline:
	$(PYTHON) scripts/wikidata_age_map.py --offline

age-validate:
	$(PYTHON) scripts/validate_age_mapping.py

runtime: ranking
	$(PYTHON) scripts/sync_runtime.py

runtime-check:
	$(PYTHON) scripts/sync_runtime.py --check

drift:
	$(PYTHON) scripts/check_drift.py

eval:
	$(PYTHON) scripts/log_eval.py

up:
	docker compose up --build

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ('.pytest_cache', 'htmlcov', '.coverage')]"
