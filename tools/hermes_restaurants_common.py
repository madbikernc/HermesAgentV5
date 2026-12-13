#!/usr/bin/env python3
# Version: 1.5.0
#
# 1.5.0 (2026-12-13) — S49 Build order Phase 6: the read/write surface
# hermes-restaurants-research.py (new) needs. unresearched_requests() is that tool's own input
# queue (status='pending'), distinct from pending_research_requests()'s operator-facing queue
# (status='researched'). resolve_restaurant_id_by_exact_name() deliberately only trusts an exact
# normalize_name() match -- find_discovery_match() never trusts a bare name match either, for
# the same reason (no coordinates to proximity-check a name-only request against), so this
# doesn't invent a looser standard than the one already established. mark_research_result()/
# mark_research_no_match() are the tool's two write paths; the no_match status exists
# specifically so a failed/inconclusive research attempt can never reach
# approve_research_request(), whose own existing guard checks restaurant_id is non-null but
# never checks proposed_genre is non-null -- a 'researched' row with nothing proposed would let
# an operator's approve silently null out a real restaurant's genre.
#
# 1.4.0 (2026-12-13) — S49 Phase 5: three push-side gaps Phase 4 left open.
# update_restaurant_fields_from_phone()/update_person_from_phone() close the edit-an-existing-row
# gap -- Phase 4's insert_new_restaurant_from_phone() let the phone create a brand-new restaurant
# but never edit an existing one's name/genre/hours, even though design doc §5 names those fields
# fleet-owned "for" exactly that reason: a two-sided conflict presumes both sides can write. Each
# takes a base_sync_version the caller got from its last pull; the write only applies if the
# row's current sync_version still matches (§2/§8's fleet-wins-a-tie rule — if anything else
# moved the version since, this is a silent no-op and the phone's next pull overwrites its own
# stale edit rather than this push clobbering a change it never saw). update_restaurant_fields_
# from_phone() is a thin version-gate wrapper around the existing update_restaurant_fields(), not
# a reimplementation of its field semantics; update_person_from_phone() is new, since no
# fleet-side person writer existed before this. insert_new_person_from_phone() closes the other
# half of the create gap: PeopleRepository.add() lets a phone create a brand-new household member
# entirely locally, and without a server-side counterpart that person could never reach any other
# device in the household -- same fresh-server-id-and-return-it shape
# insert_new_restaurant_from_phone() already established.
#
# 1.3.0 (2026-12-13) — S49 Phase 4: the business logic hermes-restaurants-api.py needs, so the
# service file itself stays a thin HTTP dispatcher like hermes-fleetops-ui.py's own render
# functions are. fetch_overpass_candidates() is the "real Overpass fetch" Phase 1's own
# add_discovery_candidate() docstring and Phase 2's own pending_discovery_suggestions()
# docstring both already named as this phase's job -- a direct, line-by-line port of
# OverpassClient.kt's discover()/execute()/parseCandidates() plus DiscoveryViewModel.kt's own
# fetchWidening() radius ladder (8km then 25km, widen while under ENOUGH_CANDIDATES=10), same
# three-mirror fallback list, same cuisine-regex escaping (escapeRegexLiteral/escapeQlString/
# cuisineRegexForOverpass), using urllib instead of OkHttp since this is stdlib-only Python, not
# a new dependency. discovery_for_location() is the cache-or-fetch orchestration the design
# doc's own §5 note describes ("every household device shares one Overpass round trip") --
# checks get_cached_discovery() first, calls fetch_overpass_candidates() + set_cached_discovery()
# only on a miss/stale entry, then returns pending_discovery_suggestions()'s already-filtered
# list, so a server-side cache hit costs nothing extra. upsert_score()/merge_pick_log_entry()/
# insert_new_restaurant_from_phone()/create_research_request() are the four phone-authored
# write shapes design doc §5/§8 describes: restaurant_scores is a plain upsert (phone
# unconditionally wins this table, §2/§8 — there is no fleet-side writer to conflict with except
# add_discovery_candidate()'s own scores arg, which is itself an admin stand-in for the same
# phone-shaped write); pick_log merges by union, deduplicated on (picked_restaurant_id,
# picked_at) per §5, unlike log_pick() which always inserts with a fresh timestamp and has no
# dedup — a genuinely different shape, not a duplicate of that function; a brand-new restaurant
# the phone created fully offline always gets a fresh server-minted id (the one place this phase
# resolves the Android Long-id vs. fleet TEXT-id mismatch flagged since Phase 1/3: the id
# mapping travels back in the push response for the Phase 5 sync worker to store, not guessed at
# here); create_research_request() is §6 step 1's "either surface... lets a person flag a
# restaurant" — the piece nothing built yet, since FleetopsUI's Discovery tab (Phase 3) never
# grew a "flag for research" action either, found while building this and left that way,
# recorded rather than silently expanded in scope. pull_changes() is the sync-pull read: an
# ISO-8601 string watermark per table (people.updated_at/restaurants.updated_at/
# restaurant_scores.updated_at/pick_log.picked_at/dismissed_suggestions.dismissed_at), empty/None
# `since` meaning a full first-sync dump — chosen over a new global monotonic-counter table
# because every one of these columns already exists and _now_iso()'s own isoformat() output
# sorts correctly as plain text, the same ordering get_cached_discovery()'s TTL check already
# relies on.
#
# 1.2.0 (2026-12-13) — S49 Phase 3: the read/write surface the new FleetopsUI /restaurants page
# needs. normalize_genre() is a new port this phase needed that neither Phase 1 nor 2 built --
# direct line-by-line port of Restaurant.kt's normalizeGenre(). update_restaurant_fields() is a
# direct port of RestaurantDetailViewModel.kt's save(), deliberately including that screen's own
# behavior, not improved on here: editing genre never touches genre_source, only an actual change
# to the hours text touches hours_source/hours_last_fetched. add_discovery_candidate() ports
# DiscoveryViewModel.kt's toRestaurant() (genre_source/hours_source='osm', user_added=0),
# optionally scoring it in the same write -- the design doc's "add-with-scores". list_people()/
# list_restaurants() are plain reads. pending_research_requests()/approve_research_request()/
# reject_research_request() are new -- Phase 1 created restaurant_research_requests but nobody
# read or wrote it yet; approve refuses a restaurant_id-less row (a brand-new place with no local
# row, which only the not-yet-built Phase 6 research tool would ever produce) rather than guessing
# what "approve" should do for a case nothing can create yet. Found, not fixed: design doc §6 says
# rejecting a research request happens "with a reason", but §5's own field list for
# restaurant_research_requests never names a column to hold one -- reviewed_by/reviewed_at record
# who/when, not why; flagged here rather than silently adding an unasked-for column.
#
# 1.1.0 (2026-12-13) — S49 Phase 2: read/write helpers for the three merge-by-union/fleet-only
# tables Phase 1's SCHEMA block already created but left unused -- pick_log (log_pick/
# recent_picks), discovery_cache (area_key/get_cached_discovery/set_cached_discovery, a 36-hour
# TTL and 0.01-degree area bucketing ported from DiscoveryStore.kt's own CACHE_TTL/cacheKey()),
# and dismissed_suggestions (dismiss_suggestion/filter_dismissed). pending_discovery_suggestions()
# composes the three with the existing find_discovery_match()/candidates lookup into the single
# "what's new to review" query FleetopsUI's /restaurants page (build order Phase 3) will call.
#
# 1.0.0 (2026-12-13) — initial build, S49 Phase 1: a new, dedicated SQLite store
# (RESTAURANT_PICKER_INTEGRATION_DESIGN.md §4/§5) plus the one-calculation-path business logic
# every surface (FleetopsUI, the phone, the future hermes-restaurants-api.py) will share, same
# split hermes_finance_common.py/hermes_fitness_common.py already establish. The ranking formula
# (rank_restaurants()/_rank_one(), ported from RestaurantPickerApp's ranking/TonightRanker.kt) and
# the dedup logic (normalize_name()/jaro_winkler()/names_match()/find_discovery_match(), ported
# from discovery/DiscoveryDedup.kt) are direct, faithful ports — same constants, same formula,
# checked against the Kotlin source line by line, not reimplemented from a description.
# evaluate_hours() is a new port this module needed that the design doc's own Phase 1 bullet
# didn't name explicitly: TonightRanker.rank() calls hours/OpeningHoursEvaluator.kt internally,
# and without an equivalent, nothing here could actually tell whether a restaurant is open. It
# reimplements that evaluator's own documented supported subset (weekday ranges including
# wrap-around, time spans including overnight, comma-separated multi-span days, 24/7,
# semicolon-separated rules where a later rule overrides an earlier one, and the off/closed/
# unknown modifiers) rather than the full OSM opening_hours grammar the Kotlin side gets for free
# from ch.poole's OpeningHoursParser library — anything outside that documented subset returns
# "unparseable", the same fail-safe the Kotlin evaluator chooses over guessing.

