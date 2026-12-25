"""Tests for identity normalisation helpers."""

from datetime import date

import pytest

from scoutai.identity import (
    age_on,
    club_match,
    country_variants,
    name_variants,
    norm,
    parse_date,
    precision_name,
    team_tokens,
)
from scoutai.identity.normalize import is_plausible_age


class TestNorm:
    def test_strips_accents_and_case(self):
        assert norm("Aitana Bonmatí Conca") == "aitana bonmati conca"

    def test_removes_punctuation(self):
        assert norm("N'Golo Kanté") == "n golo kante"

    def test_collapses_whitespace(self):
        assert norm("  Sam   Kerr  ") == "sam kerr"

    @pytest.mark.parametrize("value", [None, float("nan"), ""])
    def test_empty_values(self, value):
        assert norm(value) == ""


class TestNameVariants:
    def test_includes_original_and_normalised(self):
        variants = name_variants("Aitana Bonmatí Conca")
        assert "Aitana Bonmatí Conca" in variants
        assert "aitana bonmati conca" in variants

    def test_includes_nicknames(self):
        variants = name_variants("Samantha Kerr", "Sam Kerr | Sammy Kerr")
        assert {"Sam Kerr", "Sammy Kerr"} <= variants

    def test_ignores_missing_names(self):
        assert name_variants("", "") == set()
        assert name_variants(None, float("nan")) == set()


class TestCountryVariants:
    def test_england_accepts_uk(self):
        assert "united kingdom" in country_variants("England")

    def test_united_states_accepts_usa(self):
        assert {"united states", "usa"} <= country_variants("United States of America")

    def test_unknown_country_falls_back_to_normalised(self):
        assert country_variants("Wales") == {"wales", "united kingdom", "great britain"}
        assert country_variants("Atlantis") == {"atlantis"}


class TestTeamTokens:
    def test_drops_club_stopwords(self):
        assert team_tokens("Chelsea F.C. Women") == {"chelsea"}

    def test_drops_femeni(self):
        assert team_tokens("FC Barcelona Femení") == {"barcelona"}

    def test_empty_name(self):
        assert team_tokens("F.C.") == set()


class TestClubMatch:
    def test_exact_match(self):
        assert club_match(["Chelsea"], {"Chelsea F.C. Women"})

    def test_subset_match(self):
        assert club_match(["Barcelona"], {"FC Barcelona Femení"})

    def test_jaccard_match(self):
        assert club_match(["Real Sociedad"], {"Real Sociedad de Fútbol"})

    def test_no_match(self):
        assert not club_match(["Everton"], {"Chelsea F.C. Women"})

    def test_ignores_empty_names(self):
        assert not club_match([], {"Chelsea"})
        assert not club_match(["FC"], {"Chelsea"})
        assert not club_match(["Chelsea"], {"FC"})


class TestParseDate:
    def test_valid_date(self):
        assert parse_date("1993-09-10T00:00:00Z") == date(1993, 9, 10)

    @pytest.mark.parametrize("value", [None, "", "not-a-date", "1993-13-40"])
    def test_invalid_dates(self, value):
        assert parse_date(value) is None


class TestPrecisionName:
    @pytest.mark.parametrize(
        "values,expected",
        [({"11"}, "day"), ({"10"}, "month"), ({"9"}, "year"), ({"7"}, "unknown"), (set(), None)],
    )
    def test_mapping(self, values, expected):
        assert precision_name(values) == expected

    def test_picks_highest_precision(self):
        assert precision_name({"9", "11"}) == "day"


class TestAgeOn:
    def test_before_birthday(self):
        assert age_on(date(1993, 9, 10), date(2023, 8, 1)) == 29

    def test_on_birthday(self):
        assert age_on(date(1993, 9, 10), date(2023, 9, 10)) == 30

    def test_after_birthday(self):
        assert age_on(date(1993, 9, 10), date(2023, 12, 1)) == 30


class TestPlausibleAge:
    @pytest.mark.parametrize("age,expected", [(15, True), (16, True), (45, True), (14, False), (46, False), (None, False)])
    def test_bounds(self, age, expected):
        assert is_plausible_age(age) is expected
