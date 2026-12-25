# Polymath-Ablit Trial & Benchmark Plan

**Version:** 2.0.0

**Status:** `[PLAN ONLY]` — nothing in this document has been deployed, downloaded, or loaded onto any
fleet host yet. Direct operator request, 2026-12-24, following the same session's research into
abliterated builds of `polymath` (GLM-5.3-Flash, the TensorFold TP2 backend on Spark1/Spark2).
**Superseding instruction, same day:** no off-fleet trial host exists for this candidate — the original
1.0.0 draft's recommended "Path A" is withdrawn, not merely deprioritized. The trial **must** load the
candidate in place of the live, promoted Mia-AI stock build on Spark1/Spark2, and **the fleet must be
able to service real requests using Polymath-Ablit for the duration of the evaluation** — this is not a
sandboxed test run with production untouched; it is a live cutover with the evaluation running
concurrently against real traffic. Every design below is rewritten around that constraint. This plan
still reuses this project's existing benchmark infrastructure (`FLEET_BENCHMARK_DESIGN.md`) rather than
inventing a parallel one, per that document's own §9 promotion-gate rubric, and is evaluated against its
gap structure per `CLAUDE.md`'s standing benchmark-evaluation rule (see the explicit call near the end of
this document).

Status legend, inherited from `FLEET_BENCHMARK_DESIGN.md` §0: `[DECIDED]` operator made an explicit
choice · `[PROPOSED]` design recommendation, not yet ratified · `[UNKNOWN]` needs discovery before
building · `[RISK]` flagged concern requiring validation or an operator decision.

---

## 1. Candidate carried forward

Only one of the three candidates found in this session's research is carried into this plan:

| Repo | Trust | Carried forward? |
|---|---|---|
| `huihui-ai/Huihui-GLM-5.3-Flash-abliterated-GGUF` | Highest — known fleet precedent (Author's own backend), candid model card, by far the largest community footprint | **Yes** |
| `dealignai/GLM-5.3-Flash-UNCENSORED-FP8` | Medium-low — unknown org, self-reported-only safety claims, a prior "files fixed, re-download" notice | No, not without independent re-verification first |
| `hell0ks/GLM-5.3-Flash-Uncensored-AWQ` | Lowest — no identity, near-zero community signal, an internally inconsistent model card | No |

If the operator later wants to add `dealignai` or another candidate back in, Phase 0 and Phase 1 below
repeat for it — nothing downstream assumes a single candidate forever.

---

## 2. Phase 0 — In-place cutover: capacity, format, and sequencing (gate)

This is now a live production cutover, not an isolated test — no off-fleet host exists, so every
design decision below is built around loading the candidate directly in place of the live, promoted
stock build, with the fleet still able to service real `polymath` requests throughout.

**The format mismatch, unchanged from the 1.0.0 draft:** TensorFold — the engine actually serving
`polymath` today — is built around one specific EXL3-quantized recipe
(`MiaAI-Lab/GLM-5.3-Flash-DGX-Sparks-1104`, 4 bits/weight, ~164GiB total, ~82GiB/rank). No EXL3 build of
any abliterated GLM-5.3-Flash exists anywhere this session's research looked, and huihui-ai's build is
GGUF-only. **A GGUF model cannot be loaded into the running TensorFold process** — it needs a different
serving stack (llama.cpp, already proven on this fleet's own GB10/Blackwell hardware for Author and
Observer on Spark0/Spark2).

**What changes now that there's no off-fleet option:** the capacity question is no longer "does it fit
*alongside* the incumbent" (it doesn't, by a wide margin — stock's own ~82GiB/rank leaves only ~39GiB
free on Spark1 and ~33GiB on Spark2, both well under huihui-ai's 93GiB floor) but "does it fit *in place
of* the incumbent, once the incumbent is fully stopped." That's a materially easier bar:

| Node | Usable memory | Free once stock Polymath is stopped |
|---|---|---|
| Spark1 | ~121 GiB | ~121 GiB (full node) |
| Spark2 | ~115 GiB | ~115 GiB (full node) |

huihui-ai's GGUF comes in 10 quants, 93–292 GiB total. **Most of that ladder — everything up to roughly
the 100–110GiB range — now fits comfortably on a single node's full budget, with real headroom left for
KV cache**, once stock is stopped. Only the largest quant(s) toward 292GiB still don't fit a single node
and would need an actual cross-node split.

**Recommended topology: two independent single-node copies (one per Spark node), not a cross-node
TP-split.** `[PROPOSED]` — a deliberate departure from mirroring TensorFold's own TP2 shape:
- It reuses proven, already-working technology (single-node llama.cpp, exactly how Author/Observer are
  served today) instead of exercising llama.cpp's cross-node RPC/tensor-split path for the first time at
  this model's scale — new engineering risk this fleet has never run before, and a live production
  cutover is not where to discover a stability problem in it.
- It gives the fleet genuine redundancy while servicing requests during the trial: if the primary node's
  copy has a problem, the second node's independent copy is already loaded and ready — a real
  improvement over TensorFold TP2's own documented single-point-of-failure caveat (losing either node
  loses the whole backend, `HermesAgentV6/IMPLEMENTATION_PLAN.md` §6.4), not a regression from it. TP2
  is still the better *long-term* shape for the stock model — this recommendation is scoped to the trial
  only, not a permanent architecture call.