import datetime
import json
import math
import os
import re
import sqlite3
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

# A new, dedicated SQLite store, isolated per feature — RESTAURANT_PICKER_INTEGRATION_DESIGN.md
# §4 — not folded into hermes-memory or any other existing store. Kept out of git purely by
# location (never under the repo's working tree), same as finance.db/market.db.
RESTAURANTS_DB = Path(os.environ.get("RESTAURANTS_DB", "/mnt/hermes-data/restaurants/restaurants.db"))

# `people`/`restaurants`/`restaurant_scores` carry `sync_version`/`updated_at` (design doc §5/§8)
# because they're the three tables a phone can also write to, and the field-level merge the
# Android sync worker performs needs a way to detect divergence at all. `pick_log`,
# `discovery_cache`, `dismissed_suggestions`, and `restaurant_research_requests` are all
# merge-by-union/fleet-only-transition tables (design doc §5) with no two-sided conflict to
# detect, so none of them carry those columns.
SCHEMA = """
CREATE TABLE IF NOT EXISTS people (
    id                  TEXT NOT NULL PRIMARY KEY,
    name                TEXT NOT NULL,
    is_default_attendee INTEGER NOT NULL DEFAULT 1,
    created_at          TEXT NOT NULL,
    sync_version        INTEGER NOT NULL DEFAULT 0,
    updated_at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS restaurants (
    id                 TEXT NOT NULL PRIMARY KEY,
    name               TEXT NOT NULL,
    genre              TEXT,
    genre_source       TEXT NOT NULL DEFAULT 'user',
    latitude           REAL,
    longitude          REAL,
    osm_type           TEXT,
    osm_id             INTEGER,
    address            TEXT,
    hours_raw          TEXT,
    hours_last_fetched TEXT,
    hours_source       TEXT,
    user_added         INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL,
    sync_version       INTEGER NOT NULL DEFAULT 0,
    updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_restaurants_genre ON restaurants(genre);
CREATE TABLE IF NOT EXISTS restaurant_scores (
    restaurant_id TEXT NOT NULL,
    person_id     TEXT NOT NULL,
    score         INTEGER NOT NULL,
    updated_at    TEXT NOT NULL,
    sync_version  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (restaurant_id, person_id),
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id),
    FOREIGN KEY (person_id) REFERENCES people(id)
);
CREATE TABLE IF NOT EXISTS pick_log (
    id                   TEXT NOT NULL PRIMARY KEY,
    picked_restaurant_id TEXT NOT NULL,
    attendee_person_ids  TEXT NOT NULL,
    genre_filter         TEXT,
    picked_at            TEXT NOT NULL,
    logged_via           TEXT NOT NULL,
    FOREIGN KEY (picked_restaurant_id) REFERENCES restaurants(id)
);
CREATE INDEX IF NOT EXISTS idx_pick_log_picked_at ON pick_log(picked_at);
CREATE TABLE IF NOT EXISTS discovery_cache (
    id             TEXT NOT NULL PRIMARY KEY,
    area_key       TEXT NOT NULL,
    genre_filter   TEXT,
    candidate_json TEXT NOT NULL,
    fetched_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discovery_cache_area ON discovery_cache(area_key, genre_filter);
CREATE TABLE IF NOT EXISTS dismissed_suggestions (
    osm_type     TEXT NOT NULL,
    osm_id       INTEGER NOT NULL,
    dismissed_at TEXT NOT NULL,
    PRIMARY KEY (osm_type, osm_id)
);
CREATE TABLE IF NOT EXISTS restaurant_research_requests (
    id                       TEXT NOT NULL PRIMARY KEY,
    restaurant_id            TEXT,
    requested_name           TEXT NOT NULL,
    requested_by_person_id   TEXT,
    status                   TEXT NOT NULL DEFAULT 'pending',
    proposed_genre           TEXT,
    proposed_source_citation TEXT,
    reviewed_by              TEXT,
    reviewed_at              TEXT,
    created_at               TEXT NOT NULL,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
);
"""


def connect(readonly=False):
    """Writer: mkdir the parent + idempotent CREATE TABLE IF NOT EXISTS + busy_timeout, the same
    shape hermes_finance_common.py's/hermes_market_common.py's own connect() uses. Reader: opens
    `mode=ro` by URI (hermes-fleetops-ui.py's own ro_sqlite() pattern) — a bug in a read path
    cannot write to a store it has no business writing to, and a missing file raises instead of
    silently creating an empty one."""
    if readonly:
        return sqlite3.connect(f"file:{urllib.parse.quote(str(RESTAURANTS_DB))}?mode=ro", uri=True,
                                timeout=15)
    RESTAURANTS_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(RESTAURANTS_DB)
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    con.commit()
    return con


# ---------------------------------------------------------------------------
# Opening-hours evaluation — port of hours/OpeningHoursEvaluator.kt's own documented subset.
# ---------------------------------------------------------------------------

MINUTES_PER_DAY = 1440

_DAY_ABBR = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
_DAY_INDEX = {abbr: i for i, abbr in enumerate(_DAY_ABBR)}
_DAY_TOKEN_RE = re.compile(r"^(Mo|Tu|We|Th|Fr|Sa|Su)(-(Mo|Tu|We|Th|Fr|Sa|Su))?$")
_DAY_SELECTOR_PREFIX_RE = re.compile(
    r"^((?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?"
    r"(?:,(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?)*)\s+(.*)$"
)
_TIME_SPAN_RE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")
# Anything matching this makes the whole string "unparseable" rather than guessed: holiday/
# sunrise-sunset selectors, month names (date selectors), a bare year, or an "nth weekday"
# bracket — the same exclusion list OpeningHoursEvaluator.kt's usesUnsupportedSyntax() checks.
_UNSUPPORTED_RE = re.compile(
    r"\b(sunrise|sunset|dawn|dusk|PH|SH|easter|week)\b|"
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b|"
    r"\[-?\d+\]|\b\d{4}\b",
    re.IGNORECASE,
)

