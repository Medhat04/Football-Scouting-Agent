"""Tests for the per-player, per-match event aggregation."""

import csv
import json

import pytest

from scoutai.data.pools import Competition, Pool, PoolSet
from scoutai.features.player_match import (
    METRIC_COLUMNS,
    PLAYER_MATCH_COLUMNS,
    MatchInfo,
    PlayerMatchError,
    aggregate_events,
    build_player_match_rows,
    empty_metrics,
    load_match_catalog,
    write_player_match_csv,
)


def event(
    name,
    player_id=1,
    period=1,
    minute=10,
    second=0,
    location=(60.0, 40.0),
    event_id=None,
    **payload,
):
    body = {
        "id": event_id or f"{name}-{player_id}-{minute}-{second}",
        "type": {"name": name},
        "period": period,
        "minute": minute,
        "second": second,
    }
    if player_id is not None:
        body["player"] = {"id": player_id, "name": f"Player {player_id}"}
    if location is not None:
        body["location"] = list(location)
    key = "goalkeeper" if name == "Goal Keeper" else name.lower().replace(" ", "_")
    if payload:
        merged = {field.rstrip("_"): value for field, value in payload.items()}
        if key in merged:
            body[key] = merged.pop(key)
        else:
            body[key] = merged
    return body


def match_info(**overrides):
    values = {
        "match_id": 1,
        "pool": "men_club_2015_16",
        "competition_id": 11,
        "season_id": 1,
        "competition_name": "La Liga",
        "season_name": "2015/2016",
        "match_date": "2015-08-23",
        "data_version": "1.0.2",
        "home_team_id": 100,
        "home_team_name": "Home",
        "away_team_id": 200,
        "away_team_name": "Away",
        "home_score": 2,
        "away_score": 1,
    }
    values.update(overrides)
    return MatchInfo(**values)


def interval(position_id, start, end, start_reason="Starting XI", end_reason="Final Whistle"):
    return {
        "position_id": position_id,
        "position": str(position_id),
        "from": start,
        "to": end,
        "start_reason": start_reason,
        "end_reason": end_reason,
    }


def team(team_id, *players):
    return {"team_id": team_id, "team_name": f"Team {team_id}", "lineup": list(players)}


def player(player_id, positions, name=None):
    return {
        "player_id": player_id,
        "player_name": name or f"Player {player_id}",
        "positions": positions,
    }


def half_end(minute=90):
    return event("Half End", player_id=None, minute=minute, location=None)


def test_empty_metrics_has_every_column():
    metrics = empty_metrics()
    assert set(metrics) == set(METRIC_COLUMNS)
    assert all(value == 0 for key, value in metrics.items() if key not in {"xg", "xa"})
    assert metrics["xg"] == 0.0
    assert metrics["xa"] == 0.0


def test_events_without_a_player_are_never_attributed():
    metrics = aggregate_events(
        [
            event("Pass", player_id=None, pass_={"outcome": None}),
            event("Shot", player_id=None, shot={"statsbomb_xg": 0.5}),
        ]
    )
    assert metrics == {}


def test_shootout_periods_are_excluded():
    metrics = aggregate_events(
        [
            event("Shot", period=5, shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.8}),
            event("Shot", period=4, shot={"outcome": {"name": "Saved"}, "statsbomb_xg": 0.2}),
        ]
    )
    assert metrics[1]["shots"] == 1
    assert metrics[1]["goals"] == 0
    assert metrics[1]["shots_on_target"] == 1
    assert metrics[1]["xg"] == pytest.approx(0.2)


def test_pass_metrics_are_geometric_and_progressive():
    metrics = aggregate_events(
        [
            event(
                "Pass",
                location=(50.0, 40.0),
                pass_={"end_location": [85.0, 40.0]},
            ),
            event(
                "Pass",
                location=(50.0, 40.0),
                pass_={"end_location": [55.0, 40.0], "outcome": {"name": "Incomplete"}},
            ),
        ]
    )
    row = metrics[1]
    assert row["passes"] == 2
    assert row["passes_completed"] == 1
    assert row["progressive_passes"] == 1
    assert row["passes_final_third"] == 1
    assert row["passes_into_box"] == 0
    assert row["crosses"] == 0


def test_cross_is_a_wide_delivery_into_the_box_not_the_empty_technique_flag():
    metrics = aggregate_events(
        [
            event(
                "Pass",
                location=(100.0, 5.0),
                pass_={"end_location": [110.0, 40.0], "technique": {"name": "Inswinging"}},
            ),
            event(
                "Pass",
                location=(100.0, 5.0),
                pass_={"end_location": [110.0, 40.0], "outcome": {"name": "Incomplete"}},
            ),
            event(
                "Pass",
                location=(100.0, 5.0),
                pass_={"end_location": [110.0, 40.0], "type": {"name": "Corner"}},
            ),
        ]
    )
    row = metrics[1]
    assert row["crosses"] == 2
    assert row["crosses_completed"] == 1


