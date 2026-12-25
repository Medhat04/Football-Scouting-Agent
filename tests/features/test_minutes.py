"""Tests for minutes derived from lineup intervals."""

import json

import pytest

from scoutai.features.minutes import (
    MinutesError,
    compute_player_minutes,
    load_match_minutes,
    match_end_seconds,
    parse_clock,
    permanent_substitution_times,
    substitution_on_times,
)


def event(name, period, minute, second=0):
    return {"type": {"name": name}, "period": period, "minute": minute, "second": second}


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


def test_parse_clock_supports_mm_ss_and_hh_mm_ss():
    assert parse_clock("00:00") == 0
    assert parse_clock("44:35") == 44 * 60 + 35
    assert parse_clock("91:05") == 91 * 60 + 5
    assert parse_clock("01:02:03") == 3723


def test_parse_clock_treats_missing_or_empty_as_none():
    assert parse_clock(None) is None
    assert parse_clock("") is None
    assert parse_clock("   ") is None


@pytest.mark.parametrize("value", ["abc", "1:2:3:4", "12", "1:xx"])
def test_parse_clock_rejects_malformed_values(value):
    with pytest.raises(MinutesError, match="invalid match clock"):
        parse_clock(value)


def test_match_end_is_last_regulation_half_end_not_the_shootout():
    events = [
        event("Half End", 1, 47, 6),
        event("Half End", 2, 94, 31),
        event("Half End", 3, 105, 7),
        event("Half End", 4, 120, 20),
        event("Half End", 5, 129, 35),
    ]
    assert match_end_seconds(events) == 120 * 60 + 20


def test_match_end_falls_back_to_latest_event_clock():
    events = [event("Pass", 2, 90, 5), event("Half Start", 2, 45, 0)]
    assert match_end_seconds(events) == 90 * 60 + 5


def test_match_end_requires_any_clock():
    with pytest.raises(MinutesError, match="cannot determine match end"):
        match_end_seconds([{"type": {"name": "Pass"}}])


def test_open_interval_ends_at_the_final_whistle():
    events = [event("Half End", 1, 48, 38), event("Half End", 2, 95, 38)]
    lineups = [team(33, player(3339, [interval(1, "00:00", None)]))]
    rows = compute_player_minutes(3754217, lineups, events)
    assert len(rows) == 1
    assert rows[0].seconds == 95 * 60 + 38
    assert rows[0].minutes == 95.63
    assert rows[0].started is True
    assert rows[0].played is True
    assert rows[0].position_ids == (1,)


def test_intervals_are_summed_across_an_injury_gap():
    events = [event("Half End", 1, 45, 0), event("Half End", 2, 95, 0)]
    positions = [
        interval(17, "00:00", "44:35", end_reason="Player Off"),
        interval(17, "46:01", None, start_reason="Player On"),
    ]
    rows = compute_player_minutes(1, [team(1, player(7, positions))], events)
    assert rows[0].seconds == (44 * 60 + 35) + (95 * 60 - (46 * 60 + 1))
    assert rows[0].started is True


def test_tactical_shift_keeps_one_appearance_and_splits_positions():
    events = [event("Half End", 1, 45, 0), event("Half End", 2, 90, 0)]
    positions = [
        interval(5, "00:00", "45:00", end_reason="Tactical Shift"),
        interval(15, "45:00", None, start_reason="Tactical Shift"),
    ]
    rows = compute_player_minutes(1, [team(1, player(9, positions))], events)
    assert rows[0].seconds == 90 * 60
    assert rows[0].position_seconds == {5: 45 * 60, 15: 45 * 60}
    assert rows[0].position_ids == (5, 15)
    assert rows[0].started is True


def test_red_card_interval_ends_early():
    events = [event("Half End", 1, 45, 0), event("Half End", 2, 90, 0)]
    positions = [interval(3, "00:00", "30:00", end_reason="Foul Committed (Red Card)")]
    rows = compute_player_minutes(1, [team(1, player(4, positions))], events)
    assert rows[0].seconds == 30 * 60


def test_zero_length_interval_is_ignored():
    events = [event("Half End", 2, 90, 0)]
    positions = [interval(1, "00:00", "00:00"), interval(1, "00:00", "30:00")]
    rows = compute_player_minutes(1, [team(1, player(1, positions))], events)
    assert rows[0].seconds == 30 * 60


def test_unused_substitute_is_kept_with_zero_minutes():
    events = [event("Half End", 2, 90, 0)]
    lineups = [team(1, player(1, []), player(2, [interval(1, "00:00", None)]))]
    rows = compute_player_minutes(1, lineups, events)
    unused = next(row for row in rows if row.player_id == 1)
    assert unused.seconds == 0
    assert unused.minutes == 0.0
    assert unused.played is False
    assert unused.started is False
    assert unused.position_ids == ()


