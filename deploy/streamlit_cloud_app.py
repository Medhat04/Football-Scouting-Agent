"""Single-process entrypoint for Streamlit Community Cloud.

Starts the FastAPI backend once in a background daemon thread on localhost and
then runs the existing Streamlit UI unchanged against that local API.
"""

from __future__ import annotations

import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

API_HOST = "127.0.0.1"
API_PORT = int(os.getenv("SCOUTAI_INTERNAL_API_PORT", "8000"))
API_URL = f"http://{API_HOST}:{API_PORT}"

os.environ.setdefault("SCOUTAI_SEASON_CSV", str(ROOT / "data" / "runtime" / "player_season.csv"))
os.environ.setdefault("SCOUTAI_RANKING_CSV", str(ROOT / "data" / "runtime" / "ranking.csv"))
os.environ.setdefault("SCOUTAI_API_URL", API_URL)

_API_LOCK = threading.Lock()
_API_THREAD: threading.Thread | None = None


def _load_streamlit_secrets() -> None:
    """Forward optional Gemini settings from Streamlit Cloud secrets to os.environ."""
    import streamlit as st
    from streamlit.errors import StreamlitSecretNotFoundError

    for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if name in os.environ:
            continue
        try:
            value = st.secrets.get(name)
        except (StreamlitSecretNotFoundError, FileNotFoundError, KeyError):
            return
        if value:
            os.environ[name] = str(value)


def _api_healthy() -> bool:
    try:
        with urllib.request.urlopen(f"{API_URL}/health", timeout=1) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _run_api_server() -> None:
    import uvicorn

    config = uvicorn.Config(
        "scoutai.api.server:app",
        host=API_HOST,
        port=API_PORT,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    server.run()


def ensure_api_running(timeout_seconds: float = 20.0) -> None:
    """Start the local FastAPI server once per process and wait until healthy."""
    global _API_THREAD
    if _api_healthy():
        return
    with _API_LOCK:
        if _api_healthy():
            return
        if _API_THREAD is None or not _API_THREAD.is_alive():
            _API_THREAD = threading.Thread(target=_run_api_server, name="scoutai-api", daemon=True)
            _API_THREAD.start()
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if _api_healthy():
                return
            time.sleep(0.25)
    raise RuntimeError(f"FastAPI backend did not become healthy at {API_URL}/health within {timeout_seconds}s")


_load_streamlit_secrets()
ensure_api_running()

from ui.streamlit_app import main

main()