def test_inside_box_pass_and_head_pass_are_counted():
    metrics = aggregate_events(
        [
            event(
                "Pass",
                location=(90.0, 40.0),
                pass_={"end_location": [110.0, 40.0], "body_part": {"name": "Head"}},
            )
        ]
    )
    row = metrics[1]
    assert row["passes_into_box"] == 1
    assert row["head_passes"] == 1
    assert row["progressive_passes"] == 1


def test_shot_metrics_and_a_goal():
    metrics = aggregate_events(
        [
            event("Shot", shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.4}),
            event("Shot", shot={"outcome": {"name": "Off T"}, "statsbomb_xg": 0.1}),
        ]
    )
    row = metrics[1]
    assert row["shots"] == 2
    assert row["goals"] == 1
    assert row["shots_on_target"] == 1
    assert row["xg"] == pytest.approx(0.5)


def test_key_pass_and_xa_are_credited_to_the_passer():
    pass_event = event(
        "Pass",
        player_id=7,
        event_id="pass-1",
        pass_={"end_location": [110.0, 40.0]},
    )
    shot_event = event(
        "Shot",
        player_id=9,
        event_id="shot-1",
        shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.3, "key_pass_id": "pass-1"},
    )
    metrics = aggregate_events([pass_event, shot_event])
    assert metrics[7]["key_passes"] == 1
    assert metrics[7]["xa"] == pytest.approx(0.3)
    assert metrics[9]["key_passes"] == 0


def test_key_pass_without_a_known_passer_is_ignored():
    metrics = aggregate_events(
        [
            event(
                "Shot",
                shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.3, "key_pass_id": "missing"},
            )
        ]
    )
    assert metrics[1]["key_passes"] == 0


def test_carry_and_dribble_metrics():
    metrics = aggregate_events(
        [
            event("Carry", location=(20.0, 40.0), carry={"end_location": [35.0, 40.0]}),
            event("Carry", location=(20.0, 40.0), carry={"end_location": [25.0, 40.0]}),
            event("Dribble", dribble={"outcome": {"name": "Complete"}}),
            event("Dribble", dribble={"outcome": {"name": "Incomplete"}}),
        ]
    )
    row = metrics[1]
    assert row["carries"] == 2
    assert row["progressive_carries"] == 1
    assert row["dribbles_completed"] == 1


def test_duel_metrics_distinguish_tackles_and_aerial_losses():
    metrics = aggregate_events(
        [
            event("Duel", duel={"type": {"name": "Tackle"}, "outcome": {"name": "Won"}}),
            event("Duel", duel={"type": {"name": "Tackle"}, "outcome": {"name": "Lost In Play"}}),
            event("Duel", duel={"type": {"name": "Aerial Lost"}}),
        ]
    )
    row = metrics[1]
    assert row["tackles"] == 2
    assert row["tackles_won"] == 1
    assert row["aerial_losses"] == 1


def test_defensive_and_discipline_metrics():
    metrics = aggregate_events(
        [
            event("Interception"),
            event("Block"),
            event("Clearance", clearance={"body_part": {"name": "Head"}}),
            event("Clearance", clearance={"body_part": {"name": "Left Foot"}}),
            event("Pressure"),
            event("Ball Recovery"),
            event("Foul Committed"),
            event("Foul Won"),
            event("Own Goal Against", own_goal_against={}),
        ]
    )
    row = metrics[1]
    assert row["interceptions"] == 1
    assert row["blocks"] == 1
    assert row["clearances"] == 2
    assert row["head_clearances"] == 1
    assert row["pressures"] == 1
    assert row["recoveries"] == 1
    assert row["fouls_committed"] == 1
    assert row["fouls_won"] == 1
    assert row["own_goals"] == 1


def test_goalkeeper_metrics():
    metrics = aggregate_events(
        [
            event("Goal Keeper", goalkeeper={"type": {"name": "Shot Faced"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Shot Saved"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Goal Conceded"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Collected"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Punch"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Smother"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Keeper Sweeper"}}),
            event("Goal Keeper", goalkeeper={"type": {"name": "Penalty Conceded"}}),
        ]
    )
    row = metrics[1]
    assert row["gk_shot_faced"] == 1
    assert row["gk_saves"] == 1
    assert row["gk_goals_conceded"] == 1
    assert row["gk_claims"] == 1
    assert row["gk_punches"] == 1
    assert row["gk_smothers"] == 1
    assert row["gk_sweeper"] == 1
    assert row["gk_penalties_conceded"] == 1


def test_touch_counts_only_events_with_a_location():
    metrics = aggregate_events(
        [
            event("Pass", location=(50.0, 40.0), pass_={"end_location": [60.0, 40.0]}),
            event("Pressure", location=(110.0, 40.0)),
            event("Half Start", location=None),
        ]
    )
    assert metrics[1]["touches"] == 2
    assert metrics[1]["touches_in_box"] == 1