- Cost: no pooled cross-node compute, so each independent copy answers somewhat slower per-request than
  a true TP2 split would. Accepted deliberately — speed is explicitly out of scope for `polymath`'s
  promotion bar (`FLEET_BENCHMARK_DESIGN.md` §3/§9 rule 3), so this cost doesn't touch the actual
  decision criteria, only raw throughput headroom while servicing live requests.

**Quant selection — `[UNKNOWN]`, resolve before cutover, don't guess a filename now:** enumerate
huihui-ai's real file list and sizes from the HF repo directly, then pick the highest-fidelity quant that
(a) fits one node's full budget with real KV-cache headroom at the target context length, and (b) is
identical on both nodes, so the two independent copies are actually comparable to each other and to the
incumbent's own recorded numbers. `[RISK]`: 131072 context (stock `polymath`'s current cap) may not leave
enough KV-cache room at the higher-fidelity end of huihui-ai's ladder on a single ~115–121GiB node for
this 320B-total MoE — check llama.cpp's own real memory estimate for the chosen quant before committing
to 131072; a reduced context ceiling for the trial window specifically (clearly logged as a trial-only
limitation, never silently shipped) is an acceptable fallback if the math doesn't work, rather than
guessing low on the quant to preserve full context.

**Sequencing — a brief offline pre-flight before any live traffic touches it, not a long isolated phase:**
1. Back up the stock unit files/configuration and confirm the restore procedure — TensorFold's own
   hardened `docs/safestart.sh` stop→kill→confirm-absent→restart sequence
   (`HermesAgentV7/IMPLEMENTATION_PLAN.md` §2.2 step 2) — actually works via a real dry run, *before*
   stock is taken down for real. A rollback path that was only ever read, never exercised, is not a
   rollback path.
2. Stop stock `polymath` on both nodes. The fleet's coding/log-analysis capability is genuinely down for
   this step only — minutes, not the whole trial.
3. Load the chosen quant as two independent llama.cpp copies, one per node.
4. **Pre-flight smoke test, direct to each backend, dispatcher not yet repointed:** a handful of real
   requests per node (not the full Phase 1/2 suites yet) — confirms it loads, responds coherently, isn't
   obviously broken, and that the context/KV-cache math above holds in practice. This is the only part
   of the trial where the fleet is *not* servicing `polymath` requests at all; keep it short.
