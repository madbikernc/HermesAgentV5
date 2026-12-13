#!/usr/bin/env python3
# Version: 1.0.0
#
# 1.0.0 (2026-12-13) -- S50 Build order Phase 1: schema (individuals, bodyweight_history,
# exercise_types, activity_log, schedules, goals, exercise_research_requests), connect(), and
# seed_exercise_types_from_compendium() -- the same schema+business-logic/rendering-elsewhere
# split hermes_finance_common.py/hermes_restaurants_common.py already use. Seeds every MET row
# FITNESS_TRACKER_DESIGN.md Sec.2 confirmed against the 2024 Adult Compendium of Physical
# Activities, deliberately excluding Bicycling (Sec.2's own [RISK] flag -- the extraction
# couldn't re-pair that category's MET values to their descriptions, not re-derived here).
# A few source rows give a range rather than one MET value for a single named effort level
# (e.g. "Shoveling snow, by hand, moderate: 5.3-6.0"); seeded as that range's midpoint rather
# than silently narrowed to one end. The one row naming three distinct effort tiers under one
# activity ("Yardwork, general, light/moderate/vigorous: 2.3/4.0/6.0") is seeded as three
# separate rows, one per tier, rather than inventing the JSON effort-tier column the design doc
# itself only floated as an option, never decided. calories_for_activity() is this module's one
# calculation path per Sec.2's own [DECIDED] call ("use the MET table... Sec.3's
# hermes_fitness_common.py owns it") -- not duplicated in either UI file.
#
# No network, no model, no service.

import datetime
import os
import sqlite3
import urllib.parse
import uuid
from pathlib import Path

# A new, dedicated SQLite store, isolated per feature -- FITNESS_TRACKER_DESIGN.md Sec.3 -- same
# pattern as finance.db/restaurants.db/market.db. Kept out of git purely by location (never
# under the repo's working tree).
FITNESS_DB = Path(os.environ.get("FITNESS_DB", "/mnt/hermes-data/fitness/fitness.db"))

CITATION = ("2024 Adult Compendium of Physical Activities (Herrmann et al./Ainsworth et al., "
            "Journal of Sport and Health Science, Jan 2024), pacompendium.com")

# `individuals`/`goals` carry sync_version/updated_at (design doc Sec.3/Sec.6a) because they're
# the two tables with a genuine two-sided write conflict to detect once the Android client syncs.
# `exercise_types`/`schedules` are fleet-only (no phone edit path exists for either); `activity_log`
# merges by union on client_uuid; `bodyweight_history` merges by union on (individual_id,
# recorded_at); `exercise_research_requests` is phone-creates/fleet-transitions. None of those five
# need the columns.
SCHEMA = """
CREATE TABLE IF NOT EXISTS individuals (
    id             TEXT NOT NULL PRIMARY KEY,
    display_name   TEXT NOT NULL,
    bodyweight_kg  REAL,
    unit_prefs     TEXT NOT NULL DEFAULT 'metric',
    created_at     TEXT NOT NULL,
    sync_version   INTEGER NOT NULL DEFAULT 0,
    updated_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bodyweight_history (
    individual_id  TEXT NOT NULL,
    recorded_at    TEXT NOT NULL,
    bodyweight_kg  REAL NOT NULL,
    PRIMARY KEY (individual_id, recorded_at),
    FOREIGN KEY (individual_id) REFERENCES individuals(id)
);
CREATE TABLE IF NOT EXISTS exercise_types (
    id                        TEXT NOT NULL PRIMARY KEY,
    name                      TEXT NOT NULL,
    category                  TEXT NOT NULL,
    met_value                 REAL NOT NULL,
    input_mode                TEXT NOT NULL DEFAULT 'duration_only',
    default_duration_minutes  INTEGER NOT NULL DEFAULT 30,
    status                    TEXT NOT NULL DEFAULT 'approved',
    source                    TEXT NOT NULL DEFAULT 'compendium',
    source_citation           TEXT,
    created_at                TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_exercise_types_category ON exercise_types(category);
CREATE TABLE IF NOT EXISTS activity_log (
    id                 TEXT NOT NULL PRIMARY KEY,
    individual_id      TEXT NOT NULL,
    exercise_type_id   TEXT NOT NULL,
    started_at         TEXT NOT NULL,
    duration_minutes   REAL NOT NULL,
    distance           REAL,
    reps               INTEGER,
    watts              REAL,
    computed_calories  REAL NOT NULL,
    calc_method        TEXT NOT NULL DEFAULT 'met',
    logged_via         TEXT NOT NULL,
    client_uuid        TEXT NOT NULL UNIQUE,
    created_at         TEXT NOT NULL,
    FOREIGN KEY (individual_id) REFERENCES individuals(id),
    FOREIGN KEY (exercise_type_id) REFERENCES exercise_types(id)
);
CREATE INDEX IF NOT EXISTS idx_activity_log_individual ON activity_log(individual_id, started_at);
CREATE TABLE IF NOT EXISTS schedules (
    id                       TEXT NOT NULL PRIMARY KEY,
    individual_id            TEXT NOT NULL,
    exercise_type_id         TEXT NOT NULL,
    recurrence               TEXT NOT NULL,
    target_duration_minutes  INTEGER,
    status                   TEXT NOT NULL DEFAULT 'recommended',
    source                   TEXT NOT NULL DEFAULT 'operator',
    created_at               TEXT NOT NULL,
    FOREIGN KEY (individual_id) REFERENCES individuals(id),
    FOREIGN KEY (exercise_type_id) REFERENCES exercise_types(id)
);
CREATE TABLE IF NOT EXISTS goals (
    id             TEXT NOT NULL PRIMARY KEY,
    individual_id  TEXT NOT NULL,
    period         TEXT NOT NULL,
    metric         TEXT NOT NULL,
    target_value   REAL NOT NULL,
    for_date       TEXT,
    created_at     TEXT NOT NULL,
    sync_version   INTEGER NOT NULL DEFAULT 0,
    updated_at     TEXT NOT NULL,
    FOREIGN KEY (individual_id) REFERENCES individuals(id)
);
CREATE TABLE IF NOT EXISTS exercise_research_requests (
    id                          TEXT NOT NULL PRIMARY KEY,
    requested_name              TEXT NOT NULL,
    requested_by_individual_id  TEXT,
    status                      TEXT NOT NULL DEFAULT 'pending',
    proposed_met_value          REAL,
    proposed_source_citation    TEXT,
    reviewed_by                 TEXT,
    reviewed_at                 TEXT,
    created_at                  TEXT NOT NULL,
    FOREIGN KEY (requested_by_individual_id) REFERENCES individuals(id)
);
"""


