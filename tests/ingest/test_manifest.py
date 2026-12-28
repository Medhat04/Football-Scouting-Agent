"""Tests for manifest construction and raw-file inventory."""

import json

import pytest

from scoutai.data.pools import PROJECT_ROOT, Competition, Pool, PoolSet, load_pools
from scoutai.data.source import SourcePin, load_source
from scoutai.ingest.manifest import (
    MANIFEST_VERSION,
    ManifestError,
    build_manifest,
    check_committed_manifest,
    check_manifest,
    index_all_match_ids,
    index_matches,
    inventory,
    manifest_text,
    matches_path,
    write_manifest,
)

PIN = SourcePin("https://github.com/statsbomb/open-data", "a" * 40, "2026-09-07")
MEN = PoolSet(
    min_minutes=900,
    pools={"p": Pool("p", "Pool P", "male", (Competition(2, 27, "Premier League", "2015/2016"),))},
)
TWO_COMPS = PoolSet(
    min_minutes=900,
    pools={
        "p": Pool(
            "p",
            "Pool P",
            "male",
            (Competition(2, 27, "Premier League", "2015/2016"), Competition(11, 27, "La Liga", "2015/2016")),
        )
    },
)


def row(match_id, **extra):
    payload = {"match_id": match_id, "match_date": "2015-08-08"}
    payload.update(extra)
    return payload


def make_raw(tmp_path, rows=(101, 102), events=None, lineups=None, orphans=(), pools=MEN, other_rows=()):
    raw = tmp_path / "open-data"
    rows = [item if isinstance(item, dict) else row(item) for item in rows]
    other_rows = [item if isinstance(item, dict) else row(item) for item in other_rows]
    for competition in next(iter(pools.pools.values())).competitions:
        folder = raw / "data" / "matches" / str(competition.competition_id)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{competition.season_id}.json").write_text(json.dumps(list(rows)), encoding="utf-8")
    if other_rows:
        folder = raw / "data" / "matches" / "999"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "1.json").write_text(json.dumps(other_rows), encoding="utf-8")
    (raw / "data" / "competitions.json").write_text("[]", encoding="utf-8")
    (raw / "data" / "events").mkdir(parents=True)
    (raw / "data" / "lineups").mkdir(parents=True)
    events = list([*rows, *other_rows] if events is None else events)
    lineups = list([*rows, *other_rows] if lineups is None else lineups)
    events = [item["match_id"] if isinstance(item, dict) else item for item in events]
    lineups = [item["match_id"] if isinstance(item, dict) else item for item in lineups]
    for match_id in events:
        (raw / "data" / "events" / f"{match_id}.json").write_text("[]", encoding="utf-8")
    for match_id in lineups:
        (raw / "data" / "lineups" / f"{match_id}.json").write_text("[]", encoding="utf-8")
    for match_id in orphans:
        (raw / "data" / "events" / f"{match_id}.json").write_text("[]", encoding="utf-8")
        (raw / "data" / "lineups" / f"{match_id}.json").write_text("[]", encoding="utf-8")
    return raw


def test_matches_path_layout(tmp_path):
    assert matches_path(tmp_path, 182, 281) == tmp_path / "data" / "matches" / "182" / "281.json"


def test_index_matches_reads_in_scope_rows(tmp_path):
    raw = make_raw(tmp_path)
    records, duplicates = index_matches(MEN, raw)
    assert list(records) == [101, 102]
    assert duplicates == []
    assert records[101].pool == "p"
    assert records[101].competition_id == 2
    assert records[101].match_date == "2015-08-08"


def test_index_matches_rejects_duplicate_ids(tmp_path):
    raw = make_raw(tmp_path, rows=[row(101), row(101)])
    records, duplicates = index_matches(MEN, raw)
    assert duplicates == [101]
    assert len(records) == 1


def test_index_matches_rejects_duplicate_across_competitions(tmp_path):
    raw = make_raw(tmp_path, rows=[row(101)], pools=TWO_COMPS)
    records, duplicates = index_matches(TWO_COMPS, raw)
    assert duplicates == [101]
    assert records[101].competition_id == 2


def test_index_all_match_ids_includes_out_of_scope_competitions(tmp_path):
    raw = make_raw(tmp_path, rows=[101], other_rows=[102])
    assert index_all_match_ids(raw) == {101, 102}


