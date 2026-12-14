#!/usr/bin/env python3
# Version: 1.3.0
#
# 1.3.0 (2026-12-13) -- S50 Build order Phase 4: the read/write surface hermes-fitness-api.py
# needs. pull_changes() mirrors hermes_restaurants_common.py's own function of the same name --
# individuals/goals/bodyweight_history/activity_log filtered by their own timestamp column
# against `since`; exercise_types/schedules returned in FULL every time instead, since neither
# table's Phase 1 schema has an updated_at column to filter on, and both are small/bounded
# (62 seeded rows, a handful of schedules per household) so sending the whole table every pull
# is cheap -- sidesteps a real latent gap rather than adding a migration neither table otherwise
# needs: filtering exercise_types by created_at would silently hide an existing row's own edit
# (FleetopsUI's exercises_bulk never touches that column) from every client's next incremental
# pull. exercise_research_requests is deliberately not pulled at all, phone-authored/write-only
# in v1, the identical asymmetry restaurant_research_requests already has. Five push-side writes:
# insert_new_individual_from_phone()/update_individual_profile_from_phone() mirror
# hermes_restaurants_common.py's insert_new_person_from_phone()/update_person_from_phone()
# (the same version-gated edit shape, Sec.6a's recency-first/phone-fallback rule for
# display_name/unit_prefs) -- bodyweight_kg is deliberately excluded from the profile-edit path,
# since that field has its own, different conflict rule. merge_bodyweight_entry() is that
# different rule's own writer: Sec.6a's "the individual's own entries win outright, no recency
# check" bucket -- INSERT OR REPLACE on the table's existing (individual_id, recorded_at)
# primary key, no version comparison at all, since there's only one legitimate writer.
# log_activity_from_phone() computes calories server-side via calories_for_activity() (Sec.2's
# own one-calculation-path rule), refusing rather than guessing when the individual's cached
# bodyweight or the exercise_type is unknown; dedups on activity_log's own client_uuid UNIQUE
# constraint, same shape merge_pick_log_entry() uses for pick_log. set_goal_from_phone() is
# simpler than Sec.6a's own "recency decides, fleet wins only a literal tie" rule sounds: goals
# has no single mutable row to version-gate at all (active_goal_progress() already reads
# `ORDER BY updated_at DESC LIMIT 1`), so a plain new row lets that existing read path decide
# recency with no merge code needed here -- the literal-tie fallback is named as a real, open
# simplification rather than silently resolved, since FleetopsUI has no goal-write path to race
# against yet (Sec.5 point 1's own note).
#
# 1.2.0 (2026-12-13) -- S50 Build order Phase 3: the four functions hermes-fitness-research.py
# needs. unresearched_requests() is that tool's own input queue (status='pending', distinct from
# pending_research_requests() above, which also includes status='researched' for the *operator's*
# approve/reject queue) -- same split hermes_restaurants_common.py's own unresearched_requests()/
# pending_research_requests() already draw. resolve_existing_met_by_exact_name() mirrors
# hermes_restaurants_common.py's resolve_restaurant_id_by_exact_name(): a deliberately
# conservative, exact-normalized-name-only match against exercise_types, letting the research
# tool skip a web search/LLM call entirely when the answer's already known (Sec.4's own
# "Compendium table first" step) -- 0 or 2+ matches return None rather than guessing, same
# discipline. mark_research_result()/mark_research_no_match() are that tool's two write paths,
# guarded to WHERE status='pending' so an already-processed or already-decided row can't be
# silently reprocessed -- the same guard shape restaurants' own two functions use. Deliberately
# unchanged: approve_research_request() still always inserts a brand-new exercise_types row and
# still always takes an operator-supplied met_value/source_citation rather than committing a
# proposal verbatim -- Phase 2's own manual-entry path stays exactly as capable as before, with
# the research tool's proposed_met_value/proposed_source_citation now additionally pre-filling
# those same inputs for the operator to accept, edit, or ignore (hermes-fleetops-ui.py 4.11.0).
#
# 1.1.0 (2026-12-13) -- S50 Build order Phase 2: the read/write surface the new FleetopsUI
# /fitness page needs. list_individuals/add_individual back the individual selector -- nothing
# else creates one yet, so this page is the only way the table is ever populated in v1.
# list_exercise_types/update_exercise_type back exercise-type management (name/category/
# met_value/input_mode/default_duration_minutes, validated against INPUT_MODES rather than
# accepted as free text). create_research_request/pending_research_requests/
# approve_research_request/reject_research_request back the "register new exercise type" ask
# (Sec.4) -- deliberately let the operator type a MET value and citation directly on a pending
# row and approve it in the same step, since the automated research tool (Build order Phase 3)
# doesn't exist yet; approve_research_request() refuses a blank/non-positive met_value rather
# than creating a zero-MET exercise_types row, the same "don't guess" discipline
# hermes_restaurants_common.py's approve_research_request() already applies to a missing genre.
# list_schedules/add_schedule/delete_schedule back the planned/recommended-schedule ask (Sec.5
# point 4) -- v1 is operator-authored only, and this is the only surface that can create one.
# activity_summary/recent_activity/active_goal_progress back the activity-summary ask (Sec.5
# point 1); goal-setting itself stays out of this page deliberately (Sec.1's own ask list names
# the Android app, not FleetopsUI, as where a goal gets registered) -- active_goal_progress()
# just reads whatever already exists, which for now is nothing, and reports that honestly rather
# than fabricating a default.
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
import re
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


