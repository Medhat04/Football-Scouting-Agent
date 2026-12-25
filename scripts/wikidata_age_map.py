"""
Age enrichment for ScoutAI.

Reads the StatsBomb player list produced by ``extract_age_players.py``, queries
Wikidata for footballers with matching labels/aliases, fetches club history to
disambiguate common names, and scores candidates against StatsBomb country,
club and season age plausibility.

Evidence is split into direct (label/alias) and search (full-text fallback)
provenance so a nickname match can never be accepted on its own. Accepted rows
are labelled ``high`` (club-history match) or ``medium`` (exact name +
nationality). Everything else goes to review with the reason recorded.

The Wikidata responses are cached in ``data/processed/wikidata_cache.json``;
use ``--offline`` to rebuild the CSV from the cache without network access.

Outputs:
  data/processed/age_candidates.csv
  data/processed/player_identity.csv
  data/processed/age_review.csv
  data/processed/age_coverage.json
  data/processed/wikidata_cache.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd
import requests

from scoutai.identity import SEASON_START, name_variants, score_candidate, select_candidate

ROOT = Path(r"D:\NU\Semester 7\MLOps\Project")
PROCESSED = ROOT / "data" / "processed"
CACHE_PATH = PROCESSED / "wikidata_cache.json"
SPARQL = "https://query.wikidata.org/sparql"
SEARCH_API = "https://www.wikidata.org/w/api.php"
HEADERS = {
    "User-Agent": "ScoutAI-UniversityProject/0.1 (research; contact: team@example.com)",
    "Accept": "application/sparql-results+json",
}
CACHE_VERSION = 3


def split(value: object) -> list[str]:
    if not isinstance(value, str) or not value or value == "nan":
        return []
    return [x.strip() for x in value.split("|") if x.strip()]


def post_sparql(query: str, retries: int = 4) -> list[dict]:
    last_error = None
    for attempt in range(retries):
        try:
            r = requests.post(SPARQL, data={"query": query}, headers=HEADERS, timeout=180)
            if r.status_code == 200:
                return r.json()["results"]["bindings"]
            last_error = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10 * (attempt + 1))
                continue
            r.raise_for_status()
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Wikidata query failed after {retries} retries: {last_error}")


def fetch_candidates(names: list[str]) -> list[dict]:
    values = " ".join(json.dumps(n, ensure_ascii=False) + "@en" for n in names)
    query = f"""
