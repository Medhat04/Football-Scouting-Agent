"""Pure helpers for matching StatsBomb players to Wikidata entities.

StatsBomb open data exposes ``player_id``, names, nationality and positions but
no date of birth. ``P569`` on Wikidata supplies the DOB. Before a DOB can be
attached to a StatsBomb ``player_id`` the candidate entities must be
disambiguated, which is what these helpers support.
"""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime

SEASON_START = {
    "men_club_2015_16": date(2015, 8, 1),
    "women_club_2023_24": date(2023, 8, 1),
}

# StatsBomb nationality -> acceptable Wikidata ``P27`` labels.
COUNTRY_VARIANTS = {
    "england": {"england", "united kingdom", "great britain"},
    "scotland": {"scotland", "united kingdom", "great britain"},
    "wales": {"wales", "united kingdom", "great britain"},
    "northern ireland": {"northern ireland", "united kingdom", "great britain"},
    "ireland": {"ireland", "republic of ireland", "united kingdom"},
    "united states of america": {"united states of america", "united states", "usa"},
    "cote d ivoire": {"cote d ivoire", "ivory coast"},
    "ivory coast": {"cote d ivoire", "ivory coast"},
    "venezuela bolivarian republic": {"venezuela", "venezuela bolivarian republic"},
    "congo kinshasa": {"democratic republic of the congo", "dr congo", "congo kinshasa"},
    "congo brazzaville": {"republic of the congo", "congo brazzaville"},
    "czech republic": {"czech republic", "czechia"},
    "turkey": {"turkey", "turkiye"},
    "south korea": {"south korea", "republic of korea", "korea republic"},
    "north korea": {"north korea", "democratic people s republic of korea"},
    "russia": {"russia", "russian federation"},
    "iran": {"iran", "islamic republic of iran"},
    "syria": {"syria", "syrian arab republic"},
    "vietnam": {"vietnam", "viet nam"},
    "brunei": {"brunei", "brunei darussalam"},
    "laos": {"laos", "lao people s democratic republic"},
    "moldova": {"moldova", "republic of moldova"},
    "tanzania": {"tanzania", "united republic of tanzania"},
    "bolivia": {"bolivia", "plurinational state of bolivia"},
    "micronesia": {"micronesia", "federated states of micronesia"},
    "denmark": {"denmark", "kingdom of denmark"},
    "netherlands": {"netherlands", "kingdom of the netherlands", "holland"},
    "macedonia republic of": {"north macedonia", "macedonia", "republic of north macedonia"},
    "bosnia and herzegovina": {"bosnia and herzegovina", "bosnia"},
    "trinidad and tobago": {"trinidad and tobago"},
    "curacao": {"curacao"},
    "cape verde": {"cape verde", "cabo verde"},
    "swaziland": {"eswatini", "swaziland"},
    "east timor": {"timor leste", "east timor"},
}

# Tokens that carry no identity signal in club names.
TEAM_STOPWORDS = {
    "fc", "cf", "afc", "sc", "ac", "as", "us", "cd", "ud", "sd", "ss", "ssc",
    "fk", "bk", "if", "ff", "f", "c", "club", "football", "calcio", "soccer",
    "women", "womens", "women s", "ladies", "feminine", "femenino", "femeni",
    "reserves", "reserve", "academy", "youth", "u19", "u20", "u21", "u23",
}

# Minimum and maximum plausible age at the start of a season.
MIN_AGE = 15
MAX_AGE = 45


def norm(value: object) -> str:
    """Lowercase, strip accents and punctuation, and collapse whitespace."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_variants(player_name: str | None, all_nicknames: object = "") -> set[str]:
    """Return original and normalised spelling variants for a player."""
    raw: list[str] = []
    if norm(player_name):
        raw.append(str(player_name).strip())
    if norm(all_nicknames):
        raw.extend(x.strip() for x in str(all_nicknames).split("|") if x.strip())
    variants = set(raw)
    for value in raw:
        normalised = norm(value)
        if normalised:
            variants.add(normalised)
    return {v for v in variants if v}


def country_variants(country: str) -> set[str]:
    """Return the acceptable Wikidata country labels for a StatsBomb country."""
    key = norm(country)
    return COUNTRY_VARIANTS.get(key, {key})


def team_tokens(name: str) -> set[str]:
    """Reduce a club name to identity-bearing tokens."""
    return {t for t in norm(name).split() if t and t not in TEAM_STOPWORDS and len(t) > 1}


def club_match(statsbomb_teams: list[str], wikidata_clubs: set[str]) -> bool:
    """Return True if any StatsBomb team overlaps a Wikidata club history."""
    for team in statsbomb_teams:
        a = team_tokens(team)
        if not a:
            continue
        for club in wikidata_clubs:
            b = team_tokens(club)
            if not b:
                continue
            if a == b or " ".join(sorted(a)) in " ".join(sorted(b)) or " ".join(sorted(b)) in " ".join(sorted(a)):
                return True
            inter = len(a & b)
            union = len(a | b)
            if union and inter / union >= 0.6:
                return True
    return False


def parse_date(value: str | None) -> date | None:
    """Parse a Wikidata ``YYYY-MM-DD`` value, returning None on failure."""
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def precision_name(values: set[str]) -> str | None:
    """Map Wikidata time precision values to a readable label."""
    numeric = [int(v) for v in values if str(v).isdigit()]
    if not numeric:
        return None
    return {11: "day", 10: "month", 9: "year"}.get(max(numeric), "unknown")


def age_on(dob: date, on_date: date) -> int:
    """Age in whole years on a given date."""
    years = on_date.year - dob.year
    if (on_date.month, on_date.day) < (dob.month, dob.day):
        years -= 1
    return years


def is_plausible_age(age: int | None) -> bool:
    """Whether an age falls inside the supported scouting range."""
    return age is not None and MIN_AGE <= age <= MAX_AGE