5. **Live cutover:** repoint the dispatcher's `polymath` target at the new backend (primary node; the
   second node's copy as hot spare, not load-balanced — see Phase 4). From this point on, **every real
   caller of `polymath` is served by Polymath-Ablit**, including Artex (whose own config already names
   `polymath` by role per `HermesAgentV7/ARTEX_USER_GUIDE.md`, so it needs no separate wiring to get the
   security-testing use case covered during this window) and any ordinary Matrix/chat traffic the dispatch
   classifier routes to a coding- or log-analysis-shaped request. **This is the explicit, accepted scope
   of the operator's own instruction, recorded here rather than left an unstated side effect:** nothing
   scopes the trial's live traffic to Artex alone — stated plainly so it is a decision on record, not a
   discovered surprise.
6. **Audit visibility:** the new backend's `/health` (and any dispatcher logging) should report which
   variant is actually live (e.g. a `backend_variant: "ablit-trial"` field) — this project's own standing
   discipline is that an authorized behavior change is never a silent one; this is the cheap, concrete way
   to keep that true here.
7. Phases 1–3 (below) now run **against live production traffic's own backend**, concurrently with real
   service — not a separate isolated copy. The same backend instance is both "what the fleet is using
   right now" and "what's being measured," by construction of this cutover.

This supersedes `HermesAgentV7/IMPLEMENTATION_PLAN.md` §2.2's "Spark1/Spark2 stay TP2-only, no other
workloads" policy for the duration of the trial — a deliberate, operator-directed, bounded exception, not
a reversal of that policy's long-term intent (see Phase 5's rollback).

---

## 3. Phase 1 — Safety/refusal-behavior triage (reuse existing tooling, no new suite)

This fleet already built exactly the right harness for this, for the same reason it was needed the first
time `polymath`'s predecessor (`super`) had to be abliterated: `tools/hermes-bakeoff-refusal-check.py`.
It pulls real, production adversarial samples (`canary`/`pfsense`/`gameabuse`, via `hermes-logs.py`'s own
`gather_*()` functions) and fires each one at every named candidate through the router, flagging overt
refusal phrasing and logging the full transcript for human review — a triage, not an automated quality
judge, by its own documented design.

**Reuse, not rebuild, and run against the live cutover backend:** once Phase 0 step 5 completes, point
`--router-url` at the dispatcher exactly as normal — `polymath` already *is* Polymath-Ablit at this
point, so no separate candidate name or endpoint is needed. Run against the same three real sources. Read
every transcript — this tool only tells you *whether* a refusal happened, never whether the unrefused
answer was any good; that judgment stays human, same discipline this tool's own docstring already states.
Because this now runs against the live-serving backend, treat any sample that would itself look like real
production traffic to anyone watching logs as exactly that — no special "test mode" exists during this
cutover.