def test_extra_time_is_included_but_an_interval_is_capped_at_match_end():
    events = [
        event("Half End", 1, 47, 6),
        event("Half End", 2, 94, 31),
        event("Half End", 3, 105, 7),
        event("Half End", 4, 120, 20),
        event("Half End", 5, 129, 35),
    ]
    positions = [interval(1, "00:00", "125:00")]
    rows = compute_player_minutes(1, [team(1, player(1, positions))], events)
    assert rows[0].seconds == 120 * 60 + 20


def test_rows_are_sorted_by_team_then_player():
    events = [event("Half End", 2, 90, 0)]
    lineups = [
        team(9, player(20, [interval(1, "00:00", None)]), player(10, [])),
        team(2, player(30, [interval(1, "00:00", None)])),
    ]
    rows = compute_player_minutes(1, lineups, events)
    assert [(row.team_id, row.player_id) for row in rows] == [(2, 30), (9, 10), (9, 20)]


def test_interval_without_start_clock_raises():
    events = [event("Half End", 2, 90, 0)]
    with pytest.raises(MinutesError, match="no start clock"):
        compute_player_minutes(1, [team(1, player(1, [{"position_id": 1, "from": None}]))], events)


def test_reversed_interval_is_normalised_instead_of_crashing():
    events = [event("Half End", 2, 100, 0)]
    positions = [interval(1, "100:00", "40:00", start_reason="Tactical Shift")]
    rows = compute_player_minutes(1, [team(1, player(1, positions))], events)
    assert rows[0].seconds == 60 * 60


def test_permanent_substitution_caps_and_drops_later_intervals():
    events = [
        event("Half End", 2, 90, 0),
        {
            "type": {"name": "Substitution"},
            "period": 2,
            "minute": 60,
            "second": 0,
            "player": {"id": 1},
            "substitution": {"replacement": {"id": 2}},
        },
    ]
    assert permanent_substitution_times(events) == {1: 60 * 60}
    positions = [interval(1, "00:00", "30:00"), interval(1, "60:00", None, start_reason="Player On")]
    rows = compute_player_minutes(1, [team(1, player(1, positions))], events)
    assert rows[0].seconds == 30 * 60


def test_substitution_without_payload_is_ignored():
    events = [event("Substitution", 2, 60, 0), event("Half End", 2, 90, 0)]
    assert permanent_substitution_times(events) == {}
    assert substitution_on_times(events) == {}


def test_substitute_is_trimmed_to_the_on_clock():
    events = [
        event("Half End", 2, 100, 0),
        {
            "type": {"name": "Substitution"},
            "period": 2,
            "minute": 47,
            "second": 31,
            "player": {"id": 1},
            "substitution": {"replacement": {"id": 2}},
        },
    ]
    assert substitution_on_times(events) == {2: 47 * 60 + 31}
    positions = [
        interval(1, "45:00", "47:31", start_reason="Tactical Shift"),
        interval(1, "47:31", None, start_reason="Substitution - On (Injury)"),
    ]
    rows = compute_player_minutes(1, [team(1, player(2, positions))], events)
    assert rows[0].seconds == 100 * 60 - (47 * 60 + 31)


def test_overlapping_intervals_are_counted_once():
    events = [event("Half End", 2, 100, 0)]
    positions = [
        interval(13, "00:00", "100:00"),
        interval(19, "100:00", "60:00", start_reason="Player On"),
        interval(13, "60:00", "90:24", start_reason="Tactical Shift"),
    ]
    rows = compute_player_minutes(1, [team(1, player(1, positions))], events)
    assert rows[0].seconds == 100 * 60
    assert rows[0].position_seconds == {13: 100 * 60}


def test_load_match_minutes_reads_both_files(tmp_path):
    base = tmp_path / "open-data" / "data"
    (base / "lineups").mkdir(parents=True)
    (base / "events").mkdir(parents=True)
    (base / "lineups" / "7.json").write_text(
        json.dumps([team(1, player(5, [interval(1, "00:00", None)]))]), encoding="utf-8"
    )
    (base / "events" / "7.json").write_text(
        json.dumps([event("Half End", 2, 90, 0)]), encoding="utf-8"
    )
    rows = load_match_minutes(tmp_path / "open-data", 7)
    assert rows[0].match_id == 7
    assert rows[0].player_id == 5
    assert rows[0].seconds == 90 * 60
