#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-18) -- new "probed" status: hermes-canary-probe-report.py 1.4.0 now distinguishes
# "genuinely nothing happened" (quiet) from "zero external/attacker activity, but this fleet's own
# recognized systems (Spark/HomeD13/PMWin11) did generate real verification-probe traffic" --
# previously that traffic was silently dropped before ever reaching this store at all, so there
# was nothing to distinguish. See that file's own 1.4.0 entry and hermes-canary-report.py's 1.6.0.
#
# 1.1.0 (2026-12-18) -- new list_reports(), for the fleetops-ui /security trend charts (pfSense's
# blocked-connections and botnet-detection time series, one point per day across history): one
# connection and one query, instead of the UI looping list_report_dates()+get_report() once per
# date.
"""
hermes_security_reports_common.py — Shared sqlite-backed history store for
the fleet's daily security report scripts (hermes-pfsense-report.py,
hermes-canary-probe-report.py, hermes-nextdns-report.py), read by the
Security tab in hermes-fleetops-ui.py. One row per (source, report_date);
a manual re-run on the same calendar date overwrites that day's row rather
than duplicating it. RETENTION_DAYS of history are kept — record_report()
prunes anything older on every write, so no separate cleanup job is needed.

Writers call record_report() defensively: a failure writing to this store
must never take down the primary job (the email that already went out, or
is about to) — it never raises for a storage failure, only for a genuine
programming error (unknown source/status), and every real call site wraps
it in a best-effort try/except regardless.

report_date is a plain 'YYYY-MM-DD' string, the UTC calendar date the run
covers — matching the existing UTC-date convention each writer's own email
subject line already uses (e.g. hermes-pfsense-report.py's
`run_started.strftime('%Y-%m-%d')`).
"""
import os
import sqlite3
import sys
import urllib.parse
from pathlib import Path

DB_PATH = os.environ.get("HERMES_SECURITY_REPORTS_DB",
                          str(Path.home() / ".hermes" / "state" / "security-reports.db"))
RETENTION_DAYS = 30
FIRST_TRACKED_DATE = "2026-12-18"  # this feature's own launch date -- used only to tell a
                                   # genuinely-untracked date apart from a run that failed/never
                                   # happened, in the UI's missing-data message.

SOURCES = ("pfsense", "canary", "nextdns")
SOURCE_LABELS = {"pfsense": "pfSense", "canary": "OpenCanary", "nextdns": "NextDNS"}
STATUSES = ("ok", "quiet", "probed", "error")


def _rw_connect():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY,
            source TEXT NOT NULL,
            report_date TEXT NOT NULL,
            generated_at TEXT NOT NULL,
            status TEXT NOT NULL,
            summary_text TEXT,
            ai_analysis TEXT,
            raw_json TEXT,
            UNIQUE(source, report_date)
        )
    """)
    return conn


def record_report(source, report_date, status, generated_at,
                   summary_text="", ai_analysis="", raw_json=""):
    """Upserts one (source, report_date) row, then prunes anything older than
    RETENTION_DAYS across every source. Returns True/False for a storage
    failure (logged, never raised) so the caller's real job -- the email --
    is never put at risk by this optional history write."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r} -- add it to SOURCES first")
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    try:
        conn = _rw_connect()
        try:
            conn.execute(
                """INSERT INTO reports (source, report_date, generated_at, status,
                                         summary_text, ai_analysis, raw_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(source, report_date) DO UPDATE SET
                       generated_at=excluded.generated_at, status=excluded.status,
                       summary_text=excluded.summary_text, ai_analysis=excluded.ai_analysis,
                       raw_json=excluded.raw_json""",
                (source, report_date, generated_at, status, summary_text, ai_analysis, raw_json),
            )
            # Keeps exactly RETENTION_DAYS calendar days (today through today-(RETENTION_DAYS-1));
            # the UI's date-picker `min` attribute uses the same bound so neither side drifts.
            conn.execute("DELETE FROM reports WHERE report_date < date('now', ?)",
                         (f"-{RETENTION_DAYS - 1} days",))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception as e:
        print(f"WARNING: hermes_security_reports_common.record_report failed: {e}", file=sys.stderr)
        return False


# ── read side (hermes-fleetops-ui.py) ──────────────────────────────────────

def db_exists():
    return Path(DB_PATH).exists()


def _ro_connect():
    conn = sqlite3.connect(f"file:{urllib.parse.quote(str(DB_PATH))}?mode=ro", uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def get_report(source, report_date):
    """Returns a dict for this (source, report_date), or None if no row exists --
    the caller distinguishes a missing row from a missing database via db_exists()."""
    if not db_exists():
        return None
    conn = _ro_connect()
    try:
        row = conn.execute(
            "SELECT * FROM reports WHERE source=? AND report_date=?", (source, report_date),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_reports(source):
    """Every stored row for this source, oldest first (already capped to RETENTION_DAYS by
    record_report()'s own pruning) -- for a trend chart across history in one query, rather than
    one get_report() call per date."""
    if not db_exists():
        return []
    conn = _ro_connect()
    try:
        rows = conn.execute(
            "SELECT * FROM reports WHERE source=? ORDER BY report_date ASC", (source,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_report_dates(source):
    """Every report_date with a row for this source, most recent first."""
    if not db_exists():
        return []
    conn = _ro_connect()
    try:
        rows = conn.execute(
            "SELECT report_date FROM reports WHERE source=? ORDER BY report_date DESC", (source,),
        ).fetchall()
        return [r["report_date"] for r in rows]
    finally:
        conn.close()
