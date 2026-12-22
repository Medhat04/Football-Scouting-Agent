# Level 0: what the StatsBomb open data actually contains

This is the audit of the raw layer, written before any aggregation. Every
number below is produced by `scripts/audit_raw_data.py`; nothing is estimated
by hand.

```bash
make audit                          # 40-match event sample, writes data/processed/raw_audit.json
python scripts/audit_raw_data.py --events-sample 0   # scans all 2,288 in-scope matches (~13 GB)
```

Snapshot: `open-data` @ `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb` (2026-09-07),
clean working tree. Sizes are GiB as reported by the script.

## 1. Inventory

| Item | Count |
|---|---:|
| Competitions in `competitions.json` | 24 |
| Competition-seasons | 80 |
| Matches in `matches/*/*.json` | 3,961 |
| Event files | 4,235 |
| Lineup files | 4,235 |
| 360 files | 426 |
| Unique player ids in all lineups | 11,794 |
| Event files without match metadata | 274 |
| Event volume (`events/` on disk) | 12.54 GiB |
| 360 volume (`three-sixty/` on disk) | 3.10 GiB |
| Lineups on disk | 0.08 GiB |
| Matches metadata on disk | 0.01 GiB |

Five folders, five different roles:

```text
open-data/data/
├── competitions.json          # 1 row per competition-season (80)
├── matches/{competition_id}/{season_id}.json   # 1 array of match rows per competition-season
├── lineups/{match_id}.json    # squads + appearance intervals, 1 file per match
├── events/{match_id}.json     # every on-ball event, 1 file per match (~3.5k events)
└── three-sixty/{match_id}.json# freeze frames, 426 matches only, none in our pools
```

`match_id` is the join key across `matches`, `lineups`, `events` and
`three-sixty`. It is an **integer in the JSON** and a **filename stem** on disk;
the audit normalises it to `str` once, because mixing the two types silently
produces "0 matches found" bugs (it happened during this audit).

## 2. `competitions.json`

One array, 80 rows, 24 distinct `competition_id`s, 80 distinct
`(competition_id, season_id)` pairs.

| Field | Meaning |
|---|---|
| `competition_id`, `season_id` | Identity of the competition-season |
| `country_name`, `competition_name`, `season_name` | Display labels |
| `competition_gender` | `male` (67 rows) / `female` (13) |
| `competition_youth` | 1 youth competition in the repo, outside our pools |
| `competition_international` | 17 international competitions, outside our pools |
| `match_updated`, `match_available` | When StatsBomb last touched / released the data |
| `match_updated_360`, `match_available_360` | Same, for 360 data (present even when no 360 file exists) |

Only **9** of those 80 competition-seasons are in scope, declared in
`configs/pools.yaml`:

| Pool | Competition-seasons | Matches |
|---|---|---:|
| `men_club_2015_16` | Premier League, La Liga, Serie A, Ligue 1 — 2015/2016 | 1,517 |
| `women_club_2023_24` | Liga F, WSL, Serie A Women, Frauen Bundesliga — 2023/2024; NWSL 2023 | 771 |

Two scope notes:

- Bundesliga 2015/16 exists in the repo but has only 34 matches, so it is not a
  complete season and is excluded from the men's pool.
- NWSL runs on a calendar year: its `season_name` is `2023`, not `2023/2024`,
  even though it is grouped into the women's 2023/24 pool. The women's pool
  therefore spans 2023-03-25 → 2024-06-16, not a single European season.

## 3. `matches/{competition_id}/{season_id}.json`

80 files, 3,961 rows, all with `match_status = available`. One row per match:

```json
{
  "match_id": 3754217,
  "match_date": "2016-04-17",
  "kick_off": "16:00:00.000",
  "competition": {"competition_id": 2, "country_name": "England", "competition_name": "Premier League"},
  "season": {"season_id": 27, "season_name": "2015/2016"},
  "home_team": {"home_team_id": 33, "home_team_name": "Chelsea", "home_team_gender": "male",
                 "managers": [{"id": 383, "name": "...", "nickname": "José Mourinho", "dob": "1963-01-26"}]},
  "away_team": {"away_team_id": 1, "away_team_name": "Arsenal", "..." : "..."},
  "home_score": 0, "away_score": 0,
  "match_week": 34,
  "competition_stage": {"id": 1, "name": "Regular Season"},
  "stadium": {"id": 1, "name": "Stamford Bridge", "country": {"id": 68, "name": "England"}},
  "referee": {"id": 17, "name": "Michael Oliver"},
  "metadata": {"data_version": "1.1.0", "shot_fidelity_version": "2", "xy_fidelity_version": "2"}
}
```

What this file gives us:

- The **pool assignment** (`competition_id` + `season_id`), match date, teams,
  score, match week, stage, stadium and referee.
- **Manager** names and dates of birth — the only people in the dataset with a
  DOB. Players have none.
- **Data fidelity flags.** 3,771 matches are `1.1.0`; 100 are `1.0.2`, 88 are
  `1.0.3` and 2 have no version. Both pools are homogeneous: the men's pool is
  1,515 × `1.1.0` plus the same 2 unversioned matches; the women's pool is
  771 × `1.1.0`. The older versions live in competitions we do not use.
- 202 matches have no referee. 197 have no `shot_fidelity_version`, 243 no
  `xy_fidelity_version` — metadata completeness, not event completeness.

## 4. `lineups/{match_id}.json`

One array with two team objects per match (`team_id`, `team_name`,
`lineup: [...]`). This is the **only authoritative source of minutes** in the
open data; events do not contain them.

```json
{
  "player_id": 3339,
  "player_name": "Asmir Begović",
  "player_nickname": null,
  "jersey_number": 1,
  "country": {"id": 28, "name": "Bosnia and Herzegovina"},
  "cards": [{"time": "09:15", "card_type": "Yellow Card", "reason": "Foul Committed", "period": 1}],
  "positions": [
    {
      "position_id": 1, "position": "Goalkeeper",
      "from": "00:00", "to": null,
      "from_period": 1, "to_period": null,
      "start_reason": "Starting XI", "end_reason": "Final Whistle"
    }
  ]
}
```

### 4.1 Squad, not XI

A lineup holds the whole match squad, not the eleven who started. Across the
4,235 files: **161,958 entries, 121,214 played (74.8%), 40,744 never left the
bench (25.2%)**. Squads range from 11 to 26 entries, median 18. In our pools:
57,665 entries for men (15,569 unused) and 30,057 for women (6,565 unused).

A player who did not play has `positions: []`. That is how unused substitutes
are identified — there is no `is_starter` flag. Any "appearances" count that
forgets this inflates the population by about a third.

### 4.2 Position intervals are the minutes source

`positions` is a list of **intervals**, not a single position. The same player
can appear in several intervals because of tactical shifts, injuries, or being
off the pitch:

```text
Gareth Bale   00:00 -> 44:35  [Starting XI / Player Off]
              46:01 -> null   [Player On / Final Whistle]        # injured before HT, back after HT
Aaron Ramsey  00:00 -> 45:12  [Starting XI / Tactical Shift]
              45:12 -> 47:40  [Tactical Shift / Tactical Shift]
              47:40 -> 75:12  [Tactical Shift / Tactical Shift]
              75:12 -> null   [Tactical Shift / Final Whistle]
```

Rules that follow from the data (all verified against real files):

1. `from` / `to` are **absolute match-clock** `MM:SS`, not period-relative.
   A second-half substitution reads `91:05`, not `46:05`. The `minute` field of
   events uses the same continuous clock (period 2 starts at minute 45).
2. `to: null` means "still on the pitch at the final whistle"; the duration is
   `match_end − from`, where `match_end` is the clock of the last `Half End`
   event — **not** 90:00. Matches with stoppage time end at 94–97 minutes.
3. Intervals are contiguous within a stint but can have real gaps (injury,
   half-time). Summing interval durations is correct; summing "45 minutes per
   half" is not.
4. `from_period` / `to_period` are unreliable — the audit found intervals such
   as `45:12 → 47:40 (period 2 → period 1)`. Do **not** derive time from the
   period fields; use the clock strings.
