"""Candidate scoring and selection for StatsBomb -> Wikidata identity matching.

Evidence is kept explicit:

* ``direct`` names are labels/aliases returned by the Wikidata label query.
* ``search`` names are terms that a full-text search returned for the entity.

A club-history overlap (P54) is the strongest signal. When there is no club
evidence, the StatsBomb full name must match the entity name and the nationality
must agree. A nickname-only match is never enough, because common nicknames
(``Joaquín``, ``Vicente Gómez``) collide with unrelated footballers.
"""

from __future__ import annotations

from datetime import date

from scoutai.identity.normalize import (
    age_on,
    club_match,
    country_variants,
    is_plausible_age,
    norm,
    parse_date,
    precision_name,
)

ELIGIBLE = "eligible"
CONFIDENCE_HIGH = "high"
CONFIDENCE_MEDIUM = "medium"
REVIEW_REASONS = {
    "multiple_eligible_candidates",
    "no_eligible_candidate",
    "unsupported_name_match",
    "country_mismatch",
    "unmatched",
}


def score_candidate(
    *,
    wikidata_id: str,
    label: str,
    dobs: list[str] | set[str],
    dob_precisions: list[str] | set[str],
    countries: list[str] | set[str],
    positions: list[str] | set[str],
    clubs: list[str] | set[str],
    direct_names: list[str] | set[str],
    search_names: list[str] | set[str],
    statsbomb_name: str,
    statsbomb_nicknames: list[str] | set[str],
    statsbomb_country: str,
    statsbomb_teams: list[str],
    season_start: date | None,
) -> dict:
    """Score one Wikidata candidate against one StatsBomb player."""
    dobs = sorted(dobs)
    dob_date = parse_date(dobs[0]) if len(dobs) == 1 else None
    candidate_countries = {norm(c) for c in countries}
    country_ok = bool(country_variants(statsbomb_country) & candidate_countries)
    club_ok = club_match(statsbomb_teams, set(clubs))
    age = age_on(dob_date, season_start) if (dob_date and season_start) else None
    age_ok = is_plausible_age(age)

    full = norm(statsbomb_name)
    direct_full = bool(full) and any(norm(n) == full for n in direct_names)
    search_full = bool(full) and any(norm(n) == full for n in search_names)
    nicknames = {norm(n) for n in statsbomb_nicknames if norm(n)}
    nickname_match = bool(nicknames) and any(norm(n) in nicknames for n in direct_names)

    if not dobs:
        tier = "no_dob"
    elif len(dobs) > 1:
        tier = "ambiguous_dob"
    elif not age_ok:
        tier = "age_implausible"
    else:
        tier = ELIGIBLE

    return {
        "wikidata_id": wikidata_id,
        "label": label,
        "dobs": "|".join(dobs),
        "dob_precision": precision_name(set(dob_precisions)),
        "countries": "|".join(sorted(countries)),
        "positions": "|".join(sorted(positions)),
        "clubs_sample": "|".join(sorted(set(clubs))[:8]),
        "direct_names": "|".join(sorted(direct_names)),
        "search_names": "|".join(sorted(search_names)),
        "direct_full_name": direct_full,
        "search_full_name": search_full,
        "nickname_match": nickname_match,
        "country_match": country_ok,
        "club_match": club_ok,
        "age_at_season_start": age,
        "age_ok": age_ok,
        "tier": tier,
    }


def select_candidate(scored: list[dict]) -> tuple[dict | None, str, str]:
    """Pick at most one candidate.

    Returns ``(candidate, reason, confidence)``. ``confidence`` is one of
    ``high``, ``medium`` or an empty string when the row needs review.
    """
    eligible = [s for s in scored if s["tier"] == ELIGIBLE]
    club_hits = [s for s in eligible if s["club_match"]]
    country_hits = [s for s in eligible if s["country_match"]]
    named = [s for s in eligible if s["direct_full_name"] or s["search_full_name"]]

    if len(club_hits) == 1:
        return club_hits[0], "unique_club_match", CONFIDENCE_HIGH
    if len(eligible) == 1 and eligible[0]["country_match"] and (eligible[0]["direct_full_name"] or eligible[0]["search_full_name"]):
        return eligible[0], "unique_name_and_country", CONFIDENCE_MEDIUM
    if len(country_hits) == 1 and len(eligible) > 1 and country_hits[0]["direct_full_name"]:
        return country_hits[0], "unique_country_and_full_name", CONFIDENCE_MEDIUM
    if len(named) == 1 and len(eligible) == 1 and not eligible[0]["country_match"]:
        return None, "country_mismatch", ""
    if len(eligible) > 1:
        return None, "multiple_eligible_candidates", ""
    if eligible:
        return None, "unsupported_name_match", ""
    if scored:
        return None, "no_eligible_candidate", ""
    return None, "unmatched", ""
