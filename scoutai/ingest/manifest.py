"""The dataset manifest: the contract between raw files and every number.

The manifest is a small, deterministic JSON file that answers three questions:

* which upstream snapshot was used (repo + commit),
* which matches are in scope (2,288 ids, split by pool),
* what was deliberately excluded (orphan files, 360 data).

Ingestion walks ``manifest["scope"][pool]["match_ids"]`` and never globs the
raw folder, so a new or orphan file cannot silently enter a ranking.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from scoutai.data.pools import PoolSet
from scoutai.data.source import SourcePin

MANIFEST_VERSION = 1


class ManifestError(RuntimeError):
    """Raised when the raw checkout cannot produce a valid manifest."""


@dataclass(frozen=True)
class MatchRecord:
    """One in-scope match and the pool it belongs to."""

    match_id: int
    competition_id: int
    season_id: int
    pool: str
    match_date: str


def matches_path(raw_dir: Path, competition_id: int, season_id: int) -> Path:
    return raw_dir / "data" / "matches" / str(competition_id) / f"{season_id}.json"


def index_matches(pools: PoolSet, raw_dir: Path) -> tuple[dict[int, MatchRecord], list[int]]:
    """Read the in-scope ``matches`` files and index them by ``match_id``.

    Returns the index and any duplicated ids. A duplicate is a hard problem:
    the same match cannot belong to two competitions or two pools.
    """
    records: dict[int, MatchRecord] = {}
    duplicates: list[int] = []

    for competition_id, season_id in sorted(pools.match_keys):
        pool_name = pools.pool_for(competition_id, season_id)
        if pool_name is None:  # pragma: no cover - guaranteed by match_keys
            raise ManifestError(f"{competition_id}/{season_id} is not assigned to a pool")
        path = matches_path(raw_dir, competition_id, season_id)
        if not path.is_file():
            raise ManifestError(f"missing match metadata: {path}")

        for row in json.loads(path.read_text(encoding="utf-8")):
            match_id = int(row["match_id"])
            if match_id in records:
                duplicates.append(match_id)
                continue
            embedded = row.get("competition", {})
            if "competition_id" in embedded and int(embedded["competition_id"]) != competition_id:
                raise ManifestError(
                    f"match {match_id} claims competition {embedded['competition_id']} but is stored under {competition_id}"
                )
            records[match_id] = MatchRecord(
                match_id=match_id,
                competition_id=competition_id,
                season_id=season_id,
                pool=pool_name,
                match_date=row.get("match_date", ""),
            )
    return records, duplicates


def index_all_match_ids(raw_dir: Path) -> set[int]:
    """Every match id that has a row in any ``matches`` file, not just our pools.

    This is needed to tell two very different exclusions apart:

    * a match in another competition (valid data, simply out of scope);
    * an event/lineup pair with no metadata row at all (an orphan).
    """
    ids: set[int] = set()
    for path in (raw_dir / "data" / "matches").glob("*/*.json"):
        for row in json.loads(path.read_text(encoding="utf-8")):
            ids.add(int(row["match_id"]))
    return ids


def inventory(raw_dir: Path, match_ids: set[int], metadata_ids: set[int] | None = None) -> dict:
    """Presence, size and exclusions of events/lineups for the selected matches."""
    known = set(match_ids if metadata_ids is None else metadata_ids)

    def scan(folder: str) -> dict:
        files = {int(path.stem): path for path in (raw_dir / "data" / folder).glob("*.json")}
        present = sorted(match_ids & files.keys())
        missing = sorted(match_ids - files.keys())
        orphans = sorted(files.keys() - known)
        out_of_scope = sorted((files.keys() & known) - match_ids)
        return {
            "expected": len(match_ids),
            "present": len(present),
            "bytes": sum(files[match_id].stat().st_size for match_id in present),
            "missing_ids": missing,
            "orphan_ids": orphans,
            "out_of_scope_ids": out_of_scope,
        }

    return {"events": scan("events"), "lineups": scan("lineups")}


def build_manifest(pin: SourcePin, pools: PoolSet, raw_dir: Path) -> dict:
    """Build the deterministic manifest payload; raise if a selected match is broken."""
    records, duplicates = index_matches(pools, raw_dir)
    metadata_ids = index_all_match_ids(raw_dir)
    scan = inventory(raw_dir, set(records), metadata_ids)

    for kind, stats in scan.items():
        if stats["missing_ids"]:
            preview = stats["missing_ids"][:5]
            raise ManifestError(f"{len(stats['missing_ids'])} matches have no {kind} file, first: {preview}")
    if duplicates:
        raise ManifestError(f"{len(duplicates)} duplicated match ids, first: {sorted(duplicates)[:5]}")

    pool_blocks: dict[str, dict] = {}
    for name, pool in pools.pools.items():
        ids = sorted(match_id for match_id, record in records.items() if record.pool == name)
        competitions = []
        for competition in pool.competitions:
            competitions.append(
                {
                    "competition_id": competition.competition_id,
                    "season_id": competition.season_id,
                    "competition_name": competition.competition_name,
                    "season_name": competition.season_name,
                    "matches": sum(
                        1
                        for record in records.values()
                        if (record.competition_id, record.season_id) == competition.key
                    ),
                }
            )
        pool_blocks[name] = {
            "label": pool.label,
            "gender": pool.gender,
            "matches": len(ids),
            "match_ids": ids,
            "competition_seasons": competitions,
        }

    metadata_files = [raw_dir / "data" / "competitions.json"]
    metadata_files += [
        matches_path(raw_dir, competition_id, season_id)
        for competition_id, season_id in sorted(pools.match_keys)
    ]

    return {
        "manifest_version": MANIFEST_VERSION,
        "source": {
            "repo": pin.repo,
            "commit": pin.commit,
            "snapshot_date": pin.snapshot_date,
        },
        "scope": {
            "min_minutes": pools.min_minutes,
            "pools": pool_blocks,
        },
        "files": {
            "metadata": {
                "expected": len(metadata_files),
                "present": sum(1 for path in metadata_files if path.is_file()),
                "bytes": sum(path.stat().st_size for path in metadata_files if path.is_file()),
            },
            "events": {
                "expected": scan["events"]["expected"],
                "present": scan["events"]["present"],
                "bytes": scan["events"]["bytes"],
            },
            "lineups": {
                "expected": scan["lineups"]["expected"],
                "present": scan["lineups"]["present"],
                "bytes": scan["lineups"]["bytes"],
            },
        },
        "exclusions": {
            "matches_without_metadata": len(scan["events"]["orphan_ids"]),
            "reason": "no row in matches metadata; the competition cannot be proven",
            "orphan_ids": scan["events"]["orphan_ids"],
            "matches_outside_pools": len(scan["events"]["out_of_scope_ids"]),
            "out_of_scope_reason": "valid metadata, but the competition-season is not in configs/pools.yaml",
            "out_of_scope_ids": scan["events"]["out_of_scope_ids"],
            "three_sixty": "excluded: 0 coverage in either pool",
        },
    }


def manifest_text(payload: dict) -> str:
    """Canonical serialisation: rebuilds are byte-identical."""
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def write_manifest(payload: dict, path: Path) -> int:
    """Write the manifest atomically; return the number of bytes written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = manifest_text(payload).encode("utf-8")
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_bytes(data)
    temp.replace(path)
    return len(data)


