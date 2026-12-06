# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-06, direct operator instruction ("Phase C").
This is Phase C of the same 3-phase decommission `infra/hermes-scheduled-jobs-archive-12-2026/
DECOMMISSION_INDEX.md` (Phase A) and `infra/hermes-guard-archive-12-2026/DECOMMISSION_INDEX.md`
(Phase B) belong to — see `CLAUDE.md` 1.6.0's own revision-history row for the full 3-phase
account. Scope is the entire self-managed detect → draft → cross-review → apply → verify → review →
human-pick mechanism `FLEET_SELFREPAIR_DESIGN.md` designed, not just the two domains it had
registered — both `minecraft-bots` (#1) and `egress-guard` (#2) had already been decommissioned
separately before this phase even started (2026-12-05 and 2026-12-06 respectively, both unrelated
to this 3-phase audit), leaving the mechanism itself live but with nothing left to detect or fix.
No in-flight task existed at teardown time, re-checked live against `hermes-memory`'s `tasks` table
immediately before stopping anything — every row across `selfrepair`/`selfrepair-apply`/
`selfrepair-promote`/`selfrepair-promote-gate` sat in a terminal state (`done`, `error`, `rejected`,
`blocked`, `unresolved`, `apply-failed`, `apply-submit-failed`, `awaiting-completeness`,
`incomplete`, `verify-failed`, `promoted`, `promotion-declined`), none of them a claimed/
in-progress state.

## What moved here

| Archive path | What it was |
|---|---|
| `tools/hermes-self-repair-generate.py`, `-generate-wrapper.sh` | Step 2: drafts a fix from a submitted task, cross-reviewed by coder/coder2 before being offered for apply |
| `tools/hermes-self-repair-apply.py`, `-apply-wrapper.sh` | Step 3: applies an approved draft, runs verify, reverts on failure |
| `tools/hermes-self-repair-bridge.py`, `-bridge-wrapper.sh` | Step 4.4: the generic detection→submission bridge, dispatching by a registered domain's detection-source scheme (`SOURCE_POLLERS`: `buzz`, `memory-turns`) |
| `tools/hermes-self-repair-promote-gate.py`, `-promote-gate-wrapper.sh` | Step 5: the promotion gate daemon — `TRANSITIONS`/`write_turn()`/`set_task_state()`, consumed live by `hermes-fleetops-ui.py` before this phase |
| `tools/hermes-self-repair-promote.py` | Hand-submitted-task promotion path (fetch/branch/cherry-pick onto `nas2-selfrepair/master`) |
| `tools/hermes-self-repair-open-pr.py` | Registered-domain promotion path — same fetch/branch/cherry-pick mechanics as `-promote.py`, against a draft PR branch + `gh pr create --draft` instead of `master` |
| `tools/hermes-self-repair-link.py` | Completeness-hook linking for domains registering a "two linked tasks" completeness rule (only `minecraft-bots` ever used this) |
| `tools/hermes-self-repair-list.py`, `-read.py`, `-status.py` | Read-only task inspection CLIs |
| `tools/hermes-self-repair-submit.py` | Hand-submission CLI for out-of-registered-domain tasks |
| `tools/hermes-self-repair-verify.py`, `-verify-live.py` | Offline and live verify-step harnesses |
| `tools/hermes-self-repair-reminder.py` | Daily FleetOps reminder of open tasks awaiting a human promote/skip decision — its timer/service were already inactive/disabled before this phase, cleaned up in the same pass |
| `tools/hermes-self-repair-sync.sh` | `hermes-self-repair-sync.timer`'s script — periodic `nas2-selfrepair` ↔ `origin` sync, the same mechanism `selfrepair-sync-conflict-resolved-20261202` (prior session) fixed a real merge conflict in |
| `tools/hermes_self_repair_domains.py` | The domain registry (`domains.json` loader/validator) — imported directly by `hermes-fleetops-ui.py` before this phase's edit |
| `tools/hermes_self_repair_outcomes.py` | Outcome-log reader/aggregator — imported directly by `hermes-fleetops-ui.py` before this phase's edit, backing the funnel/effect panels |
| `tools/hermes_self_repair_completeness.py` | The completeness-hook engine (§4.3) consumed by `-apply.py` and `-link.py` |
| `tools/hermes_self_repair_notice.py` | Shared FleetOps-notice helper used by `-generate.py`/`-bridge.py` — not named in the governing plan's own file count, found live via `ls` and archived alongside the rest once confirmed self-repair-specific |
| `infra/hermes-self-repair/README.md` (8.0.0), `allowlist.json`, `domains.json`, `tests/` (8 files) | Install docs (closed with a decommission banner before the move, matching the `infra/hermes-guard/README.md` 5.0.0 precedent), path allowlist, domain registry data, and the full offline test suite |
| `infra/hermes-self-repair/hermes-self-repair-*.service`, `-sync.timer` | Repo copies of the live systemd units (the installed `/etc/systemd/system/` copies were deleted outright — see below, not archived) |
| `FLEET_SELFREPAIR_DESIGN.md` (2.0.0) | The full design document (§1-§9) — closed with a decommission Status line before the move, matching the README precedent |
| `skills/fleet-selfrepair-review/SKILL.md` | The daily PR-review procedure skill — confirmed self-repair-pipeline-specific end to end (reads `read_selfrepair_tasks()`, drives `hermes-self-repair-list.py`/`-open-pr.py`/`-status.py`); never actually scheduled live (§9 Phase 2 note), so no live cron needed removal |

## Edited in place, not archived

| File | What changed |
|---|---|
| `tools/hermes-fleetops-ui.py` (2.32.0 → 3.0.0, major) | Removed the entire `/selfrepair` tab: nav entry, `SELFREPAIR_GATE`/`load_selfrepair_gate()`, `MAX_SELFREPAIR_ROWS`, `SELFREPAIR_ACTION_LABELS`, `read_selfrepair_tasks()`, `selfrepair_decide_unavailable()`, `selfrepair_legal_actions()`, `apply_selfrepair_decision()`, `apply_selfrepair_decisions()`, `selfrepair_bulk_bar()`, `diff_preview()`, `render_selfrepair()`, `selfrepair_funnel()`/`selfrepair_effect()`/`render_selfrepair_funnel()`, `page_selfrepair()`, the `/selfrepair` and `/selfrepair/decide` routes, and the `hermes_self_repair_domains`/`hermes_self_repair_outcomes` imports. `do_POST()`'s `apply_fn` ternary collapsed to unconditional `apply_decisions` now that `/backlog/decide` is the only remaining write route reaching that dispatch code. Major bump: this reverses live write-path behavior, matching `hermes-router.py`'s own 4.0.0 precedent from Phase B. |
| `infra/hermes-fleetops-ui/tests/test_fleetops_ui.py` (2.26.0 → 2.27.0) | Removed `FakeSelfRepairGate`, `check_selfrepair_funnel()`, `check_selfrepair_gate_contract()`, `check_selfrepair_decisions()`, `check_selfrepair()`, `_check_selfrepair_body()`, and their four call sites in `main()`. Fixed `check_write_surface()`'s `expected_routes`/label for one fewer route. Left two unrelated generic "selfrepair"-as-sample-foreign-agent-id fixtures untouched in `check_backlog()`/`check_decisions()` — confirmed via inspection they don't import the real module. |

No other file needed an edit — `hermes-router.py` was already fully decoupled from self-repair
(confirmed zero references before this phase started), and the grep-based safety check run before
archival found no file outside the self-repair pipeline itself, `hermes-fleetops-ui.py`, or its own
test files importing any of `hermes_self_repair_notice`/`_completeness`/`_domains`/`_outcomes`.

## Explicitly NOT archived — stays live

- **`self-remediate` skill** (`skills/self-remediate/SKILL.md`) — read in full before deciding;
  tied to the separate hourly Sintra/Amy status-exchange mechanism (`hermes-remediate.sh`,
  `infra/hermes-remediate/allowlist.json`, `~/.hermes/self-repair-index.md` local log), confirmed
  unrelated to the generate/apply/verify/promote pipeline this phase removed, despite the
  name-similarity the governing plan itself flagged as worth checking.
- **`reflector` role** — confirmed not called by any self-repair code at all, in either direction.
- **`tools/hermes-node-baseline-scan.py`** — unrelated shared recommendation-lifecycle schema in
  hermes-memory; nothing here calls into it or is called by it.

## What was deleted outright, not archived

Live infrastructure installs on `dgx-spark`, not repo-tracked files — done in this same pass,
before any code was moved or committed, matching Phase A/B's own established sequencing:
- `/etc/systemd/system/hermes-self-repair-apply.service`, `-bridge.service`, `-generate.service`,
  `-promote-gate.service` — stopped, disabled, unit files removed.
- `/etc/systemd/system/hermes-self-repair-sync.timer` — stopped, disabled, unit file removed
  (`-sync.service` itself was already `inactive`/`static`, triggered only by the timer; its unit
  file was removed in the same pass for completeness, no separate stop needed).
- `/etc/systemd/system/hermes-self-repair-reminder.service`, `-reminder.timer` — found already
  `inactive`/`disabled` (the governing plan's own snapshot was slightly stale here too — it expected
  the timer still `enabled`; live re-check on 2026-12-06 found it already `disabled`). Unit files
  removed in the same cleanup pass regardless, since they were still sitting on disk pointing at a
  script about to move.

No live-unit-removal side effect was expected or observed here, unlike Phase B's Guard teardown —
none of these services send an alert on stop/disable, so this phase's live teardown and its code
archival/commit did not need the same strict "teardown before push" ordering Phase B's sequencing
note called for (confirmed by grep: neither `hermes-restart-fleet.sh` nor `hermes-repo-sync.sh`
reference any self-repair unit). The teardown was still done before this commit, as a matter of
consistency with the established pattern, not because skipping that order here would have broken
anything.

## Confirmed untouched

`self-remediate` skill and `reflector` role (above); Phase A's own archived scheduled jobs; Phase
B's own archived HermesGuard files; `minecraft-bots`' and `egress-guard`'s own separate, earlier
decommissions (2026-12-05 and 2026-12-06 respectively) and their archives, already complete before
this phase started.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-06 | Created as part of this Self-Repair Pipeline decommission — Phase C of the 3-phase V5-capability audit. |