# ---------------------------------------------------------------------------
# Individuals -- Sec.5 point 5 (the individual selector). Nothing else creates one in v1.
# ---------------------------------------------------------------------------

def list_individuals(con):
    rows = con.execute(
        "SELECT id, display_name, bodyweight_kg, unit_prefs, created_at FROM individuals "
        "ORDER BY display_name").fetchall()
    return [{"id": r[0], "display_name": r[1], "bodyweight_kg": r[2], "unit_prefs": r[3],
             "created_at": r[4]} for r in rows]


def add_individual(con, display_name, bodyweight_kg, unit_prefs):
    individual_id = uuid.uuid4().hex
    now = _now_iso()
    con.execute(
        "INSERT INTO individuals (id, display_name, bodyweight_kg, unit_prefs, created_at, "
        "sync_version, updated_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (individual_id, display_name, bodyweight_kg, unit_prefs, now, now))
    con.commit()
    return individual_id


# ---------------------------------------------------------------------------
# Exercise types -- Sec.5 point 2 (management). INPUT_MODES is the one validated vocabulary;
# everything else here is free text, matching exercise_types' own schema.
# ---------------------------------------------------------------------------

INPUT_MODES = ("duration_only", "duration_distance", "duration_watts", "reps_sets")


def list_exercise_types(con):
    rows = con.execute(
        "SELECT id, name, category, met_value, input_mode, default_duration_minutes, status, "
        "source, source_citation FROM exercise_types ORDER BY category, name").fetchall()
    return [{"id": r[0], "name": r[1], "category": r[2], "met_value": r[3], "input_mode": r[4],
             "default_duration_minutes": r[5], "status": r[6], "source": r[7],
             "source_citation": r[8]} for r in rows]


def update_exercise_type(con, exercise_type_id, name, category, met_value, input_mode,
                          default_duration_minutes):
    """An invalid input_mode (not one of INPUT_MODES) leaves the stored value unchanged rather
    than writing garbage into a column the UI's own <select> should never actually be able to
    produce -- a defensive floor, not the primary validation. Self-commits and returns False if
    exercise_type_id doesn't exist, True otherwise -- same shape
    hermes_restaurants_common.py's update_restaurant_fields() already uses."""
    row = con.execute("SELECT input_mode FROM exercise_types WHERE id = ?",
                       (exercise_type_id,)).fetchone()
    if row is None:
        return False
    if input_mode not in INPUT_MODES:
        input_mode = row[0]
    con.execute(
        "UPDATE exercise_types SET name = ?, category = ?, met_value = ?, input_mode = ?, "
        "default_duration_minutes = ? WHERE id = ?",
        (name, category, met_value, input_mode, default_duration_minutes, exercise_type_id))
    con.commit()
    return True


# ---------------------------------------------------------------------------
# Exercise research requests -- Sec.4/Sec.5 point 3 (register a new exercise type). The automated
# research tool (Build order Phase 3) doesn't exist yet, so approve_research_request() lets the
# operator supply met_value/source_citation directly on a still-'pending' row -- the same single
# approval gate serves both a future tool's proposal and today's manual entry.
# ---------------------------------------------------------------------------

def create_research_request(con, requested_name, requested_by_individual_id):
    request_id = uuid.uuid4().hex
    con.execute(
        "INSERT INTO exercise_research_requests (id, requested_name, requested_by_individual_id, "
        "status, created_at) VALUES (?, ?, ?, 'pending', ?)",
        (request_id, requested_name, requested_by_individual_id, _now_iso()))
    con.commit()
    return request_id


def pending_research_requests(con):
    rows = con.execute(
        "SELECT id, requested_name, requested_by_individual_id, proposed_met_value, "
        "proposed_source_citation, created_at FROM exercise_research_requests "
        "WHERE status IN ('pending', 'researched') ORDER BY created_at").fetchall()
    return [{"id": r[0], "requested_name": r[1], "requested_by_individual_id": r[2],
             "proposed_met_value": r[3], "proposed_source_citation": r[4], "created_at": r[5]}
            for r in rows]


def approve_research_request(con, request_id, met_value, source_citation, reviewed_by):
    """Refuses (returns False, writes nothing) a request that's already been decided, or a
    blank/non-positive met_value -- the same "don't guess" guard
    hermes_restaurants_common.py's approve_research_request() applies to a missing genre, so a
    naive click can't create a zero-MET exercise_types row that would silently wreck every future
    calories_for_activity() call against it."""
    row = con.execute(
        "SELECT requested_name, status FROM exercise_research_requests WHERE id = ?",
        (request_id,)).fetchone()
    if row is None or row[1] not in ("pending", "researched"):
        return False
    if met_value is None or met_value <= 0:
        return False
    requested_name = row[0]
    now = _now_iso()
    con.execute(
        "INSERT INTO exercise_types (id, name, category, met_value, input_mode, "
        "default_duration_minutes, status, source, source_citation, created_at) "
        "VALUES (?, ?, 'Researched', ?, 'duration_only', 30, 'approved', 'ai_researched', ?, ?)",
        (uuid.uuid4().hex, requested_name, met_value, source_citation or None, now))
    con.execute(
        "UPDATE exercise_research_requests SET status = 'approved', proposed_met_value = ?, "
        "proposed_source_citation = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
        (met_value, source_citation or None, reviewed_by, now, request_id))
    con.commit()
    return True


def reject_research_request(con, request_id, reviewed_by):
    row = con.execute("SELECT status FROM exercise_research_requests WHERE id = ?",
                       (request_id,)).fetchone()
    if row is None or row[0] not in ("pending", "researched"):
        return False
    con.execute(
        "UPDATE exercise_research_requests SET status = 'rejected', reviewed_by = ?, "
        "reviewed_at = ? WHERE id = ?", (reviewed_by, _now_iso(), request_id))
    con.commit()
    return True


_APOSTROPHE_RE = re.compile(r"['’`]")


def _normalize_name(name):
    """Lowercase, apostrophes dropped (not fuzzy-matched), everything else non-alphanumeric
    collapsed to single spaces -- deliberately simpler than
    hermes_restaurants_common.py's normalize_name(), which also strips generic business-name
    suffixes ("grill", "bistro") that have no exercise-name equivalent."""
    base = name.lower()
    base = _APOSTROPHE_RE.sub("", base)
    base = "".join(ch if ch.isalnum() else " " for ch in base)
    return re.sub(r"\s+", " ", base).strip()


def resolve_existing_met_by_exact_name(con, requested_name):
    """hermes-fitness-research.py's own Compendium-first step (Sec.4): an exact
    _normalize_name()-match against exercise_types, so the research tool can skip a web
    search/LLM call entirely when the value is already known. 0 matches (a genuinely new
    exercise) and 2+ matches (an ambiguous name reused across categories) are treated the same
    way on purpose -- neither guesses which one value to propose. Returns
    (met_value, source_citation, matched_name) on exactly one match, else None."""
    target = _normalize_name(requested_name)
    matches = [
        (row[0], row[1], row[2]) for row in
        con.execute("SELECT met_value, source_citation, name FROM exercise_types").fetchall()
        if _normalize_name(row[2]) == target
    ]
    return matches[0] if len(matches) == 1 else None


def mark_research_result(con, request_id, met_value, source_citation):
    """hermes-fitness-research.py's own success path -- records what it found (or what the
    Compendium-first shortcut already knew) and flips status to 'researched' for the operator's
    existing pending_research_requests()/approve_research_request() queue to pick up. Never
    writes exercise_types directly -- Sec.4's own gate. Guarded to only apply from
    status='pending', so an already-processed request can't be silently reprocessed. Returns True
    if applied."""
    cur = con.execute(
        "UPDATE exercise_research_requests SET proposed_met_value = ?, "
        "proposed_source_citation = ?, status = 'researched' WHERE id = ? AND status = 'pending'",
        (met_value, source_citation, request_id))
    con.commit()
    return cur.rowcount > 0


def mark_research_no_match(con, request_id, reason):
    """hermes-fitness-research.py's own give-up path -- a search/LLM failure, an unparseable or
    non-positive MET value, or an explicit "the model couldn't tell" verdict. Deliberately NOT
    status='researched' with a null proposed_met_value: approve_research_request()'s own existing
    guard already refuses a null/non-positive met_value, but pending_research_requests() would
    still surface a 'researched'-with-nothing-to-propose row as if there were something to
    review. A distinct terminal status, not read by pending_research_requests(), keeps that
    structurally unreachable instead -- same reasoning
    hermes_restaurants_common.py's mark_research_no_match() already states. Returns True if
    applied."""
    cur = con.execute(
        "UPDATE exercise_research_requests SET proposed_source_citation = ?, status = 'no_match' "
        "WHERE id = ? AND status = 'pending'", (reason, request_id))
    con.commit()
    return cur.rowcount > 0


def unresearched_requests(con):
    """hermes-fitness-research.py's own input queue -- every row still sitting at
    create_research_request()'s own starting status, distinct from pending_research_requests()
    above, which reads status IN ('pending', 'researched') for the *operator's* queue instead."""
    rows = con.execute(
        "SELECT id, requested_name, requested_by_individual_id, created_at FROM "
        "exercise_research_requests WHERE status = 'pending' ORDER BY created_at").fetchall()
    return [{"id": r[0], "requested_name": r[1], "requested_by_individual_id": r[2],
             "created_at": r[3]} for r in rows]


# ---------------------------------------------------------------------------
# Schedules -- Sec.5 point 4. v1 is operator-authored only (no phone edit path per Sec.3's own
# "fleet, trivially" conflict-owner call), so this is the only surface that ever creates one.
# ---------------------------------------------------------------------------

def list_schedules(con, individual_id):
    rows = con.execute(
        "SELECT s.id, s.exercise_type_id, e.name, s.recurrence, s.target_duration_minutes, "
        "s.status, s.source, s.created_at FROM schedules s "
        "JOIN exercise_types e ON e.id = s.exercise_type_id "
        "WHERE s.individual_id = ? ORDER BY s.created_at DESC", (individual_id,)).fetchall()
    return [{"id": r[0], "exercise_type_id": r[1], "exercise_name": r[2], "recurrence": r[3],
             "target_duration_minutes": r[4], "status": r[5], "source": r[6], "created_at": r[7]}
            for r in rows]


def add_schedule(con, individual_id, exercise_type_id, recurrence, target_duration_minutes):
    schedule_id = uuid.uuid4().hex
    con.execute(
        "INSERT INTO schedules (id, individual_id, exercise_type_id, recurrence, "
        "target_duration_minutes, source, created_at) VALUES (?, ?, ?, ?, ?, 'operator', ?)",
        (schedule_id, individual_id, exercise_type_id, recurrence, target_duration_minutes,
         _now_iso()))
    con.commit()
    return schedule_id


def delete_schedule(con, schedule_id):
    con.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
    con.commit()


# ---------------------------------------------------------------------------
# Activity summary -- Sec.5 point 1. Goal-setting itself is deliberately not built here (Sec.1's
# own ask names the Android app, not FleetopsUI, as where a goal gets registered);
# active_goal_progress() only ever reads whatever already exists.
# ---------------------------------------------------------------------------

def activity_summary(con, individual_id, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - datetime.timedelta(days=now.weekday())
    month_start = today_start.replace(day=1)

    def totals_since(since):
        row = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(duration_minutes), 0), "
            "COALESCE(SUM(computed_calories), 0) FROM activity_log "
            "WHERE individual_id = ? AND started_at >= ?",
            (individual_id, since.isoformat())).fetchone()
        return {"count": row[0], "minutes": row[1], "calories": row[2]}

    return {"today": totals_since(today_start), "week": totals_since(week_start),
            "month": totals_since(month_start)}


