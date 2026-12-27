"""Start the scouting FastAPI server locally.

    python scripts/run_api.py --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import argparse

import uvicorn


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)
    uvicorn.run("scoutai.api.server:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
