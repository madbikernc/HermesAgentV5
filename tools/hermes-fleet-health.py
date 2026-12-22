#!/usr/bin/env python3
# Version: 1.14.0
#
# 1.14.0 (2026-12-22) — Direct operator request: fleetops-ui's /status page is to show each node's
# CPU/RAM/disk "over time," not just the latest snapshot -- but this script only ever wrote one
# last-report.json, overwritten on every run, so no history existed anywhere to chart. Added
# append_history(fleet), called from main() right after the existing snapshot write: appends one
# row per identity per run to a new sqlite db (FLEET_HEALTH_HISTORY_DB, same directory family as
# the snapshot) with that identity's timestamp, reachability, overall_status, the compute figures
# section_compute() already collects (CPU load, memory %, first GPU's util/temp if present, root
# disk %), and three JSON blobs carrying the full detail fleetops-ui's own 1.14.0 needs: every
# non-ok/non-na check (name/status/value/detail, not just the summary's critical+warn-only `issues`
# list, so a real `unknown` probe failure is no longer invisible to this history), the services
# section's `loaded_models`, and its `services` list -- all already present in the report this
# script already builds every run, just never persisted past the next overwrite. Wrapped in
# try/except around the whole append: a history-write bug must never take down the real daily
# digest email, which is this file's actual job and has run unbroken since Phase 14. Deliberately
# did NOT change this file's own cadence (still once daily, 6am, per hermes-fleet-health.timer) or
# its unconditional daily email -- increasing frequency would mean four more SSH hops and a
# node-health run per node every few minutes for the rest of the fleet's life, for the same reason
# fleetops-ui's own page text already points elsewhere ("For live, minute-by-minute host CPU/
# memory/disk... see Grafana") -- Prometheus/node_exporter already does continuous collection
# (`infra/firmament-observability/`); this fills in the one thing that pipeline doesn't also do,
# a native same-page daily-granularity view with no second auth realm to visit, not a duplicate of
# it. No retention trim added: at 4 identities x 1 run/day this is ~1,460 rows/year, not worth the
# code to prune. Found and fixed a real, separately pre-existing bug while building this, caught
# by actually running it against live data rather than trusting the existing code's own shape:
# hermes-node-health.py's build_report() returns each section (compute, services, ...) as a
# top-level key of its report, sibling to `summary` -- there is no "sections" wrapper. Both this
# file's own first draft of append_history() and the existing hermes-fleetops-ui.py
# render_system_status() had been written against a `.get("sections", {})` lookup that always
# returns {} against a real report -- fixed here (see _identity_failed_checks()'s own docstring)
# and in fleetops-ui's matching changelog entry. Caught because the first real run populated every
# compute column with None/empty instead of the real CPU/mem/disk figures the raw JSON plainly
# had -- would have shipped silently wrong otherwise, exactly like the UI's own long-standing
# blank "compute / issues" column this same bug already caused there. Benchmark-evaluation call:
# not needed -- an observability/history feature, no model-role capability touched.
#
# 1.13.0 (2026-12-21) — Direct operator instruction: prep/bring-up of HermesAgentV7's new Spark0
# unit (physically acquired and powered on this same day). Added a "Spark0" TARGETS entry, same
# remote-ssh shape as "Spark2"/"HomeD13", once the node itself was reachable over SSH (fleet key
# authorized, hostname set to spark0, static IP 10.129.1.14, SSH hardening matching the other
# three nodes, fresh `~/HermesAgentV5` clone via the shared fleet-readonly GitHub deploy key) --
# full account in HermesAgentV7/IMPLEMENTATION_PLAN.md and Revision_Histories.md. Verified live,
# not assumed: a real `ssh spark0 ... hermes-node-health.py --format json` call returns a genuine
# `Healthy` report (24 ok / 0 warn / 0 critical / 20 n/a -- the n/a count is expected, since no
# role/agent config exists there yet). Benchmark-evaluation call: not needed -- infrastructure
# bring-up/health-check registration, no model-role capability touched; Spark0's actual roles
# (Conductor/Author/Orator/Transcribe/Journalist) are still unassigned model picks per the V7 plan
# and each triggers its own call when actually deployed.
#
# 1.12.0 (2026-12-21) — Direct operator report ("fleetops UI still shows spark instead of
# spark1"): the live `hostnamectl` rename earlier this same session (dgx-spark -> spark1,
# dgx-spark2 -> spark2; see this repo's CLAUDE.md 1.42.0) never touched this file's own TARGETS
# labels, since the rename's own risk inventory treated `hermes-fleet-health.py` as cosmetic-only
# (it reaches dgx-spark2 and homed13 by SSH alias, not by literal OS hostname, so nothing there was
# actually broken by the rename) -- missed that the "Spark" *label* itself, display text rather
# than a hostname dependency, was exactly the kind of thing the operator meant to bring forward.
# Relabeled the local-identity entry "Spark" -> "Spark1" (matching the already-renamed "Spark2"
# entry's own convention) and the two inter_node_comms() check names ("Spark -> HomeD13 SSH",
# "Spark's own NAS2 mount") to match. hermes-fleetops-ui.py reads these labels straight out of
# this file's own JSON snapshot rather than hardcoding them, so no fleetops-ui.py code change was
# needed for the actual rendered table -- only its two "Spark/Amy/HomeD13" help-text strings (the
# /help and /status page descriptions, still stale from the Amy->Spark2 rename, not this one)
# needed a matching text fix, done alongside this change. Verified live, not assumed: ran this
# file on dgx-spark/spark1 and confirmed the JSON snapshot and the real /status page both now read
# "Spark1" where they previously read "Spark". Benchmark-evaluation call: not needed -- a cosmetic
# label fix, no model-role capability or check logic changed.
#
# 1.11.0 (2026-12-21) — Direct operator request, during an Amy/Sintra lingering-structure sweep:
# the "Amy" TARGETS entry started failing outright on 2026-12-21 (`journalctl` confirms healthy
# through 2026-12-20, "[Amy] UNREACHABLE -- Permission denied (publickey)" from 2026-12-21 on) --
# the same `AllowUsers pmoney` SSH lockout CLAUDE.md 1.40.0 root-caused for the NFS backup, since
# this check reaches her over the identical `spark2-amy` alias. Per the same operator decision that
# drove 1.40.0 (Amy is a deprecated persona, no longer worth reopening SSH access for), removed the
# "Amy" entry -- but a bare removal would have silently dropped dgx-spark2's own health from this
# report entirely, since nothing else in TARGETS covers that host. Replaced with a "Spark2" entry
# instead, same shape the "Spark"/"HomeD13" entries already use: reached as pmoney over the
# existing `spark2` SSH alias (not `spark2-amy`), verified live before trusting it -- a real
# `ssh spark2 ... hermes-node-health.py --format json` call returned a genuine Healthy report with
# `identity.hostname: "spark-2"`. See infra/hermes-dual-persona-archive-12-2026/DECOMMISSION_INDEX.md
# for the full sweep this was found during.
#
# 1.10.0 (2026-12-09) — Same investigation as 1.9.0, one step further: after that fix landed (and
# after hermes-node-health.py 1.4.0's disabled-is-not-critical fix was deployed everywhere), a fresh
# run still reported "Fleet status: Critical". Root cause was a second, independent instance of the
# exact same bug this file's own 1.9.0 and hermes-node-health.py's 1.4.0 just fixed elsewhere:
# broker_status() probes hermes-broker's /health over plain HTTP, with no systemctl check at all, so
# it had no way to know hermes-broker.service is disabled by direct operator instruction (left off
# pending a later decision, see this repo's CLAUDE.md 1.19.0-era revision history) rather than
# unexpectedly down -- `not broker["reachable"]` in build_report() forced Critical unconditionally
# whenever the probe failed, intentional or not. Fixed the same way: broker_status() now checks
# `systemctl is-enabled hermes-broker.service` first (this script already runs locally on Spark, so
# no SSH hop needed); disabled/masked returns `reachable: None` (a new third state, distinct from
# True/False) with an explanatory error string, and build_report()'s Critical test narrowed to
# `broker["reachable"] is False` so None no longer trips it. render_text() and
# hermes-fleetops-ui.py's render_system_status() (4.1.0) both gained a third branch so the broker
# section reads "not targeted for use" instead of "UNREACHABLE" when disabled. Verified live:
# `systemctl is-enabled hermes-broker.service` on Spark returns `disabled` (confirmed, matches the
# operator's own "leave them off for now" instruction); a manual run of hermes-fleet-health.service
# now reports `[Broker] not targeted for use` and, with every other identity otherwise healthy,
# `fleet_status: Healthy` end to end through the real /status page, not just the JSON. Benchmark-
# evaluation call: not needed -- a health-check false-positive fix, no model-role capability change.
#
# 1.9.0 (2026-12-09) — Found while chasing a false "Fleet status: Critical" on hermes-fleetops-ui's
# /status page: the "Sintra" TARGETS entry ran this file's own identity-specific health check
# against a checkout and config that turned out to be badly stale, not retired as this file's own
# 2.0.0-era assumptions (see hermes-repo-sync.sh's history) had it. /home/sintra/HermesAgentV5's
# last commit was from 2026-09-01 (hermes-node-health.py stuck at 1.2.0, two full versions and
# ~2 months behind), because nothing has synced it since whatever redesign moved that job onto a
# single shared `pmoney` checkout per host — Sintra's account/checkout were simply never
# repointed, or retired, to match. Confirmed live before touching anything: her account has never
# logged in, and all three of her own systemd units (hermes-fabrication-guard,
# hermes-session-guardian-sintra, hermes-wiki-sync) are already-confirmed-dormant S8 leftovers —
# fully vestigial. Replaced with a "Spark" entry reporting the same host's health as `pmoney`
# instead (the identity every current fleet service actually runs as), backed by a freshly
# written /home/pmoney/.hermes/config/node-health.json rather than a copy of Sintra's — her old
# config was itself stale in ways beyond just being unsynced: it still listed `hermes-router`
# (permanently retired, will never run again, unlike hermes-broker which is only temporarily off)
# and four model_endpoints ports (8088-8091) with nothing live listening on any of them, both
# verified live before being dropped rather than carried forward. The six `expected_timers`, the
# queue-probe command, and the Firmament Wiki external check were all individually verified still
# real and kept. See hermes-node-health.py 1.4.0's own changelog for the companion fix this same
# investigation produced (disabled/masked units no longer count as critical) and
# hermes-repo-sync.sh's own changelog for the matching fix on Amy's side of this same gap.
#
# 1.8.0 (2026-12-06) — Direct operator request: removed HermesGuard integration fleet-wide.
# guard_status() and ROUTER_SSH_HOST (only ever used by it) are gone, along with the "guard" key
# in build_report()'s returned dict, its contribution to the Degraded threshold, and the
# "[Injection Guard — last 24h]" block in render_text() — hermes-router.py 4.0.0 removed the
# /guard/stats endpoint this polled. See infra/hermes-guard-archive-12-2026/ for where the removed
# router-side code landed.
#
# 1.7.1 (2026-10-28) — real self-reinforcing false-Critical loop found live: main() exited 1 on
# a Critical report, which systemd marks a failed unit; hermes-node-health.py's "Failed units
# (system)" check then picks that failed unit back up on Sintra's *next* report, keeping
# fleet_status Critical indefinitely even after the original cause clears -- same shape as the
# loop already fixed once in 1.1.0, just through systemd unit state instead of _parse_report's rc
# handling. Moved the Critical-report exit code to CRITICAL_EXIT_CODE (2), leaving 1 reserved for
# the script actually crashing, and declared 2 a SuccessExitStatus on hermes-fleet-health.service
# so systemd stops conflating "the report says Critical" with "this job failed to run."
#
# 1.7.0 (2026-10-27) — S45, fleetops-ui's new "System status and health" tab: this report was
# previously only ever emailed, so there was nothing for a UI running elsewhere to read. main()
# now also writes the full `fleet` dict built by build_report() to FLEET_HEALTH_SNAPSHOT_PATH
# (default ~/.hermes/state/fleet-health/last-report.json) on every run, unconditionally — same
# "every run persists its own state" precedent hermes-node-health.py's STATE_PATH already sets.
# No new flag: this happens regardless of --format/--no-email, which keep their existing meaning.
#
# 1.6.0 (2026-10-16) - S32 item (e): render_text() now also prints each identity's `checks_na`
# count alongside `checks_unknown` (hermes-node-health.py 1.3.0 split the one bucket into a
# real `unknown` and a routine `na`), so a reader of this report isn't shown an undifferentiated
# "15 unknown" the way the 2026-10-11 outage was.
#
# 1.5.0 (2026-08-30) — real bug found live: guard_status()'s spark-2 entry always failed
# ("stats unavailable — exit 28"), every single run, since the day it was written — traced to
# hermes-router.py's ROUTER_BIND defaulting to 127.0.0.1 on both nodes (deliberately, S12: no
# bearer-auth of its own), so the old ROUTER_URLS["spark-2"] = "http://10.129.1.17:8080" was
# never actually reachable; 1.4.0's own changelog had already flagged this code path as "not
# yet exercised against a live router." Fixed by reaching spark-2's router over SSH (pmoney's
# `Host spark2` alias) and curling its own loopback instead, same shape collect_remote_ssh()
# already uses for Amy's node-health report — not by opening the router's LAN exposure, which
# stays intentionally closed.
#
# 1.4.1 (2026-08-30) — HermesAgentV5 consolidation: REPO_DIR default and the fleet
# target table's per-node repo_dir entries repointed from HermesAgentV4 to
# HermesAgentV5.
#
"""
1.4.0 (2026-08-28, direct request): added guard_status(), curling each node's own hermes-router
`/guard/stats` endpoint (hermes-router.py 2.4.0) for 24h injection-guard block/flag counts — same
"curl a JSON endpoint" pattern broker_status() already uses for the broker, not an SSH+sqlite
read. A block in the last 24h now pulls fleet_status to at least Degraded, same tier
broker.dead_recent already uses — a real block is worth surfacing prominently in the daily digest
without conflating it with the Critical tier reserved for actual infra unreachability. Written
alongside hermes-router.py 2.4.0/hermes_injection_guard.py 1.1.0; not yet exercised against a
live router (no access to spark/spark-2 from the environment this was written in).

1.3.0 (2026-08-17, found during a fleet-health audit prompted by "check
their current status"): Amy's TARGETS entry was still "local-identity"
(sudo -u amy) months after her Stage 7 relocation to spark-2 — the sixth
instance in this project of a persona relocation silently breaking a
script that reaches her via a local Unix account, this time surfacing as
"[Amy] UNREACHABLE — sudo: unknown user amy" in the daily rollup itself.
Switched to "remote-ssh", the same pattern already correct for HomeD13 and
already used to reach her from hermes-repo-sync.sh/hermes-nfs-backup.sh.

hermes-fleet-health.py — Phase 14 (IMPLEMENTATION_PLAN.md §7): aggregates
Phase 13's per-identity/per-node hermes-node-health.py reports into one
fleet-wide view, adds inter-node comms health and broker queue depth/
dead-letter count (the broker is a natural reporting surface for that,
called out explicitly in the roadmap), and emails the result daily.

1.1.0 fixes a real self-reinforcing false-Critical loop found 2026-08-03: see
_parse_report()'s docstring below.

1.2.0 (2026-08-09, direct request to recheck node health comprehensiveness):
found this service had itself been failing daily — `broker_status()` and
`send_email()` both call vault-get-secret.sh directly, with no retry, and
both hit a real transient bw/Vaultwarden failure live on 2026-08-09: the
broker was misreported as UNREACHABLE (it was actually fine — only the
token fetch failed), and worse, the day's email failed to send entirely,
so the failure was invisible unless someone went looking at
`systemctl status`. Root-caused and fixed at the source in
vault-get-secret.sh 1.2.0 (an internal retry, so every caller gets it, not
just this one) rather than patched here again — this file needed one
follow-on change: NODE_HEALTH_TIMEOUT raised from a bare 60s to 120s, since
hermes-node-health.py's own queue-probe check can now legitimately take up
to 60s on its own before the rest of its checks even run.

Runs as pmoney (needs `sudo -u <identity>` to reach Sintra's and Amy's own
~/.hermes — neither can read the other's home directory, by design — plus
direct SSH to HomeD13, which has no persona of its own to run "as").

Usage:
  python3 hermes-fleet-health.py               # build report, send email
  python3 hermes-fleet-health.py --no-email     # print report, don't send
  python3 hermes-fleet-health.py --format json  # machine-readable, implies --no-email
"""
import argparse
import json
import os
import smtplib
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from email.mime.text import MIMEText
from pathlib import Path