def connect(readonly=False):
    """Writer: mkdir the parent + idempotent CREATE TABLE IF NOT EXISTS + busy_timeout, the same
    shape hermes_finance_common.py's/hermes_restaurants_common.py's own connect() uses. Reader:
    opens `mode=ro` by URI -- a bug in a read path cannot write to a store it has no business
    writing to, and a missing file raises instead of silently creating an empty one."""
    if readonly:
        return sqlite3.connect(f"file:{urllib.parse.quote(str(FITNESS_DB))}?mode=ro", uri=True,
                                timeout=15)
    FITNESS_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(FITNESS_DB)
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    con.commit()
    return con


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def calories_for_activity(met_value, bodyweight_kg, duration_minutes):
    """kcal = MET x bodyweight_kg x duration_hours x 1.05 (FITNESS_TRACKER_DESIGN.md Sec.2)."""
    return met_value * bodyweight_kg * (duration_minutes / 60.0) * 1.05


# ---------------------------------------------------------------------------
# Compendium seed data -- Sec.2's MET table, Bicycling excluded (Sec.2's own [RISK]).
# (category, name, met_value)
# ---------------------------------------------------------------------------
COMPENDIUM_SEED = [
    ("Walking", "<2.0 mph, strolling, very slow", 2.3),
    ("Walking", "2.0-2.4 mph, slow pace", 2.8),
    ("Walking", "2.5 mph, firm/level", 3.0),
    ("Walking", "2.8-3.4 mph, moderate pace", 3.8),
    ("Walking", "3.5-3.9 mph, brisk, for exercise", 4.8),
    ("Walking", "4.0-4.4 mph, very brisk", 5.5),
    ("Walking", "4.5-4.9 mph, very, very brisk", 7.0),
    ("Walking", "5.0-5.5 mph", 8.5),
    ("Walking", "Walking the dog", 3.0),
    ("Walking", "Race walking", 6.5),
    ("Walking", "Hiking, cross country", 6.0),
    ("Walking", "Nordic walking (ski poles), 2.5-3.5 mph", 4.3),
    ("Walking", "Nordic walking, 4.5-5.0 mph, fast", 8.5),
    ("Resistance/weights", "Multiple exercises, 8-15 reps, varied resistance", 3.5),
    ("Resistance/weights", "Free weight/nautilus/universal, powerlifting/bodybuilding, vigorous", 6.0),
    ("Resistance/weights", "Squats, deadlift, slow or explosive effort", 5.0),
    ("Resistance/weights", "Circuit, reciprocal supersets, peripheral heart-action training", 5.8),
    ("Resistance/weights", "Bodyweight (squat, lunge, push-up, crunch), general", 3.0),
    ("Resistance/weights", "Bodyweight (squat, lunge, push-up, crunch), high intensity", 6.5),
    ("Resistance/weights", "Calisthenics (push-up/sit-up/pull-up/lunge), moderate", 3.8),
    ("Resistance/weights", "Calisthenics (jumping-jacks/burpees/battling ropes), vigorous", 7.5),
    ("Resistance/weights", "Calisthenics (curl-ups/crunches/plank), light", 2.8),
    ("Resistance/weights", "Circuit training, light effort", 3.5),
    ("Resistance/weights", "Circuit training, moderate effort", 5.0),
    ("Resistance/weights", "Circuit training, bodyweight exercises", 6.0),
    ("Resistance/weights", "Circuit training incl. kettlebells, some aerobic, minimal rest, vigorous", 7.5),
    ("Kettlebells", "Kettlebell swings", 9.8),
    ("Rowing", "Stationary ergometer, <100 W, moderate effort", 5.0),
    ("Rowing", "Stationary ergometer, general, vigorous effort", 7.3),
    ("Rowing", "Stationary, 100-149 W, vigorous", 7.5),
    ("Rowing", "Stationary, 150-199 W, vigorous", 11.0),
    ("Rowing", "Stationary, >=200 W, very vigorous", 14.0),
    ("Rowing", "On water, competition (crew/sculling)", 12.0),
    ("Rowing", "Single scull, ergometer on slides, racing (>=32 strokes/min, >10 mph)", 15.5),
    ("Yard work", "Mowing, riding mower", 2.5),
    ("Yard work", "Mowing, walk, power mower, light/moderate", 4.5),
    ("Yard work", "Mowing, walk, power mower, moderate/vigorous", 5.0),
    ("Yard work", "Mowing, general walking, moderate", 5.5),
    ("Yard work", "Mowing, hand mower, vigorous", 6.0),
    ("Yard work", "Raking lawn/leaves, moderate", 4.0),
    ("Yard work", "Gardening, general (light)", 2.0),
    ("Yard work", "Gardening, general, moderate effort", 3.8),
    ("Yard work", "Weeding/cultivating, light-moderate", 3.8),
    ("Yard work", "Weeding/cultivating, moderate", 4.5),
    ("Yard work", "Weeding with hoe, moderate-vigorous", 5.0),
    ("Yard work", "Digging/spading/filling garden, light-moderate", 3.5),
    ("Yard work", "Digging/spading, moderate", 5.0),
    ("Yard work", "Digging/spading, vigorous", 7.3),
    ("Yard work", "Trimming shrubs/trees, manual cutter", 3.8),
    ("Yard work", "Trimming shrubs/trees, power cutter", 3.3),
    ("Yard work", "Chopping wood, splitting logs, moderate", 4.5),
    ("Yard work", "Chopping wood, vigorous", 6.5),
    ("Yard work", "Shoveling snow, by hand, moderate", 5.65),       # midpoint of 5.3-6.0
    ("Yard work", "Shoveling snow, by hand, vigorous", 7.5),
    ("Yard work", "Pushing wheelbarrow/garden cart, general", 4.8),
    ("Yard work", "Pushing heavy wheelbarrow, up to 150 kg", 6.0),
    ("Yard work", "Yardwork, general, light", 2.3),
    ("Yard work", "Yardwork, general, moderate", 4.0),
    ("Yard work", "Yardwork, general, vigorous", 6.0),
    ("Running", "Jogging, self-selected pace", 7.5),
    ("Running", "6 mph (10 min/mile)", 9.55),                      # midpoint of 9.3-9.8
    ("Running", "7.5-8 mph (7.5-8 min/mile)", 11.9),               # midpoint of 11.8-12.0
]


def seed_exercise_types_from_compendium(con):
    """Idempotent: inserts each Sec.2 row once, matched on (name, category); a repeat call
    against an already-seeded database inserts nothing further. Returns the number inserted."""
    now = _now_iso()
    inserted = 0
    for category, name, met_value in COMPENDIUM_SEED:
        existing = con.execute(
            "SELECT id FROM exercise_types WHERE name = ? AND category = ?", (name, category)
        ).fetchone()
        if existing:
            continue
        con.execute(
            "INSERT INTO exercise_types (id, name, category, met_value, input_mode, "
            "default_duration_minutes, status, source, source_citation, created_at) "
            "VALUES (?, ?, ?, ?, 'duration_only', 30, 'approved', 'compendium', ?, ?)",
            (uuid.uuid4().hex, name, category, met_value, CITATION, now),
        )
        inserted += 1
    con.commit()
    return inserted
