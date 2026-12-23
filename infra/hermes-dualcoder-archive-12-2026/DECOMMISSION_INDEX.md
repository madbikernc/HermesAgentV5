# Dual-Coder Review — Decommission Index

**Version:** 1.0.0

Direct operator instruction, 2026-12-22: "Make the role names honest to current state. Stop
masking old names on top of new capabilities." Fixing that masking fleet-wide
(`infra/hermes-dispatcher/dispatcher.py` 2.0.0 — see `CLAUDE.md`'s own revision history for this
date) surfaced that this feature's entire premise had already quietly stopped being true, not
just its naming: `tools/hermes-dualcoder.py`'s `review()` loop alternates `call_model("coder", ...)`
and `call_model("coder2", ...)` through the dispatcher's own `/v1/chat/completions` — and every
GLM-aliased role name (`super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst`) had
already been forwarding to the identical shared GLM-5.3-Flash TensorFold TP2 backend for some
time before this date. In practice, **the dual-coder review workflow has been comparing a model
against itself** — `coder`'s "draft" and `coder2`'s "review" were the same backend's own two
samples, not two independent models — for as long as that consolidation had been live, with
nothing surfacing it because the workflow's own disagreement-handling (round cap, tie-breaking
judge, `unresolved` escalation) degrades gracefully regardless of whether the two "reviewers" are
really different models.

`HermesAgentV7/IMPLEMENTATION_PLAN.md`'s already-decided target role layout (Conductor, Polymath,
Author, Orator, Transcribe, Observer, plus Journalist/Machinist) states plainly: "There is no
current plan for a separate `coder2` or `dualcoder` role; the live `coder`/`coder2` seats are not
part of this target layout." Given that, the honest fix is retirement, not a naming patch —
inventing a second real model to review against just to keep this skill's two-model premise true
would itself be a new instance of the same kind of masking this whole pass exists to stop.

## Why this was safe to archive without a live teardown

`hermes-dualcoder.service` was confirmed `disabled`/not-found fleet-wide during the preceding
same-day role-naming-honesty session (see `CLAUDE.md`'s 1.65.0 entry) — no live process, no
systemd unit to stop or disable on any node. Nothing was running; this archive only removes
tracked files that had no live counterpart left to touch.

## What moved here

- `tools/hermes-dualcoder.py` (1.3.0) — the orchestrator: draft/review/revise rounds, security
  review, meta-review, the tie-breaking Nous-judge escalation, and the `unresolved` terminal
  state this whole mechanism existed to produce honestly when two real models disagreed.
- `tools/hermes-dualcoder-wrapper.sh` — its systemd `ExecStart` wrapper (vault token fetch, env
  setup).
- `infra/hermes-dualcoder/README.md`, `infra/hermes-dualcoder/hermes-dualcoder.service`,
  `infra/hermes-dualcoder/tests/test_dualcoder.py` — its documentation, unit file, and test suite.
- `skills/dual-coder-review/SKILL.md` (1.2.1) — the user/agent-facing skill describing how to
  invoke it via the `dualcoder` Buzz topic.

## What was fixed elsewhere as a consequence, not moved here

- `tools/hermes-presenter.py` — removed the user-facing Matrix help-text bullet advertising "a
  bounded, multi-round coder/coder2 review-and-security-check loop" (real users could still read
  and ask for a feature that no longer does anything real).
- `tools/hermes-dispatch.py` — removed the `"dualcoder"` entry from the Buzz-topic classifier's
  own `VALID_TARGETS`/topic-description prompt text, so the live GLM-5.3-Flash classifier model
  can no longer route a new message to a dead topic with nobody subscribed to it.

## What was deliberately left alone, flagged instead of decided here

- **`infra/hermes-coder2/`** (README, `llama-coder2.service`, `start-coder2.sh`) — the actual
  GLM-4.7-Flash-Q4_K_M backend this fed into is still a real, live, on-demand service on Spark2
  (confirmed still running during the preceding session's audit, `CLAUDE.md` 1.65.0). This
  archive only removes the orchestrator that called it by the now-retired `coder2` dispatcher
  role name — the backend itself, and whether it's worth keeping running with its one real
  caller gone, is an infrastructure decision (stopping a live service) outside the scope of a
  naming-honesty pass. Left running, untouched.
- **`tools/hermes-dualcoder-precision-eval.py`** and `infra/model-benchmark/tests/
  test_dualcoder_precision.py` — the S44 benchmark harness that measured GLM-4.7-Flash's real
  1.000 score on `fleet_dualcoder_precision` against the original Muse-Glimmer `coder2`
  (`s39-glm47flash-beats-coder2-dualcoder` memory). This is historical benchmark evidence of a
  real bake-off that genuinely happened, not a live claim about current capability — left in
  place as a factual record, not archived.
- **`FLEET_BENCHMARK_DESIGN.md`'s own `fleet_dualcoder_precision` suite registration** and
  **`tools/hermes_benchmark_common.py`'s reference to it** — same reasoning: a benchmark suite
  name is a historical artifact of what was measured, not a claim that the capability it measured
  is still in production.
- **`tools/hermes-attention-reminder.py`'s `ATTENTION_STATES` default** (`{"unresolved"}`) — this
  was dualcoder's own escalation state and, as of this archival, has no other producer anywhere
  in the fleet, so this reminder's daily check will simply never fire going forward. Left
  unchanged rather than "fixed," since the code is still correct (a plain, generic, extensible
  set) and genuinely harmless when empty — if a future specialist ever needs the same
  "unresolved, needs a human" escalation shape, this mechanism is already there for it to reuse.

## Status

| Item | Status | Date |
|---|---|---|
| Archive dualcoder orchestrator, unit, tests, skill | done | 2026-12-22 |
| Remove live-facing traces (hermes-presenter.py, hermes-dispatch.py) | done | 2026-12-22 |
| Decide fate of `infra/hermes-coder2/`'s now-fully-orphaned backend | not started — flagged for operator | 2026-12-22 |

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial archival, direct operator role-naming-honesty request. |