_UNPARSEABLE = object()
_NO_MATCH = object()


def _day_range_indexes(token):
    m = _DAY_TOKEN_RE.match(token)
    if not m:
        return None
    start = _DAY_INDEX[m.group(1)]
    end = _DAY_INDEX[m.group(3)] if m.group(3) else start
    if start <= end:
        return list(range(start, end + 1))
    return list(range(start, 7)) + list(range(0, end + 1))


def _at_minutes(at, minutes):
    return datetime.datetime.combine(at.date(), datetime.time()) + datetime.timedelta(minutes=minutes)


def _at_minutes_next_day(at, minutes):
    return _at_minutes(at, minutes) + datetime.timedelta(days=1)


def _match_rule(rule_text, at):
    """Returns `_UNPARSEABLE` if rule_text itself can't be understood, `_NO_MATCH` if its day
    selector doesn't reach `at` at all (so it shouldn't change the running result), or
    (is_open, open_until) otherwise. Direct port of matchRule()'s branching."""
    if rule_text == "24/7":
        return (True, at + datetime.timedelta(hours=24))

    m = _DAY_SELECTOR_PREFIX_RE.match(rule_text)
    if m:
        day_tokens = m.group(1).split(",")
        rest = m.group(2).strip()
    else:
        day_tokens = []
        rest = rule_text

    day_indexes = set()
    for token in day_tokens:
        covered = _day_range_indexes(token)
        if covered is None:
            return _UNPARSEABLE
        day_indexes.update(covered)

    day_today = at.weekday()  # Python's Monday=0..Sunday=6 already matches Mo=0..Su=6
    day_yesterday = (day_today - 1) % 7
    applies_today = not day_tokens or day_today in day_indexes
    applies_yesterday = not day_tokens or day_yesterday in day_indexes
    if not applies_today and not applies_yesterday:
        return _NO_MATCH

    rest_lower = rest.lower()
    if rest_lower in ("off", "closed", "unknown"):
        closes_rule = True
        spans = [(0, MINUTES_PER_DAY)]
    else:
        spans = []
        for span_text in rest.split(","):
            sm = _TIME_SPAN_RE.match(span_text.strip())
            if not sm:
                return _UNPARSEABLE
            start = int(sm.group(1)) * 60 + int(sm.group(2))
            end = int(sm.group(3)) * 60 + int(sm.group(4))
            if end <= start:
                end += MINUTES_PER_DAY  # overnight span, e.g. 18:00-02:00
            spans.append((start, end))
        if not spans:
            return _UNPARSEABLE
        closes_rule = False

    minutes_now = at.hour * 60 + at.minute
    for start, end in spans:
        if applies_today and start <= minutes_now < min(end, MINUTES_PER_DAY):
            if closes_rule:
                return (False, None)
            open_until = (_at_minutes(at, end) if end <= MINUTES_PER_DAY
                          else _at_minutes_next_day(at, end - MINUTES_PER_DAY))
            return (True, open_until)
        if applies_yesterday and end > MINUTES_PER_DAY and minutes_now < end - MINUTES_PER_DAY:
            if closes_rule:
                return (False, None)
            return (True, _at_minutes(at, end - MINUTES_PER_DAY))
    # Day selector matched but no span covers this exact time — an explicit "closed" for this rule.
    return (False, None)


def evaluate_hours(hours_raw, at):
    """Returns (status, is_open, open_until). status is "unparseable" (is_open/open_until both
    None) or "evaluated". Semicolon-separated rules are applied in order, a later rule overriding
    an earlier one for the same day/time — same as the Kotlin original."""
    if not hours_raw or not hours_raw.strip():
        return ("unparseable", None, None)
    if _UNSUPPORTED_RE.search(hours_raw):
        return ("unparseable", None, None)

    is_open, open_until = False, None
    for rule_text in hours_raw.split(";"):
        rule_text = rule_text.strip()
        if not rule_text:
            continue
        result = _match_rule(rule_text, at)
        if result is _UNPARSEABLE:
            return ("unparseable", None, None)
        if result is not _NO_MATCH:
            is_open, open_until = result
    return ("evaluated", is_open, open_until)


# ---------------------------------------------------------------------------
# Ranking — direct port of ranking/TonightRanker.kt.
# ---------------------------------------------------------------------------

NEUTRAL_SCORE = 5.0
FULL_MARKS_MINUTES = 240.0


def _rank_one(candidate, now):
    restaurant = candidate["restaurant"]
    hours_raw = restaurant.get("hours_raw")
    if not hours_raw:
        return None
    status, is_open, open_until = evaluate_hours(hours_raw, now)
    if status != "evaluated" or not is_open or open_until is None:
        return None
    remaining_minutes = max((open_until - now).total_seconds() / 60.0, 0.0)
    avg_score = candidate.get("avg_score")
    avg_score = NEUTRAL_SCORE if avg_score is None else avg_score
    normalized_remaining = min(remaining_minutes / FULL_MARKS_MINUTES, 1.0) * 10.0
    rank_score = avg_score * 0.8 + normalized_remaining * 0.2
    return {
        "restaurant": restaurant,
        "avg_score": avg_score,
        "is_unrated": candidate.get("rating_count", 0) == 0,
        "open_until": open_until,
        "rank_score": rank_score,
    }


def rank_restaurants(candidates, now):
    """candidates: an iterable of {"restaurant": <restaurants-row dict, must include hours_raw>,
    "avg_score": float or None, "rating_count": int}. Returns ranked dicts (restaurant,
    avg_score, is_unrated, open_until, rank_score), highest rank_score first — restaurants that
    are closed or whose hours_raw is missing/unparseable are dropped, same policy as the Kotlin
    original (callers are expected to have already applied any genre filter, same as plan §7
    step 7, so an empty candidates list and an empty *result* list stay distinguishable failure
    reasons)."""
    ranked = [r for r in (_rank_one(c, now) for c in candidates) if r is not None]
    ranked.sort(key=lambda r: r["rank_score"], reverse=True)
    return ranked


def candidates_with_scores(conn, attendee_ids, genre="any"):
    """Direct port of RestaurantDao.candidatesWithScores(): one row per restaurant (optionally
    genre-filtered), each carrying avg_score/rating_count across just the given attendees. The
    attendee filter lives in the JOIN condition, not WHERE, so an unrated restaurant stays in the
    result set with a null avg_score instead of being silently dropped."""
    placeholders = ",".join("?" for _ in attendee_ids) if attendee_ids else "NULL"
    rows = conn.execute(
        f"""
        SELECT r.*, AVG(s.score) AS avg_score, COUNT(s.score) AS rating_count
        FROM restaurants r
        LEFT JOIN restaurant_scores s
            ON s.restaurant_id = r.id AND s.person_id IN ({placeholders})
        WHERE (? = 'any' OR r.genre = ?)
        GROUP BY r.id
        """,
        [*attendee_ids, genre, genre],
    ).fetchall()
    columns = [d[0] for d in conn.execute("SELECT * FROM restaurants LIMIT 0").description]
    candidates = []
    for row in rows:
        row = dict(row) if isinstance(row, sqlite3.Row) else dict(zip(columns + ["avg_score", "rating_count"], row))
        avg_score = row.pop("avg_score")
        rating_count = row.pop("rating_count")
        candidates.append({"restaurant": row, "avg_score": avg_score, "rating_count": rating_count})
    return candidates


# ---------------------------------------------------------------------------
# Discovery dedup — direct port of discovery/DiscoveryDedup.kt.
# ---------------------------------------------------------------------------

