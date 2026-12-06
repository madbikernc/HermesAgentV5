# HermesAgentV5 — Project Instructions

**Version:** 1.5.0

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