5. `start_reason = Tactical Shift` starts a new *interval*, not a new
   appearance. `start_reason` values seen: `Starting XI`, `Substitution - On
   (Tactical)`, `Substitution - On (Injury)`, `Player On`, `Player On (Off
   Camera)`, `Tactical Shift`.
6. `end_reason` values include `Final Whistle`, `Substitution - Off (Tactical)`,
   `Substitution - Off (Injury)`, `Player Off`, `Player Off (Permanent)`,
   `Tactical Shift`, and card dismissals
   (`Foul Committed (Second Yellow)`, `Foul Committed (Red Card)`).
7. Periods 3 and 4 exist: **1,127 events, all from one 2023 NWSL semi-final**.
   In-scope extra time is rare but real; any minutes or event aggregation must
   handle it, not assume two halves.
8. The clock includes stoppage time. Minutes are therefore "match-clock
   minutes" (a full match is ~94–97), and per-90 rates must use the same clock.

### 4.3 Position vocabulary (25 codes) and proposed role map

Counts are intervals across all 4,235 lineups, so they show how often a position
is occupied, not how many players hold it.

| id | Position | Intervals | Proposed role |
|---:|---|---:|---|
| 1 | Goalkeeper | 8,595 | GK |
| 2 | Right Back | 10,556 | FB/WB |
| 3 | Right Center Back | 11,271 | CB |
| 4 | Center Back | 2,166 | CB (legacy code) |
| 5 | Left Center Back | 11,080 | CB |
| 6 | Left Back | 10,097 | FB/WB |
| 7 | Right Wing Back | 2,661 | FB/WB |
| 8 | Left Wing Back | 2,560 | FB/WB |
| 9 | Right Defensive Midfield | 8,578 | DM |
| 10 | Center Defensive Midfield | 6,137 | DM |
| 11 | Left Defensive Midfield | 8,483 | DM |
| 12 | Right Midfield | 5,869 | CM / W (review) |
| 13 | Right Center Midfield | 8,434 | CM |
| 14 | Center Midfield | 102 | CM (legacy code) |
| 15 | Left Center Midfield | 8,445 | CM |
| 16 | Left Midfield | 5,925 | CM / W (review) |
| 17 | Right Wing | 11,320 | W |
| 18 | Right Attacking Midfield | 633 | AM |
| 19 | Center Attacking Midfield | 8,412 | AM |
| 20 | Left Attacking Midfield | 638 | AM |
| 21 | Left Wing | 11,078 | W |
| 22 | Right Center Forward | 5,771 | ST |
| 23 | Center Forward | 11,875 | ST |
| 24 | Left Center Forward | 5,698 | ST |
| 25 | Secondary Striker | 40 | ST (legacy code) |

Codes 4, 14 and 25 are rare legacy labels (2,166 / 102 / 40 intervals) that must
be mapped explicitly or those players become unranked. `Right/Left Midfield`
is the one genuinely ambiguous pair: in a 4-4-2 they are wide midfielders, in a
4-3-3 they are central. The mapping must be frozen in Week 2 with the role
config, and the ambiguous cases logged.

Cards are also available per player (`Yellow Card` 15,600, `Second Yellow` 391,
`Red Card` 371 across the repo), with time, period and reason.

## 5. `events/{match_id}.json`

One array per match with every on-ball action plus the structural events
(`Starting XI`, `Half Start`, `Half End`, `Tactical Shift`, `Substitution`,
`Player On/Off`, `Injury Stoppage`, `Bad Behaviour`).

**In scope: 2,288 files, 8,006,696 events, 33 types, median 3,489 events per
match (2,341–4,686).** Both pools share the same vocabulary — `Pressure`,
`Duel`, `Carry`, `Ball Receipt*` are present in 2015/16 as well as 2023/24, so
per-90 metrics are comparable inside a pool.

### 5.1 Envelope

Fields present on (almost) every event:

