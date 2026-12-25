# Age enrichment: StatsBomb → Wikidata

StatsBomb Open Data has no date of birth, but the product needs age as a filter
and as report context. Age is enriched from Wikidata and attached to the
**StatsBomb `player_id`**, never to a name alone.

Age is **never a ranking metric**. It cannot change a score, a percentile or a
weight; it is only used to filter and to describe a player.

## Files

| File | Role |
|---|---|
| `scripts/extract_age_players.py` | Builds `data/processed/age_players.csv` from lineups + matches |
| `scripts/wikidata_age_map.py` | Queries Wikidata, scores candidates, writes the identity and review tables |
| `scripts/validate_age_mapping.py` | Structural checks, coverage, manual-review samples |
| `scoutai/identity/normalize.py` | Name/nationality/club normalisation, age maths |
| `scoutai/identity/scoring.py` | Candidate scoring and selection rules (unit-tested) |
| `data/processed/wikidata_cache.json` | Cached Wikidata responses, versioned |
| `data/processed/player_identity.csv` | Accepted rows only (`high` / `medium`) |
| `data/processed/age_review.csv` | Rejected or unresolved rows, with candidates and reason |
| `data/processed/age_validation_sample.csv` | Stratified manual-review sample |
| `data/processed/age_validation_summary.json` | Machine-readable validation output |

## Pipeline

```text
lineups + matches ──► age_players.csv (4,286 players, both pools)
                        │
                        ├─ direct lookup: label / alias per name variant (batched SPARQL)
                        ├─ full-text fallback: wbsearchentities (only if direct lookup is empty)
                        ├─ club history: P54 statement form (all clubs, not just the current one)
                        ▼
                 candidate scoring (club, nationality, name, age plausibility)
                        │
              ┌─────────┴──────────┐
        accepted (high/medium)   review (+ reason)
```

### 1. Player list

`age_players.csv` is keyed by `player_id` and carries `player_name`,
`all_nicknames`, `country`, `teams`, `positions`, `pools` and
`match_appearances`. Both pools are included: `men_club_2015_16` and
`women_club_2023_24`.

### 2. Candidate lookup

Name variants (normalised full name, nickname variants, accent-folded forms) are
sent in batches of 150 to the Wikidata SPARQL endpoint, matching `rdfs:label`
and `skos:altLabel` on entities with occupation `Q937857` (footballer).

Players with **no** direct candidate get a `wbsearchentities` full-text search.
The searched term is cached separately, so a hit produced by a nickname is never
silently treated as a full-name hit.

### 3. Club history

`wdt:P54` returns only the **preferred-rank** statement, which for a living
player is usually their current club. That caused real losses: Saúl Ñíguez,
Romelu Lukaku and Sadio Mané all failed to match their 2015/16 clubs because
Wikidata now stores a single preferred club.

The job therefore uses the statement form:

```sparql
?person p:P54 ?stmt . ?stmt ps:P54 ?club .
FILTER NOT EXISTS { ?stmt wikibase:rank wikibase:DeprecatedRank . }
```

The same statement form is used for `P569` (DOB), `P27` (citizenship) and
`P413` (position), so preferred ranks never hide values and deprecated
statements are skipped.

### 4. Evidence and confidence

| Signal | Rule |
|---|---|
| Club | Any `P54` club normalises to a team the player appeared for in the pool-season |
| Nationality | `P27` matches the StatsBomb country, through a documented alias table (e.g. England → United Kingdom) |
| Name | StatsBomb full name equals a Wikidata label/alias, from direct or search evidence |

| Tier | Rule | Meaning |
|---|---|---|
| `high` | Exactly one eligible candidate has a club match | Club evidence disambiguates |
| `medium` | No club evidence, but the only eligible candidate has an exact full-name match **and** matching nationality | Name + nationality, flagged |
| review | Ambiguous DOB, no DOB, implausible age, multiple eligible candidates, name-only, nickname-only, nationality mismatch, or no candidate | Not guessed |

A **nickname-only** or **country-only** match is never accepted. Two real false
positives from the earlier country-only rule motivated this:

- **Joaquín Sánchez Rodríguez** matched `Q59914882` (a different footballer born 1999).
- **José Vicente Gómez Umpiérrez** matched `Q68018492` (born 1971).

Both are now rejected because the full name does not match and there is no club
evidence.

### 5. Selection

`select_candidate` is deterministic, in this order:

1. exactly one eligible candidate with a club match → `high`
2. exactly one eligible candidate, full-name match and nationality match → `medium`
3. exactly one country match among several eligible candidates, with a direct full-name match → `medium`
4. full-name match but nationality mismatch → review (`country_mismatch`)
5. several eligible candidates → review (`multiple_eligible_candidates`)
6. an eligible candidate that fails the name rule → review (`unsupported_name_match`)
7. candidates but none eligible → review (`no_eligible_candidate`)
8. no candidate → review (`unmatched`)

### 6. Age

`age_at_season_start` is computed from the DOB and the pool-season start
(`SEASON_START`), using a whole-year age. Ages outside 15–45 are treated as
implausible and the candidate becomes ineligible. A DOB with year-only precision
is kept but flagged in `dob_precision`.

