#!/usr/bin/env python3
# Version: 2.8.0
#
# 2.8.0 (2026-12-06) — S40 Layer 3 (egress guard) decommissioned fleet-wide: removed the
# "memory-turns:egress-block" domain entirely -- handle_egress_guard_denial() and every helper
# exclusive to it (build_egress_problem(), resolve_caller_path(), egress_cooldown_active()/
# record_egress_submission(), task_is_active()/fetch_task_state_or_none()/ACTIVE_TASK_STATES/
# UNKNOWN_TASK_STATE), its HANDLERS entry, and its EGRESS_GUARD_OWN_MODULE/
# EGRESS_COOLDOWN_SECONDS/SELF_REPAIR_READ_TOOL config (the last of these had no other caller).
# tools/hermes_egress_guard.py itself is archived to infra/hermes-egress-guard-archive-12-2026/,
# so this domain's own detection source (`_record_denial()`'s writes to hermes-memory's `turns`
# table) no longer exists either -- removing the domain isn't just cleanup, there is nothing left
# to detect. HANDLERS is now empty; domains.json's own "egress-guard" entry (domain #2) is
# removed the same way domain #1 (minecraft-ops) was on 2026-12-05 (see its own `_comment`). The
# generic dispatch loop/bootstrap/budget machinery this domain shared with the already-removed
# minecraft-ops domain (submit_task(), SOURCE_POLLERS, poll_once()'s own domain iteration) is
# unaffected -- it degrades gracefully with zero domains registered, exactly as 2.7.0 already
# proved it does with one.
#
# 2.7.0 (2026-12-05) — botworld decommission: removed the "buzz:minecraft-ops" domain entirely --
# handle_minecraft_bots_buzz() and every helper exclusive to it (parse_triage_body/
# max_severity_rank/finding_signature/finding_bot/retry_reason/should_submit/
# record_signature_submission/build_fix_problem/test_candidates/build_test_problem/
# resolve_target_path/list_candidate_paths/ask_model_for_path/literal_fragments/best_emitter/
# read_tool/locate_emitter/write_test_plan_turn/fetch_fix_diff/sweep_pending_tests/
# process_deferred/write_link_turn/note_seen/report_outage), its HANDLERS entry, its
# ROUTER_URL/MIN_SEVERITY/SIGNATURE_RETRY_SECONDS/SIGNATURE_MAX_ATTEMPTS/MAX_FILE_CHARS/
# SWEEP_SECONDS/OOM_GROUP_SECONDS/PROCESS_EXIT_DEFER_SECONDS/EMITTER_CONTEXT_LINES/
# MAX_TEST_DIFF_CHARS/RETRYABLE_TASK_STATES/SEEN_LOG_SECONDS/OUTAGE_NOTICE_SECONDS/
# OUTAGE_CATEGORIES/REPORTER_EMITTED_CATEGORIES/HUMAN_DECIDED_TASK_STATES config, and the
# process_deferred()/sweep_pending_tests() calls in poll_once(). The Firmament bot-sandbox
# instance and its bot fleet were stopped, archived, and the sandbox server itself deleted. The
# "memory-turns:egress-block" domain (egress-guard) and the generic dispatch loop/bootstrap/
# budget/signature-retry-style task-state machinery it shares with the removed domain
# (submit_task(), task_is_active()/fetch_task_state_or_none(), egress_cooldown_active(), SOURCE_
# POLLERS, poll_once()'s own domain iteration) are completely unaffected.
#
# 2.6.0 (2026-11-13) — direct operator request (self-repair improvements):
#   * "giving up on goal" is one signature per kind of goal, from the bots' new `(kind=...)` tag
#     (goal-runners.js 1.1.0), not one for every goal: 399 of a day's 400 abandons were one
#     residence goal, and its fix task stood for the shelter, bed and freeform ones too. The fix
#     file is chosen by the model from the kind and the bot's log, never the emitter -- the line
#     comes from the shared give-up path (REPORTER_EMITTED_CATEGORIES), and the problem says so.
#   * `backend-outage` (hermes-minecraft-triage.py 1.9.0) is never a fix task: report_outage()
#     posts it to FleetOps once per backend per OUTAGE_NOTICE_SECONDS.
#   * A finding that is not submitted is logged once per SEEN_LOG_SECONDS per signature with a
#     `count`, instead of one outcome line per sighting (893 of the first day's 902 lines). When
#     the signature has a task, the line carries its `task_state`; a promoted fix whose incident
#     still arrives is posted to FleetOps once and logged as `recurring`.
#   * The wrapper fetches matrix-fleetops for these notices (hermes_self_repair_notice.py).
#
# 2.5.0 (2026-11-13) — direct operator request (self-repair fidelity pass). What the bridge
# submits, and how, was the source of most of the pipeline's misses:
#   * The test task is written AFTER the fix, from its diff. Before, both were submitted at the
#     same moment and the test task got one line of text, never the fix -- and when it died the
#     fix waited forever. Now the fix goes alone with a `test-plan` turn naming the test file;
#     sweep_pending_tests() submits the test task once that fix has passed verification and is
#     parked in awaiting-completeness, its problem carrying the applied diff, and links the two.
#   * The fix target is where the log line comes from. locate_emitter() searches the domain's
#     source for the line's literal text (read tool `grep`) and takes the file that emits it;
#     the model is asked only when nothing matches. An emitter over MAX_FILE_CHARS (index.js,
#     actions.js) is skipped and logged, not handed to the model to pick a smaller file instead
#     (goals.js was picked three times for index.js's "giving up on goal").
#   * The fix problem carries the emitting code (EMITTER_CONTEXT_LINES either side) and the bot's
#     recent log lines before the incident (hermes-minecraft-triage.py 1.8.0's `recent log`).
#   * One failure, one signature: a bot crash (process-exit, either systemd line, any bot) is one
#     signature, and a crash within OOM_GROUP_SECONDS of the same bot's OOM is that OOM, not its
#     own incident -- process-exit findings wait PROCESS_EXIT_DEFER_SECONDS for the OOM to arrive.
#     "giving up on goal" is one signature, not one per goal text.
#   * "incomplete" and "verify-failed" are retryable, like "error" (hermes-self-repair-apply.py
#     2.0.0 now produces both for a real failure).
#   * Every finding, submission and skip reason is recorded to hermes_self_repair_outcomes.py.
#
# 2.4.1 (2026-11-13) — a record written before 2.4.0 has no `attempts`; retry_reason() already
# counts it as 1, but record_signature_submission() counted it as 0, so its first retry was
# recorded as attempt 1 and the signature got one submission past SIGNATURE_MAX_ATTEMPTS. Both
# now read a missing count as 1.
#
# 2.4.0 (2026-11-12) — direct operator request: a signature whose task died on a pipeline error
# was never tried again. should_submit() skipped any recorded signature for good, so when the
# generator's router calls started failing (HTTP 400/502, 2026-11-12), `[goal-abandoned]`'s fix
# task 26b36ed9 went to `error` and the bridge has logged "already submitted" for it ever since.
# A recorded signature is now resubmitted when its fix or test task ended in `error` and nothing
# has reached a human decision (`verified`/`promotion-approved`/`promoted`/`promotion-declined`),
# at most SIGNATURE_MAX_ATTEMPTS times in all and no sooner than SIGNATURE_RETRY_SECONDS after the
# last submission -- an error that repeats every time (a file over MAX_FILE_CHARS) is retried
# twice more, not every poll. The states are only looked up once that interval has passed, so the
# per-minute skips stay free. `unresolved` (the models never agreed) and `blocked` (intake
# screening) are not retried: neither is a transient failure.
#
# 2.3.0 (2026-11-10) — the linked test task no longer targets services/minecraft-bots/tests/
# unit.test.mjs: at 363k chars it was always refused by the generator's MAX_FILE_CHARS (every
# test task from 2.2.0's first live run went to `error`, so no fix could leave
# awaiting-completeness). The unit checks are now split into per-area files under
# tests/unit/, each under that limit, and the test task targets one of them, picked by the same
# validated model call as the fix path (ask_model_for_path(), now given the fix path and the
# test-file candidates only). No valid test file -> the incident is skipped and not recorded,
# so its next occurrence tries again.
#
# 2.2.0 (2026-11-10) — direct operator request ("repeat failures that have never been submitted
# should get submitted"): should_submit() gated minecraft-bots findings on triage's own occurrence
# counter being exactly 1. Triage had been counting since long before this bridge was installed
# (2026-11-08), and the bridge seeds its cursor at the topic's tip, so every failure already
# repeating by then -- `[stuck-path]` at 4000-6000+ occurrences, `[goal-abandoned]` -- could
# never be submitted, while the skip log claimed "a task was already considered". The bridge now
# keeps its own record (state key `"submitted_signatures"`, keyed by finding_signature():
# category + normalized source line, bot tag dropped, so one failure across nine bots is one
# task): a signature at or above MIN_SEVERITY is submitted the first time it arrives with no
# record, and never again once recorded. The triage count no longer gates anything.
#
# 2.1.0 (2026-11-08) — real gap found while preparing to flip egress-guard's switch on (direct
# operator request to fix before going live, not live traffic yet): unlike minecraft-bots, whose
# triage source does its own occurrence-counting dedup, tools/hermes_egress_guard.py's own
# `_record_denial()` writes a fresh turn on EVERY denial, unconditionally — no rate-limiting
# anywhere upstream. A caller stuck in a retry loop against a denied destination would have had a
# new self-repair task submitted for it every poll cycle, bounded only by the per-cycle submission
# budget (shared with minecraft-bots). Added a per-caller cooldown (`egress_cooldown_active()`,
# `record_egress_submission()`, state key `"egress_cooldown"`): a new submission is skipped while
# BOTH (a) the prior task submitted for this same caller is still actively progressing
# (`task_is_active()` — drafting/review/security/verify/awaiting a promotion decision) AND (b)
# fewer than EGRESS_COOLDOWN_SECONDS (default 3600) have passed since it was submitted. Either
# condition alone ends the cooldown: a concluded task releases it immediately (no reason to keep
# waiting once a human has already decided or the pipeline has already given up), and the time
# window is a backstop independent of being able to read the task's state at all (e.g. if
# hermes-memory is briefly unreachable — fetch_task_state_or_none() then returns a sentinel
# `task_is_active()` treats as still-active, the conservative direction, with the time window as
# the only way out). All handlers now take `state` as a fourth argument (HANDLERS' own call
# signature, both source pollers updated) so a handler can read/write bridge-wide cursor state for
# exactly this kind of per-domain bookkeeping — minecraft-bots' own handler does not yet use it.
#
# 2.0.0 (2026-11-08) — FLEET_SELFREPAIR_DESIGN.md §8.4's genericity acceptance check (Phase 4):
# renamed from hermes-self-repair-minecraft-bridge.py. Registering a real second domain
# (egress-guard) surfaced a real genericity leak Phase 3 left behind: this file's own poll_once()
# only knew how to extract a Buzz topic from a detection_source string
# (`if not source.startswith("buzz:"): continue`) — a domain whose detection source is shaped
# differently (egress-guard's denials are hermes-memory `turns` rows, not Buzz messages) was
# registered in HANDLERS correctly but then silently skipped by the orchestration loop itself.
# §4.4's own original text already called for exactly one generic bridge ("not one bridge per
# domain"); this restructuring is what actually delivers that, rather than assuming the first
# domain's own shape was the general case. poll_once() now dispatches by a source's SCHEME (the
# part before the first `:`) to SOURCE_POLLERS, not just "buzz"; HANDLERS stays keyed by the full
# detection_source string exactly as before — no change to any domain's own registration or to any
# existing handler's own logic. Added `poll_domain_memory_turns_source()` (egress-guard's own
# shape: a durable, autoincrement-id cursor over hermes-memory's own sqlite `turns` table, read
# the same `ro_sqlite()`-style direct-sqlite way `hermes-fleetops-ui.py`'s own
# `read_egress_blocks()` already does, since there's no cheap live route for "give me only the
# turns after id N" otherwise) and `handle_egress_guard_denial()` (no model path-resolution call
# needed at all — `caller` already names the real offending script's basename; resolved against
# the real repo via the read tool's own `read` op across every allowlisted prefix, never guessed).
# Same bootstrap/budget protections as 1.1.0, generalized: `seek_to_end_memory_turns()` mirrors
# `seek_to_end()`'s own "seed at the current tip, never replay history" contract for this source
# shape, and the existing BudgetExhausted/MAX_SUBMISSIONS_PER_POLL mechanism is shared by every
# source poller, not reimplemented per scheme.
#
# hermes-self-repair-bridge — FLEET_SELFREPAIR_DESIGN.md §4.4's detection -> self-repair submission
# bridge, generic across every registered domain. The orchestration loop (poll_once()/main())
# iterates every domain whose switch is on (hermes_self_repair_domains.domain_switch_on()), looks
# up a poller by that domain's own detection_source SCHEME (SOURCE_POLLERS, keyed by the text
# before the first `:` — "buzz", "memory-turns"), and that poller looks up a handler by the domain's
# full detection_source string (HANDLERS). No concrete instance exists today — both domains built
# against this bridge have since been fully decommissioned, HANDLERS is empty, and domains.json
# registers nothing:
#
#   - "buzz:minecraft-ops" (domain #1, minecraft-bots) was removed 2026-12-05 as part of the
#     Minecraft botworld decommission: handle_minecraft_bots_buzz() and every helper exclusive to
#     it (triage-body parsing, signature/retry tracking, emitter location, the model path-
#     resolution call, the fix+test "completeness" linking, OOM/process-exit deferral, the
#     seen/outage logging) are gone, along with the ROUTER_URL/MIN_SEVERITY/SIGNATURE_*/
#     MAX_FILE_CHARS/SWEEP_SECONDS/OOM_GROUP_SECONDS/PROCESS_EXIT_DEFER_SECONDS/SEEN_LOG_SECONDS/
#     OUTAGE_NOTICE_SECONDS config they existed only to support.
#   - "memory-turns:egress-block" (domain #2, egress-guard) was removed 2026-12-06 as part of the
#     S40 Layer 3 (egress guard) fleet-wide decommission: handle_egress_guard_denial() and every
#     helper exclusive to it (build_egress_problem(), resolve_caller_path(),
#     egress_cooldown_active()/record_egress_submission(), task_is_active()/
#     fetch_task_state_or_none()) are gone, along with the EGRESS_GUARD_OWN_MODULE/
#     EGRESS_COOLDOWN_SECONDS/SELF_REPAIR_READ_TOOL config they existed only to support. Its own
#     detection source stopped being written the same date tools/hermes_egress_guard.py's
#     `_record_denial()` was archived, so removing the domain is not just cleanup -- there is
#     nothing left for it to detect.
#
# Both removals left domains.json's own entry removed too (see that file's `_comment` for each),
# unlike domain #1's own removal here, which left that step open at the time -- closed for both by
# the time domain #2 was removed. The generic dispatch loop (poll_once()'s own "unhandled
# detection_source — skipping, not guessing" branch, or simply nothing to iterate) degrades
# gracefully with zero domains registered.
#
# Any future domain with a still-differently-shaped detection source registers its own entry in
# SOURCE_POLLERS (if the shape is new) and HANDLERS (always) — this file's own poll_once() does not
# change for that either. If a third domain's own shape ever again breaks that, FLEET_SELFREPAIR_
# DESIGN.md §8.4's check has done its job a second time.
#
# **This bridge is the only thing that can feed self-repair automatically, for any domain** --
# chat and hermes-dispatch.py still cannot (Step 8's own boundary, preserved). It is gated
# per-domain by that domain's own self_managed switch (domains.json).
#
# Usage: a long-running poll loop (python3 hermes-self-repair-bridge.py), same shape as
# hermes-self-repair-apply.py/-generate.py -- meant to run as a systemd service
# (hermes-self-repair-bridge.service, alongside this file).
#
# Config:
#   BUZZ_URL/BUZZ_TOKEN, MEMORY_URL/MEMORY_TOKEN   required, same as every other self-repair piece
#   MEMORY_DB                   default /mnt/hermes-data/memory/memory.db -- direct read-only
#                               sqlite access for the memory-turns source poller: no cheap live
#                               route for "turns after id N" otherwise
#   POLL_SECONDS                default 20 -- how often each on-switch domain's source is polled
#   MAX_SUBMISSIONS_PER_POLL    default 3 -- a per-cycle safety valve shared by every source, not
#                               §6's own still-open "daily action cap" question
#   BRIDGE_STATE_DIR            default ~/.hermes/state/selfrepair-bridge -- durable cursor per
#                               source so a restart never re-processes old findings, and a source
#                               with no cursor yet is seeded at its current tip, never replayed
#                               from the beginning of its history