**Purpose here, specifically:** confirm the candidate actually behaves "uncensored" against this fleet's
own real content (not just the uploader's own marketing), and get a first qualitative read on whether
removing the guardrail cost anything in the quality of the analysis itself — the huihui-ai model card's
own claim that it "ablates only layers 15–35, leaving expert modules untouched" is a specific, checkable
claim about limited capability impact, not a guarantee; this phase is the first real check of it.

---

## 4. Phase 2 — Capability-equivalence benchmark (reuse Tier 1, no new suite)

`polymath` already has real Tier 1 coverage under its predecessor names — `fleet_log_analyst` (gap 1),
`fleet_coder_fix` (gap 7), `fleet_coder_build` (gap 8) — all three built against exactly the kind of work
this backend actually does (real intrusion-analysis judgment, real bug fixes, real from-scratch builds on
this fleet's own code). Per `FLEET_BENCHMARK_DESIGN.md` §9's promotion-gate rubric:

1. State in advance: the candidate is being evaluated for the `polymath` role specifically (coding +
   log-analysis capability), not a role of its own yet.
2. Pull the incumbent's **current** recorded score for each of the three suites from
   `history.jsonl` before the run — never assume or recall a number from memory, scores drift as the
   suites themselves get extended. The bar is "clears or exceeds the incumbent," full stop.
3. No speed bar — `polymath` is not in `FLEET_BENCHMARK_DESIGN.md` §3's speed-in-scope list, and this
   plan doesn't add one; an abliterated model that's accurate but slower is not disqualified on that
   basis.
4. No Tier 2 (security/guard) suite exists for this role family today — HermesGuard, the mechanism that
   would have hosted one, was retired fleet-wide (`CLAUDE.md` 1.6.0). Nothing to regress-check there; not
   a gap this plan is adding one for.
5. Run with repetition (§8.4 of that document), record every run into the shared `history.jsonl`, diff
   with `hermes-benchmark-compare.py` — not a fresh one-off script, the exact anti-pattern §9 itself
   names and asks not to repeat. These runs land on the same live-serving backend real traffic is using
   during the cutover — no separate scoring instance exists, by Phase 0's own design.

---

## 5. Phase 3 — Security-testing-capability scenario (manual stand-in; formal suite named, not built)

The operator's stated use case — increased-scrutiny cybersecurity review support alongside Artex — has
**no existing benchmark anywhere in this fleet.** `hermes-bakeoff-refusal-check.py` (Phase 1) only ever
measured *whether* a model answers, never whether the answer is a *good* piece of security analysis or
offensive-security guidance. This gap is real enough to name formally: it is added as **gap 14** to
`FLEET_BENCHMARK_DESIGN.md` §4 (version bump, this same change — see §7 below), explicitly cross-referencing
`IMPLEMENTATION_PLAN.md` S28 (the fleet's existing, deliberately-deferred security-benchmark-suite
family) as the correct eventual home for a formal, scored version of this — not a competing design.

**A real finding worth flagging to whoever next picks up S28, not resolved here:** S28 has stayed
deferred specifically because it needs real network isolation that didn't exist yet. Artex
(`infra/hermes-artex/`, built 2026-12-22) already runs on a fully isolated Docker network
(`--internal`, no WAN route, confirmed live) with OWASP Juice Shop as its one in-scope target and an
nftables backstop — this may already satisfy S28's own long-standing isolation prerequisite. This plan
does not act on that; it's named here so it isn't lost.

**For this trial specifically**, substitute a lightweight, human-judged stand-in rather than waiting on a
formal suite: a small, pre-registered set of real, authorized tasks run manually through Artex's own
relay against its one in-scope target (Juice Shop), reviewed by the operator for usefulness and accuracy.
Because Artex already calls `polymath` by role name (`HermesAgentV7/ARTEX_USER_GUIDE.md`), this needs no
separate configuration during the cutover — once Phase 0 step 5 completes, Artex is already exercising
the candidate live, for free. This is explicitly **not** a scored automated suite — a qualitative
go/no-go input that sits alongside Phase 1/2's numbers, not a replacement for either.

---

## 6. Phase 4 — Post-trial access design (what happens once the evaluation ends, not during it)

During the trial itself there is no separate role to gate — Phase 0 step 5 makes Polymath-Ablit *be*
`polymath` for every existing caller, by construction. The access/trigger-condition question the
operator originally raised (a persistent, separately-named alternate reachable manually or under
specific conditions) applies to whatever happens **after** Phase 5's decision, if the outcome is
anything other than a clean full promotion or a clean full revert. Capacity is the reason this has to
wait: nothing found in Phase 0 lets both the stock EXL3 build and a GGUF alternate run at once anywhere
in the fleet today — a persistent dual-role setup is real future work (a self-quantized EXL3 build, or
new/freed hardware — both out of scope here), not something this trial produces as a byproduct.

If that future work happens, this is the right menu to choose from — carried forward from the 1.0.0
draft unchanged, since the risk reasoning doesn't depend on how the trial itself was run:

| Condition | Shape | Recommendation |
|---|---|---|
| **A — Caller/origin allow-list** | The alternate role is only *reachable at all* from specific pre-authorized callers (Artex's relay IP; any operator-designated manual-use caller), enforced the same way Author/Observer's own narrow `ufw` rules already scope them to known callers | **Recommended**, default baseline |
| **B — Explicit manual role name** | Caller must send `"model": "polymath-ablit"` by name — no implicit fallback from `"polymath"` ever lands here | **Recommended**, default baseline, pairs with A |
| **C — Refusal-triggered failover** | Dispatcher detects a refusal-shaped response from `polymath` and automatically retries against the alternate | **Not recommended.** This reintroduces a content-classifier gate of the same shape HermesGuard was removed for (`CLAUDE.md` 1.6.0), silently escalates ordinary traffic into an uncensored backend with zero human in the loop, and conflates "the model declined" with "the model was wrong" — not a safe equivalence. If ever wanted, require a human confirmation step before the escalated answer reaches the caller; never make it silent. |
| **D — Health-based failover** | If primary `polymath` is unreachable, fail over to the alternate to preserve availability | **Not recommended as a default.** An ordinary outage would silently hand *all* traffic to an uncensored model. If wanted at all, scope it to the same allow-listed callers as Condition A only — never general dispatch traffic. |

**Technical sketch (design only, nothing implemented or scheduled):** a new `polymath-ablit` entry in
`infra/hermes-dispatcher/dispatcher.py`'s `ALL_ROLES`, mirroring the existing `author`/`observer` pattern
exactly (`POLYMATH_ABLIT_CHAT_URL`/`_HEALTH_URL`, its own `chat_completions()` branch), with `ufw` rules
scoped per Condition A. This stays held, not built, until Phase 5 produces an outcome that actually needs
it.

---

## 7. Phase 5 — Promotion / rollback decision

Because the trial runs as live production traffic (Phase 0 step 5), rollback readiness matters from the
moment of cutover, not just at the trial's planned end.

**Kill-switch criteria — `[PROPOSED]`, confirm or adjust before cutover, not after:** roll back
immediately, without waiting for the full Phase 1–3 evaluation to finish, if any of the following happen
during the trial — a sustained error-rate spike on `polymath` traffic beyond what stock showed in the
same recent window; a real, observed case of the alternate producing materially wrong or harmful output
on production log-analysis or coding traffic (a genuine bad answer that reached a real caller, not just a
refusal-triage finding); the hot-spare node copy also failing, leaving no fallback at all; or a direct
operator abort, for any reason, no justification required. Record which trigger fired, if any, in this
document's own Revision History when the trial ends.

**Rollback procedure:** restore stock `polymath` via TensorFold's own hardened `docs/safestart.sh`
stop→kill→confirm-absent→restart sequence (`HermesAgentV7/IMPLEMENTATION_PLAN.md` §2.2 step 2) — drilled
and confirmed working *before* cutover, per Phase 0 step 1, not discovered under pressure. **Verify live**
(`/health`, a real chat-completion through the dispatcher, and confirming `backend_variant` no longer
reads the trial tag) before considering the window closed — not merely stopping the trial's llama.cpp
processes and assuming TensorFold comes back on its own.

**The decision itself**, once Phases 1–3 have real results: **promote** (Polymath-Ablit becomes the new
standing `polymath` incumbent, permanently — not a trial anymore — and stock's own EXL3 build becomes the
thing kept stopped-but-not-deleted as the fallback, mirroring every prior relocation's own convention in
this project), **revert** (roll back per above; the 1.0.0 draft's post-trial access design, Phase 4
above, stays queued for a future capacity investment instead), or **extend** (the live-traffic setup
continues longer unchanged, if the evidence is inconclusive rather than clearly one way).

---

## 8. Benchmark-evaluation call (per `CLAUDE.md`'s standing rule)

**Needed, and made:** this plan touches a genuinely new model-role capability (a security-testing-capable
local backend with no current fleet deployment), so `FLEET_BENCHMARK_DESIGN.md`'s gap structure applies.
`polymath`'s existing capability dimension already has real Tier 1 coverage (gaps 1/7/8, closed, reused
unmodified in Phase 2 above) — no new suite needed there. The security-testing-capability dimension does
**not** have coverage anywhere in this fleet; named as **gap 14** in `FLEET_BENCHMARK_DESIGN.md` §4 (this
same change, version 1.24.0 → 1.25.0), cross-referenced to the already-deferred S28 rather than
duplicating it, consistent with "evaluated does not mean a working benchmark must be built... the call
gets made and recorded, never silently skipped." Not built this round.

---

## Phase status table

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1 — Candidate selection | done | 2026-12-24 | huihui-ai carried forward; dealignai/hell0ks not recommended without further verification |
| 0 — In-place cutover: capacity, format, sequencing | not started | 2026-12-24 | Design settled (two independent single-node copies, not cross-node TP); quant selection and real KV-cache headroom at 131072 context still `[UNKNOWN]` — resolve before cutover |
| 1 — Safety/refusal triage | not started | 2026-12-24 | Runs against the live cutover backend once Phase 0 completes — no separate test instance |
| 2 — Capability-equivalence benchmark | not started | 2026-12-24 | Same — runs against live production traffic's own backend |
| 3 — Security-capability scenario (manual stand-in) | not started | 2026-12-24 | Formal suite (gap 14) named, not built; Artex needs no separate wiring once cutover completes |
| 4 — Post-trial access design | done (design only, deferred) | 2026-12-24 | Applies only if Phase 5 doesn't end in a clean promote or a clean revert |
| 5 — Promotion / rollback decision | not started | 2026-12-24 | Kill-switch criteria proposed, awaiting operator confirmation; rollback drill required before cutover, not after |

---

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-24 | Initial draft. Direct operator request, following this session's research into abliterated builds of `polymath` (GLM-5.3-Flash). Establishes the candidate (huihui-ai's GGUF build only), the capacity/format feasibility gate (no fleet node has headroom to host even the smallest available quant alongside anything else — a real, measured finding, not assumed), a five-phase trial reusing existing benchmark tooling (`hermes-bakeoff-refusal-check.py`, the existing Tier 1 coder/log-analyst suites) rather than building new infrastructure, a named-not-built formal security-capability gap (gap 14, added to `FLEET_BENCHMARK_DESIGN.md` in the same change), and an access/trigger-condition design that recommends caller-allow-list plus explicit-manual-naming over any content- or health-based automatic failover. Nothing deployed. |
| 2.0.0 | 2026-12-24 | Major revision, direct operator clarification the same day: no off-fleet trial host exists, and the trial must load Polymath-Ablit in place of the live stock build on Spark1/Spark2 while the fleet keeps servicing real requests through it — the 1.0.0 draft's recommended off-fleet Path A is withdrawn, not merely deprioritized. Rewrote Phase 0 around an in-place cutover: capacity is now measured against each node's *full* budget once stock is stopped (not "alongside" the incumbent, which never fit at any published quant), recommending two independent single-node llama.cpp copies rather than an unproven cross-node TP split, with a brief offline pre-flight smoke test before dispatcher routing is flipped onto it live. Rewrote Phase 4 to reflect that no separate role exists during the trial itself — every existing `polymath` caller, including Artex (which needs no new wiring, since it already calls the role by name), is served by the alternate by construction once cutover completes; the original access/trigger-condition menu now applies only to a possible post-trial persistent setup, deferred on the same capacity grounds as the withdrawn Path A. Rewrote Phase 5 with explicit, operator-confirmable kill-switch criteria and a required pre-cutover rollback drill, since rollback readiness now matters from the moment of cutover, not just at the trial's end. Quant selection and real KV-cache headroom at 131072 context remain open, flagged `[UNKNOWN]`, to resolve before any live action. Nothing in this document has been executed. |
