# HermesAgentV5 — Project Instructions

**Version:** 1.10.0

These instructions extend the global Claude Code instructions for work specifically within this project.
This project is the successor to `../HermesAgentV4`, which is itself the successor to `../HermesAgentRedo`.
Both predecessors are kept on disk **in full, permanently**, as reference and salvage sources — not deleted,
not depended on.

## Versioning — enforced on every file, including markdown

Inherited unchanged from `HermesAgentV4`/`HermesAgentRedo`. Every file in this project carries its own
semantic version (`MAJOR.MINOR.PATCH`), independent of every other file's version.

**Where the version lives:** a `**Version:** X.Y.Z` line immediately below the file's H1 title.

**Bump on every edit to a file, as part of the same change — never deferred:**
- **Patch**: wording/typo/formatting fixes, small clarifications that don't change meaning.
- **Minor**: new section, new phase, new guidance or factual detail added, without invalidating prior content.
- **Major**: a restructuring, a reversal/replacement of prior guidance, or any rewrite that changes a
  document's meaning or scope.

**Record every bump** in a `## Revision History` table at the bottom of the file
(`| Version | Date | Change |`) — append a row, never rewrite prior rows. Dates are absolute (`YYYY-MM-DD`).

**Exception: any file loaded into a live agent's context on every request carries a `**Version:**` line and
no Revision History table.** In V5 that means `agents/*/PROMPT.md` (the successor to V4's
`DesignFiles/*/SOUL.md`). A narrated changelog costs context budget on every single request and has zero
operational value to the agent reading it live — it belongs in `IMPLEMENTATION_PLAN.md` or `git log`.

**Baseline:** every file's content as of 2026-08-29 is versioned `1.0.0` — the point this project started.

## Benchmark evaluation — every new skill or tool for an agentic platform