import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_self_repair_domains as domains_mod
import hermes_self_repair_notice as notice  # noqa: E402
import hermes_self_repair_outcomes as outcomes  # noqa: E402

SPARK_IP = os.environ.get("SPARK_LAN_IP", "10.129.1.15")
BUZZ_URL = os.environ.get("BUZZ_URL", f"http://{SPARK_IP}:8101").rstrip("/")
BUZZ_TOKEN = os.environ.get("BUZZ_TOKEN", "")
MEMORY_URL = os.environ.get("MEMORY_URL", f"http://{SPARK_IP}:8102").rstrip("/")
MEMORY_TOKEN = os.environ.get("MEMORY_TOKEN", "")
MEMORY_DB = os.environ.get("MEMORY_DB", "/mnt/hermes-data/memory/memory.db")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "20"))
MAX_SUBMISSIONS_PER_POLL = int(os.environ.get("MAX_SUBMISSIONS_PER_POLL", "3"))
now_fn = time.time  # the offline tests replace this
STATE_DIR = Path(os.environ.get(
    "BRIDGE_STATE_DIR", str(Path.home() / ".hermes" / "state" / "selfrepair-bridge")))
BRIDGE_AGENT = "selfrepair-bridge"
# "selfrepair" (not "selfrepair-bridge") deliberately -- the identity Buzz's own KNOWN_AGENTS
# allowlist already has registered (hermes-self-repair-generate.py's publish_result() already
# posts as this identity live), so this bridge needs zero live hermes-buzz.py config change to
# work. hermes-memory's own "agent" field (BRIDGE_AGENT above) is unconstrained free text, so that
# one IS its own honest, distinct identity.
BUZZ_FROM = "selfrepair"