SELECT ?person ?personLabel ?dob ?dobPrecision ?countryLabel ?positionLabel ?name WHERE {{
  VALUES ?name {{ {values} }}
  {{ ?person rdfs:label ?name. }} UNION {{ ?person skos:altLabel ?name. }}
  ?person wdt:P106 wd:Q937857.
  OPTIONAL {{
    ?person p:P569 ?dobStmt.
    ?dobStmt psv:P569 ?dobValue.
    ?dobValue wikibase:timeValue ?dob.
    OPTIONAL {{ ?dobValue wikibase:timePrecision ?dobPrecision. }}
    FILTER NOT EXISTS {{ ?dobStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  OPTIONAL {{
    ?person p:P27 ?countryStmt.
    ?countryStmt ps:P27 ?country.
    FILTER NOT EXISTS {{ ?countryStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  OPTIONAL {{
    ?person p:P413 ?positionStmt.
    ?positionStmt ps:P413 ?position.
    FILTER NOT EXISTS {{ ?positionStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,es,fr,de,pt,it,nl,mul". }}
}}
LIMIT 10000
"""
    return post_sparql(query)


def fetch_by_ids(qids: list[str]) -> list[dict]:
    values = " ".join("wd:" + q for q in qids)
    query = f"""
SELECT ?person ?personLabel ?dob ?dobPrecision ?countryLabel ?positionLabel ?clubLabel WHERE {{
  VALUES ?person {{ {values} }}
  ?person wdt:P106 wd:Q937857.
  OPTIONAL {{
    ?person p:P569 ?dobStmt.
    ?dobStmt psv:P569 ?dobValue.
    ?dobValue wikibase:timeValue ?dob.
    OPTIONAL {{ ?dobValue wikibase:timePrecision ?dobPrecision. }}
    FILTER NOT EXISTS {{ ?dobStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  OPTIONAL {{
    ?person p:P27 ?countryStmt.
    ?countryStmt ps:P27 ?country.
    FILTER NOT EXISTS {{ ?countryStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  OPTIONAL {{
    ?person p:P413 ?positionStmt.
    ?positionStmt ps:P413 ?position.
    FILTER NOT EXISTS {{ ?positionStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  OPTIONAL {{
    ?person p:P54 ?clubStmt.
    ?clubStmt ps:P54 ?club.
    FILTER NOT EXISTS {{ ?clubStmt wikibase:rank wikibase:DeprecatedRank. }}
  }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,es,fr,de,pt,it,nl,mul". }}
}}
LIMIT 10000
"""
    return post_sparql(query)


def fetch_clubs(qids: list[str], batch_size: int = 100, cache: Cache | None = None) -> dict[str, set[str]]:
    """Fetch full club history.

    ``wdt:P54`` only returns the preferred-rank (usually current) club, so the
    statement form ``p:P54/ps:P54`` is required to get every club a player
    turned out for. When a cache is supplied the results are checkpointed after
    every batch, which makes the long job resumable.
    """
    clubs: dict[str, set[str]] = defaultdict(set)
    for start in range(0, len(qids), batch_size):
        batch = qids[start : start + batch_size]
        values = " ".join("wd:" + q for q in batch)
        query = f"""
SELECT ?person ?clubLabel WHERE {{
  VALUES ?person {{ {values} }}
  ?person p:P54 ?clubStmt.
  ?clubStmt ps:P54 ?club.
  FILTER NOT EXISTS {{ ?clubStmt wikibase:rank wikibase:DeprecatedRank. }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,es,fr,de,pt,it,nl,mul". }}
}}
LIMIT 10000
"""
        for b in post_sparql(query):
            qid = b["person"]["value"].rsplit("/", 1)[-1]
            label = b.get("clubLabel", {}).get("value")
            if label:
                clubs[qid].add(label)
        if cache is not None:
            for qid in batch:
                rec = cache.candidate(qid)
                if clubs.get(qid):
                    rec["clubs"] = sorted(clubs[qid])
                rec["clubs_fetched"] = True
            cache.save()
        time.sleep(1.0)
    return clubs


def label_of(entity: dict) -> str:
    """Pick the best available label for an entity."""
    labels = entity.get("labels", {})
    for lang in ("en", "mul", "es", "fr", "de", "pt", "it", "nl"):
        value = labels.get(lang, {}).get("value")
        if value:
            return value
    return ""


def backfill_labels(cache: Cache) -> int:
    """Fill labels that the SPARQL label service could not resolve.

    Some items only carry a ``mul`` (multilingual) label. The label service
    ignores it and returns the QID, so those rows are repaired here through the
    entity API.
    """
    missing = [
        qid
        for qid, rec in cache.candidates.items()
        if not rec.get("label") or re.fullmatch(r"Q\d+", rec["label"])
    ]
    for start in range(0, len(missing), 50):
        params = {
            "action": "wbgetentities",
            "ids": "|".join(missing[start : start + 50]),
            "props": "labels",
            "languages": "en|mul|es|fr|de|pt|it|nl",
            "format": "json",
        }
        for attempt in range(4):
            try:
                r = requests.get(SEARCH_API, params=params, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=60)
                r.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(5 * (attempt + 1))
        for qid, entity in r.json().get("entities", {}).items():
            label = label_of(entity)
            if label:
                cache.candidate(qid)["label"] = label
        time.sleep(1.0)
    return len(missing)


def search_entities(name: str, limit: int = 5) -> list[dict]:
    params = {
        "action": "wbsearchentities",
        "search": name,
        "language": "en",
        "uselang": "en",
        "limit": limit,
        "type": "item",
        "format": "json",
    }
    last_error = None
    for attempt in range(4):
        try:
            r = requests.get(SEARCH_API, params=params, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=30)
            if r.status_code == 200:
                return r.json().get("search", [])
            last_error = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(8 * (attempt + 1))
                continue
            r.raise_for_status()
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(8 * (attempt + 1))
    print(f"  search failed for {name!r}: {last_error}", flush=True)
    return []


class Cache:
    """JSON-backed store for Wikidata responses."""

    def __init__(self, path: Path):
        self.path = path
        self.candidates: dict[str, dict] = {}
        self.searched_terms: dict[str, list[str]] = {}
        self.batches_done = 0
        self.names_hash = ""
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("version") == CACHE_VERSION:
                self.candidates = data.get("candidates", {})
                self.searched_terms = data.get("searched_terms", {})
                self.batches_done = int(data.get("batches_done", 0))
                self.names_hash = data.get("names_hash", "")

    def candidate(self, qid: str) -> dict:
        return self.candidates.setdefault(
            qid,
            {
                "label": "",
                "dobs": [],
                "dob_precisions": [],
                "countries": [],
                "positions": [],
                "direct_names": [],
                "clubs": [],
                "clubs_fetched": False,
            },
        )

    def add_row(self, row: dict, direct: bool = False) -> None:
        qid = row["person"]["value"].rsplit("/", 1)[-1]
        rec = self.candidate(qid)
        if not rec["label"] and row.get("personLabel"):
            rec["label"] = row["personLabel"]["value"]
        for field, key in (
            ("dobs", "dob"),
            ("dob_precisions", "dobPrecision"),
            ("countries", "countryLabel"),
            ("positions", "positionLabel"),
            ("clubs", "clubLabel"),
        ):
            if row.get(key):
                value = row[key]["value"][:10] if key == "dob" else row[key]["value"]
                if value not in rec[field]:
                    rec[field].append(value)
        if direct and row.get("name") and row["name"]["value"] not in rec["direct_names"]:
            rec["direct_names"].append(row["name"]["value"])

    def save(self) -> None:
        payload = {
            "version": CACHE_VERSION,
            "candidates": self.candidates,
            "searched_terms": self.searched_terms,
            "batches_done": self.batches_done,
            "names_hash": self.names_hash,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-players", type=int, default=0, help="Limit for a pilot run; 0 = all players")
    parser.add_argument("--pool", default="", help="Filter to one pool id")
    parser.add_argument("--batch-size", type=int, default=150)
    parser.add_argument("--offline", action="store_true", help="Rebuild from the cache without network access")
    parser.add_argument("--no-requery", action="store_true", help="Trust the candidate cache and only finish missing work")
    parser.add_argument("--out-suffix", default="", help="Suffix for pilot outputs, e.g. _smoke")
    args = parser.parse_args()
    suffix = args.out_suffix

    PROCESSED.mkdir(parents=True, exist_ok=True)
    players = pd.read_csv(PROCESSED / "age_players.csv", dtype={"player_id": str}).fillna("")
    if args.pool:
        players = players[players["pools"].str.contains(args.pool, regex=False)].copy()
    if args.limit_players:
        players = players.head(args.limit_players).copy()

    # Player -> name variants, and the reverse index used for label matching.
    player_variants: dict[str, set[str]] = {}
    name_to_players: dict[str, set[str]] = defaultdict(set)
    for _, row in players.iterrows():
        pid = str(row["player_id"])
        variants = name_variants(row["player_name"], row["all_nicknames"])
        player_variants[pid] = variants
        for v in variants:
            name_to_players[v].add(pid)

    all_names = sorted(name_to_players)
    print(f"players={len(players)} name_variants={len(all_names)}", flush=True)

    cache = Cache(CACHE_PATH)

    names_hash = hashlib.sha1("\n".join(all_names).encode("utf-8")).hexdigest()
    if cache.names_hash and cache.names_hash != names_hash:
        # A different player list invalidates the batch cursor.
        cache.batches_done = 0
    cache.names_hash = names_hash

    if not args.offline and not args.no_requery:
        total_batches = (len(all_names) + args.batch_size - 1) // args.batch_size
        for index in range(cache.batches_done, total_batches):
            batch = all_names[index * args.batch_size : (index + 1) * args.batch_size]
            print(f"candidates batch {index + 1}/{total_batches}: {len(batch)} names ...", flush=True)
            for row in fetch_candidates(batch):
                cache.add_row(row, direct=True)
            cache.batches_done = index + 1
            cache.save()
            time.sleep(1.0)

    print(f"candidates={len(cache.candidates)}", flush=True)

    if not args.offline:
        missing_clubs = [q for q, rec in cache.candidates.items() if not rec.get("clubs_fetched")]
        if missing_clubs:
            print(f"fetching club history for {len(missing_clubs)} candidates ...", flush=True)
            fetch_clubs(missing_clubs, cache=cache)
            cache.save()

    # Link candidates to players through direct label/alias names.
    direct_candidates: dict[str, set[str]] = defaultdict(set)
    for qid, rec in cache.candidates.items():
        for name in rec["direct_names"]:
            for pid in name_to_players.get(name, set()):
                direct_candidates[pid].add(qid)

    # Full-text fallback for players with no direct candidate. The matched term
    # is cached so a nickname hit is never mistaken for a full-name hit.
    if not args.offline:
        unmatched = [row for _, row in players.iterrows() if not direct_candidates.get(str(row["player_id"]))]
        print(f"fallback search for {len(unmatched)} unmatched players ...", flush=True)
        searched = 0
        for row in unmatched:
            terms = [row["player_name"]] + split(row["all_nicknames"])
            for term in dict.fromkeys(t for t in terms if t):
                if term in cache.searched_terms:
                    qids = cache.searched_terms[term]
                else:
                    qids = [
                        r["id"]
                        for r in search_entities(term)
                        if "football" in (r.get("description") or "").lower()
                        or "soccer" in (r.get("description") or "").lower()
                    ]
                    cache.searched_terms[term] = qids
                    searched += 1
                    time.sleep(1.2)
                if qids:
                    break
            if searched and searched % 25 == 0:
                print(f"  searched {searched} new terms", flush=True)
                cache.save()
        cache.save()
        new_qids = sorted({q for term in cache.searched_terms.values() for q in term} - set(cache.candidates))
        if new_qids:
            print(f"fetching entity data for {len(new_qids)} fallback candidates ...", flush=True)
            for start in range(0, len(new_qids), 50):
                for row in fetch_by_ids(new_qids[start : start + 50]):
                    cache.add_row(row)
                time.sleep(1.0)
            cache.save()

    if not args.offline:
        fixed = backfill_labels(cache)
        if fixed:
            print(f"backfilled labels for {fixed} candidates", flush=True)
            cache.save()

    # Search evidence per player: which terms we searched and which entities
    # they returned. Iterating player variants keeps this cheap.
    search_by_qid: dict[str, dict[str, list[str]]] = {}
    for pid, variants in player_variants.items():
        by_qid: dict[str, list[str]] = defaultdict(list)
        for term in variants:
            for qid in cache.searched_terms.get(term, []):
                if term not in by_qid[qid]:
                    by_qid[qid].append(term)
        search_by_qid[pid] = by_qid

    identity_rows = []
    review_rows = []
    counts = defaultdict(lambda: defaultdict(int))

    for _, row in players.iterrows():
        pid = str(row["player_id"])
        pool = row["pools"].split(" | ")[0]
        season_start = SEASON_START.get(pool)
        teams = split(row["teams"])
        nicknames = split(row["all_nicknames"])
        fallback_terms = search_by_qid.get(pid, {})
        qids = direct_candidates.get(pid, set()) | set(fallback_terms)

        scored = []
        for qid in sorted(qids):
            rec = cache.candidates.get(qid)
            if not rec:
                continue
            search_names = fallback_terms.get(qid, [])
            scored.append(
                score_candidate(
                    wikidata_id=qid,
                    label=rec["label"],
                    dobs=rec["dobs"],
                    dob_precisions=rec["dob_precisions"],
                    countries=rec["countries"],
                    positions=rec["positions"],
                    clubs=rec["clubs"],
                    direct_names=rec["direct_names"],
                    search_names=search_names,
                    statsbomb_name=row["player_name"],
                    statsbomb_nicknames=nicknames,
                    statsbomb_country=row["country"],
                    statsbomb_teams=teams,
                    season_start=season_start,
                )
            )

        chosen, reason, confidence = select_candidate(scored)
        base = {
            "player_id": pid,
            "player_name": row["player_name"],
            "country": row["country"],
            "pools": row["pools"],
            "teams": row["teams"],
            "positions": row["positions"],
        }

        if chosen is None:
            review_rows.append(
                {
                    **base,
                    "reason": reason,
                    "candidates": json.dumps(scored, ensure_ascii=False),
                }
            )
            counts[pool]["review"] += 1
            counts[pool][reason] += 1
            continue

        identity_rows.append(
            {
                **base,
                "wikidata_id": chosen["wikidata_id"],
                "wikidata_label": chosen["label"],
                "dob": chosen["dobs"],
                "dob_precision": chosen["dob_precision"],
                "age_at_season_start": chosen["age_at_season_start"],
                "wikidata_countries": chosen["countries"],
                "wikidata_positions": chosen["positions"],
                "club_match": chosen["club_match"],
                "country_match": chosen["country_match"],
                "direct_full_name": chosen["direct_full_name"],
                "search_full_name": chosen["search_full_name"],
                "confidence": confidence,
                "confidence_reason": reason,
                "source": "wikidata",
                "verified": False,
            }
        )
        counts[pool][confidence] += 1
        counts[pool][reason] += 1

    identity = pd.DataFrame(identity_rows)
    review = pd.DataFrame(review_rows)
    candidates_out = pd.DataFrame(
        [
            {
                "wikidata_id": qid,
                "label": rec["label"],
                "dobs": "|".join(rec["dobs"]),
                "dob_precisions": "|".join(rec["dob_precisions"]),
                "countries": "|".join(rec["countries"]),
                "positions": "|".join(rec["positions"]),
                "clubs": "|".join(rec["clubs"]),
                "direct_names": "|".join(rec["direct_names"]),
            }
            for qid, rec in cache.candidates.items()
        ]
    )

    identity.to_csv(PROCESSED / f"player_identity{suffix}.csv", index=False, encoding="utf-8-sig")
    review.to_csv(PROCESSED / f"age_review{suffix}.csv", index=False, encoding="utf-8-sig")
    candidates_out.to_csv(PROCESSED / f"age_candidates{suffix}.csv", index=False, encoding="utf-8-sig")

    by_pool = {}
    for pool in sorted({str(p).split(" | ")[0] for p in players["pools"]}):
        total = int(sum(1 for p in players["pools"] if pool in str(p).split(" | ")))
        by_pool[pool] = {
            "players": total,
            "high": int(counts[pool]["high"]),
            "medium": int(counts[pool]["medium"]),
            "review": int(counts[pool]["review"]),
            "coverage_pct": round(100 * (counts[pool]["high"] + counts[pool]["medium"]) / total, 2) if total else 0,
        }

    coverage = {
        "players_total": len(players),
        "accepted": len(identity),
        "high": int((identity["confidence"] == "high").sum()) if len(identity) else 0,
        "medium": int((identity["confidence"] == "medium").sum()) if len(identity) else 0,
        "review": len(review),
        "coverage_pct": round(100 * len(identity) / len(players), 2) if len(players) else 0,
        "by_pool": by_pool,
        "confidence_reasons": identity["confidence_reason"].value_counts().to_dict() if len(identity) else {},
        "review_reasons": review["reason"].value_counts().to_dict() if len(review) else {},
    }
    (PROCESSED / f"age_coverage{suffix}.json").write_text(json.dumps(coverage, indent=2), encoding="utf-8")
    print(json.dumps(coverage, indent=2))


if __name__ == "__main__":
    main()
