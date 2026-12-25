"""Restore the in-scope StatsBomb raw files from the pinned commit.

GitHub is not a data store: the raw checkout is ~16 GB and its history pushes
the folder to ~23 GB, far beyond what a normal repository should hold. This
script downloads only what the product uses, from one immutable commit:

* ``data/competitions.json`` and the 9 in-scope ``data/matches/*.json`` files,
* ``data/lineups/{match_id}.json`` and ``data/events/{match_id}.json`` for the
  2,288 matches of the two pools,
* never ``data/three-sixty/`` (0 coverage in the pools) and never the 274
  orphan match files.

Result: ~6.8 GiB instead of ~16 GiB, reproducible from ``configs/source.yaml``.

Usage:
    python scripts/fetch_raw_data.py                  # download / resume
    python scripts/fetch_raw_data.py --check          # verify a local checkout
    python scripts/fetch_raw_data.py --match-limit 2  # smoke test
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from scoutai.data.pools import PROJECT_ROOT, load_pools
from scoutai.data.source import load_source

DEFAULT_DEST = PROJECT_ROOT / "open-data"
USER_AGENT = "scoutai-data-fetch/0.1 (+https://github.com/)"


class FetchError(RuntimeError):
    """Raised when a pinned file cannot be downloaded or is not valid JSON."""


def download(pin, relative_path: str, dest: Path, retries: int = 3) -> int:
    """Download one pinned file atomically; return its size in bytes."""
    url = pin.raw_url(relative_path)
    target = dest / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".part")

    for attempt in range(1, retries + 1):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=120) as response, temp.open("wb") as handle:
                shutil.copyfileobj(response, handle)
            if temp.stat().st_size < 2:
                raise FetchError("empty payload")
            with temp.open("rb") as handle:
                if handle.read(1) not in (b"[", b"{"):
                    raise FetchError("payload is not JSON")
            temp.replace(target)
            return target.stat().st_size
        except (URLError, OSError, FetchError) as error:
            temp.unlink(missing_ok=True)
            if attempt == retries:
                raise FetchError(f"{relative_path}: {error}") from error
            time.sleep(1.5**attempt)
    raise AssertionError("unreachable")


def match_ids(pools, dest: Path) -> list[str]:
    """Match ids of every in-scope competition-season, read from local files."""
    ids: list[str] = []
    for competition_id, season_id in sorted(pools.match_keys):
        pool_name = pools.pool_for(competition_id, season_id)
        path = dest / "data" / "matches" / str(competition_id) / f"{season_id}.json"
        if not path.is_file():
            raise FetchError(f"missing match metadata {path}; rerun without --check")
        if pool_name is None:
            raise AssertionError(f"{competition_id}/{season_id} is not in any pool")
        ids.extend(str(match["match_id"]) for match in json.loads(path.read_text(encoding="utf-8")))
    return sorted(set(ids))


def expected_files(pools, ids: list[str]) -> list[str]:
    """Relative paths of every file the pipeline needs."""
    files = ["data/competitions.json"]
    for competition_id, season_id in sorted(pools.match_keys):
        files.append(f"data/matches/{competition_id}/{season_id}.json")
    for match_id in ids:
        files.append(f"data/lineups/{match_id}.json")
        files.append(f"data/events/{match_id}.json")
    return files


def check_checkout(pin, dest: Path, pools, ids: list[str]) -> int:
    """Verify an existing checkout against the pin; return the missing-file count."""
    git_dir = dest / ".git"
    if git_dir.exists():
        head = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if head and head != pin.commit:
            print(f"WARNING: local checkout is at {head}, pin is {pin.commit}", file=sys.stderr)
    files = expected_files(pools, ids)
    missing = [rel for rel in files if not (dest / rel).is_file()]
    size_gib = sum((dest / rel).stat().st_size for rel in files if (dest / rel).is_file()) / 1024**3
    print(f"checked {len(files) - len(missing)}/{len(files)} files ({size_gib:.2f} GiB)")
    if missing:
        print(f"missing {len(missing)} files, first: {missing[:3]}", file=sys.stderr)
    return len(missing)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="checkout directory (default: open-data/)")
    parser.add_argument("--workers", type=int, default=12, help="parallel downloads")
    parser.add_argument("--match-limit", type=int, default=0, help="only fetch the first N matches (smoke test)")
    parser.add_argument("--check", action="store_true", help="verify a local checkout, download nothing")
    parser.add_argument("--force", action="store_true", help="re-download files that already exist")
    args = parser.parse_args()

    pin = load_source()
    pools = load_pools()
    dest = args.dest.resolve()
    print(f"source {pin.repo} @ {pin.commit} ({pin.snapshot_date})")

    metadata = ["data/competitions.json"]
    metadata += [
        f"data/matches/{competition_id}/{season_id}.json"
        for competition_id, season_id in sorted(pools.match_keys)
    ]

    if args.check:
        try:
            ids = match_ids(pools, dest)
        except FetchError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
        return 1 if check_checkout(pin, dest, pools, ids) else 0

    downloaded = skipped = 0
    for relative_path in metadata:
        if (dest / relative_path).is_file() and not args.force:
            skipped += 1
            continue
        download(pin, relative_path, dest)
        downloaded += 1

    ids = match_ids(pools, dest)
    if args.match_limit:
        ids = ids[: args.match_limit]
    tasks = [f"data/lineups/{match_id}.json" for match_id in ids]
    tasks += [f"data/events/{match_id}.json" for match_id in ids]

    pending = [rel for rel in tasks if args.force or not (dest / rel).is_file()]
    skipped += len(tasks) - len(pending)
    print(f"{len(ids)} matches | {len(tasks)} files | {len(pending)} to download")

    total_bytes = 0
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(download, pin, rel, dest): rel for rel in pending}
        for index, future in enumerate(as_completed(futures), start=1):
            relative_path = futures[future]
            try:
                total_bytes += future.result()
            except FetchError as error:
                failures.append(str(error))
            if index % 200 == 0 or index == len(pending):
                print(f"  {index}/{len(pending)} files, {total_bytes / 1024**2:.0f} MiB")

    print(f"downloaded {downloaded} metadata files, {len(pending) - len(failures)} data files, skipped {skipped}")
    print(f"new bytes: {total_bytes / 1024**3:.2f} GiB | checkout: {dest}")
    if failures:
        print(f"{len(failures)} downloads failed:", file=sys.stderr)
        for failure in failures[:10]:
            print(f"  {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