DEAD_LETTER_RECENT_WINDOW_SECONDS = 24 * 3600

REPO_DIR = "/home/pmoney/HermesAgentV5"
VAULT_GET = f"{REPO_DIR}/tools/vault-get-secret.sh"

BROKER_URL = "http://10.129.1.15:8100"
BROKER_SERVICE = "hermes-broker.service"
EMAIL_TO = "notifications@canislupisnc.net"
EMAIL_TO_NAME = "Fleet Notifications"

# S45: fleetops-ui's "System status and health" tab reads this file directly (plain read, no
# subprocess/SSH of its own) — it is the only way that sandboxed, read-only UI can ever see this
# report. Same directory family as hermes-fleetops-ui.py's own USAGE_DB default.
FLEET_HEALTH_SNAPSHOT_PATH = os.environ.get(
    "FLEET_HEALTH_SNAPSHOT_PATH", str(Path.home() / ".hermes" / "state" / "fleet-health" / "last-report.json"))
# 1.14.0: one row per identity per run -- fleetops-ui's /status page reads this directly (plain
# read-only sqlite, same access pattern it already uses for every other *.db it reports on) to
# chart CPU/RAM/disk over time and to show the full failed-check/loaded-model detail a given run
# actually saw, not just today's single overwritten snapshot.
FLEET_HEALTH_HISTORY_DB = os.environ.get(
    "FLEET_HEALTH_HISTORY_DB", str(Path.home() / ".hermes" / "state" / "fleet-health" / "history.db"))

