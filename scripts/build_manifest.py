"""Build ``data/manifest.json`` from the pinned raw checkout.

Usage:
    python scripts/build_manifest.py
    python scripts/build_manifest.py --check              # fail if the committed manifest is stale
    python scripts/build_manifest.py --check-committed    # validate the committed contract without raw data
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from scoutai.data.pools import PROJECT_ROOT, load_pools
from scoutai.data.source import load_source
from scoutai.ingest.manifest import (
    ManifestError,
    build_manifest,
    check_committed_manifest,
    check_manifest,
    manifest_text,
    write_manifest,
)

DEFAULT_RAW = PROJECT_ROOT / "open-data"
DEFAULT_OUT = PROJECT_ROOT / "data" / "manifest.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW, help="raw checkout (default: open-data/)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="manifest path (default: data/manifest.json)")
    parser.add_argument("--check", action="store_true", help="verify the manifest on disk, do not rewrite it")
    parser.add_argument(
        "--check-committed",
        action="store_true",
        help="validate the committed manifest against configs without the raw checkout",
    )
    args = parser.parse_args()

    pin = load_source()
    pools = load_pools()

    if args.check_committed:
        try:
            payload = check_committed_manifest(args.out, pin, pools)
        except ManifestError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
        print(f"committed manifest {payload['manifest_version']} -> {args.out}")
        print(f"  source    {pin.commit} ({pin.snapshot_date})")
        for name, block in payload["scope"]["pools"].items():
            print(f"  {name:<20} matches={block['matches']:>4}  competitions={len(block['competition_seasons'])}")
        print("  check     committed manifest contract OK")
        return 0

    raw_dir = args.raw_dir.resolve()
    if not (raw_dir / "data" / "competitions.json").is_file():
        print(f"ERROR: no raw checkout at {raw_dir}; run `make raw-data` first", file=sys.stderr)
        return 1

    try:
        payload = build_manifest(pin, pools, raw_dir)
        if args.check:
            check_manifest(payload, args.out)
    except ManifestError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    text = manifest_text(payload)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if not args.check:
        size = write_manifest(payload, args.out)

    files = payload["files"]
    print(f"manifest {payload['manifest_version']} -> {args.out}")
    print(f"  source    {pin.commit} ({pin.snapshot_date})")
    for name, block in payload["scope"]["pools"].items():
        print(f"  {name:<20} matches={block['matches']:>4}  competitions={len(block['competition_seasons'])}")
    print(
        f"  files     events={files['events']['present']}/{files['events']['expected']} "
        f"lineups={files['lineups']['present']}/{files['lineups']['expected']} "
        f"metadata={files['metadata']['present']}/{files['metadata']['expected']}"
    )
    total = sum(block["bytes"] for key, block in files.items() if key != "metadata")
    print(f"  raw size  {total / 1024**3:.2f} GiB (events + lineups)")
    print(
        f"  excluded  {payload['exclusions']['matches_without_metadata']} orphan match files, "
        f"{payload['exclusions']['matches_outside_pools']} out-of-scope matches, 360 data"
    )
    if args.check:
        print("  check     manifest is up to date")
    else:
        print(f"  wrote     {size / 1024:.1f} KiB")
    print(f"  sha256    {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