def recent_activity(con, individual_id, limit=20):
    rows = con.execute(
        "SELECT a.started_at, a.duration_minutes, a.computed_calories, a.logged_via, e.name "
        "FROM activity_log a JOIN exercise_types e ON e.id = a.exercise_type_id "
        "WHERE a.individual_id = ? ORDER BY a.started_at DESC LIMIT ?",
        (individual_id, limit)).fetchall()
    return [{"started_at": r[0], "duration_minutes": r[1], "computed_calories": r[2],
             "logged_via": r[3], "exercise_name": r[4]} for r in rows]


def active_goal_progress(con, individual_id, summary=None, now=None):
    if summary is None:
        summary = activity_summary(con, individual_id, now)
    metric_key = {"calories": "calories", "minutes": "minutes", "sessions": "count"}
    results = []
    for period, bucket in (("daily", "today"), ("weekly", "week")):
        goal = con.execute(
            "SELECT metric, target_value FROM goals WHERE individual_id = ? AND period = ? "
            "ORDER BY updated_at DESC LIMIT 1", (individual_id, period)).fetchone()
        if goal is None:
            continue
        metric, target_value = goal
        actual = summary[bucket].get(metric_key.get(metric, metric), 0)
        results.append({"period": period, "metric": metric, "target": target_value,
                         "actual": actual})
    return results


