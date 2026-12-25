"""Tests for the player-season aggregation."""

import csv
import json

import pytest

from scoutai.data.roles import load_roles
from scoutai.features.player_match import METRIC_COLUMNS
from scoutai.features.player_season import (
    PER90_COLUMNS,
    PLAYER_SEASON_COLUMNS,
    PlayerSeasonError,
    build_player_season_rows,
    load_player_identity,
    write_player_season_csv,
)


def match_row(
    player_id=1,
    pool="men_club_2015_16",
    team_name="Team A",
    seconds=900,
    started=True,
    competition_name="La Liga",
    season_name="2015/2016",
    match_id=1,
    match_date="2015-08-23",
    data_version="1.0.2",
    position_seconds=None,
    **metrics,
):
    row = {
        "match_id": match_id,
        "pool": pool,
        "competition_name": competition_name,
        "season_name": season_name,
        "match_date": match_date,
        "data_version": data_version,
        "team_id": 100,
        "team_name": team_name,
        "player_id": player_id,
        "player_name": f"Player {player_id}",
        "minutes": round(seconds / 60, 2),
        "seconds": seconds,
        "started": started,
        "position_seconds": json.dumps(position_seconds or {1: seconds}),
    }
    for metric in METRIC_COLUMNS:
        row[metric] = 0
    row.update(metrics)
    return row


def test_two_matches_are_summed_with_per90_metrics():
    rows = [
        match_row(match_id=1, seconds=1800, passes=20, passes_completed=15),
        match_row(match_id=2, seconds=900, passes=10, passes_completed=8),
    ]
    season = build_player_season_rows(rows)[0]
    assert season["matches"] == 2
    assert season["starts"] == 2
    assert season["minutes"] == 45.0
    assert season["played"] is True
    assert season["per90_passes"] == round(30 / 45 * 90, 4)
    assert season["per90_passes_completed"] == round(23 / 45 * 90, 4)


def test_one_row_per_player_per_pool_and_multi_team_context():
    rows = [
        match_row(match_id=1, team_name="Team A", seconds=1800, competition_name="La Liga"),
        match_row(match_id=2, team_name="Team B", seconds=900, competition_name="Serie A", season_name="2015/2016"),
        match_row(match_id=3, team_name="Team A", seconds=1500, competition_name="La Liga"),
    ]
    season = build_player_season_rows(rows)[0]
    assert season["team"] == "Team A"
    assert season["teams"] == "Team A | Team B"
    assert season["competitions"] == "La Liga | Serie A"
    assert season["minutes"] == 70.0


def test_minutes_threshold_and_unused_player():
    seasons = build_player_season_rows(
        [
            match_row(player_id=1, seconds=899 * 60),
            match_row(player_id=2, seconds=900 * 60),
            match_row(player_id=3, seconds=0, started=False),
        ]
    )
    by_id = {row["player_id"]: row for row in seasons}
    assert by_id[1]["min_minutes_met"] is False
    assert by_id[2]["min_minutes_met"] is True
    unused = by_id[3]
    assert unused["played"] is False
    assert unused["matches"] == 0
    assert unused["minutes"] == 0.0
    assert all(unused[f"per90_{metric}"] == 0.0 for metric in METRIC_COLUMNS)


def test_age_is_left_joined_and_unknown_stays_unknown():
    identity = {
        1: {
            "player_id": "1",
            "dob": "1995-02-03",
            "age_at_season_start": "20",
            "confidence": "high",
            "verified": "False",
        }
    }
    rows = [match_row(player_id=1, seconds=600), match_row(player_id=2, seconds=600)]
    seasons = {row["player_id"]: row for row in build_player_season_rows(rows, identity)}
    assert seasons[1]["dob"] == "1995-02-03"
    assert seasons[1]["age_at_season_start"] == "20"
    assert seasons[1]["age_confidence"] == "high"
    assert seasons[1]["age_verified"] == "False"
    assert seasons[2]["dob"] == ""
    assert seasons[2]["age_at_season_start"] == ""
    assert seasons[2]["age_confidence"] == "unknown"