# Reserved separately from exit code 1 (Python's own default on an uncaught exception) so a
# Critical *report* -- the aggregator ran fine, the fleet itself is unhealthy -- never looks like
# this script failing to run. hermes-fleet-health.service declares this a SuccessExitStatus.
CRITICAL_EXIT_CODE = 2

TARGETS = [
    # Replaces the old "Sintra" entry (1.9.0): her Unix account/checkout turned out to still
    # exist, contra this file's own long-standing assumption, but confirmed live 2026-12-09 to be
    # fully vestigial -- never logged in, her own three systemd units already-dormant S8
    # leftovers, her checkout's last commit from 2026-09-01. Reporting Spark's own health "as
    # pmoney" instead, the same identity every other current fleet service actually runs as, and
    # the same shape HomeD13's own entry below already uses. Needs no SSH/sudo hop at all since
    # this script already runs as pmoney on Spark -- "local-identity" still applies cleanly since
    # `sudo -u pmoney` as pmoney is a harmless no-op, and it avoids adding a third `kind`.
    # Label updated to "Spark1" (1.12.0) to match the real 2026-12-21 hostnamectl rename
    # (dgx-spark -> spark1) -- this entry never changed what host it reports on, only the name.
    {"label": "Spark1", "kind": "local-identity", "user": "pmoney", "hermes_home": "/home/pmoney/.hermes",
     "repo_dir": "/home/pmoney/HermesAgentV5"},
    # Replaces the old "Amy" entry (1.11.0): her persona is deprecated and the
    # `spark2-amy` SSH alias it used is now deliberately unreachable (same
    # AllowUsers lockout CLAUDE.md 1.40.0 root-caused for the NFS backup).
    # Reporting dgx-spark2's own health "as pmoney" instead, over the plain
    # `spark2` alias -- same shape "Spark1"/"HomeD13" already use.
    {"label": "Spark2", "kind": "remote-ssh", "ssh_host": "spark2", "hermes_home": "/home/pmoney/.hermes",
     "repo_dir": "/home/pmoney/HermesAgentV5", "vault_node": "spark2"},
    {"label": "HomeD13", "kind": "remote-ssh", "ssh_host": "homed13", "hermes_home": "/home/pmoney/.node-health",
     "repo_dir": "/home/pmoney/HermesAgentV5", "vault_node": "homed13"},
    # New (1.13.0): HermesAgentV7's Spark0 unit, brought up as a fleet member 2026-12-21 (hostname
    # spark0, static 10.129.1.14, same hardening as the other three nodes). Same shape as the
    # Spark2 entry above -- same hardware family, nothing resident on it yet, so this only reports
    # baseline OS/identity health until a role is actually deployed there.
    {"label": "Spark0", "kind": "remote-ssh", "ssh_host": "spark0", "hermes_home": "/home/pmoney/.hermes",
     "repo_dir": "/home/pmoney/HermesAgentV5", "vault_node": "spark0"},
]


