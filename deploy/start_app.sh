#!/usr/bin/env bash
set -euo pipefail

# Single-container deployment: FastAPI backend on localhost:8000 + Streamlit UI
# on the hosting platform's public port (HF Spaces sets PORT=7860, Render sets PORT).
export STREAMLIT_SERVER_PORT="${PORT:-${STREAMLIT_SERVER_PORT:-7860}}"

python scripts/run_api.py --host 127.0.0.1 --port 8000 &
API_PID=$!

for _ in $(seq 1 60); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=1)" 2>/dev/null; then
    break
  fi
  sleep 1
done

if ! python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" 2>/dev/null; then
  echo "API failed to start" >&2
  kill "$API_PID" 2>/dev/null || true
  exit 1
fi

exec python scripts/run_ui.py