def test_positions_are_merged_and_secondary_roles_use_15_percent():
    rows = [
        match_row(match_id=1, seconds=900, position_seconds={"1": 600, "3": 300}),
        match_row(match_id=2, seconds=900, position_seconds={"1": 400, "3": 500}),
    ]
    season = build_player_season_rows(rows)[0]
    assert json.loads(season["position_seconds"]) == {"1": 1000, "3": 800}
    assert season["primary_position_id"] == 1
    assert season["secondary_position_ids"] == "3"


def test_position_below_15_percent_is_not_a_secondary_role():
    rows = [match_row(seconds=1000, position_seconds={"1": 900, "3": 100})]
    season = build_player_season_rows(rows)[0]
    assert season["primary_position_id"] == 1
    assert season["secondary_position_ids"] == ""


def test_roles_are_derived_from_position_exposure():
    roles = load_roles()
    rows = [
        match_row(player_id=1, seconds=900, position_seconds={"1": 900}),
        match_row(player_id=2, seconds=900, position_seconds={"17": 600, "13": 300}),
    ]
    seasons = {row["player_id"]: row for row in build_player_season_rows(rows, roles=roles)}
    assert seasons[1]["primary_role"] == "GK"
    assert seasons[1]["secondary_roles"] == ""
    assert seasons[2]["primary_role"] == "W"
    assert seasons[2]["secondary_roles"] == "CM"


def test_rows_are_sorted_by_pool_then_minutes_descending():
    rows = [
        match_row(player_id=1, seconds=600),
        match_row(player_id=2, seconds=1200),
        match_row(player_id=3, pool="women_club_2023_24", seconds=3000),
    ]
    ordered = build_player_season_rows(rows)
    assert [(row["pool"], row["player_id"]) for row in ordered] == [
        ("men_club_2015_16", 2),
        ("men_club_2015_16", 1),
        ("women_club_2023_24", 3),
    ]


def test_data_versions_are_kept_distinct():
    rows = [
        match_row(match_id=1, data_version="1.0.2"),
        match_row(match_id=2, data_version="1.0.2"),
        match_row(match_id=3, data_version="1.0.3"),
    ]
    season = build_player_season_rows(rows)[0]
    assert season["data_versions"] == "1.0.2 | 1.0.3"


def test_invalid_position_json_raises():
    row = match_row()
    row["position_seconds"] = "not json"
    with pytest.raises(PlayerSeasonError, match="invalid position_seconds"):
        build_player_season_rows([row])


def test_load_player_identity_handles_bom_and_missing_file(tmp_path):
    path = tmp_path / "identity.csv"
    path.write_text(
        "\ufeffplayer_id,player_name,dob,age_at_season_start,confidence,verified\n"
        "7,Player Seven,1990-01-01,25,high,True\n",
        encoding="utf-8",
    )
    identity = load_player_identity(path)
    assert identity[7]["dob"] == "1990-01-01"
    assert identity[7]["confidence"] == "high"
    assert load_player_identity(tmp_path / "absent.csv") == {}
    assert load_player_identity(None) == {}


def test_load_player_identity_rejects_duplicates(tmp_path):
    path = tmp_path / "identity.csv"
    path.write_text(
        "player_id,dob,age_at_season_start,confidence,verified\n"
        "7,1990-01-01,25,high,True\n"
        "7,1991-01-01,24,medium,False\n",
        encoding="utf-8",
    )
    with pytest.raises(PlayerSeasonError, match="duplicate player_id 7"):
        load_player_identity(path)


def test_write_player_season_csv_has_the_full_contract(tmp_path):
    rows = build_player_season_rows([match_row(seconds=900, passes=5)])
    path = tmp_path / "processed" / "player_season.csv"
    assert write_player_season_csv(rows, path) == 1
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == list(PLAYER_SEASON_COLUMNS)
        written = next(reader)
    assert set(PER90_COLUMNS) <= set(written)
    assert written["minutes"] == "15.0"
    assert written["per90_passes"] == "30.0"