class BudgetExhausted(Exception):
    """Raised by a handler when MAX_SUBMISSIONS_PER_POLL is already spent this cycle -- the
    finding that triggered it is left unprocessed (cursor not advanced past it), so it's retried
    next cycle rather than lost. Shared by every source poller, not reimplemented per scheme."""


def log(msg):
    print(f"[hermes-self-repair-bridge] {msg}", flush=True)


def _get(url, token=None, timeout=15):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _post(url, payload, token=None, timeout=15, extra_headers=None):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json", **(extra_headers or {})},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def ro_sqlite(path):
    """Same read-only, no-lock-risk connection every other direct-sqlite reader in this fleet
    already uses (hermes-fleetops-ui.py, hermes-self-repair-list.py)."""
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


# --- State (a cursor per source, durable across restarts) ---------------------------------------

def load_state():
    f = STATE_DIR / "state.json"
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text())
    except Exception:
        return {}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / "state.json").write_text(json.dumps(state))


def task_exists(task_id):
    try:
        _get(f"{MEMORY_URL}/tasks/{task_id}", MEMORY_TOKEN)
        return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise


def submit_task(path, problem):
    """Same {"path", "problem"} spec shape and Buzz pointer-envelope
    hermes-self-repair-submit.py's own build_task()/submit() already use, with an honest
    "selfrepair-bridge" hermes-memory agent (instead of submit.py's "operator") and the already-
    KNOWN_AGENTS-registered "selfrepair" Buzz identity (see BUZZ_FROM's own comment above)."""
    import uuid
    task_id = uuid.uuid4().hex[:16]
    spec = json.dumps({"path": path, "problem": problem})
    turn = _post(f"{MEMORY_URL}/turns", {
        "task_id": task_id, "agent": BRIDGE_AGENT, "role": "user", "raw": spec,
    }, MEMORY_TOKEN)
    _post(f"{BUZZ_URL}/messages", {
        "from": BUZZ_FROM, "topic": "selfrepair", "task_id": task_id, "memory_ref": f"turn:{turn['id']}",
    }, BUZZ_TOKEN)
    return task_id