SIMILARITY_THRESHOLD = 0.85
PROXIMITY_METERS = 150.0

# Longest first, so "bar and grill" is stripped whole before "grill" could match its tail.
_GENERIC_SUFFIXES = [
    "bar and grill", "bar grill", "restaurant", "kitchen", "grill", "cafe", "café", "diner",
    "eatery", "bistro",
]
_APOSTROPHE_RE = re.compile(r"['’`]")


def normalize_name(name):
    base = name.lower().replace("&", " and ")
    base = _APOSTROPHE_RE.sub("", base)  # "Luigi's" and "Luigis" collapse with no fuzzy matching
    base = "".join(ch if ch.isalnum() else " " for ch in base)
    base = re.sub(r"\s+", " ", base).strip()
    if base.startswith("the "):
        base = base[4:]
    stripped = base
    changed = True
    while changed:
        changed = False
        for suffix in _GENERIC_SUFFIXES:
            if stripped.endswith(" " + suffix):
                stripped = stripped[: -(len(suffix) + 1)]
                changed = True
    # A name that is *only* generic words ("The Kitchen") keeps them — stripping to "" would
    # make every such place match every other.
    return stripped if stripped.strip() else base


def jaro_winkler(a, b):
    """Standard Jaro-Winkler similarity in [0, 1], hand-rolled per the design (no dependency),
    direct port of DiscoveryDedup.jaroWinkler()."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(0, max(len(a), len(b)) // 2 - 1)
    a_matched = [False] * len(a)
    b_matched = [False] * len(b)
    matches = 0
    for i in range(len(a)):
        lo = max(0, i - window)
        hi = min(len(b) - 1, i + window)
        for j in range(lo, hi + 1):
            if not b_matched[j] and a[i] == b[j]:
                a_matched[i] = True
                b_matched[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    transpositions = 0
    k = 0
    for i in range(len(a)):
        if not a_matched[i]:
            continue
        while not b_matched[k]:
            k += 1
        if a[i] != b[k]:
            transpositions += 1
        k += 1
    m = float(matches)
    jaro = (m / len(a) + m / len(b) + (m - transpositions / 2.0) / m) / 3.0
    prefix = 0
    max_prefix = min(4, min(len(a), len(b)))
    while prefix < max_prefix and a[prefix] == b[prefix]:
        prefix += 1
    return jaro + prefix * 0.1 * (1 - jaro)


def names_match(a, b):
    na, nb = normalize_name(a), normalize_name(b)
    return na == nb or jaro_winkler(na, nb) >= SIMILARITY_THRESHOLD


def haversine_meters(lat1, lon1, lat2, lon2):
    earth_radius_meters = 6_371_000.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (math.sin(d_lat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_meters * c


def find_discovery_match(candidate, locals_):
    """candidate: a dict with name/osm_type/osm_id/latitude/longitude (an Overpass result).
    locals_: restaurants-row dicts already in the fleet store. Returns the first matching local
    restaurant, or None if the candidate looks new. The same OSM element always matches;
    otherwise it takes a name match *and* a local entry within PROXIMITY_METERS — a chain's
    second location must not vanish as a "duplicate." A local entry with no coordinates can't be
    proximity-checked, so it never matches by name alone. Direct port of
    DiscoveryDedup.findMatch()."""
    for local in locals_:
        if (local.get("osm_type") == candidate.get("osm_type") and
                local.get("osm_id") == candidate.get("osm_id")):
            return local
        lat, lon = candidate.get("latitude"), candidate.get("longitude")
        local_lat, local_lon = local.get("latitude"), local.get("longitude")
        if lat is None or lon is None or local_lat is None or local_lon is None:
            continue
        if (haversine_meters(lat, lon, local_lat, local_lon) <= PROXIMITY_METERS and
                names_match(candidate.get("name", ""), local.get("name", ""))):
            return local
    return None


# ---------------------------------------------------------------------------
# Pick log, discovery cache, and dismissed suggestions -- the three merge-by-union/fleet-only
# tables (design doc §5) Phase 1's SCHEMA block created but left without read/write helpers.
# ---------------------------------------------------------------------------


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def log_pick(conn, picked_restaurant_id, attendee_person_ids, genre_filter, logged_via):
    """Append-only (design doc §5) -- always a new row, never an edit."""
    conn.execute(
        "INSERT INTO pick_log (id, picked_restaurant_id, attendee_person_ids, genre_filter,"
        " picked_at, logged_via) VALUES (?,?,?,?,?,?)",
        (uuid.uuid4().hex, picked_restaurant_id, json.dumps(list(attendee_person_ids)),
         genre_filter, _now_iso(), logged_via),
    )
    conn.commit()


def recent_picks(conn, limit=20):
    """Most recent picks first, each carrying the restaurant's current name (not a snapshot --
    a later rename should show up in history too) and the attendee id list decoded from JSON."""
    rows = conn.execute(
        """
        SELECT pick_log.id, pick_log.picked_restaurant_id, restaurants.name AS restaurant_name,
               pick_log.attendee_person_ids, pick_log.genre_filter, pick_log.picked_at,
               pick_log.logged_via
        FROM pick_log
        JOIN restaurants ON restaurants.id = pick_log.picked_restaurant_id
        ORDER BY pick_log.picked_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    columns = ["id", "picked_restaurant_id", "restaurant_name", "attendee_person_ids",
               "genre_filter", "picked_at", "logged_via"]
    picks = []
    for row in rows:
        pick = dict(row) if isinstance(row, sqlite3.Row) else dict(zip(columns, row))
        pick["attendee_person_ids"] = json.loads(pick["attendee_person_ids"])
        picks.append(pick)
    return picks


# Port of DiscoveryStore.kt's CACHE_TTL ("reuse for a day or two before re-querying").
DISCOVERY_CACHE_TTL_SECONDS = 36 * 3600


def area_key(latitude, longitude):
    """0.01-degree (~1km) rounding bucket, same as DiscoveryStore.kt's cacheKey() -- small GPS
    jitter still hits the same cache entry. genre_filter stays a separate SCHEMA column here
    rather than folded into this string, since SQL can index/query it directly."""
    return f"{latitude:.2f},{longitude:.2f}"


def get_cached_discovery(conn, area_key_value, genre_filter, now=None):
    """Returns the cached candidate list (decoded from JSON) if an entry exists for this exact
    area/genre pair and isn't older than DISCOVERY_CACHE_TTL_SECONDS, else None -- the caller
    re-queries Overpass on a miss, the same "cached or fetch" shape cached()/put() give the
    phone-local version."""
    row = conn.execute(
        "SELECT candidate_json, fetched_at FROM discovery_cache WHERE area_key=? AND genre_filter=?",
        (area_key_value, genre_filter),
    ).fetchone()
    if row is None:
        return None
    candidate_json, fetched_at = row
    now = now or datetime.datetime.now(datetime.timezone.utc)
    fetched_dt = datetime.datetime.fromisoformat(fetched_at)
    if (now - fetched_dt).total_seconds() > DISCOVERY_CACHE_TTL_SECONDS:
        return None
    return json.loads(candidate_json)


