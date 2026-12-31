"""Stage and publish the scouting app as a Hugging Face Space (Docker SDK).

The Space runs the FastAPI backend and the Streamlit UI in the same container:
Streamlit is served on the Space's public port 7860 and calls the local API.

    hf auth login
    python scripts/deploy_hf_space.py --wait

Optional live Gemini reports:
    GEMINI_API_KEY=... python scripts/deploy_hf_space.py --set-gemini-secret
"""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]
SPACE_FILES = ("Dockerfile", "README.md")
COPY_DIRS = ("configs", "data/runtime", "scoutai", "ui", "scripts")
COPY_FILES = ("pyproject.toml",)


def stage(destination: Path) -> int:
    """Copy only the files needed to build and run the Space (never .env or tests)."""
    destination.mkdir(parents=True, exist_ok=True)
    for name in COPY_FILES:
        shutil.copy2(ROOT / name, destination / name)
    for rel in COPY_DIRS:
        src = ROOT / rel
        dst = destination / rel
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env"))
    for name in SPACE_FILES:
        shutil.copy2(ROOT / "deploy" / "hf_space" / name, destination / name)
    (destination / "deploy").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "deploy" / "start_app.sh", destination / "deploy" / "start_app.sh")
    return sum(1 for path in destination.rglob("*") if path.is_file())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space-id", default="medhat04/football-scouting-agent")
    parser.add_argument("--token-env", default="HF_TOKEN", help="Env var holding an HF write token")
    parser.add_argument("--set-gemini-secret", action="store_true")
    parser.add_argument("--wait", action="store_true", help="Wait for the Space to build and start")
    parser.add_argument("--dry-run", action="store_true", help="Stage locally without uploading")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="scoutai-hf-space-") as tmp:
        staged = Path(tmp) / "space"
        count = stage(staged)
        print(f"Staged {count} files for {args.space_id}")
        if args.dry_run:
            print("Dry run only; nothing uploaded.")
            return

        token = os.getenv(args.token_env)
        api = HfApi()
        print(f"Ensuring Docker Space {args.space_id} exists...")
        api.create_repo(
            repo_id=args.space_id,
            repo_type="space",
            space_sdk="docker",
            private=False,
            exist_ok=True,
            token=token,
        )
        print("Uploading staged files...")
        api.upload_folder(
            repo_id=args.space_id,
            repo_type="space",
            folder_path=staged,
            commit_message="Deploy Football Scouting Agent (FastAPI + Streamlit)",
            token=token,
        )
        if args.set_gemini_secret:
            gemini_key = os.getenv("GEMINI_API_KEY")
            if not gemini_key:
                parser.error("GEMINI_API_KEY is not set in the environment")
            api.add_space_secret(args.space_id, "GEMINI_API_KEY", gemini_key, token=token)
            print("Set GEMINI_API_KEY Space secret.")
        if args.wait:
            runtime = api.wait_for_space(args.space_id, timeout=900, token=token)
            print("Space runtime state:", runtime.stage, getattr(runtime, "message", "") or "")
        print(f"Space URL: https://huggingface.co/spaces/{args.space_id}")


if __name__ == "__main__":
    main()
