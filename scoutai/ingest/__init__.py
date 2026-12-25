"""Ingestion: manifest construction and raw-file validation."""

from scoutai.ingest.manifest import (
    MANIFEST_VERSION,
    ManifestError,
    MatchRecord,
    build_manifest,
    check_manifest,
    index_all_match_ids,
    index_matches,
    inventory,
    manifest_text,
    matches_path,
    write_manifest,
)

__all__ = [
    "MANIFEST_VERSION",
    "ManifestError",
    "MatchRecord",
    "build_manifest",
    "check_manifest",
    "index_all_match_ids",
    "index_matches",
    "inventory",
    "manifest_text",
    "matches_path",
    "write_manifest",
]