def set_cached_discovery(conn, area_key_value, genre_filter, candidates):
    """One row per (area_key, genre_filter) pair -- centralized so every household device shares
    the same Overpass round trip (design doc §5), unlike the phone-local version's per-device
    8-entry cap. Updates the existing row in place rather than appending, since there is nothing
    to keep once a fresher fetch for the same area/genre lands."""
    existing = conn.execute(
        "SELECT id FROM discovery_cache WHERE area_key=? AND genre_filter=?",
        (area_key_value, genre_filter),
    ).fetchone()
    candidate_json = json.dumps(candidates)
    now = _now_iso()
    if existing:
        conn.execute(
            "UPDATE discovery_cache SET candidate_json=?, fetched_at=? WHERE id=?",
            (candidate_json, now, existing[0]),
        )
    else:
        conn.execute(
            "INSERT INTO discovery_cache (id, area_key, genre_filter, candidate_json, fetched_at)"
            " VALUES (?,?,?,?,?)",
            (uuid.uuid4().hex, area_key_value, genre_filter, candidate_json, now),
        )
    conn.commit()


def dismiss_suggestion(conn, osm_type, osm_id):
    """Idempotent -- dismissing an already-dismissed suggestion is a no-op, not an error."""
    conn.execute(
        "INSERT OR IGNORE INTO dismissed_suggestions (osm_type, osm_id, dismissed_at) VALUES (?,?,?)",
        (osm_type, osm_id, _now_iso()),
    )
    conn.commit()


def filter_dismissed(conn, candidates):
    """Drops any candidate whose (osm_type, osm_id) has been dismissed -- design doc §5's
    "once dismissed, stays dismissed" (most-restrictive-wins), regardless of which side is
    nominally canonical. One query for the whole batch rather than one per candidate."""
    dismissed = {
        (row[0], row[1])
        for row in conn.execute("SELECT osm_type, osm_id FROM dismissed_suggestions").fetchall()
    }
    return [c for c in candidates if (c.get("osm_type"), c.get("osm_id")) not in dismissed]


def pending_discovery_suggestions(conn, area_key_value, genre_filter):
    """The "something new" review queue design doc §7.3 names: the cached discovery candidates
    for this area/genre, minus anything already dismissed and anything that already matches an
    existing restaurant (find_discovery_match) -- what's left is genuinely new. Returns an empty
    list on a cache miss rather than querying Overpass itself; that round trip belongs to
    whatever caller owns network access (hermes-restaurants-api.py, build order Phase 4), not
    this offline-only module."""
    candidates = get_cached_discovery(conn, area_key_value, genre_filter)
    if not candidates:
        return []
    candidates = filter_dismissed(conn, candidates)
    columns = [d[0] for d in conn.execute("SELECT * FROM restaurants LIMIT 0").description]
    locals_ = [dict(zip(columns, row)) for row in conn.execute("SELECT * FROM restaurants").fetchall()]
    return [c for c in candidates if find_discovery_match(c, locals_) is None]


def all_pending_discovery_suggestions(conn):
    """The fleet-wide variant FleetopsUI's review page actually needs: there is no "current
    location" on a server, so rather than resolve one area_key, this sweeps every (area_key,
    genre_filter) pair anyone has ever cached and runs the same dismissed/dedup filter against
    each, tagging each surviving candidate with the area/genre/fetched_at it came from."""
    pairs = conn.execute("SELECT DISTINCT area_key, genre_filter FROM discovery_cache").fetchall()
    results = []
    for area_key_value, genre_filter in pairs:
        for c in pending_discovery_suggestions(conn, area_key_value, genre_filter):
            results.append({**c, "area_key": area_key_value, "genre_filter": genre_filter})
    return results


# ---------------------------------------------------------------------------
# Genre normalization, restaurant editing, discovery add, and research-request review -- the
# FleetopsUI /restaurants page's remaining read/write surface (S49 Phase 3).
# ---------------------------------------------------------------------------


def normalize_genre(raw):
    """Direct port of Restaurant.kt's normalizeGenre(): lowercase, split on ';' or ',', keep only
    the first token. Genre is deliberately an unstructured string, not an enum (plan §3)."""
    return re.split(r"[;,]", raw.strip().lower(), maxsplit=1)[0].strip()


def list_people(conn):
    rows = conn.execute(
        "SELECT id, name, is_default_attendee FROM people ORDER BY name"
    ).fetchall()
    return [{"id": r[0], "name": r[1], "is_default_attendee": bool(r[2])} for r in rows]


def list_restaurants(conn):
    columns = [d[0] for d in conn.execute("SELECT * FROM restaurants LIMIT 0").description]
    rows = conn.execute("SELECT * FROM restaurants ORDER BY name").fetchall()
    return [dict(zip(columns, row)) for row in rows]


def update_restaurant_fields(conn, restaurant_id, name, genre, hours_raw):
    """Direct port of RestaurantDetailViewModel.kt's save() -- deliberately including that
    screen's own behavior, not improving on it here: a genre edit never touches genre_source
    (that screen doesn't either), and hours_source/hours_last_fetched only change when the hours
    text itself actually changed, so a name/genre-only edit can't silently turn OSM-sourced hours
    into 'user' hours a refresh would then never touch again. Returns False if restaurant_id
    doesn't exist, True otherwise."""
    row = conn.execute("SELECT hours_raw FROM restaurants WHERE id = ?", (restaurant_id,)).fetchone()
    if row is None:
        return False
    current_hours_raw = row[0]
    new_hours_raw = (hours_raw or "").strip() or None
    now = _now_iso()
    if new_hours_raw != current_hours_raw:
        hours_source = "user" if new_hours_raw is not None else None
        conn.execute(
            "UPDATE restaurants SET name=?, genre=?, hours_raw=?, hours_source=?, "
            "hours_last_fetched=NULL, sync_version=sync_version+1, updated_at=? WHERE id=?",
            (name.strip(), normalize_genre(genre), new_hours_raw, hours_source, now, restaurant_id),
        )
    else:
        conn.execute(
            "UPDATE restaurants SET name=?, genre=?, sync_version=sync_version+1, updated_at=? "
            "WHERE id=?",
            (name.strip(), normalize_genre(genre), now, restaurant_id),
        )
    conn.commit()
    return True


def add_discovery_candidate(conn, candidate, scores=None):
    """Direct port of DiscoveryViewModel.kt's toRestaurant() + addWithScores(): a cached Overpass
    candidate becomes a new restaurants row with genre_source/hours_source='osm' and
    user_added=0, optionally scored for the given {person_id: score} map in the same write --
    the design doc's "add-with-scores" (§7.3). The candidate is assumed already filtered against
    find_discovery_match() by the caller (pending_discovery_suggestions()); unlike the Kotlin
    side's own add(), which can re-target an existing unrated local match instead of inserting a
    duplicate, this function always inserts -- the fleet review queue never surfaces a candidate
    that already matches a local restaurant in the first place, so that branch has nothing to do
    here. Returns the new restaurant's id. Candidate keys are snake_case (name/genre/osm_type/
    osm_id/latitude/longitude/address/hours_raw) -- the contract build order Phase 4
    (hermes-restaurants-api.py, the real Overpass fetch) must produce when it populates
    discovery_cache."""
    restaurant_id = uuid.uuid4().hex
    now = _now_iso()
    hours_raw = candidate.get("hours_raw")
    conn.execute(
        "INSERT INTO restaurants (id, name, genre, genre_source, latitude, longitude, osm_type, "
        "osm_id, address, hours_raw, hours_last_fetched, hours_source, user_added, created_at, "
        "updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (restaurant_id, candidate.get("name"), candidate.get("genre"), "osm",
         candidate.get("latitude"), candidate.get("longitude"), candidate.get("osm_type"),
         candidate.get("osm_id"), candidate.get("address"), hours_raw,
         now if hours_raw else None, "osm" if hours_raw else None, 0, now, now),
    )
    for person_id, score in (scores or {}).items():
        conn.execute(
            "INSERT INTO restaurant_scores (restaurant_id, person_id, score, updated_at) "
            "VALUES (?,?,?,?)",
            (restaurant_id, person_id, score, now),
        )
    conn.commit()
    return restaurant_id