| Field | Coverage | Meaning |
|---|---:|---|
| `id`, `index`, `period`, `timestamp`, `minute`, `second` | 100% | Identity and match clock |
| `type` | 100% | Event type id + name |
| `possession`, `possession_team`, `play_pattern` | 100% | Possession id and how it started |
| `team` | 100% | Acting team |
| `player`, `position` | 99.58% | Acting player and their position at that moment |
| `location` | 99.23% | `[x, y]` on a 120 × 80 pitch, attacking left → right |
| `related_events` | 95.53% | Ids of linked events (e.g. pass → receipt) |
| `duration` | 74.24% | Seconds the action lasted |
| `under_pressure` | 21.48% | Pressure flag on defensive/on-ball actions |
| `counterpress` | 3.40% | Counter-pressing flag |

The ~0.4% without `player` are team-level events (whistles, some set-piece
restarts). They must never be attributed to a player.

### 5.2 Type mix (all 2,288 in-scope matches)

| Type | Events | Share |
|---|---:|---:|
| Pass | 2,197,400 | 27.44% |
| Ball Receipt* | 2,062,428 | 25.76% |
| Carry | 1,689,504 | 21.10% |
| Pressure | 771,972 | 9.64% |
| Ball Recovery | 257,763 | 3.22% |
| Duel | 177,731 | 2.22% |
| Clearance | 110,310 | 1.38% |
| Block | 95,569 | 1.19% |
| Dribble | 76,937 | 0.96% |
| Goal Keeper | 72,188 | 0.90% |
| Miscontrol | 71,510 | 0.89% |
| Foul Committed | 62,588 | 0.78% |
| Dispossessed | 61,496 | 0.77% |
| Foul Won | 59,449 | 0.74% |
| Shot | 58,147 | 0.73% |
| Interception | 54,069 | 0.68% |
| Dribbled Past | 46,402 | 0.58% |
| Substitution | 15,252 | 0.19% |
| 50/50 | 10,209 | 0.13% |
| Injury Stoppage | 9,692 | 0.12% |
| Half Start / Half End | 9,156 each | 0.11% |
| Tactical Shift | 6,948 | 0.09% |
| Starting XI | 4,576 | 0.06% |
| Shield | 3,551 | 0.04% |
| Referee Ball-Drop | 3,225 | 0.04% |
| Player Off / Player On | 2,728 / 2,699 | 0.03% |
| Bad Behaviour | 1,693 | 0.02% |
| Error | 1,150 | 0.01% |
| Offside | 796 | 0.01% |
| Own Goal For / Against | 201 each | <0.01% |

`Ball Receipt*` and `Carry` are a third of the data and are what make
"touches", "carries" and "progressive carries" computable.

### 5.3 Payload vocabularies

The type-specific object is the real content of an event.

**Pass** (`event["pass"]`) — 100% of passes have `height`, `end_location` and
`body_part`; `outcome` is **absent when the pass was completed**.

- `height`: Ground Pass / Low Pass / High Pass.
- `body_part`: Right Foot / Left Foot / Head / Keeper Arm / Drop Kick / Other / No Touch.
- `type`: absent for regular play; otherwise Recovery, Throw-in, Free Kick,
  Goal Kick, Corner, Interception, Kick Off.
- `outcome`: Incomplete, Out, Pass Offside, Injury Clearance, Unknown.
- `technique`: only *special* techniques are tagged — Inswinging, Outswinging,
  Through Ball, Straight. A normal cross is **not** tagged `Cross` in these
  pools, so "crosses" must be defined geometrically.

**Shot** (`event["shot"]`) — `statsbomb_xg` present on 100% of shots,
`freeze_frame` on ~99%.

- `outcome`: Goal, Saved, Saved Off Target, Blocked, Off T, Wayward, Post.
- `type`: Open Play, Free Kick, Penalty (Corner and Kick Off also exist).
- `technique`: Normal, Volley, Half Volley, Lob, Overhead Kick, Backheel, Diving Header.
- `body_part`: Right Foot, Left Foot, Head, Other.

**Duel** (`event["duel"]`) — only two types exist: `Tackle` and `Aerial Lost`.

