"""Start the Streamlit UI against the scouting API.

    python scripts/run_ui.py
    SCOUTAI_API_URL=http://127.0.0.1:8000 python scripts/run_ui.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit.web.cli as stcli


def main() -> None:
    app_path = Path(__file__).resolve().parents[1] / "ui" / "streamlit_app.py"
    sys.argv = ["streamlit", "run", str(app_path), "--server.headless=true"]
    stcli.main()


if __name__ == "__main__":
    main()