def pending_research_requests(conn):
    """Rows awaiting operator review -- status='researched', the shape build order Phase 6's
    hermes-restaurants-research.py will produce once it exists. Empty until it does; that's
    correct, not a bug to work around."""
    rows = conn.execute(
        "SELECT id, restaurant_id, requested_name, requested_by_person_id, proposed_genre, "
        "proposed_source_citation, created_at FROM restaurant_research_requests "
        "WHERE status = 'researched' ORDER BY created_at"
    ).fetchall()
    columns = ["id", "restaurant_id", "requested_name", "requested_by_person_id", "proposed_genre",
               "proposed_source_citation", "created_at"]
    return [dict(zip(columns, row)) for row in rows]


def approve_research_request(conn, request_id, reviewed_by):
    """Commits the proposed genre into restaurants.genre (genre_source='llm_research') and marks
    the request approved -- design doc §6 step 3's gate: no LLM-sourced genre reaches live,
    ranking-affecting data without this explicit approval. Refuses (returns False, writes
    nothing) a request with no restaurant_id -- a brand-new place with no local row yet, which
    only Phase 6 could ever produce and hasn't yet -- rather than guessing what "approve" should
    do for a case that can't occur today. Also False if request_id doesn't name a 'researched'
    row at all (already decided, or never existed)."""
    row = conn.execute(
        "SELECT restaurant_id, proposed_genre FROM restaurant_research_requests "
        "WHERE id = ? AND status = 'researched'", (request_id,)
    ).fetchone()
    if row is None or row[0] is None:
        return False
    restaurant_id, proposed_genre = row
    now = _now_iso()
    conn.execute(
        "UPDATE restaurants SET genre=?, genre_source='llm_research', updated_at=? WHERE id=?",
        (proposed_genre, now, restaurant_id),
    )
    conn.execute(
        "UPDATE restaurant_research_requests SET status='approved', reviewed_by=?, reviewed_at=? "
        "WHERE id=?", (reviewed_by, now, request_id),
    )
    conn.commit()
    return True


def reject_research_request(conn, request_id, reviewed_by):
    """No restaurants write -- a rejected request simply stops being pending. See this module's
    own 1.2.0 header note: there is no column to record a reason, though design doc §6 names one;
    reviewed_by/reviewed_at record who and when, not why."""
    now = _now_iso()
    cur = conn.execute(
        "UPDATE restaurant_research_requests SET status='rejected', reviewed_by=?, reviewed_at=? "
        "WHERE id=? AND status='researched'", (reviewed_by, now, request_id),
    )
    conn.commit()
    return cur.rowcount > 0


def unresearched_requests(conn):
    """hermes-restaurants-research.py's own input queue -- every row still sitting at
    create_research_request()'s own starting status, distinct from pending_research_requests()
    above, which reads status='researched' for the *operator's* queue instead."""
    rows = conn.execute(
        "SELECT id, restaurant_id, requested_name, requested_by_person_id, created_at "
        "FROM restaurant_research_requests WHERE status = 'pending' ORDER BY created_at"
    ).fetchall()
    columns = ["id", "restaurant_id", "requested_name", "requested_by_person_id", "created_at"]
    return [dict(zip(columns, row)) for row in rows]


def resolve_restaurant_id_by_exact_name(conn, requested_name):
    """Deliberately conservative: only an exact (normalize_name()-normalized) match links a
    request to an existing restaurant. find_discovery_match() above never trusts a name match
    alone either -- it requires a proximity check too, since two different towns can each have a
    "Luigi's" -- and a bare requested_name has no coordinates to proximity-check against at all.
    0 matches (genuinely new place) and 2+ matches (ambiguous) are treated the same way on
    purpose: neither guesses, both leave restaurant_id unset for the research tool to record as
    unknown rather than silently picking one. Does not write anything -- the caller decides
    whether/when to persist what this resolves to."""
    target = normalize_name(requested_name)
    matches = [
        row[0] for row in conn.execute("SELECT id, name FROM restaurants").fetchall()
        if normalize_name(row[1]) == target
    ]
    return matches[0] if len(matches) == 1 else None


def mark_research_result(conn, request_id, restaurant_id, proposed_genre, proposed_source_citation):
    """hermes-restaurants-research.py's own success path: records what it found and flips status
    to 'researched' for the operator's existing pending_research_requests()/
    approve_research_request() queue to pick up -- never writes restaurants.genre directly,
    design doc §6's own gate. Guarded to only apply from status='pending', so a request this
    tool has already processed (or one an operator has somehow already decided) can't be
    silently reprocessed. Returns True if applied."""
    cur = conn.execute(
        "UPDATE restaurant_research_requests SET restaurant_id=?, proposed_genre=?, "
        "proposed_source_citation=?, status='researched' WHERE id=? AND status='pending'",
        (restaurant_id, proposed_genre, proposed_source_citation, request_id),
    )
    conn.commit()
    return cur.rowcount > 0


def mark_research_no_match(conn, request_id, reason):
    """hermes-restaurants-research.py's own give-up path -- a search/LLM failure or an explicit
    "the model couldn't tell" verdict. Deliberately NOT status='researched' with a null
    proposed_genre: approve_research_request()'s own existing guard only checks restaurant_id is
    non-null, not that proposed_genre is non-null, so a 'researched' row with nothing to propose
    would let an operator's approve silently null out a real restaurant's genre. A distinct
    terminal status keeps that structurally unreachable rather than relying on UI discipline (or
    an operator reading the blank field carefully) to avoid it. Not read by
    pending_research_requests() -- these don't show up in the operator's approve/reject queue,
    on purpose; there is nothing actionable for a human to approve or reject here. Returns True
    if applied."""
    cur = conn.execute(
        "UPDATE restaurant_research_requests SET proposed_source_citation=?, status='no_match' "
        "WHERE id=? AND status='pending'",
        (reason, request_id),
    )
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Overpass fetch — the real network call, ported from OverpassClient.kt/DiscoveryViewModel.kt.
# Server-side (not the phone) per design doc §5: every household device shares one round trip.
# ---------------------------------------------------------------------------

OVERPASS_MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)
OVERPASS_USER_AGENT = "hermes-restaurants-api/1.0 (fleet-hosted RestaurantPickerApp backend)"
OVERPASS_TIMEOUT_SECONDS = 30
SEARCH_RADII_METERS = (8000, 25000)
ENOUGH_CANDIDATES = 10

_REGEX_METACHAR_RE = re.compile(r"[.\[\](){}*+?|^$\\]")


def _escape_regex_literal(text):
    """Backslash each POSIX ERE metacharacter (Overpass's regex engine), same as
    OverpassClient.kt's escapeRegexLiteral() -- not re.escape(), which escapes differently."""
    return _REGEX_METACHAR_RE.sub(lambda m: "\\" + m.group(0), text)


