"""
Validate the Wikidata age mapping and create a manual-review sample.

Usage:
  python scripts/validate_age_mapping.py
  python scripts/validate_age_mapping.py --sample-size 60

Outputs:
  data/processed/age_validation_sample.csv
  data/processed/age_review_template.csv
  data/processed/age_validation_summary.json
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd

from scoutai.identity import SEASON_START, age_on, parse_date

ROOT = Path(r"D:\NU\Semester 7\MLOps\Project")
PROCESSED = ROOT / "data" / "processed"
VALID_CONFIDENCE = {"high", "medium"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample-size", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    players = pd.read_csv(PROCESSED / "age_players.csv", dtype={"player_id": str}).fillna("")
    identity = pd.read_csv(PROCESSED / "player_identity.csv", dtype={"player_id": str}).fillna("")
    review = pd.read_csv(PROCESSED / "age_review.csv", dtype={"player_id": str}).fillna("")

    errors = []

    # Structural checks.
    duplicated = identity[identity.duplicated("player_id", keep=False)]
    if len(duplicated):
        errors.append(f"{len(duplicated)} duplicated player_id rows in player_identity.csv")

    bad_confidence = identity[~identity["confidence"].isin(VALID_CONFIDENCE)]
    if len(bad_confidence):
        errors.append(f"{len(bad_confidence)} accepted rows have invalid confidence")

    for _, row in identity.iterrows():
        dob = parse_date(row.get("dob"))
        if dob is None:
            errors.append(f"{row['player_id']} {row['player_name']}: invalid DOB {row['dob']!r}")
            continue
        if dob > date.today():
            errors.append(f"{row['player_id']} {row['player_name']}: DOB is in the future")
        pool = str(row["pools"]).split(" | ")[0]
        start = SEASON_START.get(pool)
        if start:
            age = age_on(dob, start)
            if not 15 <= age <= 45:
                errors.append(f"{row['player_id']} {row['player_name']}: implausible age {age}")

    overlap = set(identity["player_id"]) & set(review["player_id"])
    if overlap:
        errors.append(f"{len(overlap)} player_ids appear in both identity and review")

    # Coverage per pool against the full StatsBomb player list.
    totals: dict[str, int] = {}
    for value in players["pools"]:
        for pool in str(value).split(" | "):
            totals[pool] = totals.get(pool, 0) + 1

    accepted: dict[str, int] = {}
    high: dict[str, int] = {}
    for _, row in identity.iterrows():
        for pool in str(row["pools"]).split(" | "):
            accepted[pool] = accepted.get(pool, 0) + 1
            if row["confidence"] == "high":
                high[pool] = high.get(pool, 0) + 1

    coverage = {
        pool: {
            "total": totals[pool],
            "accepted": accepted.get(pool, 0),
            "high": high.get(pool, 0),
            "medium": accepted.get(pool, 0) - high.get(pool, 0),
            "coverage_pct": round(100 * accepted.get(pool, 0) / totals[pool], 2),
        }
        for pool in sorted(totals)
    }

    # Support breakdown helps spot accepted rows that rest on weak evidence.
    support = pd.Series(
        {
            "club_match": int(identity["club_match"].astype(str).str.lower().eq("true").sum()),
            "country_match": int(identity["country_match"].astype(str).str.lower().eq("true").sum()),
            "direct_full_name": int(identity["direct_full_name"].astype(str).str.lower().eq("true").sum()),
            "search_full_name": int(identity["search_full_name"].astype(str).str.lower().eq("true").sum()),
        }
    )
    shared_ids = identity[identity.duplicated("wikidata_id", keep=False)][
        ["player_id", "player_name", "wikidata_id", "dob"]
    ]
    duplicate_names = players[players.duplicated("player_name", keep=False)][
        ["player_id", "player_name", "country", "teams"]
    ].sort_values("player_name")

    # Manual review sample, stratified by pool and confidence.
    sample = identity.copy()
    sample["review_decision"] = ""
    sample["reviewer"] = ""
    sample["review_notes"] = ""
    sample = sample[
        [
            "player_id",
            "player_name",
            "country",
            "teams",
            "pools",
            "dob",
            "dob_precision",
            "age_at_season_start",
            "wikidata_id",
            "wikidata_label",
            "wikidata_countries",
            "club_match",
            "country_match",
            "direct_full_name",
            "search_full_name",
            "confidence",
            "confidence_reason",
            "review_decision",
            "reviewer",
            "review_notes",
        ]
    ]
    n = min(args.sample_size, len(sample))
    parts = []
    for _, group in sample.groupby(["pools", "confidence"]):
        take = max(1, round(n * len(group) / len(sample)))
        parts.append(group.sample(n=min(take, len(group)), random_state=args.seed))
    sample = pd.concat(parts).head(n).reset_index(drop=True)
    sample.to_csv(PROCESSED / "age_validation_sample.csv", index=False, encoding="utf-8-sig")

    review_out = review.copy()
    review_out["review_decision"] = ""
    review_out["reviewer"] = ""
    review_out["review_notes"] = ""
    review_out.to_csv(PROCESSED / "age_review_template.csv", index=False, encoding="utf-8-sig")

    summary = {
        "identity_rows": len(identity),
        "review_rows": len(review),
        "errors": errors,
        "coverage_by_pool": coverage,
        "confidence": identity["confidence"].value_counts().to_dict() if len(identity) else {},
        "confidence_reasons": identity["confidence_reason"].value_counts().to_dict() if len(identity) else {},
        "review_reasons": review["reason"].value_counts().to_dict() if len(review) else {},
        "support": support.to_dict(),
        "age_min": int(identity["age_at_season_start"].min()) if len(identity) else None,
        "age_max": int(identity["age_at_season_start"].max()) if len(identity) else None,
        "shared_wikidata_ids": int(shared_ids["wikidata_id"].nunique()),
        "duplicate_statsbomb_names": int(duplicate_names["player_name"].nunique()),
        "sample_rows": len(sample),
    }
    (PROCESSED / "age_validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if len(shared_ids):
        print("\nSHARED WIKIDATA IDS")
        print(shared_ids.to_string(index=False))
    if len(duplicate_names):
        print("\nSTATSBOMB DUPLICATE NAMES")
        print(duplicate_names.to_string(index=False))


if __name__ == "__main__":
    main()