HANDLERS = {}


# --- "buzz" source poller (Buzz topic, seq-ordered) ----------------------------------------------

def seek_to_end_buzz(topic):
    """Advances to the current tip of `topic` without processing anything -- called once, the
    first time this topic is ever polled (no persisted cursor yet), so a freshly-enabled bridge
    reacts only to incidents from the moment it actually started, never replays weeks of history
    as a flood of real model calls and real task submissions on first boot."""
    since = 0
    while True:
        resp = _get(f"{BUZZ_URL}/messages/poll?topic={topic}&since={since}&limit=200", BUZZ_TOKEN)
        messages = resp.get("messages", [])
        if not messages:
            return since
        since = max(m.get("seq", 0) for m in messages)
        if len(messages) < 200:
            return since


def poll_domain_buzz_source(domain, source_rest, state, budget):
    topic = source_rest
    cursor_key = f"buzz:{topic}"
    if cursor_key not in state:
        try:
            seeded_at = seek_to_end_buzz(topic)
        except Exception as exc:
            log(f"seek_to_end_buzz failed for topic {topic!r}: {exc} — will retry next poll")
            return
        state[cursor_key] = seeded_at
        save_state(state)
        log(f"first run for topic {topic!r} — seeded cursor at seq={seeded_at}, will not replay "
            f"its history")
        return  # nothing to process this cycle -- only genuinely new messages arrive from here

    since = state[cursor_key]
    try:
        resp = _get(f"{BUZZ_URL}/messages/poll?topic={topic}&since={since}&limit=50", BUZZ_TOKEN)
    except Exception as exc:
        log(f"poll failed for topic {topic!r}: {exc}")
        return
    messages = resp.get("messages", [])
    if not messages:
        return
    handler = HANDLERS[domain["detection_source"]]
    for message in messages:
        try:
            handler(message, domain, budget, state)
        except BudgetExhausted:
            log(f"MAX_SUBMISSIONS_PER_POLL reached — leaving message seq={message.get('seq')} and "
                f"any later ones in topic {topic!r} for the next poll cycle")
            break
        except Exception as exc:
            log(f"handler failed on message seq={message.get('seq')}: {exc}")
        state[cursor_key] = max(state.get(cursor_key, 0), message.get("seq", 0))
    save_state(state)


