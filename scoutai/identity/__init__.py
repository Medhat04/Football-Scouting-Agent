"""Player identity resolution: name normalisation and Wikidata matching."""

from scoutai.identity.normalize import (
    COUNTRY_VARIANTS,
    SEASON_START,
    age_on,
    club_match,
    country_variants,
    name_variants,
    norm,
    parse_date,
    precision_name,
    team_tokens,
)
from scoutai.identity.scoring import (
    CONFIDENCE_HIGH,
    CONFIDENCE_MEDIUM,
    ELIGIBLE,
    REVIEW_REASONS,
    score_candidate,
    select_candidate,
)

__all__ = [
    "CONFIDENCE_HIGH",
    "CONFIDENCE_MEDIUM",
    "COUNTRY_VARIANTS",
    "ELIGIBLE",
    "REVIEW_REASONS",
    "SEASON_START",
    "age_on",
    "club_match",
    "country_variants",
    "name_variants",
    "norm",
    "parse_date",
    "precision_name",
    "score_candidate",
    "select_candidate",
    "team_tokens",
]