# ---------------------------------------------------------------------------
# hermes-fitness-api.py's own read/write surface -- Sec.4/Sec.6/Sec.6a, S50 Build order Phase 4.
# ---------------------------------------------------------------------------

def pull_changes(con, since):
    """hermes-fitness-api.py's GET /sync/pull -- every row whose own timestamp column is
    strictly greater than `since` (an ISO-8601 UTC string, the same lexical ordering _now_iso()
    already relies on), or everything when `since` is empty/None -- a first sync. See this
    module's own 1.3.0 header note for why exercise_types/schedules are returned whole instead of
    filtered, and why exercise_research_requests is never pulled at all."""
    since = since or ""

    def rows_since(table, ts_column, columns):
        rows = con.execute(
            f"SELECT {','.join(columns)} FROM {table} WHERE {ts_column} > ? ORDER BY {ts_column}",
            (since,)).fetchall()
        return [dict(zip(columns, row)) for row in rows]

    exercise_type_columns = [d[0] for d in con.execute("SELECT * FROM exercise_types LIMIT 0").description]
    schedule_columns = [d[0] for d in con.execute("SELECT * FROM schedules LIMIT 0").description]
    return {
        "server_time": _now_iso(),
        "individuals": rows_since(
            "individuals", "updated_at",
            ["id", "display_name", "bodyweight_kg", "unit_prefs", "created_at", "sync_version",
             "updated_at"]),
        "exercise_types": [dict(zip(exercise_type_columns, row))
                            for row in con.execute("SELECT * FROM exercise_types").fetchall()],
        "schedules": [dict(zip(schedule_columns, row))
                      for row in con.execute("SELECT * FROM schedules").fetchall()],
        "goals": rows_since(
            "goals", "updated_at",
            ["id", "individual_id", "period", "metric", "target_value", "for_date", "created_at",
             "sync_version", "updated_at"]),
        "bodyweight_history": rows_since(
            "bodyweight_history", "recorded_at", ["individual_id", "recorded_at", "bodyweight_kg"]),
        "activity_log": rows_since(
            "activity_log", "created_at",
            ["id", "individual_id", "exercise_type_id", "started_at", "duration_minutes",
             "distance", "reps", "watts", "computed_calories", "calc_method", "logged_via",
             "client_uuid", "created_at"]),
    }