# --- "memory-turns" source poller (hermes-memory sqlite `turns`, id-ordered) ---------------------

def fetch_memory_turns(task_id, after_id, limit):
    """Direct read-only sqlite, the same `read_egress_blocks()`-style reason every other reader of
    a sentinel-task_id turns stream in this fleet already has: no cheap live HTTP route exists for
    "turns for this task_id with id > N", only a 500-row-capped, non-id-filterable one."""
    conn = ro_sqlite(MEMORY_DB)
    try:
        rows = conn.execute(
            "SELECT id, raw FROM turns WHERE task_id = ? AND id > ? ORDER BY id ASC LIMIT ?",
            (task_id, after_id, limit),
        ).fetchall()
    finally:
        conn.close()
    out = []
    for row_id, raw in rows:
        try:
            payload = json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        out.append({"id": row_id, "payload": payload})
    return out


def seek_to_end_memory_turns(task_id):
    """Same contract as seek_to_end_buzz(): the current max `id` for this task_id, found without
    ever handing a single row to a handler."""
    conn = ro_sqlite(MEMORY_DB)
    try:
        row = conn.execute("SELECT max(id) FROM turns WHERE task_id = ?", (task_id,)).fetchone()
    finally:
        conn.close()
    return row[0] if row and row[0] is not None else 0