- Tackle outcomes: Won, Success In Play, Success Out, Lost In Play, Lost Out.
- `Aerial Lost` has **no outcome** and is recorded only for the player who
  *lost* the header. The winner's header appears as a Pass, Clearance or Ball
  Recovery. **Aerial win % cannot be computed directly** (see §8).

**Goal Keeper** (`event["goalkeeper"]`)

- `type`: Shot Faced, Shot Saved, Goal Conceded, Collected, Keeper Sweeper,
  Punch, Smother, Penalty Conceded, Save, Shot Saved Off Target.
- `outcome`: Success, No Touch, Claim, Touched Out, In Play Danger,
  In Play Safe, Clear, Saved Twice, Fail, Touched In, Punched Out, etc.

**Interception**: outcome Won, Success In Play, Success Out, Lost In Play, Lost Out.

**Clearance**: `body_part` (Head 462, Right Foot 302, Left Foot 179, Other 7 in
a 24-match sample) — header clearances are the only usable proxy for aerial
defensive work.

**Ball Recovery**: the `ball_recovery` object appears only when the recovery
*failed* (`recovery_failure: true`). A normal recovery has no payload — count
the event type, not the payload.

**Block**: the `block` object appears only for save-blocks/deflections. A normal
block is just the event.

**Substitution**: `substitution.outcome` (Tactical / Injury) and
`substitution.replacement` (player id + name). This duplicates the lineup
interval; the lineup stays authoritative for minutes.

**Starting XI / Tactical Shift**: `tactics.formation` plus the eleven players
and positions. This is a second, event-side view of formations and role changes.

## 6. `three-sixty/{match_id}.json`

426 files covering 12 competition-seasons, none of them in our pools:

```text
11/90 (35)   43/106 (64)   53/106 (31)   53/315 (31)   55/282 (51)   55/43 (51)
7/108 (26)   7/235 (32)    72/107 (64)   9/281 (34)    44/107 (6)    1267/107 (1)
```

Each file is a list of freeze frames (`event_uuid`, `visible_area`,
`freeze_frame` with player coordinates and `teammate` flags). It would enable
pitch control and off-ball positioning, but **pool coverage is 0**, so 360 is
out of scope for v1. Do not put it in the architecture diagram as if it were
used.

## 7. Integrity findings

| Finding | Count | Consequence |
|---|---:|---|
| Event files without match metadata ("orphans") | 274 | Excluded from ingestion; listed in the manifest |
| Lineup files without match metadata | 274 | Same 274 pairs |
| Matches without an event file | 0 | Every metadata row is playable |
| Matches without a lineup file | 0 | Every metadata row has minutes |
| In-scope matches | 2,288 | 100% have events and lineups |
| 360 files without metadata | 0 | 360 is internally consistent |

The 274 orphans: 272 ids in `3,890,259 – 3,890,564`, plus `7,298` and `69,143`.
They have no competition/season row, so they cannot be assigned to a pool
without guessing. Rule: **exclude and record**, never infer the competition from
an id range.

Other quirks that the pipeline must survive:

- **Duplicate player identity across ids.** Two StatsBomb ids can map to one
  person (`Miku Kojima`, ids `136429` and `409118`, both → Wikidata
  `Q97738752`). Identity is `player_id`; a shared Wikidata id is flagged, not
  merged silently.
- **Dirty names.** Real examples: `Daniel Arnaud N''Di\t` (tab inside the
  name), doubled apostrophes, accents, and nicknames that differ from full
  names. Regex-based name joins will fail; use the normalisation module.
- **Missing `data_version`** on 2 in-scope matches; both still have full events.
- **No `player` on 0.42% of events** — team-level, never attributed.
- **Card dismissals end intervals early**; the `to` clock reflects it, so
  minutes are correct without special-casing red cards.
- **Unused substitutes are in the lineup** and are 25% of entries.

## 8. Metric availability

What the plan asks for versus what the data can actually support.