def run(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        return "", "timed out", -1
    except Exception as e:
        return "", str(e), -1


#  hermes-node-health.py's own queue-depth probe alone can now legitimately take up to
# 60s (vault-get-secret.sh 1.2.0's internal retry budget), on top of its other checks
# (network pings, external service curls, etc.) — the default 60s run() timeout is no
# longer enough margin for the full report, and a timeout here gets misreported as the
# identity being "unreachable" (_parse_report) rather than what it actually is: a slow
# but real report. 120s comfortably covers the new worst case.
NODE_HEALTH_TIMEOUT = 120


def collect_local_identity(target):
    cmd = [
        "sudo", "-u", target["user"], "bash", "-c",
        f'export HERMES_HOME={target["hermes_home"]} VAULT_NODE={target["user"]}; '
        f'python3 {target["repo_dir"]}/tools/hermes-node-health.py --format json'
    ]
    out, err, rc = run(cmd, timeout=NODE_HEALTH_TIMEOUT)
    return _parse_report(target["label"], out, err, rc)


def collect_remote_ssh(target):
    remote_cmd = (
        f'export HERMES_HOME={target["hermes_home"]} '
        f'HERMES_REPO_DIR={target["repo_dir"]} VAULT_NODE={target["vault_node"]}; '
        f'python3 {target["repo_dir"]}/tools/hermes-node-health.py --format json'
    )
    out, err, rc = run(["ssh", "-o", "ConnectTimeout=10", target["ssh_host"], remote_cmd],
                        timeout=NODE_HEALTH_TIMEOUT)
    return _parse_report(target["label"], out, err, rc)


def _parse_report(label, out, err, rc):
    """hermes-node-health.py deliberately exits 1 when its own report is
    Critical (same convention this script uses for itself) — a non-zero exit
    here means "here's a real report, and it's bad," not "couldn't produce
    one." Treating any rc != 0 as unreachable (the original check) discarded
    a perfectly valid Critical report and reported the identity as
    UNREACHABLE instead, which is false and forced this script's own status
    to Critical over a problem that was already visible in the real report.
    Try to parse stdout first, regardless of rc; only fall back to
    unreachable when there's genuinely no parseable output. Found 2026-08-03
    investigating a real self-reinforcing loop: this bug turned a real
    "Sintra is Critical because two services are failed" into "Sintra is
    unreachable," making hermes-fleet-health.service itself fail, which then
    became one of the two failed units feeding the next Critical report."""
    if out.strip():
        try:
            report = json.loads(out)
            return {"label": label, "reachable": True, "error": None, "report": report}
        except json.JSONDecodeError as e:
            return {"label": label, "reachable": False, "error": f"unparseable output: {e}", "report": None}
    return {"label": label, "reachable": False, "error": err.strip() or f"exit {rc}", "report": None}


def broker_status():
    """reachable: None (distinct from False) means the service is disabled/masked -- an admin's
    own declaration that it isn't currently targeted for use, same principle hermes-node-health.py
    1.4.0 applies per-identity, applied here directly since this is a standalone HTTP probe outside
    that per-identity check. Must never count toward Critical the way a real False (actually down
    while meant to be up) does."""
    enabled, _, _ = run(["systemctl", "is-enabled", BROKER_SERVICE])
    enabled = enabled.strip()
    if enabled in ("disabled", "masked"):
        return {"reachable": None, "error": f"{enabled} -- not currently targeted for use"}
    token, _, rc = run([VAULT_GET, "broker-token", "password"])
    token = token.strip()
    if rc != 0 or not token:
        return {"reachable": False, "error": "could not fetch broker-token from vault"}
    health_out, _, health_rc = run(["curl", "-s", "-m", "5", f"{BROKER_URL}/health"])
    if health_rc != 0 or not health_out.strip():
        return {"reachable": False, "error": "broker /health unreachable"}
    jobs_out, _, jobs_rc = run([
        "curl", "-s", "-m", "5", "-H", f"Authorization: Bearer {token}", f"{BROKER_URL}/jobs"
    ])
    try:
        jobs = json.loads(jobs_out)["jobs"]
    except Exception:
        return {"reachable": True, "error": "jobs list unparseable", "jobs": []}
    now = time.time()
    done = sum(1 for j in jobs if j.get("state") == "done")
    dead = sum(1 for j in jobs if j.get("state") == "dead")
    # A dead-lettered job is worth knowing about forever (hence `dead` above, always
    # reported), but should only degrade *today's* status while it's recent — otherwise
    # one old, already-understood test failure (found live: a malformed test submission
    # from two days prior, correctly dead-lettered as designed) would flag every single
    # daily report indefinitely, which is exactly the alert-fatigue outcome a health
    # check exists to prevent, not cause.
    dead_recent = sum(
        1 for j in jobs
        if j.get("state") == "dead" and (now - j.get("finished_at", 0)) < DEAD_LETTER_RECENT_WINDOW_SECONDS
    )
    in_flight = sum(1 for j in jobs if j.get("state") not in ("done", "dead"))
    return {
        "reachable": True, "error": None, "total": len(jobs),
        "done": done, "dead": dead, "dead_recent": dead_recent, "in_flight": in_flight,
    }


def inter_node_comms():
    """Spark1 <-> HomeD13 specifically, distinct from each report's own generic
    network section — this is the one link the whole render pipeline depends on."""
    checks = []
    out, err, rc = run(["ssh", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", "homed13", "echo ok"])
    checks.append({"name": "Spark1 -> HomeD13 SSH", "ok": rc == 0 and out.strip() == "ok",
                    "detail": err.strip() if rc != 0 else "ok"})
    mount_out, _, mount_rc = run(["mountpoint", "-q", "/mnt/nas2-hermes-backup"])
    checks.append({"name": "Spark1's own NAS2 mount", "ok": mount_rc == 0,
                    "detail": "mounted" if mount_rc == 0 else "not mounted"})
    return checks


def build_report():
    identity_results = []
    for t in TARGETS:
        if t["kind"] == "local-identity":
            identity_results.append(collect_local_identity(t))
        else:
            identity_results.append(collect_remote_ssh(t))

    broker = broker_status()
    comms = inter_node_comms()

    statuses = [r["report"]["summary"]["overall_status"] for r in identity_results if r["reachable"]]
    unreachable = [r["label"] for r in identity_results if not r["reachable"]]
    comms_failed = [c["name"] for c in comms if not c["ok"]]

    if unreachable or comms_failed or "Critical" in statuses or broker["reachable"] is False:
        fleet_status = "Critical"
    elif "Degraded" in statuses or broker.get("dead_recent", 0) > 0:
        fleet_status = "Degraded"
    elif statuses:
        fleet_status = "Healthy"
    else:
        fleet_status = "Unknown"

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "fleet_status": fleet_status,
        "identities": identity_results,
        "broker": broker,
        "inter_node_comms": comms,
    }


def _identity_failed_checks(report):
    """Every check across every section whose status is critical/warn/unknown -- deliberately
    broader than build_summary()'s own `issues` list, which is critical+warn only and drops
    `unknown` (a real probe failure, not routine `na`) entirely. fleetops-ui's /status page wants
    to show a reader every check that didn't come back clean, not just the two tiers that already
    drive overall_status.

    hermes-node-health.py's build_report() returns each section (identity/services/compute/
    network/storage/security/tasks/observability) as a top-level key of `report` itself, sibling
    to `summary` -- there is no "sections" wrapper key. Found live while building this: the
    existing hermes-fleetops-ui.py render_system_status() already called
    `report.get("sections", {})`, which has always returned {} against a real report, silently
    leaving its "compute / issues" column blank since whenever that was written -- fixed there too
    (fleetops-ui's own changelog), not just avoided here."""
    out = []
    for section_name, sec in report.items():
        if section_name == "summary" or not isinstance(sec, dict):
            continue
        for c in sec.get("checks", []):
            if c.get("status") in ("critical", "warn", "unknown"):
                out.append({"section": section_name, **c})
    return out


def append_history(fleet):
    """Best-effort: a history-write failure must never break the real daily digest email below
    it in main(). See 1.14.0's own changelog for why this is daily-granularity, not continuous."""
    try:
        db_path = Path(FLEET_HEALTH_HISTORY_DB)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=15)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS node_metrics (
                    ts TEXT NOT NULL,
                    node TEXT NOT NULL,
                    reachable INTEGER NOT NULL,
                    overall_status TEXT,
                    cpu_load_1m REAL,
                    ncpu INTEGER,
                    mem_pct REAL,
                    disk_root_pct REAL,
                    gpu_util_pct REAL,
                    gpu_temp_c REAL,
                    checks_ok INTEGER,
                    checks_warn INTEGER,
                    checks_critical INTEGER,
                    checks_unknown INTEGER,
                    checks_na INTEGER,
                    failed_checks TEXT,
                    loaded_models TEXT,
                    services TEXT
                )
            """)
            ts = fleet["timestamp"]
            for r in fleet.get("identities", []):
                label = r.get("label", "?")
                if not r.get("reachable"):
                    conn.execute(
                        "INSERT INTO node_metrics (ts, node, reachable, overall_status) "
                        "VALUES (?, ?, 0, 'Unreachable')", (ts, label))
                    continue
                report = r.get("report") or {}
                summ = report.get("summary", {})
                compute = report.get("compute", {})
                services = report.get("services", {})
                load = compute.get("load") or {}
                mem = compute.get("memory") or {}
                gpus = compute.get("gpus") or []
                gpu0 = gpus[0] if gpus else {}
                root_disk = next((d for d in compute.get("disks", []) if d.get("path") == "/"), None)
                conn.execute(
                    "INSERT INTO node_metrics (ts, node, reachable, overall_status, cpu_load_1m, "
                    "ncpu, mem_pct, disk_root_pct, gpu_util_pct, gpu_temp_c, checks_ok, "
                    "checks_warn, checks_critical, checks_unknown, checks_na, failed_checks, "
                    "loaded_models, services) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                    "?, ?, ?)",
                    (ts, label, summ.get("overall_status"),
                     _float_or_none(load.get("1m")), load.get("ncpu"),
                     mem.get("pct"), root_disk.get("pct") if root_disk else None,
                     _float_or_none(gpu0.get("util_pct")), _float_or_none(gpu0.get("temp_c")),
                     summ.get("checks_ok", 0), summ.get("checks_warn", 0),
                     summ.get("checks_critical", 0), summ.get("checks_unknown", 0),
                     summ.get("checks_na", 0),
                     json.dumps(_identity_failed_checks(report)),
                     json.dumps(services.get("loaded_models", [])),
                     json.dumps(services.get("services", []))))
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        print(f"WARNING: could not append to history db: {e}", file=sys.stderr)


def _float_or_none(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def render_text(fleet):
    lines = []
    lines.append(f"Hermes Fleet Health Report — {fleet['timestamp']}")
    lines.append(f"Overall fleet status: {fleet['fleet_status']}")
    lines.append("")
    for r in fleet["identities"]:
        if not r["reachable"]:
            lines.append(f"[{r['label']}] UNREACHABLE — {r['error']}")
            continue
        summ = r["report"]["summary"]
        # S32 item (e): hermes-node-health.py 1.3.0 split "unknown" into a real `unknown` (a
        # probe that should have answered, didn't) and routine `na`. .get(..., 0) on checks_na
        # for a report from an older, unupgraded node that hasn't pulled the split yet.
        lines.append(f"[{r['label']}] {summ['overall_status']} — "
                      f"{summ['checks_ok']} ok / {summ['checks_warn']} warn / "
                      f"{summ['checks_critical']} critical / {summ['checks_unknown']} unknown / "
                      f"{summ.get('checks_na', 0)} n/a")
        for issue in summ.get("issues", []):
            lines.append(f"    - {issue}")
    lines.append("")
    b = fleet["broker"]
    if b["reachable"] is None:
        lines.append(f"[Broker] not targeted for use — {b['error']}")
    elif b["reachable"]:
        lines.append(f"[Broker] reachable — {b['total']} job(s) in history, "
                      f"{b['done']} done, {b['dead']} dead-lettered all-time "
                      f"({b['dead_recent']} in the last 24h), {b['in_flight']} in flight")
    else:
        lines.append(f"[Broker] UNREACHABLE — {b['error']}")
    lines.append("")
    lines.append("[Inter-node comms]")
    for c in fleet["inter_node_comms"]:
        mark = "OK" if c["ok"] else "FAIL"
        lines.append(f"    [{mark}] {c['name']}: {c['detail']}")
    return "\n".join(lines)


def send_email(subject, body):
    password, _, rc = run([VAULT_GET, "email-sintra", "password"])
    password = password.strip()
    if rc != 0 or not password:
        print("ERROR: could not fetch email-sintra password from vault", file=sys.stderr)
        return False

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = "mercury@canislupisnc.net"
    msg["To"] = f"{EMAIL_TO_NAME} <{EMAIL_TO}>"

    try:
        with smtplib.SMTP("mail.hover.com", 587, timeout=20) as server:
            server.starttls()
            server.login("mercury@canislupisnc.net", password)
            server.send_message(msg)
        return True
    except Exception as e:
        print(f"ERROR: email send failed: {e}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description="Hermes fleet health aggregator")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--no-email", action="store_true")
    args = parser.parse_args()

    fleet = build_report()

    snapshot_path = Path(FLEET_HEALTH_SNAPSHOT_PATH)
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path.write_text(json.dumps(fleet, indent=2))
    append_history(fleet)

    if args.format == "json":
        print(json.dumps(fleet, indent=2))
        sys.exit(0 if fleet["fleet_status"] != "Critical" else CRITICAL_EXIT_CODE)

    text = render_text(fleet)
    print(text)

    if not args.no_email:
        subject = f"[Hermes Fleet] {fleet['fleet_status']} — {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        sent = send_email(subject, text)
        print(f"\nEmail {'sent' if sent else 'FAILED to send'} to {EMAIL_TO}")

    sys.exit(0 if fleet["fleet_status"] != "Critical" else CRITICAL_EXIT_CODE)


if __name__ == "__main__":
    main()