def insert_new_individual_from_phone(con, display_name, bodyweight_kg, unit_prefs):
    """Push-side create for the app-level "pick-a-name... on first launch" identification
    mechanism Sec.6 proposes -- the Android client (Build order Phase 5, not yet built) may need
    to mint a brand-new individual entirely from its own first-run flow, the same gap
    hermes_restaurants_common.py's insert_new_person_from_phone() closes for
    PeopleRepository.add(). Always mints a fresh server-side id. Returns the new individual's id."""
    individual_id = uuid.uuid4().hex
    now = _now_iso()
    con.execute(
        "INSERT INTO individuals (id, display_name, bodyweight_kg, unit_prefs, created_at, "
        "sync_version, updated_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (individual_id, display_name.strip(), bodyweight_kg, unit_prefs or "metric", now, now))
    con.commit()
    return individual_id


def update_individual_profile_from_phone(con, individual_id, display_name, unit_prefs,
                                          base_sync_version):
    """Push-side counterpart to the fleet-authored individual row -- Sec.6a's own
    recency-first/phone-fallback conflict rule for display_name/unit_prefs. Same version-gated
    shape as hermes_restaurants_common.py's update_person_from_phone(): only applies when the
    row's current sync_version still equals base_sync_version (what the phone had when it
    started editing); otherwise a silent no-op, and the phone's next pull overwrites its own
    now-stale local edit. Returns False if the row doesn't exist or the version has already
    moved, True if applied. bodyweight_kg is deliberately untouched here -- that field has a
    completely different conflict rule, handled only by merge_bodyweight_entry() below."""
    row = con.execute(
        "SELECT 1 FROM individuals WHERE id = ? AND sync_version = ?",
        (individual_id, base_sync_version)).fetchone()
    if row is None:
        return False
    con.execute(
        "UPDATE individuals SET display_name = ?, unit_prefs = ?, sync_version = sync_version + 1, "
        "updated_at = ? WHERE id = ?",
        (display_name.strip(), unit_prefs, _now_iso(), individual_id))
    con.commit()
    return True


def merge_bodyweight_entry(con, individual_id, recorded_at, bodyweight_kg):
    """Push-side write for bodyweight_history -- Sec.6a's "the individual's own entries about
    themselves win outright, no recency check" bucket: only one legitimate writer (the person
    themself), so unlike every version-gated function above, this never compares against an
    existing value at all. INSERT OR REPLACE on the table's own (individual_id, recorded_at)
    primary key makes a repeat push of the exact same moment idempotent (a correction to that
    timestamp's value, not a duplicate row). Also refreshes individuals.bodyweight_kg -- the
    "current weight" cache calories_for_activity() calls read via log_activity_from_phone() --
    but only when this entry is at least as recent as whatever's already on record, so a
    late-arriving historical backfill can never regress that cache backwards. Always returns
    True; there's no reject case for this bucket."""
    con.execute(
        "INSERT OR REPLACE INTO bodyweight_history (individual_id, recorded_at, bodyweight_kg) "
        "VALUES (?, ?, ?)", (individual_id, recorded_at, bodyweight_kg))
    latest = con.execute(
        "SELECT recorded_at FROM bodyweight_history WHERE individual_id = ? "
        "ORDER BY recorded_at DESC LIMIT 1", (individual_id,)).fetchone()
    if latest and latest[0] == recorded_at:
        con.execute("UPDATE individuals SET bodyweight_kg = ? WHERE id = ?",
                     (bodyweight_kg, individual_id))
    con.commit()
    return True


def log_activity_from_phone(con, individual_id, exercise_type_id, started_at, duration_minutes,
                             distance, reps, watts, logged_via, client_uuid):
    """Push-side write for activity_log -- Sec.6a's "append-only logs merge by union" bucket,
    deduplicated on the table's own client_uuid UNIQUE constraint rather than a value
    comparison, the identical shape hermes_restaurants_common.py's merge_pick_log_entry() uses
    for pick_log. Computes calories server-side via calories_for_activity() (Sec.2's own
    one-calculation-path [DECIDED] call) using the individual's currently-cached bodyweight_kg
    and the exercise_type's met_value. Refuses (returns False, writes nothing) when either the
    individual's bodyweight or the exercise_type is unknown, rather than guessing a default that
    would silently mis-compute a real calorie count. A re-push of an already-applied client_uuid
    is caught as an IntegrityError and treated as success (True) -- idempotent, not a failure,
    since the row it would have inserted already exists."""
    row = con.execute("SELECT bodyweight_kg FROM individuals WHERE id = ?",
                       (individual_id,)).fetchone()
    if row is None or row[0] is None:
        return False
    bodyweight_kg = row[0]
    met_row = con.execute("SELECT met_value FROM exercise_types WHERE id = ?",
                           (exercise_type_id,)).fetchone()
    if met_row is None:
        return False
    calories = calories_for_activity(met_row[0], bodyweight_kg, duration_minutes)
    try:
        con.execute(
            "INSERT INTO activity_log (id, individual_id, exercise_type_id, started_at, "
            "duration_minutes, distance, reps, watts, computed_calories, calc_method, "
            "logged_via, client_uuid, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'met', ?, ?, ?)",
            (uuid.uuid4().hex, individual_id, exercise_type_id, started_at, duration_minutes,
             distance, reps, watts, calories, logged_via, client_uuid, _now_iso()))
    except sqlite3.IntegrityError:
        return True  # already applied by an earlier push of the same client_uuid
    con.commit()
    return True


def set_goal_from_phone(con, individual_id, period, metric, target_value, for_date,
                         updated_at=None):
    """Push-side write for goals -- Sec.6a's "recency decides first... fleet wins only a literal
    tie" bucket, simpler in practice than that rule sounds: this table has no single mutable row
    to version-gate at all (active_goal_progress() already reads `ORDER BY updated_at DESC LIMIT
    1`), so a plain new row lets that existing read path decide recency with no merge logic
    needed here -- every push is just another row, fleet-authored or phone-authored alike, and
    whichever has the latest updated_at wins the next read. The literal-tie fallback is named as
    a real, open simplification rather than silently resolved: FleetopsUI has no goal-write path
    at all today (Sec.5 point 1's own note -- goal *setting* is deliberately the Android app's
    job, never this page's), so there is no actual second writer to arbitrate against yet.
    Returns the new row's id."""
    goal_id = uuid.uuid4().hex
    now = updated_at or _now_iso()
    con.execute(
        "INSERT INTO goals (id, individual_id, period, metric, target_value, for_date, "
        "created_at, sync_version, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
        (goal_id, individual_id, period, metric, target_value, for_date, now, now))
    con.commit()
    return goal_id