| Metric | Source | Status |
|---|---|---|
| Minutes | Lineup intervals (§4.2) | Derived |
| Appearances / starts | Lineup intervals + `start_reason` | Derived |
| Goals | `Shot` + `shot.outcome = Goal` | Direct |
| xG | `shot.statsbomb_xg` | Direct |
| Shots | `Shot` events | Direct |
| xA | xG of the shot whose `key_pass_id` is the pass | Derived |
| Key passes | Pass whose `id` is some shot's `key_pass_id` | Derived |
| Pass completion % | `Pass` without `pass.outcome` | Direct |
| Progressive passes / carries | Location delta toward goal (own definition) | Derived |
| Passes into final third | `pass.end_location.x >= 80` | Derived |
| Crosses | Wide-origin pass into the box (technique is not tagged) | Derived, definition needed |
| Touches in box | Any player event with location in the box | Derived |
| Carries / progressive carries | `Carry` events + `carry.end_location` | Direct / derived |
| Dribbles completed | `Dribble` + `outcome = Complete` | Direct |
| Tackles | `Duel` + `duel.type = Tackle` | Direct |
| Tackle win % | Tackle outcomes Won/Success In Play/Success Out vs Lost In Play/Lost Out | Derived |
| Interceptions | `Interception` events | Direct |
| Blocks | `Block` events | Direct |
| Clearances | `Clearance` events | Direct |
| Pressures | `Pressure` events | Direct |
| Recoveries | `Ball Recovery` events | Direct |
| Saves / save % | `Goal Keeper`: Shot Saved vs Goal Conceded | Derived |
| Goals conceded | `Goal Keeper`: Goal Conceded | Direct |
| Claims / punches | `Goal Keeper`: Collected, Punch, Smother | Direct |
| Sweeper actions | `Goal Keeper`: Keeper Sweeper | Direct |
| **Aerial win %** | Only `Aerial Lost` is recorded | **Not available** |
| Post-shot xG | Not in the open data | **Not available** |
| Defensive duels won % (ground) | Tackle outcomes | Derived |

Two plan corrections follow from this table:

1. **Aerial win % must be replaced.** The data records only the loser of an
   aerial duel. Use `aerial losses/90` (lower is better) plus `head
   clearances/90` and `head passes/90` as the v1 proxy, and say so in the UI.
2. **Crosses need a geometric definition** (origin wide, end location in the
   penalty area). Do not claim a `Cross` technique flag that is not populated.

## 9. What does not exist in the data at all

| Missing | Where it comes from instead |
|---|---|
| Player date of birth / age | Wikidata (see `docs/age_enrichment.md`); 87.6% coverage, `age_confidence` per row |
| Height, weight, preferred foot | Not available — out of scope |
| Market value, wages, contract | Not available — out of scope |
| Injury history | Not available — out of scope |
| Precomputed minutes, per-90 metrics | Computed by this pipeline |
| Progressive pass/carry flags | Own documented definition |
| Aerial duels won | Not recorded |
| Post-shot xG, xT, packing | Not in the open data |
| Player photos / bios | Out of scope |

Also note: **age must be computed per competition-season start**, using the
first match date of that competition-season, not a global pool date. The NWSL
2023 season starts in March while the European 2023/24 seasons start in
August/September; a single pool-wide date would mis-age players by up to five
months and can flip a birthday.

## 10. What this means for the data pipeline (v1)

1. `manifest.json` pins the `open-data` commit, the 9 competition-seasons, the
   2,288 match ids, and the 274 excluded orphan ids. Ingestion fails if a
   selected match lacks events or lineups.
2. Minutes come from lineup intervals using the clock rules in §4.2, never from
   substitutions or a 90-minute assumption.
3. `player_match` = one row per `(player_id, match_id)`, aggregated from events,
   with team, opponent, competition-season, position intervals and minutes.
4. `player_season` = sum over matches, then per-90 metrics, the 900-minute flag,
   and a left join to `player_identity` for `dob`, `age_at_season_start` and
   `age_confidence`. Unknown ages stay unknown.
5. Role features use only the definitions in §8; the ambiguous `RM/LM` mapping
   and the missing aerial-win metric are frozen in the role config before any
   ranking runs.
6. Pools are never mixed: every percentile is computed within one pool and one
   role, using only players above the minutes threshold.