def test_build_rows_maps_home_and_away_sides():
    match = match_info()
    lineups = [
        team(100, player(1, [interval(1, "00:00", None)])),
        team(200, player(2, [interval(4, "00:00", "30:00")])),
    ]
    events = [half_end(90)]
    rows = build_player_match_rows(match, lineups, events)
    home = next(row for row in rows if row["player_id"] == 1)
    away = next(row for row in rows if row["player_id"] == 2)
    assert home["is_home"] is True
    assert home["opponent_id"] == 200
    assert home["team_score"] == 2
    assert home["opponent_score"] == 1
    assert away["is_home"] is False
    assert away["opponent_id"] == 100
    assert away["team_score"] == 1
    assert away["opponent_score"] == 2
    assert away["minutes"] == 30.0


def test_build_rows_keeps_unused_substitutes_with_zero_metrics():
    match = match_info()
    lineups = [team(100, player(1, [interval(1, "00:00", None)]), player(2, []))]
    events = [half_end(90), event("Shot", player_id=1, shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.5})]
    rows = build_player_match_rows(match, lineups, events)
    unused = next(row for row in rows if row["player_id"] == 2)
    assert unused["minutes"] == 0.0
    assert unused["started"] is False
    assert unused["goals"] == 0
    assert unused["position_seconds"] == {}


def test_build_rows_attaches_metrics_and_is_sorted():
    match = match_info()
    lineups = [
        team(200, player(20, [interval(1, "00:00", None)])),
        team(100, player(10, [interval(1, "00:00", None)])),
    ]
    events = [
        half_end(90),
        event("Shot", player_id=10, shot={"outcome": {"name": "Goal"}, "statsbomb_xg": 0.5}),
    ]
    rows = build_player_match_rows(match, lineups, events)
    assert [(row["team_id"], row["player_id"]) for row in rows] == [(100, 10), (200, 20)]
    assert rows[0]["goals"] == 1
    assert rows[0]["pool"] == "men_club_2015_16"
    assert rows[0]["match_date"] == "2015-08-23"


def test_build_rows_rejects_an_unknown_team():
    match = match_info()
    lineups = [team(999, player(1, [interval(1, "00:00", None)]))]
    with pytest.raises(PlayerMatchError, match="is not home or away"):
        build_player_match_rows(match, lineups, [half_end(90)])


def test_write_player_match_csv_serialises_the_position_map(tmp_path):
    match = match_info()
    lineups = [team(100, player(1, [interval(1, "00:00", None)]))]
    rows = build_player_match_rows(match, lineups, [half_end(90)])
    path = tmp_path / "nested" / "player_match.csv"
    assert write_player_match_csv(rows, path) == 1
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == list(PLAYER_MATCH_COLUMNS)
        written = next(reader)
    assert json.loads(written["position_seconds"]) == {"1": 90 * 60}
    assert written["player_id"] == "1"


def _pools(tmp_path):
    competition = Competition(11, 1, "La Liga", "2015/2016")
    pool = Pool("men_club_2015_16", "Men", "male", (competition,))
    return PoolSet(min_minutes=900, pools={"men_club_2015_16": pool}), competition


def test_load_match_catalog_reads_only_configured_competitions(tmp_path):
    pools, competition = _pools(tmp_path)
    raw = tmp_path / "raw"
    matches_dir = raw / "data" / "matches" / str(competition.competition_id)
    matches_dir.mkdir(parents=True)
    (matches_dir / f"{competition.season_id}.json").write_text(
        json.dumps(
            [
                {
                    "match_id": 1,
                    "match_date": "2015-08-23",
                    "competition": {"competition_id": 11, "competition_name": "La Liga"},
                    "season": {"season_id": 1, "season_name": "2015/2016"},
                    "home_team": {"home_team_id": 100, "home_team_name": "Home"},
                    "away_team": {"away_team_id": 200, "away_team_name": "Away"},
                    "home_score": 2,
                    "away_score": 1,
                    "metadata": {"data_version": "1.0.2"},
                }
            ]
        ),
        encoding="utf-8",
    )
    catalog = load_match_catalog(raw, pools)
    assert catalog[1].pool == "men_club_2015_16"
    assert catalog[1].home_team_name == "Home"
    assert catalog[1].away_score == 1


def test_load_match_catalog_rejects_a_duplicate_match_id(tmp_path):
    pools, competition = _pools(tmp_path)
    raw = tmp_path / "raw"
    matches_dir = raw / "data" / "matches" / str(competition.competition_id)
    matches_dir.mkdir(parents=True)
    row = {
        "match_id": 1,
        "competition": {"competition_id": 11},
        "season": {"season_id": 1},
        "home_team": {"home_team_id": 100},
        "away_team": {"away_team_id": 200},
    }
    (matches_dir / f"{competition.season_id}.json").write_text(json.dumps([row, row]), encoding="utf-8")
    with pytest.raises(PlayerMatchError, match="duplicate match metadata"):
        load_match_catalog(raw, pools)


def test_load_match_catalog_rejects_a_missing_file(tmp_path):
    pools, _ = _pools(tmp_path)
    with pytest.raises(PlayerMatchError, match="missing match metadata"):
        load_match_catalog(tmp_path / "raw", pools)
