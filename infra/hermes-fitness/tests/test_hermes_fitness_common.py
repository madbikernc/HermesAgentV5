#!/usr/bin/env python3
# Version: 1.0.0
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