Any skill, tool, or capability built for The Firmament, or for any other agentic platform shaped like it
(a router/dispatcher fronting role-specific model backends, Hermes's own shape), must, in the same change,
be evaluated against `FLEET_BENCHMARK_DESIGN.md`'s gap structure (§4) for whether it needs a new benchmark
scenario. "Evaluated" does not mean "a working benchmark must be built" — S39 is still planned, not
executed, gated on operator sign-off (S39a) — it means the call gets made and recorded, never silently
skipped:

- Does the role this capability touches already have Tier 1 coverage (§2/§6)? If not, that's a gap worth
  naming the same way gaps 1-8 were found — by checking against existing coverage, not invented.
- If the work is coding capability on `coder`/`coder2` specifically — a tool genuinely built from a real
  requirement, or a real bug found and fixed in one — it is exactly the shape §6.7 (`fleet_coder_fix`)/§6.8
  (`fleet_coder_build`) draw their corpus from. Add the commit to that design doc's own candidate table
  (file, commit hash, one-line requirement/symptom) the same way the existing nine fix / eight build
  examples were sourced, so a future S39 build starts from a grown pool instead of zero.
- State the call either way — needs a scenario, or doesn't, and why — in the commit message or PR
  description. A decision made silently is indistinguishable from a decision never made.

## Implementation plans — a phased status table, kept current

Any implementation-plan-shaped document — a dedicated `IMPLEMENTATION_PLAN.md`-style file, or a
design doc's own rollout/build-order section — ends with a table of its phases or steps, carrying
at minimum `Status` and `Date` (`YYYY-MM-DD`) columns, e.g. `| Phase | Status | Date | Notes |`.
This table sits at the end of the document, immediately before the file's own `## Revision
History` table — Revision History stays the true final section (per the versioning rule above),
since the two tables track different things: Revision History records what changed about the
document itself; this table records what changed about the plan the document describes.

Whenever a phase or step is started, progressed, or completed, update that row in the same change
— never deferred to a later pass. Status values are free text but stay consistent within one
document (e.g. `not started` / `in progress` / `blocked` / `done`).

## Inherited non-negotiables

`../HermesAgentRedo/LESSONS_LEARNED.md` is **forked into this repo** at `LESSONS_LEARNED.md` rather than
referenced across two sibling checkouts (V4 left this unresolved as its §9 risk 5; a three-hop reference
chain settles it). Its standing rules (§6), platform gotchas (§7), and security findings (§9–§10) apply here
in full and are not re-derived.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-08-29 | Initial versioned baseline — versioning convention inherited from `HermesAgentV4`. |
| 1.1.0 | 2026-09-24 | Added the Minecraft-bots rule: every behavior fix ships with unit/live/baseline tests. |
| 1.2.0 | 2026-10-20 | Direct operator request: added the benchmark-evaluation rule — any skill/tool built for The Firmament or a similarly-shaped agentic platform must be evaluated against `FLEET_BENCHMARK_DESIGN.md`'s gap structure for whether it needs a new benchmark scenario, call recorded either way. Also fixed a real structural bug found while editing this exact area: the Minecraft-bots rule had been spliced into the middle of the "record every bump" sentence at some point, breaking both into malformed headings — restored as two separate, correctly-headed sections. |
| 1.3.0 | 2026-11-07 | Direct operator request: added the implementation-plans rule — any implementation-plan-shaped document (a dedicated plan file, or a design doc's rollout/build-order section) ends with a phased status table (`Status`/`Date` columns at minimum), placed immediately before the file's own Revision History table, updated in the same change whenever a phase starts, progresses, or completes. |
| 1.4.0 | 2026-12-05 | Removed the Minecraft-bots rule: the bot fleet and its test system (`services/minecraft-bots/`) were decommissioned this date — dead policy with no subject left to govern. See `MINECRAFT_BOTS_RESTART_PLAN.md`'s own final phase row (archived to `services/minecraft-bots-archive-12-2026/`) for the decommission's full account. |
| 1.5.0 | 2026-12-06 | Direct operator request: decommissioned 4 scheduled jobs found still live despite being marked `Defer` in `HermesAgentV6/V5_CAPABILITY_REIMPLEMENTATION_PLAN.md` — `hermes-model-scout` (+ its always-on decision-gate daemon), `hermes-model-watch`, LinodeMercury Watch (fleet-side puller only — the Linode-side scan units stay live), and Game-Server-Monitor's scheduled job (its script stays, still shared with the live `game-server-monitor` skill). Archived to `infra/hermes-scheduled-jobs-archive-12-2026/`, see that directory's own `DECOMMISSION_INDEX.md`. First (smallest) of 3 phases from the same audit; the other two (HermesGuard, Self-Repair Pipeline) are larger and tracked separately. |
| 1.6.0 | 2026-12-06 | Phase B of the same 3-phase decommission: HermesGuard (Layer 1 `hermes_injection_guard.py` + Layer 2 `hermes-guard.py`) removed fleet-wide, plus `hermes-screen.py` (a Buzz-topic wrapper around HermesGuard's own `classify()`, purposeless once HermesGuard is gone). 16 caller scripts, `hermes-router.py` (4.0.0, major), `hermes-fleetops-ui.py`, `hermes-fleet-health.py`, `hermes_benchmark_common.py`, `hermes-bakeoff-typesafe.py`, `hermes-dispatch.py`, and `hermes-buzz.py` had their screening calls/integration stripped; 7 test files fixed for regressions the stripping caused, caught by actually running each suite, not just `py_compile` (including, incidentally, a from-Phase-A regression in `test_fleetops_ui.py` that had been silently crashing that whole suite before any of its later checks could run — `hermes-model-scout-gate.py`'s archival left `load_gate()` permanently unable to succeed, and several of that suite's own checks still assumed it could). Archived to `infra/hermes-guard-archive-12-2026/`, see that directory's own `DECOMMISSION_INDEX.md`. Live teardown on `dgx-spark` deliberately not yet done, pending operator go-ahead: `hermes-guard.service` turned out to be actively serving real traffic (the plan's "already inactive" snapshot was stale). It must be disabled and its unit files removed *before* this commit reaches `dgx-spark`, not after — `dgx-spark` autopulls on its own timer outside this session's control, and pulling first would leave the live unit pointing at a `tools/hermes-guard.py` that has already moved, so the next automated restart would fail to start it outright. Tearing the units down first only costs one spurious, self-resolving "Layer 2 guard unreachable" alert (Matrix + email) from the still-live old router's fail-open path — a real side effect, so it waits for explicit confirmation rather than happening unprompted. |
| 1.7.0 | 2026-12-06 | Phase C (final) of the same 3-phase decommission: the entire Self-Repair Pipeline removed fleet-wide — not just its two registered domains (`minecraft-bots`, `egress-guard`), which had already been decommissioned separately and earlier, each unrelated to this audit. Live teardown on `dgx-spark` done in this same pass (no alert side effect here, unlike Phase B, so no operator go-ahead gate was needed for sequencing): stopped+disabled+removed unit files for `hermes-self-repair-apply.service`, `-bridge.service`, `-generate.service`, `-promote-gate.service`, `-sync.timer` (all found live/enabled, contra nothing stale this time), plus cleaned up `-reminder.service`/`-reminder.timer` (found already inactive/disabled, one tick staler than the plan's own "still enabled" assumption — the third time this audit caught a stale plan snapshot, not the first). All 23 `tools/hermes-self-repair-*`/`hermes_self_repair_*` files, `infra/hermes-self-repair/` (README bumped to 8.0.0 with a closing status banner), `FLEET_SELFREPAIR_DESIGN.md` (bumped to 2.0.0, same banner pattern), and `skills/fleet-selfrepair-review/` (confirmed self-repair-specific) archived to `infra/hermes-self-repair-archive-12-2026/`, see that directory's own `DECOMMISSION_INDEX.md`. `hermes-fleetops-ui.py` (3.0.0, major — reverses live write-path behavior) lost its entire `/selfrepair` tab; its test file fixed to match (2.27.0), no new regressions after an actual suite run. `self-remediate` skill and `reflector` role independently re-confirmed unrelated and left untouched. This closes the 3-phase decommission started at 1.5.0. |
| 1.7.1 | 2026-12-06 | Correction to 1.7.0's own last sentence: a broader post-commit grep sweep found `hermes-buzz.py` still carried dead `selfrepair`/`operator` Buzz identities (removed, 2.0.27) and that `hermes-self-repair-reminder.py` was never actually part of the removed pipeline — it's a long-dead, unrelated `self-remediate` artifact that merely shared its name (see `infra/hermes-self-repair-archive-12-2026/DECOMMISSION_INDEX.md` 1.1.0). `self-remediate`'s actual mechanism (the hourly status exchange, its decision-tree skill, `hermes-remediate.sh`) remains fully untouched; only that one dead reminder was swept up. Landed in a follow-up commit, not an amend, per the standing no-amend-unless-asked default. |
| 1.8.0 | 2026-12-06 | Direct operator request: a fleet-wide audit for model roles/services with no active caller found `hermes-tts` (Kokoro-82M TTS, `spark-2`) had none — only status/health reporting and the generic manual CLI ever reached it. Removed from the fleet: live container, systemd unit, and both `ufw` rules torn down on `spark-2` (found actually running, 17h uptime, contrary to `IMPLEMENTATION_PLAN.md`'s stale "never started" snapshot); its Docker image exported and copied to NAS2 rather than deleted with no copy anywhere, same purpose `hermes-model-archive.py` serves for every GGUF model file on this fleet. Unlike every other decommission this session, `infra/hermes-tts/README.md` was deliberately kept in place, unarchived and bumped only to 1.1.0 — direct operator instruction to keep the backing documentation available for future use, since it is itself a working recreate checklist. `tools/hermes-status.py` (1.6.0) and `tools/hermes-model-scan.py` (1.9.0) had their `tts` reporting/scan-candidate entries removed to match. `IMPLEMENTATION_PLAN.md` (3.96.0) had both open findings that tracked this (§4.5, S24 finding 3) resolved in place. Benchmark-evaluation call: not needed — `hermes-tts` was never a `hermes-router.py` chat-completions role, so none of `FLEET_BENCHMARK_DESIGN.md` §4's gaps apply, and this is a removal, not a new capability. |
| 1.9.0 | 2026-12-08 | Direct operator request to retire `hermes-session-cap-guard.sh` while restoring Wave 4 of `HermesAgentV6/Migration_Plan.md` — found live that this guard's target (the dual-persona Matrix gateway it watched) was never actually retired despite `V5_CAPABILITY_REIMPLEMENTATION_PLAN.md`'s own "retired 2026-08-29" claim: a real `gateway run` process has been running continuously on `spark` since 2026-12-05. Retiring the cap guard does not touch that gateway — flagged to the operator as a separate finding, not acted on. Before archiving anything, cleared an explicit, code-level "do not retire" gate: `tools/hermes-memory.py`'s own header (and `infra/hermes-memory/README.md` §0/§3) required recall against `hermes-memory` to be verified per V4 S11's bar first — a fact written in one session, recalled in a genuinely separate session with zero shared context, confirmed by a direct `sqlite3` query against the real store, never by self-report (`nano` fabricated that exact claim twice in V4 S11). Exercised live for real, not assumed already satisfied by Wave 3's earlier informal round-trip: wrote a unique phrase, recalled it by semantic search alone in a separate process, cross-checked the same row via raw `sqlite3` — all three agreed. `hermes-session-cap-guard.sh` and its two per-persona systemd units (already `disabled`/`inactive` fleet-wide, a leftover of Wave 2's stop sweep, not freshly stopped here) archived to `infra/hermes-session-cap-guard-archive-12-2026/`; their installed unit files removed outright from both `dgx-spark`/`dgx-spark2`. `tools/hermes-memory.py` (1.6.0) and `infra/hermes-memory/README.md` (1.2.0) updated past-tense to reflect the gate closing rather than left describing a standing instruction that no longer applies. Benchmark-evaluation call: not needed — same reasoning as 1.8.0's, this is a removal, not a new capability, and Session-Cap-Guard was never a `hermes-router.py`/dispatcher chat-completions role. |
| 1.10.0 | 2026-12-08 | Direct operator instruction, same session: "make sure the Matrix chat channel is still active... move it if needed" — this resolved 1.9.0's own carried-forward finding about the still-live gateway. Confirmed its placement on `spark` is already correct and that it has proper reboot survival (a **user** systemd unit, `enabled` with linger on — invisible to the system-level `systemctl list-unit-files` check the prior session ran, which is why "zero reboot-survival mechanism" was wrong). The channel was dead because `~/.hermes/config.yaml` still pointed `base_url` at the now-fully-retired `hermes-router.py`'s old `127.0.0.1:8080` address; repointed to `homed13`'s live V6 dispatcher. That alone didn't fix it: found and fixed two further real bugs in `homed13`'s dispatcher/vLLM stack, surfaced only once an actual tool-using, streaming client exercised the path for the first time — a dispatcher streaming bug that mis-surfaced as `502`s and, for GLM-aliased roles, almost certainly tripped one spurious, self-resolving health-monitor alert; and the `dispatch` role's vLLM backend never having been started with tool-calling enabled at all. Full account, including the live-infra fix details and the separately-discovered GLM-5.3-Flash backend outage (not fixed, out of scope), in `HermesAgentV6/Migration_Plan.md` 1.16.0. Benchmark-evaluation call: needed this time — enabling tool-calling on `dispatch` is a genuinely new capability with no ground truth in `FLEET_BENCHMARK_DESIGN.md`'s existing gaps; added as gap 9 there (1.19.0). |
