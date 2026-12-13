#!/usr/bin/env python3
# Version: 1.5.0
#
# 1.5.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.5.0 (S49 Build order Phase 6):
# the four new research-fallback functions. unresearched_requests (only status='pending' rows,
# the research tool's own input queue, distinct from pending_research_requests' status='researched'
# operator queue); resolve_restaurant_id_by_exact_name (an exact normalized-name match resolves,
# a genuinely new name and an ambiguous duplicate name are both treated as "don't guess" and
# return None the same way); mark_research_result (applies only from status='pending', refuses a
# repeat call against an already-'researched' row); mark_research_no_match (status='no_match'
# leaves proposed_genre NULL rather than 'researched' with nothing to propose -- confirmed that
# status is invisible to pending_research_requests()' own approve/reject queue, the real bug this
# function exists to make unreachable rather than relying on operator discipline).
#
# 1.4.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.4.0 (S49 Phase 5):
# update_restaurant_fields_from_phone/update_person_from_phone, both branches of the version
# gate (a matching base_sync_version applies and advances the counter exactly once; a stale or
# unknown one is refused and writes nothing, confirmed by re-reading the row after the refusal);
# insert_new_person_from_phone, confirming a fresh server-minted id and that both fields land.
#
# 1.3.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.3.0 (S49 Phase 4): the Overpass
# fetch (fetch_overpass_candidates/_parse_overpass_candidates) with _overpass_execute() monkey-
# patched out so this file's own "no network" guarantee stays true — a dropped no-name element,
# cuisine normalization, the UNTAGGED_GENRE fallback, address-building, distance sort, and the
# 8km->25km widening ladder firing when the mocked response stays under ENOUGH_CANDIDATES both
# times. The four phone-authored sync writes (upsert_score, including its two FK-style refusals
# and its update-in-place-not-duplicate behavior on a repeat push; merge_pick_log_entry,
# including its exact-duplicate-pair no-op; insert_new_restaurant_from_phone, confirming a fresh
# server-minted id and normalized genre; create_research_request) and pull_changes (full dump vs.
# an incremental since-watermark, and that is_default_attendee comes back as a real bool) all run
# against a fresh temp SQLite file, independent of the Phase 2/3 fixture above so neither disturbs
# the other's row-count assertions. discovery_for_location's cache-or-fetch orchestration is
# checked with fetch_overpass_candidates() itself monkeypatched: a miss fetches once, a repeat
# call for the same area/genre hits the cache with no second fetch.
#
# 1.2.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.2.0 (S49 Phase 3): normalize_genre
# (the ';'/','-split-and-keep-first-token port), update_restaurant_fields (both the hours-changed
# and hours-unchanged branches, confirming genre_source is never touched either way -- the real
# app's own behavior, not improved on here), add_discovery_candidate (genre_source/hours_source
# ='osm', user_added=0, optional same-write scoring), list_people/list_restaurants, and the
# research-request queue (pending_research_requests/approve_research_request, including its
# refusal of a restaurant_id-less row/reject_research_request, including idempotency against an
# already-decided row). All_pending_discovery_suggestions' fleet-wide sweep across multiple
# cached area/genre pairs is covered too.
#
# 1.1.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.1.0 (S49 Phase 2): log_pick/
# recent_picks, area_key/get_cached_discovery/set_cached_discovery (fresh read, TTL expiry via an
# explicit `now`, and upsert-not-append on a repeat write for the same area/genre), dismiss_
# suggestion/filter_dismissed (including idempotent re-dismissal), and pending_discovery_
# suggestions composing all three with the existing find_discovery_match -- a cached candidate
# that exactly matches a local restaurant's OSM id is dropped, a dismissed one is dropped, and a
# genuinely new one survives.
#
# 1.0.0 (2026-12-13) — coverage for hermes_restaurants_common.py 1.0.0 (S49 Phase 1): the ported
# dedup (normalize_name/jaro_winkler/names_match/find_discovery_match), the new opening-hours
# evaluator (evaluate_hours, covering the same supported-subset cases
# RestaurantPickerApp/hours/OpeningHoursEvaluator.kt's own doc comment names: weekday ranges incl.
# wrap-around, overnight spans, comma-separated multi-span days, 24/7, semicolon-rule override,
# and unsupported-syntax rejection), the ported ranking formula (rank_restaurants), and the
# schema/connect()/candidates_with_scores() path against a real temp SQLite file. Every numeric
# expectation here (jaro_winkler("martha","marhta"), rank scores, haversine distances) was
# confirmed by actually running this module first, not hand-derived and hoped correct.
#
# No network, no model, no service — same guarantee every other test file in this repo states.
#
# Run: python3 infra/hermes-restaurants/tests/test_hermes_restaurants_common.py

