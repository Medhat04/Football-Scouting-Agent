"""Tests for Wikidata candidate scoring and selection."""

from datetime import date

import pytest

from scoutai.identity.scoring import (
    CONFIDENCE_HIGH,
    CONFIDENCE_MEDIUM,
    ELIGIBLE,
    REVIEW_REASONS,
    score_candidate,
    select_candidate,
)

SEASON_START = date(2023, 8, 1)
MEN_START = date(2015, 8, 1)


def make_candidate(**overrides):
    base = {
        "wikidata_id": "Q1",
        "label": "Sam Kerr",
        "dobs": ["1993-09-10"],
        "dob_precisions": ["11"],
        "countries": ["Australia"],
        "positions": ["forward"],
        "clubs": ["Chelsea F.C. Women"],
        "direct_names": ["Sam Kerr"],
        "search_names": [],
        "statsbomb_name": "Sam Kerr",
        "statsbomb_nicknames": ["Sam"],
        "statsbomb_country": "Australia",
        "statsbomb_teams": ["Chelsea"],
        "season_start": SEASON_START,
    }
    base.update(overrides)
    return score_candidate(**base)


class TestScoreCandidate:
    def test_eligible_candidate(self):
        scored = make_candidate()
        assert scored["tier"] == ELIGIBLE
        assert scored["country_match"] is True
        assert scored["club_match"] is True
        assert scored["direct_full_name"] is True
        assert scored["search_full_name"] is False
        assert scored["age_at_season_start"] == 29
        assert scored["dob_precision"] == "day"
        assert scored["clubs_sample"] == "Chelsea F.C. Women"

    def test_missing_dob(self):
        assert make_candidate(dobs=[])["tier"] == "no_dob"

    def test_ambiguous_dob(self):
        assert make_candidate(dobs=["1993-09-10", "1993-09-11"])["tier"] == "ambiguous_dob"

    def test_implausible_age(self):
        scored = make_candidate(dobs=["2020-01-01"])
        assert scored["tier"] == "age_implausible"
        assert scored["age_ok"] is False

    def test_country_mismatch_is_flagged_but_still_eligible(self):
        scored = make_candidate(countries=["United Kingdom"])
        assert scored["tier"] == ELIGIBLE
        assert scored["country_match"] is False

    def test_search_evidence_is_separate(self):
        scored = make_candidate(direct_names=["S. Kerr"], search_names=["Sam Kerr"])
        assert scored["direct_full_name"] is False
        assert scored["search_full_name"] is True

    def test_nickname_match(self):
        scored = make_candidate(direct_names=["Sam"], statsbomb_nicknames=["Sam"])
        assert scored["nickname_match"] is True
        assert scored["direct_full_name"] is False

    def test_partial_rendering_of_sets(self):
        scored = make_candidate(
            countries={"Australia", "England"},
            positions={"forward", "winger"},
            clubs={"Chelsea F.C. Women", "Perth Glory"},
        )
        assert scored["countries"] == "Australia|England"
        assert scored["positions"] == "forward|winger"
        assert "Chelsea" in scored["clubs_sample"]

    def test_male_pool_season_start(self):
        scored = make_candidate(
            dobs=["1987-04-16"],
            countries=["United Kingdom"],
            statsbomb_country="England",
            season_start=MEN_START,
        )
        assert scored["age_at_season_start"] == 28


def scored(**overrides):
    return make_candidate(**overrides)


class TestSelectCandidate:
    def test_unique_club_match_is_high_confidence(self):
        a = scored()
        b = scored(wikidata_id="Q2", clubs=["Melbourne Victory"], label="Other")
        chosen, reason, confidence = select_candidate([a, b])
        assert chosen["wikidata_id"] == "Q1"
        assert reason == "unique_club_match"
        assert confidence == CONFIDENCE_HIGH

    def test_multiple_club_matches_go_to_review(self):
        a = scored()
        b = scored(wikidata_id="Q2", direct_names=["Sam Kerr"], clubs=["Chelsea"])
        chosen, reason, confidence = select_candidate([a, b])
        assert chosen is None
        assert reason == "multiple_eligible_candidates"
        assert confidence == ""

    def test_unique_exact_name_and_country_is_medium(self):
        chosen, reason, confidence = select_candidate([scored(clubs=[])])
        assert chosen is not None
        assert reason == "unique_name_and_country"
        assert confidence == CONFIDENCE_MEDIUM

    def test_search_name_is_accepted_with_country(self):
        chosen, _, confidence = select_candidate([scored(direct_names=[], search_names=["Sam Kerr"], clubs=[])])
        assert chosen is not None
        assert confidence == CONFIDENCE_MEDIUM

    def test_nickname_only_is_never_accepted(self):
        """Regression: Joaquín Sánchez Rodríguez -> wrong Joaquín (born 1999)."""
        chosen, reason, confidence = select_candidate(
            [
                scored(
                    direct_names=["Joaquín"],
                    statsbomb_name="Joaquín Sánchez Rodríguez",
                    statsbomb_nicknames=["Joaquín"],
                    clubs=[],
                )
            ]
        )
        assert chosen is None
        assert reason == "unsupported_name_match"
        assert confidence == ""

    def test_full_name_without_country_goes_to_review(self):
        chosen, reason, _ = select_candidate(
            [scored(countries=["England"], direct_names=["Sam Kerr"], clubs=[])]
        )
        assert chosen is None
        assert reason == "country_mismatch"

    def test_unique_country_and_full_name_among_multiple(self):
        a = scored(wikidata_id="Q1", countries=["Australia"], clubs=[])
        b = scored(wikidata_id="Q2", countries=["England"], clubs=[], direct_names=["Sam Kerr"])
        chosen, reason, confidence = select_candidate([a, b])
        assert chosen["wikidata_id"] == "Q1"
        assert reason == "unique_country_and_full_name"
        assert confidence == CONFIDENCE_MEDIUM

    def test_no_eligible_candidate(self):
        chosen, reason, _ = select_candidate([scored(dobs=[], clubs=[])])
        assert chosen is None
        assert reason == "no_eligible_candidate"

    def test_unmatched(self):
        chosen, reason, confidence = select_candidate([])
        assert chosen is None
        assert reason == "unmatched"
        assert confidence == ""

    @pytest.mark.parametrize("reason", sorted(REVIEW_REASONS))
    def test_review_reasons_are_declared(self, reason):
        assert reason in REVIEW_REASONS