def check_manifest(payload: dict, path: Path) -> None:
    """Raise when the manifest on disk differs from a fresh build."""
    if not path.is_file():
        raise ManifestError(f"manifest not found: {path}")
    expected = manifest_text(payload).encode("utf-8")
    # Git may check out the committed file with CRLF on Windows; line endings
    # are not part of the manifest contract, its content is.
    actual = path.read_bytes().replace(b"\r\n", b"\n")
    if actual != expected:
        raise ManifestError(f"manifest is stale: {path} differs from a fresh build; rerun build_manifest.py")


def check_committed_manifest(path: Path, pin: SourcePin, pools: PoolSet) -> dict:
    """Validate the committed manifest against the config pins without raw data.

    CI runs on a clean checkout where the 6.8 GiB raw snapshot is absent. This
    check verifies the contract that does not require raw files: source pin,
    pool definitions, competition seasons, match-id sets and file counts.
    """
    if not path.is_file():
        raise ManifestError(f"manifest not found: {path}")
    try:
        payload = json.loads(path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ManifestError(f"manifest is not valid JSON: {path}: {error}") from error

    expected_source = {"repo": pin.repo, "commit": pin.commit, "snapshot_date": pin.snapshot_date}
    if payload.get("source") != expected_source:
        raise ManifestError("manifest source does not match configs/source.yaml")
    if payload.get("manifest_version") != MANIFEST_VERSION:
        raise ManifestError("manifest version mismatch")

    scope = payload.get("scope", {})
    if scope.get("min_minutes") != pools.min_minutes:
        raise ManifestError("manifest min_minutes does not match configs/pools.yaml")
    pool_blocks = scope.get("pools", {})
    if set(pool_blocks) != set(pools.pools):
        raise ManifestError("manifest pools do not match configs/pools.yaml")

    total_matches = 0
    for name, pool in pools.pools.items():
        block = pool_blocks[name]
        ids = block.get("match_ids", [])
        if block.get("label") != pool.label or block.get("gender") != pool.gender:
            raise ManifestError(f"manifest pool metadata differs for {name}")
        if len(ids) != len(set(ids)) or ids != sorted(ids):
            raise ManifestError(f"manifest match_ids for {name} are not unique and sorted")
        if block.get("matches") != len(ids):
            raise ManifestError(f"manifest match count differs for {name}")
        expected_competitions = [
            {
                "competition_id": competition.competition_id,
                "season_id": competition.season_id,
                "competition_name": competition.competition_name,
                "season_name": competition.season_name,
            }
            for competition in pool.competitions
        ]
        # Compare competition-season keys and names in config order.
        actual_competitions = [
            {key: entry.get(key) for key in ("competition_id", "season_id", "competition_name", "season_name")}
            for entry in block.get("competition_seasons", [])
        ]
        if actual_competitions != expected_competitions:
            raise ManifestError(f"manifest competition seasons differ for {name}")
        if sum(entry.get("matches", 0) for entry in block.get("competition_seasons", [])) != len(ids):
            raise ManifestError(f"manifest competition match totals differ for {name}")
        total_matches += len(ids)

    files = payload.get("files", {})
    expected_metadata = 1 + len(pools.match_keys)
    for kind in ("events", "lineups"):
        block = files.get(kind, {})
        if block.get("expected") != total_matches or block.get("present") != total_matches:
            raise ManifestError(f"manifest {kind} counts are incomplete")
    if files.get("metadata", {}).get("expected") != expected_metadata:
        raise ManifestError("manifest metadata count differs from configs/pools.yaml")
    return payload
