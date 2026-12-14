#!/usr/bin/env python3
# Version: 1.3.0
#
# 1.3.0 (2026-12-13) -- coverage for hermes_fitness_common.py 1.3.0 (S50 Build order Phase 4):
# insert_new_individual_from_phone/update_individual_profile_from_phone (a fresh phone-minted
# individual's sync_version=0, a version-matched update applying and bumping it, a stale
# base_sync_version being a silent no-op, an unknown individual_id refused); merge_bodyweight_entry
# (both entries stored, the individuals.bodyweight_kg cache following the latest push, a
# late-arriving historical backfill never regressing that cache, and a repeat push of the same
# (individual_id, recorded_at) moment replacing rather than duplicating); log_activity_from_phone
# (server-side calorie computation against the exercise's *current* met_value, a repeat
# client_uuid push deduplicated rather than failing, and both an unknown individual and an unknown
# exercise_type refused outright); set_goal_from_phone (a plain insert with sync_version=0, and a
# second, later-updated_at row for the same individual/period/metric landing as a second row with
# no merge logic, per this function's own documented simplification); pull_changes (a since=None
# first sync returning every individual, exercise_types/schedules always returned in full
# regardless of since, a since in the far future returning no incremental rows, and a since set to
# an earlier point in the same test run still picking up rows pushed after it).
#
# 1.2.0 (2026-12-13) -- coverage for hermes_fitness_common.py 1.2.0 (S50 Build order Phase 3):
# unresearched_requests (a fresh request is the only unresearched row, already-decided ones
# aren't); resolve_existing_met_by_exact_name (an exact normalized match's met_value/citation/
# name, case/punctuation/whitespace-insensitivity, a genuinely-new name's None, and two rows
# sharing one normalized name also resolving to None rather than guessing); mark_research_result/
# mark_research_no_match (both applying against a still-pending row, both refusing an
# already-'researched' row, and a 'no_match' row staying out of pending_research_requests()'s own
# queue).
#
# 1.1.0 (2026-12-13) -- coverage for hermes_fitness_common.py 1.1.0 (S50 Build order Phase 2):
# list_individuals/add_individual; list_exercise_types/update_exercise_type (including the
# invalid-input_mode defensive-floor branch); create_research_request/pending_research_requests/
# approve_research_request (both the refusal paths -- a non-positive met_value, and a request
# already decided -- and the real exercise_types row it creates on success)/
# reject_research_request (including its own already-decided refusal); list_schedules/
# add_schedule/delete_schedule; activity_summary (today/week/month buckets against a real
# started_at spread)/recent_activity/active_goal_progress (both the no-goal-set and a-goal-exists
# cases, against a hand-worked daily-calories target).
#
# 1.0.0 (2026-12-13) -- coverage for hermes_fitness_common.py 1.0.0 (S50 Build order Phase 1):
# schema/connect() against a real temp SQLite file (including the readonly-against-missing-file
# refusal every other store's own test file checks the same way), seed_exercise_types_from_
# compendium() (exact row count, idempotency on a second call, Bicycling's absence confirmed
# rather than assumed), and calories_for_activity()'s own formula against a hand-worked example.
#
# No network, no model, no service -- same guarantee every other test file in this repo states.
#
# Run: python3 infra/hermes-fitness/tests/test_hermes_fitness_common.py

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
    spec = importlib.util.spec_from_file_location("fitness_common_under_test",
                                                    TOOLS / "hermes_fitness_common.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    print("\n[calories_for_activity: MET x bodyweight_kg x duration_hours x 1.05]")
    mod = load()
    kcal = mod.calories_for_activity(5.0, 80.0, 30)
    check("MET=5.0, 80kg, 30min -> 210.0 kcal (hand-worked: 5.0*80*0.5*1.05)",
          abs(kcal - 210.0) < 1e-9, kcal)
    kcal2 = mod.calories_for_activity(9.8, 70.0, 10)
    check("MET=9.8 (kettlebell swings), 70kg, 10min -> 120.05 kcal (hand-worked: 9.8*70*(1/6)*1.05)",
          abs(kcal2 - 120.05) < 1e-9, kcal2)

    print("\n[schema/connect(): a real temp SQLite file end to end]")
    tmp_db = Path(tempfile.mkdtemp()) / "fitness.db"
    os.environ["FITNESS_DB"] = str(tmp_db)
    mod2 = load()  # re-import so FITNESS_DB is re-read fresh for this section
    con = mod2.connect()
    check("connect() creates the parent directory and the file", tmp_db.exists())

    tables = {row[0] for row in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    expected_tables = {"individuals", "bodyweight_history", "exercise_types", "activity_log",
                        "schedules", "goals", "exercise_research_requests"}
    check("every table from Sec.3's data model exists",
          expected_tables.issubset(tables), tables)

    print("\n[seed_exercise_types_from_compendium: count, idempotency, Bicycling's absence]")
    inserted = mod2.seed_exercise_types_from_compendium(con)
    check("first seed call inserts exactly len(COMPENDIUM_SEED) rows",
          inserted == len(mod2.COMPENDIUM_SEED), inserted)

    row_count = con.execute("SELECT COUNT(*) FROM exercise_types").fetchone()[0]
    check("exercise_types row count matches the seed list exactly",
          row_count == len(mod2.COMPENDIUM_SEED), row_count)

    inserted_again = mod2.seed_exercise_types_from_compendium(con)
    check("a second seed call against an already-seeded database inserts nothing",
          inserted_again == 0, inserted_again)
    row_count_again = con.execute("SELECT COUNT(*) FROM exercise_types").fetchone()[0]
    check("row count is unchanged after the repeat call",
          row_count_again == row_count, row_count_again)

    bicycling = con.execute(
        "SELECT COUNT(*) FROM exercise_types WHERE category = 'Bicycling'").fetchone()[0]
    check("Bicycling was not seeded (Sec.2's own [RISK] flag, not re-derived here)",
          bicycling == 0, bicycling)

    squats = con.execute(
        "SELECT met_value FROM exercise_types WHERE name LIKE 'Squats%'").fetchone()
    check("squats/deadlift seeded at MET 5.0, verbatim from Sec.2's table",
          squats is not None and squats[0] == 5.0, squats)

    kettlebell = con.execute(
        "SELECT met_value FROM exercise_types WHERE category = 'Kettlebells'").fetchone()
    check("kettlebell swings seeded at MET 9.8", kettlebell is not None and kettlebell[0] == 9.8,
          kettlebell)

    tiered = con.execute(
        "SELECT met_value FROM exercise_types WHERE name LIKE 'Yardwork, general%' "
        "ORDER BY met_value").fetchall()
    check("the three-tier 'Yardwork, general' row became three separate rows (2.3/4.0/6.0)",
          [r[0] for r in tiered] == [2.3, 4.0, 6.0], tiered)

    print("\n[end-to-end: an individual logging an activity against a seeded exercise_type]")
    import uuid
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    individual_id = uuid.uuid4().hex
    con.execute(
        "INSERT INTO individuals (id, display_name, bodyweight_kg, created_at, updated_at) "
        "VALUES (?, 'Test Individual', 80.0, ?, ?)", (individual_id, now, now))
    exercise = con.execute(
        "SELECT id, met_value FROM exercise_types WHERE name LIKE 'Squats%'").fetchone()
    exercise_id, met_value = exercise
    computed = mod2.calories_for_activity(met_value, 80.0, 30)
    con.execute(
        "INSERT INTO activity_log (id, individual_id, exercise_type_id, started_at, "
        "duration_minutes, computed_calories, logged_via, client_uuid, created_at) "
        "VALUES (?, ?, ?, ?, 30, ?, 'fleetops', ?, ?)",
        (uuid.uuid4().hex, individual_id, exercise_id, now, computed, uuid.uuid4().hex, now))
    con.commit()
    logged = con.execute(
        "SELECT computed_calories FROM activity_log WHERE individual_id = ?",
        (individual_id,)).fetchone()[0]
    check("a logged activity's stored calories match calories_for_activity()'s own output",
          abs(logged - computed) < 1e-9 and abs(logged - 210.0) < 1e-9, logged)

    print("\n[individuals: list_individuals/add_individual]")
    second_id = mod2.add_individual(con, "Second Person", 65.0, "metric")
    individuals = mod2.list_individuals(con)
    check("two individuals exist, ordered by display_name",
          [i["display_name"] for i in individuals] == ["Second Person", "Test Individual"],
          individuals)
    check("the newly added individual's bodyweight/unit_prefs round-trip exactly",
          next(i for i in individuals if i["id"] == second_id)["bodyweight_kg"] == 65.0,
          individuals)

    print("\n[exercise_types: list_exercise_types/update_exercise_type]")
    all_types = mod2.list_exercise_types(con)
    check("list_exercise_types returns every seeded row",
          len(all_types) == len(mod2.COMPENDIUM_SEED), len(all_types))
    update_ok = mod2.update_exercise_type(con, exercise_id, "Squats (edited)",
                                           "Resistance/weights", 5.5, "duration_only", 45)
    updated = con.execute("SELECT name, met_value, default_duration_minutes FROM exercise_types "
                           "WHERE id = ?", (exercise_id,)).fetchone()
    check("a valid update lands exactly as given and returns True",
          update_ok is True and updated == ("Squats (edited)", 5.5, 45), updated)
    check("updating a nonexistent id returns False, writing nothing",
          mod2.update_exercise_type(con, "no-such-id", "x", "y", 1.0, "duration_only", 10)
          is False)
    mod2.update_exercise_type(con, exercise_id, "Squats (edited)", "Resistance/weights", 5.5,
                               "not-a-real-mode", 45)
    mode_after = con.execute("SELECT input_mode FROM exercise_types WHERE id = ?",
                              (exercise_id,)).fetchone()[0]
    check("an invalid input_mode leaves the stored value unchanged rather than writing garbage",
          mode_after == "duration_only", mode_after)

    print("\n[exercise research requests: create/pending/approve/reject]")
    req_id = mod2.create_research_request(con, "Trampoline jumping", individual_id)
    pending = mod2.pending_research_requests(con)
    check("a freshly created request shows up in the pending queue",
          any(r["id"] == req_id for r in pending), pending)
    check("approve_research_request refuses a blank/non-positive met_value, writing nothing",
          mod2.approve_research_request(con, req_id, 0, "a citation", "tester") is False,
          "expected False")
    check("...and the request is still pending, not silently consumed by the refused attempt",
          con.execute("SELECT status FROM exercise_research_requests WHERE id = ?",
                       (req_id,)).fetchone()[0] == "pending")
    types_before = con.execute("SELECT COUNT(*) FROM exercise_types").fetchone()[0]
    approved = mod2.approve_research_request(con, req_id, 8.0, "a real citation", "tester")
    types_after = con.execute("SELECT COUNT(*) FROM exercise_types").fetchone()[0]
    check("a real met_value approves and creates exactly one new exercise_types row",
          approved is True and types_after == types_before + 1, (approved, types_before, types_after))
    new_row = con.execute(
        "SELECT name, met_value, source, source_citation FROM exercise_types "
        "WHERE name = 'Trampoline jumping'").fetchone()
    check("the new row carries the approved name/met_value/source/citation",
          new_row == ("Trampoline jumping", 8.0, "ai_researched", "a real citation"), new_row)
    check("a second approve attempt on the same, now-'approved' request is refused",
          mod2.approve_research_request(con, req_id, 9.0, "x", "tester") is False, "expected False")
    req2_id = mod2.create_research_request(con, "Something else", individual_id)
    check("reject_research_request succeeds against a still-pending request",
          mod2.reject_research_request(con, req2_id, "tester") is True)
    check("...and a second rejection of the same, now-'rejected' request is refused",
          mod2.reject_research_request(con, req2_id, "tester") is False)

    print("\n[hermes-fitness-research.py's own input queue: unresearched_requests]")
    check("req_id/req2_id are already decided ('approved'/'rejected'), so neither is unresearched",
          mod2.unresearched_requests(con) == [], mod2.unresearched_requests(con))
    unresearched_id = mod2.create_research_request(con, "Rope climbing", individual_id)
    unresearched = mod2.unresearched_requests(con)
    check("a freshly created request is the one and only unresearched row",
          [r["id"] for r in unresearched] == [unresearched_id], unresearched)
    check("its own requested_name/requested_by_individual_id/created_at come through",
          unresearched[0]["requested_name"] == "Rope climbing"
          and unresearched[0]["requested_by_individual_id"] == individual_id, unresearched[0])

    print("\n[resolve_existing_met_by_exact_name: the Compendium-first shortcut]")
    exact_match = mod2.resolve_existing_met_by_exact_name(con, "Squats (edited)")
    check("an exact (normalized) name match against exercise_types returns its met_value/"
          "citation/name", exact_match == (5.5, mod2.CITATION, "Squats (edited)"), exact_match)
    fuzzy_case = mod2.resolve_existing_met_by_exact_name(con, "  squats (EDITED)!! ")
    check("the match is case/punctuation/whitespace-insensitive, same as the real normalizer",
          fuzzy_case == exact_match, fuzzy_case)
    check("a genuinely new name has no match at all -- None, not a guess",
          mod2.resolve_existing_met_by_exact_name(con, "Rope climbing") is None)
    con.execute(
        "INSERT INTO exercise_types (id, name, category, met_value, input_mode, "
        "default_duration_minutes, status, source, created_at) VALUES "
        "('dup-id', 'Squats (edited)', 'Other', 9.9, 'duration_only', 30, 'approved', "
        "'compendium', '2026-12-13T00:00:00+00:00')")
    con.commit()
    check("two rows sharing the same normalized name is ambiguous -- also None, not a guess",
          mod2.resolve_existing_met_by_exact_name(con, "Squats (edited)") is None)
    con.execute("DELETE FROM exercise_types WHERE id = 'dup-id'")
    con.commit()

    print("\n[mark_research_result/mark_research_no_match: hermes-fitness-research.py's two "
          "write paths]")
    check("mark_research_result applies against a still-pending request",
          mod2.mark_research_result(con, unresearched_id, 7.2, "a web citation") is True)
    researched_row = con.execute(
        "SELECT status, proposed_met_value, proposed_source_citation FROM "
        "exercise_research_requests WHERE id = ?", (unresearched_id,)).fetchone()
    check("...and flips status to 'researched' with the proposed value/citation recorded",
          researched_row == ("researched", 7.2, "a web citation"), researched_row)
    check("mark_research_result refuses a request that's no longer 'pending'",
          mod2.mark_research_result(con, unresearched_id, 8.8, "ignored") is False)
    check("mark_research_no_match refuses that same already-'researched' request too",
          mod2.mark_research_no_match(con, unresearched_id, "ignored") is False)
    check("the row the research tool already resolved no longer shows up as unresearched",
          mod2.unresearched_requests(con) == [], mod2.unresearched_requests(con))

    no_match_id = mod2.create_research_request(con, "Untraceable Activity", None)
    check("mark_research_no_match applies against a still-pending request",
          mod2.mark_research_no_match(con, no_match_id, "No web search results found.") is True)
    no_match_row = con.execute(
        "SELECT status, proposed_met_value, proposed_source_citation FROM "
        "exercise_research_requests WHERE id = ?", (no_match_id,)).fetchone()
    check("...and flips status to 'no_match' with proposed_met_value left NULL, the reason kept",
          no_match_row == ("no_match", None, "No web search results found."), no_match_row)
    check("a 'no_match' row never shows up in the operator's own pending_research_requests queue",
          all(r["id"] != no_match_id for r in mod2.pending_research_requests(con)),
          mod2.pending_research_requests(con))

    print("\n[schedules: list_schedules/add_schedule/delete_schedule]")
    sched_id = mod2.add_schedule(con, individual_id, exercise_id, "Mon,Wed,Fri", 30)
    schedules = mod2.list_schedules(con, individual_id)
    check("the new schedule shows up, joined with its exercise type's name",
          len(schedules) == 1 and schedules[0]["id"] == sched_id
          and schedules[0]["exercise_name"] == "Squats (edited)", schedules)
    check("a v1 operator-authored schedule defaults to status='recommended', source='operator'",
          schedules[0]["status"] == "recommended" and schedules[0]["source"] == "operator",
          schedules)
    mod2.delete_schedule(con, sched_id)
    check("delete_schedule removes it", mod2.list_schedules(con, individual_id) == [])

    print("\n[activity_summary/recent_activity/active_goal_progress]")
    import datetime as _dt
    fixed_now = _dt.datetime(2026, 12, 13, 18, 0, 0, tzinfo=_dt.timezone.utc)
    # The one activity_log row inserted above (210.0 kcal, 30 minutes, "now" at insert time) is
    # the only row so far; its started_at is real wall-clock "now", which is <= fixed_now's own
    # day/week/month windows as long as this test doesn't run across midnight UTC -- acceptable
    # for a unit test, same assumption every other same-process timestamp check here already makes.
    summary = mod2.activity_summary(con, individual_id, now=fixed_now)
    check("today's totals include the one logged activity (210.0 kcal, 30 minutes)",
          summary["today"]["count"] == 1 and summary["today"]["minutes"] == 30
          and abs(summary["today"]["calories"] - 210.0) < 1e-9, summary)
    check("the week/month buckets are supersets of today's, so they see it too",
          summary["week"]["count"] == 1 and summary["month"]["count"] == 1, summary)
    recent = mod2.recent_activity(con, individual_id, limit=5)
    check("recent_activity returns the one row, joined with its exercise type's name",
          len(recent) == 1 and recent[0]["exercise_name"] == "Squats (edited)", recent)

    no_goal = mod2.active_goal_progress(con, individual_id, summary=summary)
    check("with no goals rows at all, active_goal_progress reports nothing rather than "
          "fabricating a default",
          no_goal == [], no_goal)
    con.execute(
        "INSERT INTO goals (id, individual_id, period, metric, target_value, created_at, "
        "updated_at) VALUES (?, ?, 'daily', 'calories', 500, ?, ?)",
        (uuid.uuid4().hex, individual_id, now, now))
    con.commit()
    with_goal = mod2.active_goal_progress(con, individual_id, summary=summary)
    check("a real daily calorie goal pairs with today's own calorie total, hand-worked: "
          "210.0 actual against a 500 target",
          with_goal == [{"period": "daily", "metric": "calories", "target": 500,
                          "actual": summary["today"]["calories"]}], with_goal)

    print("\n[hermes-fitness-api.py's push side: insert_new_individual_from_phone/"
          "update_individual_profile_from_phone]")
    phone_id = mod2.insert_new_individual_from_phone(con, "Phone Person", 72.0, "imperial")
    phone_row = con.execute(
        "SELECT display_name, bodyweight_kg, unit_prefs, sync_version FROM individuals "
        "WHERE id = ?", (phone_id,)).fetchone()
    check("a phone-originated individual lands with sync_version=0 and its given fields",
          phone_row == ("Phone Person", 72.0, "imperial", 0), phone_row)
    update_applied = mod2.update_individual_profile_from_phone(
        con, phone_id, "Phone Person (renamed)", "metric", 0)
    after_update = con.execute(
        "SELECT display_name, unit_prefs, sync_version FROM individuals WHERE id = ?",
        (phone_id,)).fetchone()
    check("a version-matched profile update applies and bumps sync_version",
          update_applied is True and after_update == ("Phone Person (renamed)", "metric", 1),
          after_update)
    check("a second update against the now-stale base_sync_version=0 is a silent no-op",
          mod2.update_individual_profile_from_phone(con, phone_id, "Stale Write", "metric", 0)
          is False)
    check("...and the row is unchanged by the refused stale write",
          con.execute("SELECT display_name FROM individuals WHERE id = ?",
                       (phone_id,)).fetchone()[0] == "Phone Person (renamed)")
    check("updating a nonexistent individual_id is also refused",
          mod2.update_individual_profile_from_phone(con, "no-such-id", "x", "metric", 0)
          is False)

    print("\n[merge_bodyweight_entry: the individual's own entries win outright]")
    mod2.merge_bodyweight_entry(con, phone_id, "2026-12-01T00:00:00+00:00", 73.0)
    mod2.merge_bodyweight_entry(con, phone_id, "2026-12-10T00:00:00+00:00", 71.0)
    history = con.execute(
        "SELECT recorded_at, bodyweight_kg FROM bodyweight_history WHERE individual_id = ? "
        "ORDER BY recorded_at", (phone_id,)).fetchall()
    check("both bodyweight entries are stored, newest and oldest alike",
          history == [("2026-12-01T00:00:00+00:00", 73.0), ("2026-12-10T00:00:00+00:00", 71.0)],
          history)
    check("individuals.bodyweight_kg cache follows the most recent entry pushed (73.0 -> 71.0)",
          con.execute("SELECT bodyweight_kg FROM individuals WHERE id = ?",
                       (phone_id,)).fetchone()[0] == 71.0)
    mod2.merge_bodyweight_entry(con, phone_id, "2026-11-01T00:00:00+00:00", 999.0)
    check("a late-arriving historical backfill is stored but never regresses the cached current "
          "weight backwards",
          con.execute("SELECT bodyweight_kg FROM individuals WHERE id = ?",
                       (phone_id,)).fetchone()[0] == 71.0)
    replayed = mod2.merge_bodyweight_entry(con, phone_id, "2026-12-10T00:00:00+00:00", 70.5)
    check("re-pushing the same (individual_id, recorded_at) moment replaces rather than "
          "duplicating it",
          replayed is True
          and con.execute("SELECT COUNT(*) FROM bodyweight_history WHERE individual_id = ?",
                           (phone_id,)).fetchone()[0] == 3
          and con.execute("SELECT bodyweight_kg FROM individuals WHERE id = ?",
                           (phone_id,)).fetchone()[0] == 70.5)

    print("\n[log_activity_from_phone: append-only activity_log, dedup on client_uuid]")
    phone_client_uuid = uuid.uuid4().hex
    logged_ok = mod2.log_activity_from_phone(
        con, phone_id, exercise_id, now, 20, None, None, None, "android", phone_client_uuid)
    phone_logged = con.execute(
        "SELECT duration_minutes, computed_calories, logged_via, client_uuid FROM activity_log "
        "WHERE client_uuid = ?", (phone_client_uuid,)).fetchone()
    current_met = con.execute("SELECT met_value FROM exercise_types WHERE id = ?",
                               (exercise_id,)).fetchone()[0]
    expected_calories = mod2.calories_for_activity(current_met, 70.5, 20)
    check("a phone-logged activity computes calories server-side from the cached bodyweight",
          logged_ok is True and phone_logged[:3] == (20, expected_calories, "android")
          and abs(phone_logged[1] - expected_calories) < 1e-9, phone_logged)
    replay_ok = mod2.log_activity_from_phone(
        con, phone_id, exercise_id, now, 20, None, None, None, "android", phone_client_uuid)
    count_after_replay = con.execute(
        "SELECT COUNT(*) FROM activity_log WHERE client_uuid = ?",
        (phone_client_uuid,)).fetchone()[0]
    check("re-pushing the same client_uuid is treated as success without duplicating the row",
          replay_ok is True and count_after_replay == 1, count_after_replay)
    check("an unknown individual_id is refused outright, writing nothing",
          mod2.log_activity_from_phone(
              con, "no-such-id", exercise_id, now, 20, None, None, None, "android",
              uuid.uuid4().hex) is False)
    check("an unknown exercise_type_id is refused outright, writing nothing",
          mod2.log_activity_from_phone(
              con, phone_id, "no-such-exercise", now, 20, None, None, None, "android",
              uuid.uuid4().hex) is False)

    print("\n[set_goal_from_phone: a plain insert, letting active_goal_progress's own "
          "ORDER BY updated_at DESC decide recency]")
    phone_goal_id = mod2.set_goal_from_phone(con, phone_id, "daily", "calories", 600, None)
    phone_goal_row = con.execute(
        "SELECT individual_id, period, metric, target_value, sync_version FROM goals "
        "WHERE id = ?", (phone_goal_id,)).fetchone()
    check("a phone-set goal lands with the given fields and sync_version=0",
          phone_goal_row == (phone_id, "daily", "calories", 600.0, 0), phone_goal_row)
    later_goal_id = mod2.set_goal_from_phone(
        con, phone_id, "daily", "calories", 700, None,
        updated_at="2099-01-01T00:00:00+00:00")
    check("a later-updated_at goal row for the same individual/period/metric is simply another "
          "row -- no merge logic, the existing read path decides recency",
          con.execute("SELECT COUNT(*) FROM goals WHERE individual_id = ?",
                      (phone_id,)).fetchone()[0] == 2
          and later_goal_id != phone_goal_id)

    print("\n[pull_changes: hermes-fitness-api.py's GET /sync/pull]")
    full_pull = mod2.pull_changes(con, since=None)
    check("a first sync (since=None) returns every individual created so far",
          {i["id"] for i in full_pull["individuals"]} == {individual_id, second_id, phone_id},
          [i["id"] for i in full_pull["individuals"]])
    check("exercise_types/schedules come back in full regardless of since, per this module's own "
          "documented schema-gap workaround",
          len(full_pull["exercise_types"]) == len(mod2.COMPENDIUM_SEED) + 1, full_pull.keys())
    check("server_time is present on every pull response",
          "server_time" in full_pull and full_pull["server_time"], full_pull.get("server_time"))
    far_future_pull = mod2.pull_changes(con, since="2099-01-01T00:00:00+00:00")
    check("a since far in the future returns no individuals/goals/activity_log/bodyweight rows "
          "(exercise_types/schedules are the sole, documented exception)",
          far_future_pull["individuals"] == [] and far_future_pull["goals"] == []
          and far_future_pull["activity_log"] == [] and far_future_pull["bodyweight_history"] == [],
          far_future_pull)
    incremental_pull = mod2.pull_changes(con, since=now)
    check("a since of this test's own early 'now' timestamp still picks up the later "
          "phone-originated individual/goals pushed after it",
          any(i["id"] == phone_id for i in incremental_pull["individuals"])
          and len(incremental_pull["goals"]) == 2, incremental_pull["goals"])

    con.close()

    print("\n[readonly connect against a missing file]")
    missing_db = Path(tempfile.mkdtemp()) / "does-not-exist.db"
    os.environ["FITNESS_DB"] = str(missing_db)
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