def _escape_ql_string(text):
    """Escape backslash/double-quote for an Overpass QL '...' string literal, same as
    OverpassClient.kt's escapeQlString()."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _cuisine_regex_for_overpass(genres):
    """Matches any of `genres` as a whole ';'-separated cuisine-tag entry, same as
    OverpassClient.kt's cuisineRegexForOverpass() -- 'italian' matches 'pizza;italian' but not
    'italian_pizza'."""
    alternation = "|".join(_escape_regex_literal(g) for g in genres)
    return _escape_ql_string(f"(^|;) *({alternation}) *(;|$)")


def _overpass_execute(query):
    """POSTs `data=<query>` to each mirror in turn, same fallback order as OverpassClient.kt's
    own mirrors list, returning the first successful JSON body. Raises if every mirror fails."""
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_error = None
    for mirror in OVERPASS_MIRRORS:
        req = urllib.request.Request(
            mirror, data=body, headers={"User-Agent": OVERPASS_USER_AGENT}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=OVERPASS_TIMEOUT_SECONDS) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            last_error = exc
            continue
    raise RuntimeError(f"all Overpass mirrors failed: {last_error}")


def _parse_overpass_candidates(data, origin_lat, origin_lon):
    """Direct port of OverpassClient.kt's parseCandidates()/buildAddress() -- genre defaults to
    'restaurant' (UNTAGGED_GENRE) when OSM has no cuisine tag, normalized through
    normalize_genre() when it does, same as the Kotlin side's normalizeGenre() call."""
    candidates = []
    for element in data.get("elements", []):
        tags = element.get("tags")
        if not tags:
            continue
        name = (tags.get("name") or "").strip()
        if not name:
            continue
        if "lat" in element and "lon" in element:
            lat, lon = element.get("lat"), element.get("lon")
        else:
            center = element.get("center") or {}
            lat, lon = center.get("lat"), center.get("lon")
        house_number = tags.get("addr:housenumber")
        street = tags.get("addr:street")
        if house_number and street:
            address = f"{house_number} {street}"
        elif street:
            address = street
        else:
            address = None
        cuisine = (tags.get("cuisine") or "").strip()
        genre = normalize_genre(cuisine) if cuisine else "restaurant"
        distance = (
            haversine_meters(origin_lat, origin_lon, lat, lon) if lat is not None and lon is not None else None
        )
        candidates.append({
            "name": name,
            "genre": genre,
            "hours_raw": tags.get("opening_hours") or None,
            "latitude": lat,
            "longitude": lon,
            "osm_type": element.get("type"),
            "osm_id": element.get("id"),
            "address": address,
            "distance_meters": distance,
        })
    candidates.sort(key=lambda c: c["distance_meters"] if c["distance_meters"] is not None else float("inf"))
    return candidates


def fetch_overpass_candidates(genres, latitude, longitude):
    """The real Overpass fetch — same radius-widening ladder as DiscoveryViewModel.kt's
    fetchWidening(): try 8km, widen to 25km only if that found fewer than ENOUGH_CANDIDATES.
    `genres=[]` means any cuisine, matching the Kotlin side's own empty-list convention."""
    cuisine_filter = f'["cuisine"~"{_cuisine_regex_for_overpass(genres)}",i]' if genres else ""
    candidates = []
    for radius in SEARCH_RADII_METERS:
        query = (
            f"[out:json][timeout:25];\n"
            f'nwr(around:{radius},{latitude},{longitude})["amenity"="restaurant"]{cuisine_filter};\n'
            f"out center tags;"
        )
        candidates = _parse_overpass_candidates(_overpass_execute(query), latitude, longitude)
        if len(candidates) >= ENOUGH_CANDIDATES:
            break
    return candidates


def discovery_for_location(conn, latitude, longitude, genre):
    """The cache-or-fetch orchestration design doc §5 describes: a fresh cache hit costs nothing
    beyond pending_discovery_suggestions()'s own read; a miss/stale entry calls the real Overpass
    fetch once, caches it, then returns the same already-filtered (dismissed + deduped-against-
    locals) list every other caller of pending_discovery_suggestions() gets. `genre` of None/''/
    'any' means no cuisine filter, matching this module's existing any-genre convention
    elsewhere (candidates_with_scores())."""
    key = area_key(latitude, longitude)
    # "any" is this module's existing no-filter sentinel (candidates_with_scores()'s own
    # genre="any" default, and the literal string every discovery_cache row already uses for an
    # unfiltered fetch, confirmed against the Phase 2 test fixture) -- NOT None/NULL. Found live
    # while writing this function's own test: genre_filter=? bound to Python None compares as SQL
    # NULL, and `NULL = NULL` is NULL, not true, so a None sentinel could never match the row it
    # had just written. Using the same string sentinel as every other caller sidesteps that
    # entirely rather than patching the comparison.
    genre_filter = genre if genre else "any"
    if get_cached_discovery(conn, key, genre_filter) is None:
        genres = [] if genre_filter == "any" else [genre_filter]
        set_cached_discovery(conn, key, genre_filter, fetch_overpass_candidates(genres, latitude, longitude))
    return pending_discovery_suggestions(conn, key, genre_filter)


# ---------------------------------------------------------------------------
# Sync — the phone-authored write shapes and the pull read hermes-restaurants-api.py's own
# /sync/push and /sync/pull routes need (S49 Phase 4, design doc §5/§8).
# ---------------------------------------------------------------------------


def upsert_score(conn, restaurant_id, person_id, score, updated_at=None):
    """restaurant_scores is phone-owned (§2/§8: the phone unconditionally wins this table's
    conflicts) -- a plain upsert, no merge logic needed. Returns False without writing if
    restaurant_id or person_id doesn't exist (foreign keys aren't enforced by SQLite here, so a
    malformed push can't silently create an orphan row), True otherwise."""
    if conn.execute("SELECT 1 FROM restaurants WHERE id=?", (restaurant_id,)).fetchone() is None:
        return False
    if conn.execute("SELECT 1 FROM people WHERE id=?", (person_id,)).fetchone() is None:
        return False
    now = updated_at or _now_iso()
    conn.execute(
        "INSERT INTO restaurant_scores (restaurant_id, person_id, score, updated_at, sync_version) "
        "VALUES (?,?,?,?,1) ON CONFLICT(restaurant_id, person_id) DO UPDATE SET "
        "score=excluded.score, updated_at=excluded.updated_at, sync_version=sync_version+1",
        (restaurant_id, person_id, score, now),
    )
    conn.commit()
    return True


def merge_pick_log_entry(conn, picked_restaurant_id, attendee_person_ids, genre_filter, picked_at, logged_via):
    """The push-side counterpart to log_pick(): the phone supplies its own picked_at (an offline
    pick logged hours before the sync happens) and this dedups on (picked_restaurant_id,
    picked_at) per design doc §5's merge-by-union rule, rather than always inserting the way
    log_pick() does -- so re-pushing the same offline pick after a retried sync can't create a
    duplicate history row. Returns False (no-op) if that pair already exists, True if inserted."""
    if conn.execute(
        "SELECT 1 FROM pick_log WHERE picked_restaurant_id=? AND picked_at=?",
        (picked_restaurant_id, picked_at),
    ).fetchone() is not None:
        return False
    conn.execute(
        "INSERT INTO pick_log (id, picked_restaurant_id, attendee_person_ids, genre_filter, "
        "picked_at, logged_via) VALUES (?,?,?,?,?,?)",
        (uuid.uuid4().hex, picked_restaurant_id, json.dumps(list(attendee_person_ids)),
         genre_filter, picked_at, logged_via),
    )
    conn.commit()
    return True