def poll_domain_memory_turns_source(domain, source_rest, state, budget):
    task_id = source_rest
    cursor_key = f"memory-turns:{task_id}"
    if cursor_key not in state:
        try:
            seeded_at = seek_to_end_memory_turns(task_id)
        except Exception as exc:
            log(f"seek_to_end_memory_turns failed for task_id {task_id!r}: {exc} — will retry next poll")
            return
        state[cursor_key] = seeded_at
        save_state(state)
        log(f"first run for memory-turns task_id {task_id!r} — seeded cursor at id={seeded_at}, "
            f"will not replay its history")
        return

    since = state[cursor_key]
    try:
        findings = fetch_memory_turns(task_id, since, 50)
    except Exception as exc:
        log(f"poll failed for memory-turns task_id {task_id!r}: {exc}")
        return
    if not findings:
        return
    handler = HANDLERS[domain["detection_source"]]
    for finding in findings:
        try:
            handler(finding, domain, budget, state)
        except BudgetExhausted:
            log(f"MAX_SUBMISSIONS_PER_POLL reached — leaving turn id={finding['id']} and any later "
                f"ones for task_id {task_id!r} for the next poll cycle")
            break
        except Exception as exc:
            log(f"handler failed on turn id={finding['id']}: {exc}")
        state[cursor_key] = max(state.get(cursor_key, 0), finding["id"])
    save_state(state)