def test_missing_matches_file_raises(tmp_path):
    raw = make_raw(tmp_path)
    matches_path(raw, 2, 27).unlink()
    with pytest.raises(ManifestError, match="missing match metadata"):
        index_matches(MEN, raw)


def test_embedded_competition_mismatch_raises(tmp_path):
    bad = row(101, competition={"competition_id": 99})
    raw = make_raw(tmp_path, rows=[bad])
    with pytest.raises(ManifestError, match="claims competition 99"):
        index_matches(MEN, raw)


def test_inventory_counts_missing_and_orphans(tmp_path):
    raw = make_raw(tmp_path, rows=[101, 102], events=[101], lineups=[101, 102], orphans=[999])
    result = inventory(raw, {101, 102})
    assert result["events"]["present"] == 1
    assert result["events"]["missing_ids"] == [102]
    assert result["events"]["orphan_ids"] == [999]
    assert result["lineups"]["missing_ids"] == []
    assert result["lineups"]["bytes"] == 4  # "[]" twice


def test_inventory_separates_out_of_scope_matches_from_orphans(tmp_path):
    raw = make_raw(tmp_path, rows=[101], other_rows=[102], orphans=[999])
    result = inventory(raw, {101}, {101, 102})
    assert result["events"]["missing_ids"] == []
    assert result["events"]["out_of_scope_ids"] == [102]
    assert result["events"]["orphan_ids"] == [999]
    assert result["lineups"]["out_of_scope_ids"] == [102]
    assert result["lineups"]["orphan_ids"] == [999]


def test_build_manifest_shape(tmp_path):
    raw = make_raw(tmp_path, rows=[101, 102], orphans=[999])
    payload = build_manifest(PIN, MEN, raw)
    assert payload["manifest_version"] == MANIFEST_VERSION
    assert payload["source"] == {
        "repo": PIN.repo,
        "commit": PIN.commit,
        "snapshot_date": PIN.snapshot_date,
    }
    assert payload["scope"]["min_minutes"] == 900
    block = payload["scope"]["pools"]["p"]
    assert block["matches"] == 2
    assert block["match_ids"] == [101, 102]
    assert block["competition_seasons"][0]["matches"] == 2
    assert payload["files"]["events"] == {"expected": 2, "present": 2, "bytes": 4}
    assert payload["files"]["metadata"]["expected"] == 2
    assert payload["files"]["metadata"]["present"] == 2
    assert payload["files"]["metadata"]["bytes"] > 0
    assert payload["exclusions"]["matches_without_metadata"] == 1
    assert payload["exclusions"]["orphan_ids"] == [999]
    assert payload["exclusions"]["matches_outside_pools"] == 0
    assert payload["exclusions"]["out_of_scope_ids"] == []
    assert "three_sixty" in payload["exclusions"]


def test_build_manifest_records_out_of_scope_matches(tmp_path):
    raw = make_raw(tmp_path, rows=[101], other_rows=[102])
    payload = build_manifest(PIN, MEN, raw)
    assert payload["scope"]["pools"]["p"]["match_ids"] == [101]
    assert payload["exclusions"]["matches_without_metadata"] == 0
    assert payload["exclusions"]["orphan_ids"] == []
    assert payload["exclusions"]["matches_outside_pools"] == 1
    assert payload["exclusions"]["out_of_scope_ids"] == [102]


def test_build_manifest_fails_when_event_missing(tmp_path):
    raw = make_raw(tmp_path, rows=[101, 102], events=[101])
    with pytest.raises(ManifestError, match="1 matches have no events file"):
        build_manifest(PIN, MEN, raw)


def test_build_manifest_fails_when_lineup_missing(tmp_path):
    raw = make_raw(tmp_path, rows=[101, 102], lineups=[101])
    with pytest.raises(ManifestError, match="1 matches have no lineups file"):
        build_manifest(PIN, MEN, raw)


def test_build_manifest_fails_on_duplicate_ids(tmp_path):
    raw = make_raw(tmp_path, rows=[row(101), row(101)])
    with pytest.raises(ManifestError, match="duplicated match ids"):
        build_manifest(PIN, MEN, raw)


def test_manifest_text_is_deterministic(tmp_path):
    raw = make_raw(tmp_path, rows=[102, 101])
    first = manifest_text(build_manifest(PIN, MEN, raw))
    second = manifest_text(build_manifest(PIN, MEN, raw))
    assert first == second
    assert first.endswith("\n")


