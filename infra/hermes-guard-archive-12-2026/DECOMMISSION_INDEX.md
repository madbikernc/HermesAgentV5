# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-06, direct operator instruction ("remove
HermesGuard integration with The Firmament"). This is Phase B of the same 3-phase decommission
`infra/hermes-scheduled-jobs-archive-12-2026/DECOMMISSION_INDEX.md` (Phase A) belongs to — see
`HermesAgentV6/Revision_Histories.md`'s `V5_CAPABILITY_REIMPLEMENTATION_PLAN.md` section for the
third (Self-Repair Pipeline, Phase C, not yet started). Scope is both screening layers: Layer 1
(`hermes_injection_guard.py`, in-process regex/pattern scanner) and Layer 2 (`hermes-guard.py`, the
HTTP classifier service on port 8096) — Layer 1 was never a separate decision point from Layer 2 in
`HermesAgentV6/V5_CAPABILITY_REIMPLEMENTATION_PLAN.md`, both are the one "HermesGuard" identity the
original request named.

`hermes-screen.py` is archived in the same move, for a reason specific to it: its entire purpose is
exposing HermesGuard's own `classify()` verdict as a Buzz-callable topic (`screen`). There is no
"gate call to strip while leaving the rest" for this file the way there is for the 16 ordinary
callers below — once HermesGuard itself is gone, the whole file is purposeless, and leaving it live
would mean it crash-loops on import the moment `hermes_injection_guard.py` is no longer on disk.

## What moved here

| Archive path | What it was |
|---|---|
| `tools/hermes_injection_guard.py` | Layer 1: in-process deterministic regex/pattern scanner (`scan()`/`scan_messages()`/`severity()`/`overall_severity()`/`log_event()`/`recent_counts()`/`init_db()`) |
| `tools/hermes-guard.py`, `-wrapper.sh` | Layer 2: the HTTP classifier service (port 8096, `/classify`), its systemd wrapper |
| `tools/hermes-guard-eval.py` | The 36-case offline accuracy/latency harness measuring Layer 1/Layer 2 against curated attack/benign text |
| `tools/hermes-guard-report.py`, `-wrapper.sh` | Daily 07:45 blocked-call digest, posted to FleetOps, attributing blocks to callers by prompt-template shape |
| `tools/hermes-screen.py`, `-wrapper.sh` | Buzz `screen`-topic subscriber exposing HermesGuard's L1+L2 verdict on demand — decommissioned alongside HermesGuard itself, not stripped, since it has no function once HermesGuard is gone |
| `infra/hermes-guard/README.md`, `hermes-guard.service`, `hermes-guard-report.service`, `hermes-guard-report.timer`, `tests/test_guard_llm.py`, `tests/test_guard_report.py` | Install docs, systemd units' repo copies, and offline test coverage |
| `infra/hermes-screen/hermes-screen.service` | Its systemd unit's repo copy |

## Edited in place, not archived — Guard calls/integration stripped, rest of the file kept

16 caller scripts had their Layer 1 + Layer 2 calls removed (import, config constants, the
blocking `screen()`/`guard_classify()` call site, verdict logging):
`hermes-rag-mcp.py` (bespoke — its own `_layer2_classify()`/`_screen()` block),
`hermes-feed-reader.py` (Layer-1-only caller), `hermes-self-repair-generate.py`, `hermes-probe.py`,
`hermes-reolink.py`, `hermes-media.py`, `hermes-retrieve.py`, `hermes-logs.py`, `hermes-dualcoder.py`,
`hermes-game-admin.py`, `hermes-websearch.py`, `hermes-rag-discovery-acquire.py`, `hermes-code.py`,
`hermes-status.py`, and the two more that round out 16 via the mechanical 13-file pattern
documented in each file's own changelog header.

Downstream integration points, also edited rather than archived:

| File | What changed |
|---|---|
| `hermes-router.py` (3.0.1 → 4.0.0, major) | Removed `GUARD_URL`/`GUARD_TOKEN`/`MEMORY_URL`/`MEMORY_TOKEN` config, the `hermes_injection_guard` import, `guard_classify()`, `memory_log_guard_verdict()`, `KNOWN_SAFE_FIXED_PROMPTS`, the `/guard/stats` route, and `do_POST()`'s Layer 1 scan + Layer 1/Layer 2 block/flag branches. `send_email()`/`EMAIL_PASSWORD` deliberately left in place as harmless dead code, matching Phase A's own precedent of not scope-creeping into unrelated now-dead infra. |
| `hermes-fleet-health.py` (1.7.1 → 1.8.0) | Removed `guard_status()` (read `/guard/stats`, now gone), the `"guard"` key from `build_report()`, and the "Injection guard — last 24h" section from `render_text()` |
| `hermes-fleetops-ui.py` (2.31.0 → 2.32.0) | Removed the "Injection guard — last 24h" panel from `render_system_status()` and its two cosmetic mentions |
| `hermes_benchmark_common.py` (1.6.0 → 1.7.0) | Removed `fleet_guard`/`fleet_guard_latency` from `ALL_SUITES`; `check_tier2_gate()`'s `suite` parameter lost its `="fleet_guard"` default (now required — there is no longer a privileged default Tier 2 suite) |
| `hermes-bakeoff-typesafe.py` (1.2.0 → 1.3.0) | Removed the entire `guard` bake-off task (`GUARD_MODEL_DIR`, `GUARD_CASES`, `run_guard()`) and 4 `DISPATCH_CASES` entries gold-labelled `"screen"` |
| `hermes-latency-eval.py` (1.1.0 → 1.2.0) | Removed the `"guard"` benchmarked role (fixture, `build_call_fn()` branch, `_SUITE_KEY` entry, `--role` choice) — a separate, direct-to-backend latency target for `hermes-guard.py`, distinct from `hermes-router.py`'s own `ROLES` dict, which never had a `"guard"` entry |
| `hermes-dispatch.py` (→ 1.6.0) | Removed `"screen"` from `VALID_TARGETS`/`TOPIC_DESCRIPTIONS` — its only subscriber, `hermes-screen.py`, is gone, and a routable topic with no subscriber would hang a request instead of failing clearly |
| `hermes-buzz.py` (→ 2.0.26) | Removed `"screen"` from `KNOWN_AGENTS`/`KNOWN_TOPICS` |

Test files fixed for the above (regressions caught by running each tool's own test suite, not by
`py_compile` alone):
`infra/hermes-rag/tests/test_discovery_acquire.py`, `infra/hermes-feed-reader/tests/test_feed_reader.py`,
`infra/hermes-self-repair/tests/test_generate.py`, `infra/model-benchmark/tests/test_schema_unification.py`,
`infra/model-benchmark/tests/test_promotion_gate.py`, `infra/model-benchmark/tests/test_latency_eval.py`,
`infra/hermes-fleetops-ui/tests/test_fleetops_ui.py`.

## Explicitly NOT archived — stays live

- **`hermes-fabrication-guard.sh`, `hermes-session-cap-guard.sh`, `session-guardian.sh`** — "guard"
  in the name, unrelated system: these are session/fabrication safety scripts, not HermesGuard.
- **`hermes-node-baseline-scan.py`, `hermes_alert_common.py`, `hermes_egress_guard.py`** — unrelated
  shared modules other active jobs still use; nothing here calls into HermesGuard.
- **`hermes-benchmark-compare.py`** (→ 1.1.1, cosmetic only) — its live `--gate` CLI flag already
  always passed `suite` explicitly, with no default of its own, so `check_tier2_gate()`'s dropped
  `"fleet_guard"` default needed no behavior change here; only `--gate`'s own `--help` example
  string (`"e.g. fleet_guard"`, now `"e.g. fleet_coder_fix"`) was stale and fixed.

## What was deleted outright, not archived

Live infrastructure installs on `dgx-spark`, not repo-tracked files — **not yet done as of this
commit**, pending operator go-ahead (see note below):
- `/etc/systemd/system/hermes-guard.service`, `hermes-guard-report.service`, `hermes-guard-report.timer`
- `/etc/systemd/system/hermes-screen.service`

**Sequencing note, found live during this phase's execution:** the plan this phase resumed assumed
`hermes-guard.service` was already inactive (a stale 2026-10-09 boot-ordering race). Re-checked live
on 2026-12-06: it is actually active, 14h uptime, actively classifying real traffic from the
still-live (pre-this-commit) `hermes-router.py`.

The live teardown must happen **before** this commit reaches `dgx-spark`, not after — matching
how `infra/hermes-scheduled-jobs-archive-12-2026/DECOMMISSION_INDEX.md`'s own 4 jobs were
sequenced ("stopped, disabled, and their installed unit files removed... before this commit was
pulled onto the node"). Pulling first is the worse order: `dgx-spark` autopulls on its own timer
(`hermes-repo-autopull.timer` -> `hermes-repo-sync.sh` -> `hermes-restart-fleet.sh`), outside this
session's direct control, and once this commit lands `tools/hermes-guard.py` no longer exists at
the path `hermes-guard.service`'s still-installed unit file points to — the next automated
restart would then fail to start it outright. Tearing the live units down first only costs one
spurious, self-resolving "Layer 2 guard unreachable" alert (Matrix + email) from the still-live
old `hermes-router.py`'s fail-open path, a real but minor and expected side effect, not a failure.
**Disabling/removing those live units was deliberately not done in this same pass** — it sends a
real alert email, a visible side effect worth the operator's explicit go-ahead first.

## Confirmed untouched

The 3 unrelated "guard"-named scripts above; every benchmark-history entry already written under
`fleet_guard`/`fleet_guard_latency` before this change (historical data, not rewritten); `reflector`
role and the `self-remediate` skill (not HermesGuard-dependent, confirmed during the same session's
broader V5-capability audit); Phase A's own archived scheduled jobs.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-06 | Created as part of this HermesGuard (Layer 1 + Layer 2) + `hermes-screen.py` decommission. |