import datetime
import importlib.util
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def load():
    spec = importlib.util.spec_from_file_location("restaurants_common_under_test",
                                                    TOOLS / "hermes_restaurants_common.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()
    now = datetime.datetime(2026, 12, 13, 19, 0, 0)  # a real Sunday

    print("\n[normalize_name: apostrophe/case collapse, generic-suffix stripping, 'the ' prefix]")
    check("apostrophe and no-apostrophe forms collapse to the identical key",
          mod.normalize_name("Luigi's Pizza") == mod.normalize_name("Luigis Pizza") == "luigis pizza")
    check("a compound generic suffix ('bar and grill') strips whole, not just its tail",
          mod.normalize_name("Joe's Bar and Grill") == "joes")
    check("'the ' prefix is removed",
          mod.normalize_name("The Kitchen") == "kitchen")
    check("a unicode generic suffix ('café') is recognized and stripped",
          mod.normalize_name("Tony's Café") == "tonys")
    check("a name with no generic suffix is left alone apart from case/apostrophe",
          mod.normalize_name("Dragon Garden") == "dragon garden")

    print("\n[jaro_winkler: identity, emptiness, a known textbook pair, a clearly dissimilar pair]")
    check("identical strings score exactly 1.0",
          mod.jaro_winkler("abc", "abc") == 1.0)
    check("either string empty scores exactly 0.0",
          mod.jaro_winkler("abc", "") == 0.0 and mod.jaro_winkler("", "abc") == 0.0)
    jw = mod.jaro_winkler("martha", "marhta")
    check("martha/marhta (the standard Jaro-Winkler textbook example) scores ~0.9611",
          abs(jw - 0.9611111111111111) < 1e-9, jw)
    check("two unrelated words score well below the dedup threshold",
          mod.jaro_winkler("completely", "different") < mod.SIMILARITY_THRESHOLD)

    print("\n[names_match: the dedup threshold in practice]")
    check("a near-identical pair (one dropped apostrophe) matches",
          mod.names_match("Luigi's Pizza", "Luigis Pizza"))
    check("a compound-suffix pair reduces to the same normalized root and matches",
          mod.names_match("Joe's Bar and Grill", "Joes Grill"))
    check("two unrelated restaurant names do not match",
          not mod.names_match("Pizza Hut", "Taco Bell"))

    print("\n[haversine_meters: zero distance, a known short real-world distance]")
    check("the same point is zero meters from itself",
          mod.haversine_meters(40.0, -75.0, 40.0, -75.0) == 0.0)
    d = mod.haversine_meters(40.0, -75.0, 40.001, -75.0)
    check("0.001 degrees of latitude is ~111 meters",
          abs(d - 111.19) < 0.5, d)

    print("\n[evaluate_hours: the documented supported subset, port of OpeningHoursEvaluator.kt]")
    status, is_open, open_until = mod.evaluate_hours("24/7", now)
    check("24/7 is always open, 'well past' the 240-minute ranking cap",
          status == "evaluated" and is_open and (open_until - now) >= datetime.timedelta(hours=23))

    status, is_open, open_until = mod.evaluate_hours("Mo-Fr 11:00-22:00; Sa-Su 10:00-23:00", now)
    check("a Sunday falls under the Sa-Su rule, open until 23:00 same day",
          (status, is_open, open_until) == ("evaluated", True, datetime.datetime(2026, 12, 13, 23, 0)))

    status, is_open, open_until = mod.evaluate_hours(
        "Mo-Su 18:00-02:00", datetime.datetime(2026, 12, 14, 1, 0, 0))
    check("an overnight span (18:00-02:00) still shows open at 01:00 the next calendar day",
          (status, is_open, open_until) == ("evaluated", True, datetime.datetime(2026, 12, 14, 2, 0)))

    status, is_open, open_until = mod.evaluate_hours(
        "Mo-Su 09:00-17:00; Tu off", datetime.datetime(2026, 12, 15, 10, 0, 0))
    check("a later 'Tu off' rule overrides the earlier broader weekly rule for that one day",
          (status, is_open, open_until) == ("evaluated", False, None))

    status, is_open, open_until = mod.evaluate_hours(
        "Mo-Su 11:00-14:00,17:00-22:00", datetime.datetime(2026, 12, 13, 15, 30, 0))
    check("between a lunch/dinner split (comma-separated spans), correctly reads closed",
          (status, is_open, open_until) == ("evaluated", False, None))
    status, is_open, open_until = mod.evaluate_hours(
        "Mo-Su 11:00-14:00,17:00-22:00", now)
    check("inside the dinner half of the same split, correctly reads open until 22:00",
          (status, is_open, open_until) == ("evaluated", True, datetime.datetime(2026, 12, 13, 22, 0)))

    status, is_open, _ = mod.evaluate_hours("Fr-Mo 10:00-23:00", now)
    check("a wrap-around day range (Fr-Mo) applies on a Sunday",
          status == "evaluated" and is_open)
    status, is_open, _ = mod.evaluate_hours("Fr-Mo 10:00-23:00", datetime.datetime(2026, 12, 16, 19, 0, 0))
    check("the same wrap-around range does not apply on a Wednesday",
          status == "evaluated" and not is_open)

    status, is_open, open_until = mod.evaluate_hours("Mo-Su 09:00-17:00", now)
    check("plain closed-outside-hours is 'evaluated', not 'unparseable'",
          (status, is_open, open_until) == ("evaluated", False, None))

    for bad in ("PH off; Mo-Fr 09:00-17:00", "sunrise-sunset", "Mo[1] 09:00-17:00", "2026 Jan-Feb 09:00-17:00"):
        status, is_open, open_until = mod.evaluate_hours(bad, now)
        check(f"unsupported syntax ({bad!r}) is 'unparseable', never guessed",
              (status, is_open, open_until) == ("unparseable", None, None))
    check("an empty string is 'unparseable'", mod.evaluate_hours("", now) == ("unparseable", None, None))
    check("None is 'unparseable'", mod.evaluate_hours(None, now) == ("unparseable", None, None))

    print("\n[rank_restaurants: the ported TonightRanker formula]")
    r_open = {"id": "r1", "name": "Open Place", "hours_raw": "Mo-Su 11:00-23:00"}
    r_closed = {"id": "r2", "name": "Closed Place", "hours_raw": "Mo-Su 09:00-17:00"}
    r_nohours = {"id": "r3", "name": "No Hours", "hours_raw": None}
    r_unparseable = {"id": "r4", "name": "Bad Hours", "hours_raw": "PH off"}
    ranked = mod.rank_restaurants([
        {"restaurant": r_open, "avg_score": 8.0, "rating_count": 3},
        {"restaurant": r_closed, "avg_score": 9.0, "rating_count": 5},
        {"restaurant": r_nohours, "avg_score": None, "rating_count": 0},
        {"restaurant": r_unparseable, "avg_score": None, "rating_count": 0},
    ], now)
    check("closed, hours-missing, and unparseable-hours candidates are all dropped, not ranked",
          [r["restaurant"]["id"] for r in ranked] == ["r1"], ranked)
    check("the kept candidate's rank_score matches TonightRanker's exact formula "
          "(avg*0.8 + normalized_remaining*0.2)",
          abs(ranked[0]["rank_score"] - 8.4) < 1e-9, ranked[0]["rank_score"])
    check("its open_until is the real evaluated closing time",
          ranked[0]["open_until"] == datetime.datetime(2026, 12, 13, 23, 0))

    unrated = mod.rank_restaurants([
        {"restaurant": {"id": "r5", "name": "Unrated", "hours_raw": "Mo-Su 11:00-23:00"},
         "avg_score": None, "rating_count": 0},
    ], now)[0]
    check("an unrated candidate (no scores at all) falls back to the neutral score 5.0",
          unrated["avg_score"] == mod.NEUTRAL_SCORE)
    check("and is flagged is_unrated so the UI can label it as a fallback, not a real preference",
          unrated["is_unrated"] is True)

    higher = mod.rank_restaurants([
        {"restaurant": {"id": "hi", "name": "Higher", "hours_raw": "Mo-Su 00:00-23:59"}, "avg_score": 9.0, "rating_count": 2},
        {"restaurant": {"id": "lo", "name": "Lower", "hours_raw": "Mo-Su 00:00-23:59"}, "avg_score": 3.0, "rating_count": 2},
    ], now)
    check("results are sorted highest rank_score first",
          [r["restaurant"]["id"] for r in higher] == ["hi", "lo"])

    print("\n[find_discovery_match: exact OSM id, proximity+name, far-but-same-name, brand new]")
    local_a = {"id": "a", "name": "Pizza Hut", "osm_type": "node", "osm_id": 1, "latitude": 40.0, "longitude": -75.0}
    local_b = {"id": "b", "name": "Some Diner", "osm_type": "node", "osm_id": 2, "latitude": 41.0, "longitude": -76.0}
    locals_ = [local_a, local_b]
    check("the identical OSM element always matches, even if the fetched name changed",
          mod.find_discovery_match(
              {"name": "Pizza Hut Renamed", "osm_type": "node", "osm_id": 1, "latitude": 40.0, "longitude": -75.0},
              locals_) is local_a)
    check("a close-by, near-identical name (no exact OSM id) matches on proximity+name",
          mod.find_discovery_match(
              {"name": "Pizza Hutt", "osm_type": "node", "osm_id": 99, "latitude": 40.0005, "longitude": -75.0},
              locals_) is local_a)
    check("the identical name far away does not match -- a chain's second location stays visible",
          mod.find_discovery_match(
              {"name": "Pizza Hut", "osm_type": "node", "osm_id": 98, "latitude": 45.0, "longitude": -80.0},
              locals_) is None)
    check("a genuinely new place matches nothing",
          mod.find_discovery_match(
              {"name": "Brand New Place", "osm_type": "node", "osm_id": 97, "latitude": 40.0, "longitude": -75.0},
              locals_) is None)
    check("a local entry with no coordinates can't be proximity-matched, even with an identical name",
          mod.find_discovery_match(
              {"name": "Some Diner", "osm_type": "node", "osm_id": 100, "latitude": 41.0, "longitude": -76.0},
              [{"id": "c", "name": "Some Diner", "osm_type": "node", "osm_id": 3,
                "latitude": None, "longitude": None}]) is None)

    print("\n[schema/connect()/candidates_with_scores: a real temp SQLite file end to end]")
    tmp_db = Path(tempfile.mkdtemp()) / "restaurants.db"
    os.environ["RESTAURANTS_DB"] = str(tmp_db)
    mod2 = load()  # re-import so RESTAURANTS_DB is re-read fresh for this section
    con = mod2.connect()
    check("connect() creates the parent directory and the file",
          tmp_db.exists())
    con.execute("INSERT INTO people (id,name,created_at,updated_at) VALUES ('p1','Alice','2026-12-13','2026-12-13')")
    con.execute("INSERT INTO people (id,name,created_at,updated_at) VALUES ('p2','Bob','2026-12-13','2026-12-13')")
    con.execute("INSERT INTO restaurants (id,name,genre,hours_raw,created_at,updated_at) "
                "VALUES ('r1','Place A','italian','Mo-Su 11:00-23:00','2026-12-13','2026-12-13')")
    con.execute("INSERT INTO restaurants (id,name,genre,hours_raw,created_at,updated_at) "
                "VALUES ('r2','Place B','mexican','Mo-Su 11:00-23:00','2026-12-13','2026-12-13')")
    con.execute("INSERT INTO restaurant_scores (restaurant_id,person_id,score,updated_at) "
                "VALUES ('r1','p1',8,'2026-12-13')")
    con.execute("INSERT INTO restaurant_scores (restaurant_id,person_id,score,updated_at) "
                "VALUES ('r1','p2',6,'2026-12-13')")
    con.commit()

    cands = {c["restaurant"]["id"]: c for c in mod2.candidates_with_scores(con, ["p1", "p2"], "any")}
    check("a scored restaurant's avg_score is averaged across just the given attendees",
          cands["r1"]["avg_score"] == 7.0 and cands["r1"]["rating_count"] == 2, cands["r1"])
    check("an unrated restaurant stays in the result set with a null avg_score, not dropped",
          cands["r2"]["avg_score"] is None and cands["r2"]["rating_count"] == 0, cands["r2"])

    genre_filtered = mod2.candidates_with_scores(con, ["p1", "p2"], "italian")
    check("a genre filter narrows the result set to just that genre",
          [c["restaurant"]["id"] for c in genre_filtered] == ["r1"], genre_filtered)

    print("\n[log_pick/recent_picks: append-only history, most recent first]")
    mod2.log_pick(con, "r1", ["p1", "p2"], "italian", "fleetops")
    mod2.log_pick(con, "r2", ["p1"], None, "android")
    picks = mod2.recent_picks(con, limit=10)
    check("both picks are present, most recent (r2) first",
          [p["picked_restaurant_id"] for p in picks] == ["r2", "r1"], picks)
    check("the restaurant's current name is joined in, not snapshotted separately",
          picks[0]["restaurant_name"] == "Place B")
    check("attendee_person_ids round-trips through JSON as a real list",
          picks[0]["attendee_person_ids"] == ["p1"] and picks[1]["attendee_person_ids"] == ["p1", "p2"])

    print("\n[area_key/get_cached_discovery/set_cached_discovery: the fleet-hosted Overpass cache]")
    ak = mod2.area_key(40.001, -75.002)
    check("area_key rounds to 0.01 degrees, same bucketing as DiscoveryStore.kt's cacheKey()",
          ak == "40.00,-75.00", ak)
    check("an area/genre pair with nothing cached yet is a clean miss",
          mod2.get_cached_discovery(con, ak, "italian") is None)

    v1_candidates = [{"name": "New Place", "osm_type": "node", "osm_id": 500,
                       "latitude": 40.001, "longitude": -75.002}]
    mod2.set_cached_discovery(con, ak, "italian", v1_candidates)
    check("a fresh cache entry reads back exactly what was written",
          mod2.get_cached_discovery(con, ak, "italian") == v1_candidates)

    far_future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=40)
    check("an entry older than the 36-hour TTL is treated as a miss, not stale data",
          mod2.get_cached_discovery(con, ak, "italian", now=far_future) is None)

    v2_candidates = [{"name": "Replaced Place", "osm_type": "node", "osm_id": 501,
                       "latitude": 40.0, "longitude": -75.0}]
    mod2.set_cached_discovery(con, ak, "italian", v2_candidates)
    row_count = con.execute(
        "SELECT COUNT(*) FROM discovery_cache WHERE area_key=? AND genre_filter=?", (ak, "italian")
    ).fetchone()[0]
    check("a repeat fetch for the same area/genre updates the existing row rather than appending",
          row_count == 1, row_count)
    check("and the updated row serves the new candidates, not the old ones",
          mod2.get_cached_discovery(con, ak, "italian") == v2_candidates)

    print("\n[dismiss_suggestion/filter_dismissed: 'once dismissed, stays dismissed']")
    mod2.dismiss_suggestion(con, "node", 500)
    mod2.dismiss_suggestion(con, "node", 500)  # idempotent -- must not raise
    kept = mod2.filter_dismissed(con, [
        {"osm_type": "node", "osm_id": 500}, {"osm_type": "node", "osm_id": 999},
    ])
    check("a dismissed candidate is dropped and an undismissed one stays, in one batch query",
          kept == [{"osm_type": "node", "osm_id": 999}], kept)

    print("\n[pending_discovery_suggestions: cache minus dismissed minus already-known restaurants]")
    con.execute("INSERT INTO restaurants (id,name,genre,osm_type,osm_id,latitude,longitude,"
                "hours_raw,created_at,updated_at) VALUES "
                "('r3','Dup Place','italian','node',777,40.001,-75.002,'Mo-Su 11:00-23:00',"
                "'2026-12-13','2026-12-13')")
    con.commit()
    review_candidates = [
        {"name": "Dup Place", "osm_type": "node", "osm_id": 777, "latitude": 40.001, "longitude": -75.002},
        {"name": "Already Dismissed Place", "osm_type": "node", "osm_id": 888, "latitude": 40.001, "longitude": -75.002},
        {"name": "Genuinely New Place", "osm_type": "node", "osm_id": 999, "latitude": 40.001, "longitude": -75.002},
    ]
    mod2.set_cached_discovery(con, ak, "any", review_candidates)
    mod2.dismiss_suggestion(con, "node", 888)
    pending = mod2.pending_discovery_suggestions(con, ak, "any")
    check("an exact-OSM-id duplicate of an existing restaurant is excluded",
          not any(c["osm_id"] == 777 for c in pending), pending)
    check("a dismissed candidate is excluded",
          not any(c["osm_id"] == 888 for c in pending), pending)
    check("a genuinely new candidate survives both filters",
          [c["osm_id"] for c in pending] == [999], pending)
    check("a cache miss (no entry for this area/genre) returns an empty list, not an error",
          mod2.pending_discovery_suggestions(con, ak, "no_such_genre") == [])

    print("\n[normalize_genre: lowercase, split on ';'/',', keep only the first token]")
    check("a semicolon-separated tag keeps only its first token",
          mod2.normalize_genre(" Italian; Fine Dining ") == "italian")
    check("a comma-separated tag keeps only its first token",
          mod2.normalize_genre("TACOS, Burritos") == "tacos")
    check("a plain single-word tag is just lowercased",
          mod2.normalize_genre("Mexican") == "mexican")

    print("\n[update_restaurant_fields: ported RestaurantDetailViewModel.kt save() behavior]")
    ok = mod2.update_restaurant_fields(con, "r1", "Place A Renamed", "Italian; Fine Dining",
                                        "Mo-Su 11:00-23:00")  # unchanged hours
    check("updating an existing restaurant returns True", ok)
    row = con.execute("SELECT name, genre, genre_source, hours_source, hours_last_fetched "
                       "FROM restaurants WHERE id='r1'").fetchone()
    check("name is updated and genre is normalized",
          row[0] == "Place A Renamed" and row[1] == "italian", row)
    check("genre_source is never touched by a genre edit -- the real app's screen doesn't touch "
          "it either, not improved on here",
          row[2] == "user", row)
    check("hours_raw unchanged means hours_source/hours_last_fetched are left alone too",
          row[3] is None and row[4] is None, row)

    mod2.update_restaurant_fields(con, "r1", "Place A Renamed", "italian", "Mo-Su 12:00-22:00")
    row = con.execute("SELECT hours_raw, hours_source, hours_last_fetched "
                       "FROM restaurants WHERE id='r1'").fetchone()
    check("an actual hours-text change sets hours_source to 'user'",
          row[0] == "Mo-Su 12:00-22:00" and row[1] == "user", row)
    check("and clears hours_last_fetched -- it's user-authored text now, not an OSM fetch",
          row[2] is None, row)

    mod2.update_restaurant_fields(con, "r1", "Place A Renamed", "italian", "")
    row = con.execute("SELECT hours_raw, hours_source FROM restaurants WHERE id='r1'").fetchone()
    check("clearing the hours text to blank stores NULL and clears hours_source too",
          row == (None, None), row)

    check("updating a nonexistent restaurant returns False, writes nothing",
          mod2.update_restaurant_fields(con, "no-such-id", "x", "y", "z") is False)

    print("\n[add_discovery_candidate: ported DiscoveryViewModel.kt toRestaurant()/addWithScores()]")
    new_id = mod2.add_discovery_candidate(con, {
        "name": "Fresh Find", "genre": "thai", "osm_type": "node", "osm_id": 12345,
        "latitude": 40.5, "longitude": -75.5, "address": "123 Main St",
        "hours_raw": "Mo-Su 11:00-21:00",
    }, scores={"p1": 9, "p2": 7})
    row = con.execute("SELECT genre_source, hours_source, user_added, hours_last_fetched "
                       "FROM restaurants WHERE id=?", (new_id,)).fetchone()
    check("a discovery add is tagged genre_source/hours_source='osm', user_added=0",
          row[0] == "osm" and row[1] == "osm" and row[2] == 0, row)
    check("and hours_last_fetched is stamped, since this genuinely came from a fetch",
          row[3] is not None, row)
    score_rows = dict(con.execute(
        "SELECT person_id, score FROM restaurant_scores WHERE restaurant_id=?", (new_id,)
    ).fetchall())
    check("same-write scoring lands both given scores ('add-with-scores')",
          score_rows == {"p1": 9, "p2": 7}, score_rows)

    no_hours_id = mod2.add_discovery_candidate(con, {
        "name": "No Hours Place", "genre": "diner", "osm_type": "node", "osm_id": 54321,
        "latitude": 41.0, "longitude": -76.0, "address": None, "hours_raw": None,
    })
    row = con.execute("SELECT hours_source, hours_last_fetched FROM restaurants WHERE id=?",
                       (no_hours_id,)).fetchone()
    check("a candidate with no hours data gets hours_source/hours_last_fetched left NULL, not "
          "guessed",
          row == (None, None), row)

    print("\n[list_people/list_restaurants: plain reads for the person selector/management table]")
    people = mod2.list_people(con)
    check("both seeded people are present, sorted by name",
          [p["name"] for p in people] == ["Alice", "Bob"], people)
    check("is_default_attendee comes back as a real bool, not a raw 0/1 int",
          all(isinstance(p["is_default_attendee"], bool) for p in people))
    restaurant_names = {r["name"] for r in mod2.list_restaurants(con)}
    check("every restaurant inserted so far (r1/r2/r3 plus both discovery adds) is present",
          {"Place A Renamed", "Place B", "Dup Place", "Fresh Find", "No Hours Place"}
          <= restaurant_names, restaurant_names)

    print("\n[restaurant_research_requests: pending_research_requests/approve/reject]")
    con.execute("INSERT INTO restaurant_research_requests (id, restaurant_id, requested_name, "
                "proposed_genre, proposed_source_citation, status, created_at) VALUES "
                "('req1', 'r1', 'Place A Renamed', 'seafood', 'some citation', 'researched', "
                "'2026-12-13')")
    con.execute("INSERT INTO restaurant_research_requests (id, restaurant_id, requested_name, "
                "proposed_genre, proposed_source_citation, status, created_at) VALUES "
                "('req2', NULL, 'Ghost Place', 'bbq', 'another citation', 'researched', "
                "'2026-12-13')")
    con.execute("INSERT INTO restaurant_research_requests (id, restaurant_id, requested_name, "
                "status, created_at) VALUES ('req3', 'r2', 'Place B', 'pending', '2026-12-13')")
    con.commit()
    pending = mod2.pending_research_requests(con)
    check("only the two 'researched' requests are listed, not the still-'pending' one",
          {r["id"] for r in pending} == {"req1", "req2"}, pending)

    check("approving a request with a real restaurant_id commits the proposed genre",
          mod2.approve_research_request(con, "req1", "Operator X") is True)
    row = con.execute("SELECT genre, genre_source FROM restaurants WHERE id='r1'").fetchone()
    check("and the restaurant's genre/genre_source reflect the approved research",
          row == ("seafood", "llm_research"), row)
    row = con.execute("SELECT status, reviewed_by, reviewed_at FROM restaurant_research_requests "
                       "WHERE id='req1'").fetchone()
    check("the request itself is marked approved with who/when",
          row[0] == "approved" and row[1] == "Operator X" and row[2] is not None, row)

    check("approving a restaurant_id-less request (no local row exists for it yet) is refused, "
          "not guessed",
          mod2.approve_research_request(con, "req2", "Operator X") is False)
    row = con.execute("SELECT status FROM restaurant_research_requests WHERE id='req2'").fetchone()
    check("and it stays 'researched', untouched by the refused approval",
          row[0] == "researched", row)

    check("rejecting that same request succeeds",
          mod2.reject_research_request(con, "req2", "Operator X") is True)
    check("rejecting it again is a no-op (already decided, not 'researched' anymore)",
          mod2.reject_research_request(con, "req2", "Operator X") is False)
    check("approving a request id that doesn't exist at all is refused",
          mod2.approve_research_request(con, "no-such-request", "Operator X") is False)

    print("\n[all_pending_discovery_suggestions: the fleet-wide sweep across every cached area/genre]")
    all_pending = mod2.all_pending_discovery_suggestions(con)
    check("surviving candidates from BOTH cached (area,genre) pairs are present, each tagged "
          "with where it came from",
          {(c["osm_id"], c["genre_filter"]) for c in all_pending}
          == {(501, "italian"), (999, "any")}, all_pending)

    con.close()

    con_ro = mod2.connect(readonly=True)
    check("a readonly connection can read the same file connect() just wrote",
          con_ro.execute("SELECT COUNT(*) FROM restaurants").fetchone() == (5,))
    try:
        con_ro.execute("INSERT INTO people (id,name,created_at,updated_at) VALUES ('p3','x','x','x')")
        check("a readonly connection cannot write", False, "insert unexpectedly succeeded")
    except sqlite3.OperationalError:
        check("a readonly connection cannot write", True)
    con_ro.close()

    print("\n[Overpass fetch: ported discover()/parseCandidates(), network mocked out]")
    sample_overpass_response = {
        "elements": [
            {"type": "node", "id": 700, "lat": 40.01, "lon": -75.01,
             "tags": {"name": "Candidate One", "cuisine": "Italian;Pizza",
                       "addr:housenumber": "12", "addr:street": "Main St",
                       "opening_hours": "Mo-Su 11:00-22:00"}},
            {"type": "way", "id": 701, "center": {"lat": 40.02, "lon": -75.02},
             "tags": {"name": "Candidate Two"}},
            {"type": "node", "id": 702, "tags": {}},  # no name -> dropped
        ]
    }
    calls = []

    def fake_execute(query):
        calls.append(query)
        return sample_overpass_response

    mod2._overpass_execute = fake_execute
    fetched = mod2.fetch_overpass_candidates(["italian"], 40.0, -75.0)
    check("a candidate with no name tag is dropped, not surfaced as blank",
          len(fetched) == 2, fetched)
    check("cuisine 'Italian;Pizza' is normalized through normalize_genre() to its first token",
          fetched[0]["genre"] == "italian" or fetched[1]["genre"] == "italian", fetched)
    check("a candidate with no cuisine tag at all defaults to 'restaurant' (UNTAGGED_GENRE)",
          any(c["genre"] == "restaurant" for c in fetched), fetched)
    check("house number + street combine into one address string",
          any(c["address"] == "12 Main St" for c in fetched), fetched)
    check("results are sorted by distance from the origin, nearest first",
          fetched[0]["osm_id"] == 700, fetched)
    check("2 candidates is under ENOUGH_CANDIDATES (10), so the loop widens from 8km to 25km too",
          len(calls) == 2, calls)
    check("the first query uses the 8km radius, the second widens to 25km",
          "around:8000" in calls[0] and "around:25000" in calls[1], calls)
    check("the Overpass QL query carries the escaped cuisine regex, not a raw user string",
          "cuisine" in calls[0] and "italian" in calls[0], calls[0])

    print("\n[sync: the phone-authored write shapes and the pull read, S49 Phase 4]")
    tmp_db4 = Path(tempfile.mkdtemp()) / "restaurants.db"
    os.environ["RESTAURANTS_DB"] = str(tmp_db4)
    mod4 = load()
    con4 = mod4.connect()
    con4.execute("INSERT INTO people (id,name,created_at,updated_at) VALUES ('sp1','Sam','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
    con4.execute("INSERT INTO restaurants (id,name,created_at,updated_at) "
                  "VALUES ('sr1','Sync Place','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
    con4.commit()

    check("upsert_score refuses an unknown restaurant_id, writes nothing",
          mod4.upsert_score(con4, "no-such-restaurant", "sp1", 7) is False)
    check("upsert_score refuses an unknown person_id, writes nothing",
          mod4.upsert_score(con4, "sr1", "no-such-person", 7) is False)
    check("upsert_score succeeds for a real restaurant/person pair",
          mod4.upsert_score(con4, "sr1", "sp1", 7, updated_at="2020-01-01T00:00:01+00:00") is True)
    row = con4.execute(
        "SELECT score, sync_version FROM restaurant_scores WHERE restaurant_id='sr1' AND person_id='sp1'"
    ).fetchone()
    check("the score and an initial sync_version landed", row == (7, 1), row)
    mod4.upsert_score(con4, "sr1", "sp1", 9, updated_at="2020-01-01T00:00:02+00:00")
    row2 = con4.execute(
        "SELECT score, sync_version FROM restaurant_scores WHERE restaurant_id='sr1' AND person_id='sp1'"
    ).fetchone()
    check("a repeat upsert for the same pair updates in place and bumps sync_version, not a new row",
          row2 == (9, 2), row2)

    check("merge_pick_log_entry inserts a genuinely new (restaurant, picked_at) pair",
          mod4.merge_pick_log_entry(con4, "sr1", ["sp1"], None, "2026-12-13T19:00:00", "android") is True)
    check("re-pushing the exact same (restaurant, picked_at) pair is a no-op, not a duplicate",
          mod4.merge_pick_log_entry(con4, "sr1", ["sp1"], None, "2026-12-13T19:00:00", "android") is False)
    pick_count = con4.execute("SELECT COUNT(*) FROM pick_log").fetchone()[0]
    check("exactly one pick_log row exists after the duplicate push was rejected",
          pick_count == 1, pick_count)

    new_id = mod4.insert_new_restaurant_from_phone(con4, {
        "name": "Phone-Added Place", "genre": "Thai; spicy", "latitude": 40.1, "longitude": -75.1,
        "hours_raw": "Mo-Su 11:00-21:00",
    })
    new_row = con4.execute(
        "SELECT name, genre, user_added, hours_source FROM restaurants WHERE id=?", (new_id,)
    ).fetchone()
    check("a phone-added restaurant gets a fresh server-minted id, not the phone's own",
          new_id not in ("sr1",) and isinstance(new_id, str) and len(new_id) == 32, new_id)
    check("its genre is normalized and it's tagged user_added=1 with hours_source='user'",
          new_row == ("Phone-Added Place", "thai", 1, "user"), new_row)

    req_id = mod4.create_research_request(con4, "Mystery Diner", "sp1")
    req_row = con4.execute(
        "SELECT requested_name, requested_by_person_id, status, restaurant_id "
        "FROM restaurant_research_requests WHERE id=?", (req_id,)
    ).fetchone()
    check("create_research_request writes a pending row with no restaurant_id yet",
          req_row == ("Mystery Diner", "sp1", "pending", None), req_row)

    full_pull = mod4.pull_changes(con4, since=None)
    check("a full pull (since=None) returns every person", len(full_pull["people"]) == 1, full_pull)
    check("...and every restaurant, including the phone-added one", len(full_pull["restaurants"]) == 2,
          full_pull)
    check("...and the one surviving pick_log row", len(full_pull["pick_log"]) == 1, full_pull)
    check("is_default_attendee comes back as a real bool in the pull payload",
          full_pull["people"][0]["is_default_attendee"] is True, full_pull["people"])
    check("pull_changes stamps its own server_time", "server_time" in full_pull, full_pull)

    incremental = mod4.pull_changes(con4, since="2020-01-01T00:00:01+00:00")
    check("an incremental pull (since='t1') excludes the restaurant created at t0",
          all(r["id"] != "sr1" for r in incremental["restaurants"]), incremental)
    check("...but still includes the newer phone-added restaurant",
          any(r["id"] == new_id for r in incremental["restaurants"]), incremental)

    print("\n[insert_new_person_from_phone: the other half of the phone-creation gap, S49 Phase 5]")
    new_person_id = mod4.insert_new_person_from_phone(con4, "Phone-Added Person", is_default_attendee=False)
    new_person_row = con4.execute(
        "SELECT name, is_default_attendee FROM people WHERE id=?", (new_person_id,)
    ).fetchone()
    check("a phone-added person gets a fresh server-minted id, not the phone's own",
          new_person_id != "sp1" and isinstance(new_person_id, str) and len(new_person_id) == 32,
          new_person_id)
    check("the name and is_default_attendee flag both land as given",
          new_person_row == ("Phone-Added Person", 0), new_person_row)

    print("\n[version-gated phone edits: update_restaurant_fields_from_phone/update_person_from_phone, S49 Phase 5]")
    sr1_version = con4.execute("SELECT sync_version FROM restaurants WHERE id='sr1'").fetchone()[0]
    check("sr1 hasn't been touched since its own insert, so its sync_version is still 0",
          sr1_version == 0, sr1_version)
    check("a phone edit with an unknown restaurant_id is refused",
          mod4.update_restaurant_fields_from_phone(con4, "no-such-restaurant", "x", "y", None, 0) is False)
    check("a phone edit whose base_sync_version doesn't match the row's current one is refused",
          mod4.update_restaurant_fields_from_phone(con4, "sr1", "x", "y", None, sr1_version + 1) is False)
    check("a phone edit whose base_sync_version matches applies",
          mod4.update_restaurant_fields_from_phone(con4, "sr1", "Sync Place Renamed", "diner",
                                                     "Mo-Su 10:00-20:00", sr1_version) is True)
    renamed_row = con4.execute(
        "SELECT name, genre, hours_raw, sync_version FROM restaurants WHERE id='sr1'"
    ).fetchone()
    check("the edit landed and sync_version advanced exactly once",
          renamed_row == ("Sync Place Renamed", "diner", "Mo-Su 10:00-20:00", sr1_version + 1), renamed_row)
    check("re-pushing against the now-stale base_sync_version is refused, not reapplied",
          mod4.update_restaurant_fields_from_phone(con4, "sr1", "Should Not Land", "diner",
                                                     None, sr1_version) is False)
    unchanged_row = con4.execute(
        "SELECT name, sync_version FROM restaurants WHERE id='sr1'"
    ).fetchone()
    check("...confirmed: the refused push wrote nothing",
          unchanged_row == ("Sync Place Renamed", sr1_version + 1), unchanged_row)

    sp1_version = con4.execute("SELECT sync_version FROM people WHERE id='sp1'").fetchone()[0]
    check("a person edit with an unknown person_id is refused",
          mod4.update_person_from_phone(con4, "no-such-person", "x", True, 0) is False)
    check("a person edit whose base_sync_version doesn't match is refused",
          mod4.update_person_from_phone(con4, "sp1", "Samuel", False, sp1_version + 1) is False)
    check("a person edit whose base_sync_version matches applies",
          mod4.update_person_from_phone(con4, "sp1", "Samuel", False, sp1_version) is True)
    person_row = con4.execute(
        "SELECT name, is_default_attendee, sync_version FROM people WHERE id='sp1'"
    ).fetchone()
    check("the person edit landed, is_default_attendee stored as 0/1, sync_version advanced once",
          person_row == ("Samuel", 0, sp1_version + 1), person_row)

    print("\n[Build order Phase 6: unresearched_requests/resolve_restaurant_id_by_exact_name/"
          "mark_research_result/mark_research_no_match]")
    pending_requests = mod4.unresearched_requests(con4)
    check("unresearched_requests surfaces the still-pending 'Mystery Diner' request from the "
          "phone-creation section above",
          [r["requested_name"] for r in pending_requests] == ["Mystery Diner"], pending_requests)
    check("...with restaurant_id still None (create_research_request never sets one)",
          pending_requests[0]["restaurant_id"] is None, pending_requests)

    check("resolve_restaurant_id_by_exact_name finds the single exact (normalized) match",
          mod4.resolve_restaurant_id_by_exact_name(con4, "sync place renamed") == "sr1")
    check("...and is case/whitespace-insensitive via the same normalize_name() every other "
          "dedup check here uses",
          mod4.resolve_restaurant_id_by_exact_name(con4, "  SYNC PLACE   RENAMED  ") == "sr1")
    check("a genuinely new name (no local row at all) resolves to None, not guessed",
          mod4.resolve_restaurant_id_by_exact_name(con4, "Nobody's Diner") is None)

    con4.execute("INSERT INTO restaurants (id,name,created_at,updated_at) VALUES "
                  "('twin1','Twin','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
    con4.execute("INSERT INTO restaurants (id,name,created_at,updated_at) VALUES "
                  "('twin2','Twin','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
    con4.commit()
    check("an ambiguous name matching two different local restaurants also resolves to None -- "
          "treated the same as no match, never guessing which one",
          mod4.resolve_restaurant_id_by_exact_name(con4, "Twin") is None)

    check("mark_research_result applies from status='pending' and returns True",
          mod4.mark_research_result(con4, req_id, new_id, "diner", "some citation") is True)
    researched_row = con4.execute(
        "SELECT restaurant_id, proposed_genre, proposed_source_citation, status "
        "FROM restaurant_research_requests WHERE id=?", (req_id,)
    ).fetchone()
    check("...and restaurant_id/proposed_genre/proposed_source_citation/status all land",
          researched_row == (new_id, "diner", "some citation", "researched"), researched_row)
    check("a repeat mark_research_result against the now-'researched' row is refused, not "
          "silently reapplied",
          mod4.mark_research_result(con4, req_id, new_id, "thai", "different citation") is False)
    check("...confirmed: the refused call wrote nothing over the first result",
          con4.execute("SELECT proposed_genre FROM restaurant_research_requests WHERE id=?",
                        (req_id,)).fetchone() == ("diner",))
    check("the now-'researched' request is gone from unresearched_requests' own queue",
          mod4.unresearched_requests(con4) == [], mod4.unresearched_requests(con4))
    check("...and has reached pending_research_requests' operator queue",
          req_id in {r["id"] for r in mod4.pending_research_requests(con4)})

    no_match_req_id = mod4.create_research_request(con4, "Untraceable Place", None)
    check("mark_research_no_match applies from status='pending' and returns True",
          mod4.mark_research_no_match(con4, no_match_req_id, "No web search results found.") is True)
    no_match_row = con4.execute(
        "SELECT proposed_genre, proposed_source_citation, status "
        "FROM restaurant_research_requests WHERE id=?", (no_match_req_id,)
    ).fetchone()
    check("...leaving proposed_genre NULL (never 'researched' with nothing to propose) and "
          "status='no_match'",
          no_match_row == (None, "No web search results found.", "no_match"), no_match_row)
    check("a 'no_match' row never reaches pending_research_requests' operator approve/reject "
          "queue -- there's nothing actionable for a human here",
          no_match_req_id not in {r["id"] for r in mod4.pending_research_requests(con4)})
    check("a repeat mark_research_no_match against the now-'no_match' row is refused",
          mod4.mark_research_no_match(con4, no_match_req_id, "second reason") is False)

    print("\n[discovery_for_location: cache-or-fetch orchestration, network mocked out]")
    fetch_calls = []

    def fake_fetch(genres, latitude, longitude):
        fetch_calls.append((tuple(genres), latitude, longitude))
        return [{"name": "Discovered Place", "osm_type": "node", "osm_id": 900,
                  "latitude": latitude, "longitude": longitude, "genre": "any"}]

    mod4.fetch_overpass_candidates = fake_fetch
    result1 = mod4.discovery_for_location(con4, 41.0, -76.0, "any")
    check("a cache miss calls the real fetch exactly once and returns the result",
          len(fetch_calls) == 1 and len(result1) == 1, (fetch_calls, result1))
    result2 = mod4.discovery_for_location(con4, 41.0, -76.0, "any")
    check("a second call for the same area/genre hits the cache, no second fetch",
          len(fetch_calls) == 1 and len(result2) == 1, fetch_calls)

    con4.close()

    missing_db = Path(tempfile.mkdtemp()) / "does-not-exist.db"
    os.environ["RESTAURANTS_DB"] = str(missing_db)
    mod3 = load()
    try:
        mod3.connect(readonly=True)
        check("readonly open against a missing file raises, rather than silently creating one",
              False, "no exception raised")
    except sqlite3.OperationalError:
        check("readonly open against a missing file raises, rather than silently creating one", True)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