def insert_new_restaurant_from_phone(conn, restaurant):
    """A restaurant the phone created entirely offline — the one push path allowed to create a
    restaurants row, since fleet-owned fields (name/genre/hours, §2/§8) only ever apply to an
    EXISTING id and a push never touches those for a row that's already on the server (not built
    here at all, deliberately: an edit to an existing restaurant can only come from FleetopsUI's
    Manage tab or Overpass/research approval, never from a sync push). Always mints a fresh
    server-side id rather than trusting whatever local Room `Long` id the phone used internally --
    the Android-Long-vs-fleet-TEXT-id mismatch flagged since Phase 1/3 -- and returns it so the
    Phase 5 sync worker can store the mapping. `restaurant` keys are the same snake_case contract
    add_discovery_candidate() already established (name/genre/osm_type/osm_id/latitude/
    longitude/address/hours_raw)."""
    restaurant_id = uuid.uuid4().hex
    now = _now_iso()
    hours_raw = restaurant.get("hours_raw")
    genre = restaurant.get("genre")
    conn.execute(
        "INSERT INTO restaurants (id, name, genre, genre_source, latitude, longitude, osm_type, "
        "osm_id, address, hours_raw, hours_last_fetched, hours_source, user_added, created_at, "
        "updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (restaurant_id, restaurant.get("name"), normalize_genre(genre) if genre else None,
         restaurant.get("genre_source", "user"), restaurant.get("latitude"), restaurant.get("longitude"),
         restaurant.get("osm_type"), restaurant.get("osm_id"), restaurant.get("address"), hours_raw,
         now if hours_raw else None, "user" if hours_raw else None, 1, now, now),
    )
    conn.commit()
    return restaurant_id


def insert_new_person_from_phone(conn, name, is_default_attendee=True):
    """The people-table counterpart to insert_new_restaurant_from_phone() -- the other half of
    the same gap: PeopleRepository.add() lets a phone create a brand-new household member
    entirely locally, and without a server-side create path that person could never reach any
    other device in the household, the one case this table's otherwise-complete fleet-owns-a-tie
    story (§5) left unhandled. Always mints a fresh server-side id for the same reason the
    restaurant version does -- the Android Long-id vs. fleet TEXT-id mismatch -- and returns it
    so the Phase 5 sync worker can store the mapping. Returns the new person's id."""
    person_id = uuid.uuid4().hex
    now = _now_iso()
    conn.execute(
        "INSERT INTO people (id, name, is_default_attendee, created_at, updated_at) "
        "VALUES (?,?,?,?,?)",
        (person_id, name.strip(), 1 if is_default_attendee else 0, now, now),
    )
    conn.commit()
    return person_id


def create_research_request(conn, requested_name, requested_by_person_id=None):
    """Design doc §6 step 1's "either surface... lets a person flag a restaurant" -- the app's
    Add screen is this function's caller; nothing creates a pending row yet, since FleetopsUI's
    own Discovery tab (Phase 3) never grew a matching action either -- found while building this,
    left that way rather than silently widening this phase's scope to cover both surfaces.
    Returns the new request's id."""
    request_id = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO restaurant_research_requests (id, requested_name, requested_by_person_id, "
        "status, created_at) VALUES (?,?,?,'pending',?)",
        (request_id, requested_name, requested_by_person_id, _now_iso()),
    )
    conn.commit()
    return request_id


def pull_changes(conn, since):
    """The sync-pull read: every row whose own timestamp column is strictly greater than
    `since` (an ISO-8601 UTC string, the same lexical ordering _now_iso()'s own isoformat()
    output already relies on elsewhere in this module), or everything when `since` is empty/None
    -- a first sync. restaurant_scores is included even though the phone owns its conflicts,
    because another household member's phone may have pushed a score this one has never seen."""
    since = since or ""

    def rows_since(table, ts_column, columns):
        rows = conn.execute(
            f"SELECT {','.join(columns)} FROM {table} WHERE {ts_column} > ? ORDER BY {ts_column}",
            (since,),
        ).fetchall()
        return [dict(zip(columns, row)) for row in rows]

    people = rows_since("people", "updated_at",
                         ["id", "name", "is_default_attendee", "created_at", "sync_version", "updated_at"])
    for p in people:
        p["is_default_attendee"] = bool(p["is_default_attendee"])
    restaurant_columns = [d[0] for d in conn.execute("SELECT * FROM restaurants LIMIT 0").description]
    return {
        "server_time": _now_iso(),
        "people": people,
        "restaurants": rows_since("restaurants", "updated_at", restaurant_columns),
        "restaurant_scores": rows_since(
            "restaurant_scores", "updated_at", ["restaurant_id", "person_id", "score", "updated_at", "sync_version"]
        ),
        "pick_log": rows_since(
            "pick_log", "picked_at",
            ["id", "picked_restaurant_id", "attendee_person_ids", "genre_filter", "picked_at", "logged_via"]
        ),
        "dismissed_suggestions": rows_since("dismissed_suggestions", "dismissed_at",
                                             ["osm_type", "osm_id", "dismissed_at"]),
    }


def update_restaurant_fields_from_phone(conn, restaurant_id, name, genre, hours_raw, base_sync_version):
    """Push-side counterpart to update_restaurant_fields() -- the gap S49 Phase 4 left open:
    that function is FleetopsUI's Manage-tab writer, with no caller that can lose a race against
    a concurrent edit, so it never needed a version check. A phone edit can race a fleet edit
    (another device, FleetopsUI, a research approval) between the phone's last pull and this
    push, and design doc §2/§8 says fleet wins that tie -- so this only applies the edit when the
    restaurant's current sync_version still equals base_sync_version (what the phone had when it
    started editing); otherwise it's a silent no-op and the phone's next pull overwrites its own
    now-stale local edit with whatever newer value the fleet has, rather than this push clobbering
    a change it never saw. The existence check and the version check are the same WHERE clause, so
    a row that's been deleted (never happens today, but) and a row that's just moved on both read
    as "didn't apply" to the caller. Returns False if the row doesn't exist or the version has
    already moved, True if applied -- reuses update_restaurant_fields()'s own exact field
    semantics (hours_source quirk, genre normalization) rather than restating them, and that
    function's own sync_version+1 bump still applies on top of the version this check just
    confirmed, same as any other writer of this table."""
    row = conn.execute(
        "SELECT 1 FROM restaurants WHERE id=? AND sync_version=?",
        (restaurant_id, base_sync_version),
    ).fetchone()
    if row is None:
        return False
    return update_restaurant_fields(conn, restaurant_id, name, genre, hours_raw)


def update_person_from_phone(conn, person_id, name, is_default_attendee, base_sync_version):
    """Same version-gated shape as update_restaurant_fields_from_phone(), for the two fields
    PeopleViewModel.kt's rename()/toggleDefaultAttendee() let a phone edit locally -- design doc
    §5 names people fleet-owned the same way restaurants' facts are, so the same tie-break
    applies. Returns False if the row doesn't exist or the version has already moved, True if
    applied."""
    row = conn.execute(
        "SELECT 1 FROM people WHERE id=? AND sync_version=?",
        (person_id, base_sync_version),
    ).fetchone()
    if row is None:
        return False
    conn.execute(
        "UPDATE people SET name=?, is_default_attendee=?, sync_version=sync_version+1, updated_at=? "
        "WHERE id=?",
        (name.strip(), 1 if is_default_attendee else 0, _now_iso(), person_id),
    )
    conn.commit()
    return True