def test_write_and_check_manifest(tmp_path):
    raw = make_raw(tmp_path)
    payload = build_manifest(PIN, MEN, raw)
    out = tmp_path / "nested" / "manifest.json"
    size = write_manifest(payload, out)
    assert out.is_file()
    assert size == len(out.read_bytes())
    check_manifest(payload, out)


def test_check_manifest_accepts_crlf_checkout(tmp_path):
    raw = make_raw(tmp_path)
    payload = build_manifest(PIN, MEN, raw)
    out = tmp_path / "manifest.json"
    write_manifest(payload, out)
    out.write_bytes(out.read_bytes().replace(b"\n", b"\r\n"))
    check_manifest(payload, out)


def test_check_manifest_detects_stale_file(tmp_path):
    raw = make_raw(tmp_path)
    payload = build_manifest(PIN, MEN, raw)
    out = tmp_path / "manifest.json"
    write_manifest(payload, out)
    out.write_text(out.read_text(encoding="utf-8").replace("101", "777"), encoding="utf-8")
    with pytest.raises(ManifestError, match="stale"):
        check_manifest(payload, out)


def test_check_manifest_requires_file(tmp_path):
    raw = make_raw(tmp_path)
    payload = build_manifest(PIN, MEN, raw)
    with pytest.raises(ManifestError, match="not found"):
        check_manifest(payload, tmp_path / "missing.json")


def test_check_committed_manifest_matches_real_configs():
    payload = check_committed_manifest(PROJECT_ROOT / "data" / "manifest.json", load_source(), load_pools())
    assert payload["manifest_version"] == MANIFEST_VERSION
    assert sum(block["matches"] for block in payload["scope"]["pools"].values()) == 2288


def test_check_committed_manifest_accepts_crlf_and_detects_drift(tmp_path):
    raw = make_raw(tmp_path)
    payload = build_manifest(PIN, MEN, raw)
    out = tmp_path / "manifest.json"
    write_manifest(payload, out)
    out.write_bytes(out.read_bytes().replace(b"\n", b"\r\n"))
    assert check_committed_manifest(out, PIN, MEN)["scope"]["min_minutes"] == 900

    broken = json.loads(out.read_text(encoding="utf-8"))
    broken["source"]["commit"] = "b" * 40
    out.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ManifestError, match="source does not match"):
        check_committed_manifest(out, PIN, MEN)

    broken = json.loads(manifest_text(payload))
    broken["scope"]["pools"]["p"]["match_ids"] = [102, 101]
    out.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ManifestError, match="unique and sorted"):
        check_committed_manifest(out, PIN, MEN)

    broken = json.loads(manifest_text(payload))
    broken["files"]["events"]["present"] = 1
    out.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ManifestError, match="events counts are incomplete"):
        check_committed_manifest(out, PIN, MEN)

    for edit, message in [
        (lambda p: p.update(manifest_version=99), "version mismatch"),
        (lambda p: p["scope"].update(min_minutes=600), "min_minutes"),
        (lambda p: p["scope"]["pools"].update(extra={}), "pools do not match"),
        (lambda p: p["scope"]["pools"]["p"].update(label="Other"), "pool metadata"),
        (lambda p: p["scope"]["pools"]["p"]["competition_seasons"][0].update(season_id=99), "competition seasons"),
        (lambda p: p["scope"]["pools"]["p"]["competition_seasons"][0].update(matches=1), "competition match totals"),
        (lambda p: p["scope"]["pools"]["p"].update(matches=99), "match count differs"),
        (lambda p: p["files"]["lineups"].update(present=1), "lineups counts are incomplete"),
        (lambda p: p["files"]["metadata"].update(expected=99), "metadata count differs"),
    ]:
        broken = json.loads(manifest_text(payload))
        edit(broken)
        out.write_text(json.dumps(broken), encoding="utf-8")
        with pytest.raises(ManifestError, match=message):
            check_committed_manifest(out, PIN, MEN)

    out.write_text("{bad json", encoding="utf-8")
    with pytest.raises(ManifestError, match="not valid JSON"):
        check_committed_manifest(out, PIN, MEN)
    with pytest.raises(ManifestError, match="not found"):
        check_committed_manifest(tmp_path / "missing.json", PIN, MEN)