## Running it

```bash
make age-players      # rebuild age_players.csv from StatsBomb
make age-enrich       # query Wikidata (long, checkpointed cache)
make age-offline      # rebuild CSVs from the cache, no network
make age-validate     # structural checks + coverage + review samples
make test             # 63 tests, ≥ 80% coverage gate
```

The enrichment job is resumable. Candidate responses, club history and
full-text searches are checkpointed to `wikidata_cache.json`; if a run is
interrupted, `--no-requery` continues without repeating finished work:

```bash
python scripts/wikidata_age_map.py --no-requery
```

## Measured results

Full run: 4,286 players, 75 name batches, 4,614 candidate entities. 533 players
had no direct candidate and went through the full-text fallback.

19 entities only carry a `mul` (multilingual) label, which the SPARQL label
service ignores. They are repaired through the entity API after the main pass, so
no accepted row shows a bare QID as its label.

| Pool | Players | Accepted | `high` | `medium` | Review | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| `men_club_2015_16` | 2,547 | 2,356 | 2,255 (88.54%) | 101 (3.97%) | 191 | 92.50% |
| `women_club_2023_24` | 1,739 | 1,398 | 454 (26.11%) | 944 (54.28%) | 341 | 80.39% |
| **Both pools** | **4,286** | **3,754** | **2,709 (63.21%)** | **1,045 (24.38%)** | **532** | **87.59%** |

Accepted evidence:

| Reason | Rows |
|---|---:|
| `unique_club_match` | 2,709 |
| `unique_name_and_country` | 1,031 |
| `unique_country_and_full_name` | 14 |

Review reasons:

| Reason | Rows |
|---|---:|
| `unmatched` | 255 |
| `no_eligible_candidate` | 106 |
| `unsupported_name_match` | 99 |
| `country_mismatch` | 49 |
| `multiple_eligible_candidates` | 23 |

DOB quality: 3,751 of 3,754 accepted rows have day precision, 3 have year
precision (flagged in `dob_precision`). Age at season start ranges 15–42, median
25. `validate_age_mapping.py` reports **zero structural errors**, no duplicate
`player_id`, and no overlap between the accepted and review tables.

### Effect of the club-history fix

The first pass used `wdt:P54` for club history and reached 85.58% (3,668 rows,
2,406 `high`). Because `wdt:P54` returns only the preferred-rank club, several
well-known players were sent to review. Switching to `p:P54/ps:P54` raised
coverage to 87.59% and `high` to 2,709:

| Player | Before | After |
|---|---|---|
| Saúl Ñíguez | review | `high`, Atlético Madrid |
| Romelu Lukaku | review | `high`, Everton |
| Sadio Mané | review | `high`, Southampton |

### False positives fixed

| Player | Old behaviour | Current behaviour |
|---|---|---|
| Joaquín Sánchez Rodríguez | matched `Q59914882`, a footballer born 1999 | review, `unsupported_name_match` |
| José Vicente Gómez Umpiérrez | matched `Q68018492`, born 1971 | review, `unsupported_name_match` |

Gianluigi Buffon stays in review (`no_eligible_candidate`) because Wikidata has
two non-deprecated DOBs a week apart. Picking one would be a guess.

### Precision status

`age_validation_sample.csv` holds 60 rows stratified by pool and confidence
tier (38 men, 22 women; 43 `high`, 17 `medium`). All 60 were checked against
live Wikidata entity claims (`P569` DOB, `P27` country, `P641` sport, `P54`
clubs where present): every row had a single non-deprecated DOB matching the
CSV, a consistent country, and a footballer occupation. Result: **60 accept,
0 reject, 0 uncertain → 100% sample precision** (`age_review_result.json`).
That is a sample check, not a population-level precision guarantee, and the
reviewer is recorded as `scoutai-agent (Wikidata P569/P27/P641/P54 cross-check)`
rather than a human sign-off. `verified` remains `false` in
`player_identity.csv` until a team member signs off; coverage is never
presented as precision.

## Known limitations

- **Women's coverage is lower.** Wikidata has thinner club-history data for
  women's football, so more rows fall back to `medium` or to review. This is
  reported, not hidden.
- **Duplicate StatsBomb identity.** `136429` and `409118` are both "Miku Kojima"
  at the same club; both resolve to `Q97738752`. This is a StatsBomb-side
  duplicate, not a Wikidata error, and is surfaced by validation.
- **Ambiguous DOB.** Some entities have two non-deprecated `P569` values
  (e.g. Gianluigi Buffon, one week apart). The row stays in review rather than
  picking a date.
- **Recall.** Unmatched players are mostly very short cameos, youth players and
  non-English names. Querying `@es`, `@fr`, `@de` and `@it` labels is the next
  recall improvement.
- **`verified` is false** for every row until a team member checks it against the
  source. `age_validation_sample.csv` now carries the 60 agent-assisted review
  decisions and `age_review_result.json` carries the summary; it is still not a
  human sign-off.