SOURCE_POLLERS = {
    "buzz": poll_domain_buzz_source,
    "memory-turns": poll_domain_memory_turns_source,
}


def poll_once(state):
    budget = {"remaining": MAX_SUBMISSIONS_PER_POLL}
    for domain in domains_mod.load_domains():
        if not domains_mod.domain_switch_on(domain):
            continue
        source = domain.get("detection_source", "")
        if source not in HANDLERS:
            log(f"domain {domain.get('name')!r} is switched on but names an unhandled "
                f"detection_source {source!r} — skipping, not guessing")
            continue
        if ":" not in source:
            log(f"domain {domain.get('name')!r} names a detection_source {source!r} with no "
                f"'<scheme>:...' shape — skipping, not guessing")
            continue
        scheme, _, rest = source.partition(":")
        poller = SOURCE_POLLERS.get(scheme)
        if poller is None:
            log(f"domain {domain.get('name')!r} names an unhandled detection_source scheme "
                f"{scheme!r} — skipping, not guessing")
            continue
        poller(domain, rest, state, budget)


def main():
    if not BUZZ_TOKEN or not MEMORY_TOKEN:
        sys.exit("BUZZ_TOKEN and MEMORY_TOKEN are required")
    log(f"starting, poll every {POLL_SECONDS}s, "
        f"MAX_SUBMISSIONS_PER_POLL={MAX_SUBMISSIONS_PER_POLL}")
    state = load_state()
    while True:
        try:
            poll_once(state)
        except Exception as exc:
            log(f"poll_once failed: {exc}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
