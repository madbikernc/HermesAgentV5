#!/usr/bin/env python3
# Version: 2.1.0
#
# 2.1.0 (2026-12-23) -- Direct operator report: "Some OpenCode sessions continue to get 400 or
# 500." Root-caused live, not guessed: `hermes-dispatcher.service`'s own `400-debug.log` and the
# uvicorn access log together showed one real, stuck OpenCode session on PMWin11 (10.129.1.11)
# resending an ~98,785-token `polymath` prompt -- ~480 tokens over the real safe budget (131072
# context minus the 32768 reply tokens it was requesting, i.e. 98304) -- across two multi-minute
# storms (05:53-05:54 and 06:01-06:05 UTC), each attempt getting a clear, correct `400
# context_length_exceeded` straight from the real GLM-5.3-Flash backend on the first try. This
# function was swallowing every one of those into a generic `502 backend ... unreachable` (true
# for all four roles, not just `polymath` -- `fail_target` is `None` for the other three, but they
# fall through to the exact same final 502 either way), which hid the real, actionable reason from
# the caller and, for `polymath` specifically, meant a second, equally pointless 120s-timeout
# retry per request -- a 4xx is the backend's own deterministic answer to that exact request;
# retrying with a longer clock can't change it. Worse, each of those two pointless retries also
# called `_record_failure("rank0", ...)`, the same counter the real rank0/rank1 outage monitor
# uses, with `FAILURE_THRESHOLD = 2` -- a single stuck request hitting this path could reach that
# threshold and fire a spurious "[CRITICAL] ... rank0 unhealthy" Matrix/email alert even though the
# backend was never down; no such alert actually fired this time (not established why -- plausibly
# the periodic `_check_rank0()` health probe resetting the counter via `_record_success()` in
# between), but the exposure was real and is closed now regardless. Fixed: on any backend 4xx, log
# it (existing `400-debug.log` write kept) and return immediately with the backend's own real
# status code and JSON body -- no second attempt, no `_record_failure()` call -- rather than
# falling through to the generic 502 only a true connection failure/5xx/timeout still reaches.
# Companion client-side fix, not in this file: `polymath`'s declared `context` in every reachable
# OpenCode/PiG config (PMWin11, HomeNUC) trimmed from 131072 to 126976, giving OpenCode's own
# compaction trigger (`context - output`) a ~4096-token buffer against the ~480-token gap between
# its own prompt-token estimate and the real backend tokenizer's count -- PMWin11-2 was
# unreachable (SSH timeout) and left unfixed, a pre-existing, already-documented connectivity gap.
# The one session that caused this was not and cannot be fixed from here -- it needs a manual
# compact/new-session in OpenCode's own UI on PMWin11, flagged to the operator rather than guessed
# at. Benchmark-evaluation call: not needed -- an error-passthrough/reliability fix to the existing
# proxy path, no backend target or model-role behavior changed.
#
# 2.0.0 (2026-12-22) -- Direct operator instruction: "Make the role names honest to current
# state. Stop masking old names on top of new capabilities." The seven `GLM_ALIASES` names below
# (`super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst`) were a deliberate V5-cutover
# shim ("accepted as aliases rather than requiring a coordinated client-side change") that was
# never revisited once the shim became the permanent reality -- all seven have forwarded to the
# exact same shared GLM-5.3-Flash TP2 backend for a long time, with `model` overwritten before
# forwarding, so a caller choosing any one of seven "different" names got the identical model
# every time. HermesAgentV7/IMPLEMENTATION_PLAN.md had already settled the honest replacement
# name for this backend -- **Polymath** (confirmed 2026-12-20), explicitly replacing `super` and
# `coder` -- and already decided `coder2`/`dualcoder` has no place in the target role layout at
# all ("There is no current plan for a separate `coder2` or `dualcoder` role"). `muse`'s own job
# was already folded into `author` (2026-12-19/22, same plan); `omni` was already superseded by
# the real `observer` role at 1.6.0, just never actually removed as a dead second name for the
# same backend; `reflector` and `log-analyst` were each confirmed, by their own component READMEs,
# to carry zero real dispatcher-path traffic -- `reflector` is called only by the GEPA harness's
# own direct `--endpoint` convention (a different mechanism entirely, untouched by this change),
# and `log-analyst`'s one real caller (`hermes-logs.py`) is fixed in the same change to call
# `polymath` directly. `GLM_ALIASES` removed outright, replaced by a single `role == "polymath"`
# branch in `chat_completions()` (explicit, not a generic `else`, so a future role added to
# `ALL_ROLES` without its own branch fails loudly instead of silently landing on the GLM backend).
# `list_models()` rewritten the same way -- no more "legacy alias" framing, since there is no
# longer a legacy name to apologize for. **This is a deliberate breaking change**: a caller still
# sending `super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst` now gets the same
# fail-closed 400 `chat_completions()` already uses for any unrecognized role, naming the real
# accepted set -- not a quiet redirect to `polymath`, since silently keeping the old names working
# is exactly the masking this change exists to stop. Every known live caller (tools, skills,
# client configs, ARTEX) was found and fixed in the same change -- see `CLAUDE.md`'s own entry for
# this date for the full fleet-wide account; `coder2`'s only real dependent, the dual-coder-review
# pipeline (`hermes-dualcoder.py`/`.service`, already `disabled`/`not-found` fleet-wide), was
# retired rather than renamed, since there is no second model left to make its premise true.
# `ALL_ROLES` is now `{"dispatch", "author", "observer", "polymath"}`. Benchmark-evaluation call:
# not needed -- a naming/routing-table cleanup with no backend or model-role behavior change
# (every role's actual target URL and forwarded model string is unchanged; only which role *names*
# are accepted changed).
#
# 1.6.0 (2026-12-22) -- Observer, the vision/multimodal judge (IMPLEMENTATION_PLAN.md S4 item 13,
# S2.1), finished: relocated here from `omni` on spark2 (`NVIDIA-Nemotron-3.5-Bolt-74B-A9B` +
# mmproj, the real checkpoint, not to be confused with `omni` in GLM_ALIASES below, which is a
# different, text-only legacy alias onto the shared TP2 GLM-5.3-Flash backend -- the two have
# always meant different things and this change makes that collision worse, not better, by
# introducing a *third*, correctly-named role for the same real model: `observer`). On-demand,
# proxied through this dispatcher exactly like `author` -- a new `chat_completions()` branch,
# `OBSERVER_CHAT_URL`/`OBSERVER_HEALTH_URL` (loopback :8114, a new port -- :8111/:8112/:8113/:8098
# were all already taken on Spark0), `/health` gained `local_observer_backend`/`_note`,
# `list_models()` describes it. The real open technical question IMPLEMENTATION_PLAN.md S4 item 13
# left unanswered -- whether this file's text-only wiring can proxy a multimodal request through to
# a backend's `mmproj` at all -- turned out to need no new code: `chat_completions()` already
# forwards the caller's `messages` field completely unmodified (only `model`/`stream` are
# overridden), so an OpenAI-shaped vision content array (`image_url` data-URI blocks) was already
# passing through untouched; confirmed live with a real image before trusting this, not assumed
# from reading the function. `ON_DEMAND_ROLES` gains `observer`, reusing `wake_role()` verbatim --
# the broker-side `required_gib`/`displaces` logic lives in `hermes-model-wake-worker.py`
# (1.14.0), not here. `omni`'s own real backend (the physical model files, `llama-omni.service`,
# the spark-2 WAKE_TARGETS entry) is retired/relocated, not duplicated -- this role now lives only
# on Spark0 as `observer`; see that file's own changelog and `infra/hermes-observer/README.md`.
#
# 1.5.0 (2026-12-22) -- Orator routed through this dispatcher too, direct operator decision:
# "Orator should go through Conductor as well, for remote and local use in the fleet. I expect
# future consumers in the fleet to be possible." This settles the open design question
# IMPLEMENTATION_PLAN.md S4 item 13 left for Orator specifically (wake-on-connect proxy vs.
# manual-only revival) by picking neither: a real, scripted caller now exists (this dispatcher),
# so Orator gets the same wake-before-forward treatment `author` already has, through the one
# surface every current and future in-fleet consumer already knows how to reach. Orator is TTS,
# not chat-completions-shaped -- same reason `infra/hermes-tts/README.md` always called it "not a
# hermes-router.py role" -- so this is a new, separate endpoint, `POST /v1/audio/speech`
# (OpenAI-compatible, matching Kokoro-FastAPI's own real surface), not a branch inside
# chat_completions(). Caller passes `model: "orator"` (validated, fail-closed on anything else,
# same convention chat_completions() already uses for role selection) and this file translates
# that to Kokoro-FastAPI's own expected `"model": "kokoro"` before forwarding, same
# translate-the-role-not-the-backend-string pattern `dispatch`/`author` already use. Backend
# response is raw audio bytes, not JSON -- proxied through with `fastapi.responses.Response` and
# the backend's own real `Content-Type`, not JSONResponse. `ON_DEMAND_ROLES` gains `orator`,
# reusing `wake_role()` verbatim -- no role-specific logic there, already fleet-generic.
# `required_gib` for the new `hermes-model-wake-worker.py` WAKE_TARGETS entry is NOT the
# byte-size-times-~1.4535-margin figure every GPU/llama.cpp role here uses -- Orator is a
# CPU-only Docker container with no model file to byte-verify the same way; used its own real,
# live `docker stats` figure instead (919.6 MiB RSS, confirmed live) plus a flat margin for
# startup variance, rather than forcing an inapplicable formula onto a number it was never
# derived for. `/health` gained `local_orator_backend` (same "cold while idle is not a fault"
# framing `local_author_backend` already has) and `/v1/models` gained a descriptive `orator` entry
# pointing callers at `/v1/audio/speech` instead of `/v1/chat/completions`. Deliberately does NOT
# touch Orator's existing direct-access ufw rules (LAN + Tailscale, `infra/hermes-tts/README.md`
# §3) -- those stay for independent/ad-hoc harnesses exactly as before; this adds a second,
# fleet-internal path through Conductor rather than replacing the first one, per the operator's
# own "as well." A direct caller hitting :8098 while Orator is asleep still gets connection-
# refused, same as before this change -- only requests through this dispatcher's own
# `/v1/audio/speech` get the automatic wake.
#
# 1.4.0 (2026-12-22) -- `author` becomes on-demand (IMPLEMENTATION_PLAN.md S4 item 13: direct
# operator decision, Conductor is the only Spark0 backend that cannot be). Before this, this file
# forwarded straight to AUTHOR_CHAT_URL whether or not the backend was actually up -- fine while
# Author was always-resident, wrong now that its own systemd unit (hermes-author-llama, this
# version) no longer auto-starts or restarts itself. Added the exact `wake_role()`/ON_DEMAND_ROLES
# pattern hermes-router.py used before its own retirement (tools/hermes-router.py's pre-retirement
# source, not re-derived): submit a `type=wake` job to the broker and block until it reports the
# backend healthy, never running `sudo systemctl start` from this network-facing process itself --
# same "no LLM turn, and no general-purpose network-facing process, is ever load-bearing for a
# privileged action" principle this fleet already applies to cross-node render/embed jobs. New
# BROKER_URL/BROKER_TOKEN env vars (same names/defaults hermes-router.py and
# hermes-model-wake-worker.py already use); BROKER_TOKEN supplied by a new wrapper script
# (hermes-dispatcher-wrapper.sh) that fetches it from Vaultwarden at process start, same pattern
# tools/hermes-model-wake-worker-wrapper.sh already uses -- never written to disk, never an
# Environment= literal in the unit file. `/health`'s own status computation no longer downgrades to
# "degraded" just because Author is cold: that's now the expected steady state after its own
# idle-sleep timer stops it, not a fault -- only `dispatch` (still always-resident) drives
# `status`; `local_author_backend` stays an accurate true/false, with a note explaining a false
# reading isn't an outage. Companion changes, not in this file: hermes-model-wake-worker.py 1.11.0
# (new `spark0` branch/WAKE_TARGETS entry), hermes-author-llama.service (Restart=always/[Install]
# removed, matching coder/coder2/muse/omni's own on-demand shape), and a new
# hermes-author-idle-sleep.service/.timer pair. Orator and Transcribe are deliberately untouched
# here -- neither is a role this file proxies at all (`ALL_ROLES` doesn't include them), so neither
# needed a change in this file's own request path; their own on-demand conversions (if built) need
# a different mechanism entirely, per the same IMPLEMENTATION_PLAN.md item's own account. Verified
# live after deploy: the first real request landed before hermes-model-wake-worker-spark0.service
# was even started, and degraded correctly rather than hanging or crashing -- a clean 503 after the
# full 150s WAKE_POLL_TIMEOUT_S, body naming the real RuntimeError, not a bare connection failure.
# Once the worker was running, a repeat request completed in ~6.6s (wake job submit -> broker
# claim -> already-healthy check -> report done -> real completion), and `dispatch`/`coder`
# (unaffected roles) still round-tripped correctly afterward -- no regression. Genuine cold-start
# verified too: `sudo systemctl stop hermes-author-llama` first (confirmed inactive), then a real
# request -- wake-worker log shows "not healthy -- 34.0GiB free, starting", `systemctl start`,
# ~16s model load, job reported done, and the HTTP response came back with cache_n:0 (a real cold
# load, not a cached warm one). Both paths now have a real end-to-end result.
# Benchmark-evaluation call: not needed -- an on-demand/liveness mechanism change for an existing,
# already-evaluated role; no new model role or tool-calling surface touched.
#
# 1.3.0 (2026-12-22) -- Added the `author` role: a third backend class alongside `dispatch` (local
# Hermes-4.3-36B) and the GLM-5.3-Flash TP2 aliases, for HermesAgentV7's Author seat
# (IMPLEMENTATION_PLAN.md S3/S4 item 5) -- one checkpoint serving both the creative/evaluation job
# (successor to the retired `muse` role) and the general-purpose abliterated text-generation
# requirement, "attempt first" per the operator's own decision. Model picked by real-evidence
# check against the plan's two named candidates, not a fresh bake-off (one checkpoint, attempt
# first, is itself the mandate): `huihui-ai/Huihui-GLM-4.7-Flash-abliterated` already ran live in
# this fleet as the `super` role for real async production work (Canary/pfSense/game-abuse
# analysis, news-digest summarization -- FLEET_BENCHMARK_DESIGN.md 1.13.1, verified live
# 2026-11-04), retired only when `super` was later consolidated onto GLM-5.3-Flash TP2, not for a
# quality reason; its weights were already sitting on Spark1 (no download needed) and archived to
# NAS2. The competing named candidate, the original `Huihui-Qwen3.6-35B-A3B-abliterated` `muse`
# checkpoint, lost its own fleet_muse_contract bake-off to Nemotron-3-Nano-Omni-30B by the largest
# gap in that run, and its weights no longer exist anywhere in this fleet (gone from both Spark
# nodes and never archived to NAS2) -- would need a fresh HF download even to try. Also found and
# flagged, not corrected here (belongs in IMPLEMENTATION_PLAN.md instead): that plan's own text
# cites `GLM-4.7-Flash-Abliterated` as "already deployed once as a coder2 candidate" -- checked
# against `HermesAgentV6/IMPLEMENTATION_PLAN.md` S6.6 and this fleet's own benchmark memory, and
# that's a conflation -- the checkpoint that actually ran as `coder2` was the different,
# non-abliterated `zai-org/GLM-4.7-Flash-Q4_K_M`; the abliterated fork's only real fleet history is
# the `super` role cited above. New backend is local-only (loopback :8113, no ufw rule needed,
# same as `dispatch`'s own :8001) and proxied through this file exactly like `dispatch` is --
# `AUTHOR_CHAT_URL`/`AUTHOR_HEALTH_URL`, a new `chat_completions()` branch, `/health` now also
# reports `local_author_backend`, and `list_models()` describes it distinctly from both other
# classes. Not added to the periodic `_monitor_loop()` -- matches `dispatch`, which was never
# polled there either (only checked inline at `/health` time); only the GLM TP2 ranks get
# proactive polling. Verified live end-to-end before being considered done: a real
# `/v1/chat/completions` call with `model: "author"` through this dispatcher's own :8080 returned a
# genuine completion from the new backend.
#
# 1.2.0 (2026-12-21) -- Relocated this whole dispatcher + its `dispatch`-role backend from homed13
# to Spark0 (HermesAgentV7's new fourth fleet node), per direct operator instruction ("prep to move
# dispatcher to Spark0, and off of HomeD13") followed by "Full router relocation" when asked to
# scope it, then "prefer running locally, via vLLM or llama.cpp rather than any docker or other
# layers" for the backend itself. homed13's old backend, Qwen3-8B-AWQ/vLLM, was ruled out outright
# rather than just moved: its own real config.json declares max_position_embeddings: 40960 with
# rope_scaling: null, and the operator set a hard 64k-token context-floor requirement for this role
# -- clearing that would need YaRN extrapolation past the model's trained ceiling, a quality risk
# the operator explicitly ruled out (zero tolerance). Replaced with `NousResearch/Hermes-4.3-36B`
# served via llama.cpp (--ctx-size 131072, --jinja for native tool-calling, --reasoning off): its
# real config.json (fetched, not the model card) declares max_position_embeddings: 524288 with
# rope_scaling {"rope_type": "default"} -- a native, trained-in ceiling, no extrapolation -- and the
# model card's own "Function Calling & Tool Use" section names the vLLM `hermes` tool-call parser
# family this dispatcher already assumed. This exact checkpoint had already won a head-to-head
# fleet benchmark (fleet_log_analyst, 0.750 vs the live `super` role's 0.375, deployed as
# log-analyst 2026-11-04) -- real local evidence, not just a card claim. The GB10/Blackwell chip on
# Spark0 is a different architecture from homed13's Ampere RTX 3060, so the old vLLM venv could not
# simply move with it; llama.cpp's own binary (plus libggml-cuda.so.0) was instead copied wholesale
# from Spark2 -- same chip, same driver, already a known-working build -- rather than risking a
# fresh compile. Only two real code changes were needed here, since every address in this file bar
# two (GLM_HEALTH_URL/GLM_CHAT_URL, RANK1_HOST) was already loopback-relative, not homed13-specific:
# the docstring/description text below, and removing `chat_template_kwargs`/`enable_thinking` from
# the `dispatch` forward body -- a vLLM+Qwen3-specific extension the new llama.cpp backend neither
# needs nor necessarily understands; the same effect (no visible reasoning) is now achieved
# server-side via llama-server's own `--reasoning off` flag instead. Verified live end-to-end on
# Spark0 before being considered done: a real single-turn tool-calling request returned the correct
# tool name and schema-valid JSON-string arguments, and a real multi-turn request (tool_call -> tool
# result -> final answer) returned a coherent natural-language synthesis -- together satisfying this
# fleet's own gap-9 tool-calling acceptance bar. The third piece of the original relocation,
# `hermes-dispatch.service` (the Buzz `dispatch`-topic classifier, a same-named but unrelated
# process from this router), is not yet live on Spark0 -- blocked on provisioning a real Vaultwarden
# machine account for the new node, which in turn led to building a whole local mail system; see
# this change's own CLAUDE.md entry for that full account. Benchmark-evaluation call: needed and
# made -- swapping the `dispatch` role's backend model is exactly the shape gap 9 already covers
# (tool-calling correctness), and this exact checkpoint already has Tier 1 coverage from the
# log-analyst benchmark cited above, so no new scenario was required.
#
# 1.1.1 (2026-12-21) -- Pre-existing bug found while inventorying the live Spark1/Spark2 hostname
# rename (unrelated to the rename itself, just surfaced by the same investigation): RANK1_HOST's
# literal hostname "dgx-spark2" has never resolved from homed13 -- confirmed live, `ssh dgx-spark2`
# fails outright with "Could not resolve hostname" (no SSH config entry/alias for it exists on this
# host at all). This standing rank-1 health monitor has been silently hitting its own
# _record_failure("rank1", ...) path on every single check since this file's own 1.0.0, not because
# the backend is unhealthy. Fixed the immediate bug (pointed at the real IP instead of swapping in
# a new, equally-unresolvable name ahead of the rename) but NOT the deeper gap underneath it:
# homed13's own pmoney account has no general-purpose SSH keypair at all -- only GitHub deploy
# keys -- so even the correct IP will fail with Permission denied until a real key is generated and
# authorized on dgx-spark2. Minting new SSH trust between hosts is a separate, security-relevant
# decision; not done here as a side effect of a hostname-rename pass. Flagged for the operator
# rather than acted on.
#
# 1.1.0 (2026-12-18) -- This file never logged a single request anywhere, discovered while
# answering a direct operator question ("does the Call Volume table reflect calls from systems
# like OpenCode?") about hermes-fleetops-ui.py's own Models & Usage page. That table reads
# usage_log in ~/.hermes/state/usage.db on dgx-spark, written only by the now fully-retired V5
# hermes-router.py -- confirmed live, its newest row was frozen at 2026-12-15T21:06:38Z, three
# days stale, across every role. Every real caller (OpenCode, PiG, hermes-presenter,
# hermes-status) has gone through this file instead since the V6 cutover, and it had never grown
# the same logging hermes-router.py always carried. Fixed at the source rather than faked in the
# UI: chat_completions() now calls hermes_usage_log.log_request() (the same shared, best-effort,
# never-raises module hermes-router.py and hermes-usage-report.py already use, already present on
# this host's own tools/ checkout -- see this version's CLAUDE.md entry) after every attempt,
# success or exhausted-retry failure alike, writing a fresh local usage_log under this host's own
# ~/.hermes/state/usage.db -- a new, separate file from dgx-spark's now-dead one, never migrated
# or merged with it. Since the table that reads this lives on dgx-spark and this log lives on
# homed13, a shared local file was never an option -- added a new GET /usage/rows?start=&end=
# endpoint (the exact fetch_range() shape that module already exposes) for any caller on another
# host to pull raw rows over HTTP, the same "small HTTP read, not a shared file" pattern this
# fleet's hermes-memory.py /health already uses for its own cross-host embed_backlog count.
# hermes-fleetops-ui.py's read_usage_windows() and hermes-usage-report.py's own weekly digest
# (found, while fixing this, to have the identical bug -- disabled, so not currently user-visible,
# but silently broken all the same) both switched to this endpoint; see their own changelogs.
# Benchmark-evaluation call: not needed -- this is request-metadata instrumentation (latency,
# token counts, status) bolted onto the existing proxy path, not a change to what any role serves
# or how it's routed; no FLEET_BENCHMARK_DESIGN.md gap applies.
#
# 1.0.2 (2026-12-15) -- Both branches of chat_completions() force `stream: False` on the
# forwarded body (the backend is always called non-streaming; see 1.0.1's note below) but never
# stripped `stream_options` from the caller's original request. vLLM/TensorFold reject that
# combination outright with a 400 ("Stream options can only be defined when stream=True"), which
# surfaced as a false "backend unreachable" to the caller via the same path as 1.0.1's bug - found
# live via OpenCode (a new agent-harness client on PMWin11) hitting both the `dispatch` role and
# every GLM-aliased role identically, since both branches share the construction. Fixed by popping
# `stream_options` from `forward_body` right after it's built, for both branches.
#
# 1.0.1 (2026-12-14) -- _as_single_sse_chunk() forwarded only `content` from the backend's
# complete response, silently dropping `tool_calls`. Any tool-calling turn therefore streamed
# back to a `stream:true` caller as an empty delta with finish_reason "tool_calls" and no tool
# call data at all - the caller (found live via PiG on PMWin11, which uses stream:true) sees
# "toolUse" but has nothing to execute, so the turn ends with no reply and no error. Fixed by
# copying `tool_calls` into the delta (each entry tagged with its array `index`, as the OpenAI
# streaming schema requires) whenever the backend's message carries them.
#
# 1.0.0 (2026-12-08) -- first check-in. This file has run live on homed13 since V6's dispatcher
# stood up (Migration_Plan.md Wave 1/2) with no git-tracked source anywhere in V5 or V6 -- a real
# gap flagged repeatedly (1.16.0, 1.19.0) and finally closed here, direct operator request. The
# content below is NOT freshly written at 1.0.0 -- it already carries several live fixes made
# before this file was ever tracked, each already documented narratively in
# HermesAgentV6/Migration_Plan.md rather than in a changelog that didn't exist yet:
#   - the streaming/SSE fix (always forces stream:false to the backend, repackages a complete
#     response as one chat.completion.chunk + [DONE] for a caller that asked for stream:true) --
#     Migration_Plan.md 1.16.0.
#   - temporary-then-kept diagnostic request/response-body logging on any non-5xx backend error,
#     to /opt/hermes-dispatch/400-debug.log (neither this service's nor vLLM's own journal logs
#     response bodies) -- Migration_Plan.md 1.19.0.
# Going forward, real changes to this file get a version bump and a changelog entry here, per the
# standing project convention -- the gap was never having a baseline to bump from, not an
# exemption from the rule.
"""HermesAgentV6/V7 dispatcher - Spark0 (relocated from homed13, see 1.2.0).

Binds 0.0.0.0:8080 (LAN-reachable; restricted to PMWin11/HomeNUC by a ufw rule, not by this
process). OpenAI-compatible surface for the two existing external callers that were already
hitting hermes-router.py directly on the Spark side in V5 (IMPLEMENTATION_PLAN.md §7a).

Routing: `polymath` (2.0.0 -- the confirmed honest name for the shared GLM-5.3-Flash backend,
replacing the seven V5-era aliases this file used to accept) is proxied to whichever TensorFold
TP2 rank is actually live (today, dgx-spark); `dispatch` is answered directly by this host's own
local Hermes-4.3-36B (llama.cpp), never proxied. Anything else gets the same fail-closed 400
hermes-router.py always used -- including every one of the seven retired names, on purpose.

`orator` (1.5.0) is a second, parallel surface, `POST /v1/audio/speech` -- TTS is not
chat-completions-shaped, so it is not a `chat_completions()` branch and not in `ALL_ROLES`. Same
on-demand wake-before-forward treatment as `author`, through the one role-name convention
(`model: "orator"`) every other surface here already uses.

Standing health monitor (§8 item 9, Option B path): polls dgx-spark's rank-0 HTTP /health every
60s. Rank 1 (dgx-spark2) exposes no HTTP server of its own - confirmed live, contrary to this
plan's own text assuming otherwise - so its liveness is checked the same way stop.sh/safestart.sh
already do: `docker inspect` over SSH. Escalates via hermes_alert_common after 2 consecutive
failures on the same target. A client-triggered proxy failure feeds the same counter, since real
traffic can surface a wedge before the next poll tick. No auto-remediation - alert only; a human
runs docs/safestart.sh, same posture this fleet already settled on.
"""
import asyncio
import json
import os
import subprocess
import sys
import time

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
import uvicorn

sys.path.insert(0, "/home/pmoney/HermesAgentV5/tools")
from hermes_alert_common import matrix_notice, send_email  # noqa: E402
from hermes_usage_log import fetch_range, init_db, log_request  # noqa: E402

GLM_HEALTH_URL = "http://10.129.1.15:8020/health"
GLM_CHAT_URL = "http://10.129.1.15:8020/v1/chat/completions"
RANK1_HOST = "10.129.1.17"  # real IP -- see 1.1.1: homed13 has no SSH alias for dgx-spark2/spark2
RANK1_CONTAINER = "glm53-spark"
LOCAL_CHAT_URL = "http://127.0.0.1:8001/v1/chat/completions"
LOCAL_HEALTH_URL = "http://127.0.0.1:8001/health"
AUTHOR_CHAT_URL = "http://127.0.0.1:8113/v1/chat/completions"
AUTHOR_HEALTH_URL = "http://127.0.0.1:8113/health"
ORATOR_SPEECH_URL = "http://127.0.0.1:8098/v1/audio/speech"
ORATOR_HEALTH_URL = "http://127.0.0.1:8098/v1/models"
OBSERVER_CHAT_URL = "http://127.0.0.1:8114/v1/chat/completions"
OBSERVER_HEALTH_URL = "http://127.0.0.1:8114/health"

ALL_ROLES = {"dispatch", "author", "observer", "polymath"}

# author/orator/observer are on-demand (IMPLEMENTATION_PLAN.md S4 item 13) -- waking/idling any of
# them is a broker job (JOB_TYPE=wake), not embedded sudo logic, same principle hermes-router.py's
# own wake_role() already established before its retirement. See tools/hermes-model-wake-worker.py,
# which does the actual `sudo systemctl start` -- always locally, on Spark0, never from here.
# `orator` is not in ALL_ROLES -- that set only gates /v1/chat/completions; orator is reached via
# the separate /v1/audio/speech endpoint below (1.5.0).
ON_DEMAND_ROLES = {"author", "orator", "observer"}
BROKER_URL = os.environ.get("BROKER_URL", "http://10.129.1.15:8100").rstrip("/")
BROKER_TOKEN = os.environ.get("BROKER_TOKEN", "")
WAKE_POLL_TIMEOUT_S = int(os.environ.get("WAKE_POLL_TIMEOUT_S", "150"))

MONITOR_INTERVAL_S = 60
SMOKE_INTERVAL_S = 15 * 60
FAILURE_THRESHOLD = 2

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(app: FastAPI):
    init_db()
    asyncio.create_task(_monitor_loop())
    yield


app = FastAPI(lifespan=_lifespan)
client = httpx.AsyncClient(timeout=30.0)

_state = {
    "rank0_fail": 0, "rank0_escalated": False,
    "rank1_fail": 0, "rank1_escalated": False,
}
_lock = asyncio.Lock()


async def _record_failure(target: str, detail: str):
    async with _lock:
        key = f"{target}_fail"
        esc_key = f"{target}_escalated"
        _state[key] += 1
        if _state[key] >= FAILURE_THRESHOLD and not _state[esc_key]:
            _state[esc_key] = True
            msg = (f"[CRITICAL] HermesAgentV6 dispatcher: {target} unhealthy "
                   f"({_state[key]} consecutive failures) - {detail}")
            matrix_notice(msg)
            send_email(f"HermesAgentV6: {target} unhealthy", msg, priority="critical")


async def _record_success(target: str):
    async with _lock:
        _state[f"{target}_fail"] = 0
        _state[f"{target}_escalated"] = False


async def _check_rank0():
    try:
        r = await client.get(GLM_HEALTH_URL, timeout=8.0)
        r.raise_for_status()
        await _record_success("rank0")
    except Exception as e:
        await _record_failure("rank0", f"GET {GLM_HEALTH_URL} failed: {e!r}")


async def _check_rank1():
    try:
        proc = await asyncio.create_subprocess_exec(
            "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", RANK1_HOST,
            f"docker inspect {RANK1_CONTAINER} --format '{{{{.State.Status}}}}'",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        out, err = await asyncio.wait_for(proc.communicate(), timeout=15.0)
        status = out.decode().strip()
        if proc.returncode != 0 or status != "running":
            raise RuntimeError(f"rc={proc.returncode} status={status!r} err={err.decode()[:200]!r}")
        await _record_success("rank1")
    except Exception as e:
        await _record_failure("rank1", f"docker inspect over ssh to {RANK1_HOST} failed: {e!r}")


async def _smoke_test():
    try:
        r = await client.post(GLM_CHAT_URL, json={
            "model": "GLM-5.3-Flash",
            "messages": [{"role": "user", "content": "Reply with exactly: pong"}],
            "max_tokens": 10,
        }, timeout=30.0)
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        if "pong" not in content.lower():
            raise RuntimeError(f"unexpected completion content: {content!r}")
    except Exception as e:
        matrix_notice(f"[CRITICAL] HermesAgentV6 dispatcher: end-to-end smoke test failed - {e!r}")
        send_email("HermesAgentV6: smoke test failed",
                   f"Periodic /v1/chat/completions smoke test through the dispatcher's own "
                   f"forwarding path failed: {e!r}", priority="critical")


async def _monitor_loop():
    last_smoke = 0.0
    while True:
        await asyncio.gather(_check_rank0(), _check_rank1())
        now = time.monotonic()
        if now - last_smoke >= SMOKE_INTERVAL_S:
            await _smoke_test()
            last_smoke = now
        await asyncio.sleep(MONITOR_INTERVAL_S)


@app.get("/health")
async def health():
    try:
        r = await client.get(LOCAL_HEALTH_URL, timeout=5.0)
        local_ok = r.status_code == 200
    except Exception:
        local_ok = False
    try:
        r = await client.get(AUTHOR_HEALTH_URL, timeout=5.0)
        author_ok = r.status_code == 200
    except Exception:
        author_ok = False
    try:
        r = await client.get(ORATOR_HEALTH_URL, timeout=5.0)
        orator_ok = r.status_code == 200
    except Exception:
        orator_ok = False
    try:
        r = await client.get(OBSERVER_HEALTH_URL, timeout=5.0)
        observer_ok = r.status_code == 200
    except Exception:
        observer_ok = False
    # author/orator/observer are on-demand -- a cold backend between requests is the expected
    # steady state once its own idle-sleep timer has stopped it, not a fault, so none drives
    # `status`. dispatch stays always-resident, so it's still the one thing that can make this
    # "degraded".
    return {
        "status": "ok" if local_ok else "degraded",
        "local_dispatch_backend": local_ok,
        "local_author_backend": author_ok,
        "local_author_backend_note": (
            None if author_ok else "on-demand -- cold is expected when idle, not a fault"
        ),
        "local_orator_backend": orator_ok,
        "local_orator_backend_note": (
            None if orator_ok else "on-demand -- cold is expected when idle, not a fault"
        ),
        "local_observer_backend": observer_ok,
        "local_observer_backend_note": (
            None if observer_ok else "on-demand -- cold is expected when idle, not a fault"
        ),
    }


@app.get("/usage/rows")
async def usage_rows(start: str, end: str):
    """Raw rows for [start, end) -- the exact shape hermes_usage_log.fetch_range() already
    returns, read off this host's own local usage_log (written by chat_completions() below).
    The one caller-facing surface for this log: unlike every other piece of V6 state, it has no
    shared store or sibling HTTP read anywhere else, since it did not exist before 1.1.0. See
    that version's changelog for why a cross-host HTTP read rather than a shared file."""
    return fetch_range(start, end)


@app.get("/v1/models")
async def list_models():
    data = []
    for role in sorted(ALL_ROLES):
        if role == "dispatch":
            desc = "Answered locally on Spark0 (Hermes-4.3-36B, llama.cpp) - never proxied."
        elif role == "author":
            desc = ("Answered locally on Spark0 (Huihui-GLM-4.7-Flash-abliterated, llama.cpp) - "
                    "never proxied. Creative/evaluation + general-purpose abliterated, one seat.")
        elif role == "observer":
            desc = ("Answered locally on Spark0 (NVIDIA-Nemotron-3.5-Bolt-74B-A9B + mmproj, "
                    "llama.cpp, on-demand) - never proxied elsewhere. Vision/multimodal judge; "
                    "accepts OpenAI-shaped image_url content blocks in `messages`, not just text.")
        else:
            desc = ("GLM-5.3-Flash, TensorFold TP2 (dgx-spark/dgx-spark2) - primary code "
                    "generation / general reasoning.")
        data.append({"id": role, "object": "model", "owned_by": "hermes", "description": desc})
    data.append({
        "id": "orator", "object": "model", "owned_by": "hermes",
        "description": ("Kokoro-82M via Kokoro-FastAPI (CPU, on-demand), text-to-speech. Not a "
                         "chat-completions role -- POST /v1/audio/speech with model: \"orator\", "
                         "not /v1/chat/completions."),
    })
    return {"object": "list", "data": data}


async def wake_role(role: str):
    """Submit a `wake` job to the broker for an on-demand role and block until it reports the
    backend healthy (already-warm counts as success immediately -- see
    hermes-model-wake-worker.py). Raises on timeout or a dead job, which the caller turns into a
    503 rather than proxying to a backend that may not be there. Same pattern hermes-router.py's
    own wake_role() used before it was retired -- ported here rather than re-derived, since this
    dispatcher is the real request path those roles' on-demand callers now hit."""
    auth = {"Authorization": f"Bearer {BROKER_TOKEN}"}
    r = await client.post(f"{BROKER_URL}/jobs", json={"type": "wake", "payload": {"role": role}},
                           headers=auth, timeout=15.0)
    r.raise_for_status()
    job_id = r.json()["id"]

    deadline = time.monotonic() + WAKE_POLL_TIMEOUT_S
    while time.monotonic() < deadline:
        r = await client.get(f"{BROKER_URL}/jobs/{job_id}", headers=auth, timeout=10.0)
        r.raise_for_status()
        job = r.json()
        if job["state"] == "done":
            return
        if job["state"] == "dead":
            raise RuntimeError(f"wake job for {role!r} failed: {job.get('error')}")
        await asyncio.sleep(2)
    raise RuntimeError(f"wake job for {role!r} did not finish within {WAKE_POLL_TIMEOUT_S}s")


def _as_single_sse_chunk(completion: dict):
    """Repackage one complete chat.completion as a one-shot SSE stream.

    This dispatcher always calls the backend with stream=False (see chat_completions) and never
    relays incremental deltas, so a streaming caller gets the whole answer as a single well-formed
    chunk instead of the token-by-token UI experience - still a valid OpenAI streaming response,
    just not an incremental one.
    """
    choice = completion["choices"][0]
    message = choice.get("message", {}) or {}
    base = {
        "id": completion.get("id", ""),
        "object": "chat.completion.chunk",
        "created": completion.get("created", int(time.time())),
        "model": completion.get("model", ""),
    }
    delta = {"role": "assistant", "content": message.get("content", "")}
    if message.get("tool_calls"):
        delta["tool_calls"] = [{**tc, "index": i} for i, tc in enumerate(message["tool_calls"])]
    delta_chunk = {**base, "choices": [{
        "index": choice.get("index", 0),
        "delta": delta,
        "finish_reason": None,
    }]}
    yield f"data: {json.dumps(delta_chunk)}\n\n"
    final_chunk = {**base, "choices": [{
        "index": choice.get("index", 0),
        "delta": {},
        "finish_reason": choice.get("finish_reason", "stop"),
    }]}
    yield f"data: {json.dumps(final_chunk)}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    role = body.get("model")
    want_stream = bool(body.get("stream"))

    if role not in ALL_ROLES:
        return JSONResponse(status_code=400, content={
            "error": f"unknown model/role {role!r} - expected one of {sorted(ALL_ROLES)}"
        })

    if role in ON_DEMAND_ROLES:
        try:
            await wake_role(role)
        except Exception as exc:
            return JSONResponse(status_code=503, content={
                "error": f"{role!r} is on-demand and failed to wake: {exc!r}"
            })

    # Backend is always called non-streaming: this dispatcher has no incremental SSE relay, and
    # forwarding the caller's own stream=true verbatim used to make the backend return an SSE body
    # that r.json() then choked on (surfaced as a false "backend unreachable" - and, for GLM-aliased
    # roles, falsely fed the rank0 failure counter below).
    if role == "dispatch":
        target_url = LOCAL_CHAT_URL
        # No chat_template_kwargs/enable_thinking here (that was a vLLM+Qwen3-specific extension
        # for the old backend) -- the new Hermes-4.3-36B backend's reasoning is already disabled
        # server-side via llama-server's own --reasoning off flag (see 1.2.0, start-dispatch-spark0.sh).
        forward_body = {**body, "model": "Hermes-4.3-36B", "stream": False}
        fail_target = None
    elif role == "author":
        target_url = AUTHOR_CHAT_URL
        forward_body = {**body, "model": "Huihui-GLM-4.7-Flash-abliterated", "stream": False}
        fail_target = None
    elif role == "observer":
        target_url = OBSERVER_CHAT_URL
        # `messages` is carried through untouched by the {**body, ...} spread below -- an OpenAI-
        # shaped image_url content block in there reaches the backend exactly as the caller sent
        # it, no special-casing needed here for multimodal vs. text-only requests.
        forward_body = {**body, "model": "NVIDIA-Nemotron-3.5-Bolt-74B-A9B", "stream": False}
        fail_target = None
    else:  # role == "polymath" -- the only remaining member of ALL_ROLES at this point
        target_url = GLM_CHAT_URL
        forward_body = {**body, "model": "GLM-5.3-Flash", "stream": False}
        fail_target = "rank0"

    # stream is always forced False above, and vLLM/TensorFold both reject stream_options
    # outright unless stream=True.
    forward_body.pop("stream_options", None)

    call_start = time.monotonic()
    attempts = 2 if fail_target else 1
    last_exc = None
    for attempt in range(attempts):
        try:
            r = await client.post(target_url, json=forward_body,
                                   timeout=8.0 if attempt == 0 and attempts > 1 else 120.0)
            r.raise_for_status()
            if fail_target:
                await _record_success(fail_target)
            data = r.json()
            usage = data.get("usage") or {}
            log_request(role=role, status="ok",
                        latency_ms=int((time.monotonic() - call_start) * 1000),
                        prompt_tokens=usage.get("prompt_tokens"),
                        completion_tokens=usage.get("completion_tokens"),
                        total_tokens=usage.get("total_tokens"))
            if want_stream:
                return StreamingResponse(_as_single_sse_chunk(data), media_type="text/event-stream")
            return JSONResponse(status_code=r.status_code, content=data)
        except Exception as e:
            last_exc = e
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500:
                try:
                    with open("/opt/hermes-dispatch/400-debug.log", "a") as f:
                        f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} role={role} status={e.response.status_code} ---\n")
                        f.write("REQUEST: " + json.dumps(forward_body)[:4000] + "\n")
                        f.write("RESPONSE: " + e.response.text[:4000] + "\n")
                except Exception:
                    pass
                # A 4xx is the backend's own deterministic verdict on this exact request (most
                # often context_length_exceeded from a client whose conversation outgrew the real
                # window) -- a second attempt at a longer timeout can't change that answer, and it
                # is not evidence the backend itself is unhealthy, so (unlike a real connection
                # failure below) it must neither retry nor feed _record_failure()'s rank0/rank1
                # escalation counter (FAILURE_THRESHOLD=2 -- two attempts at the same deterministic
                # 4xx would otherwise reach it on a single caller request). Found live 2026-12-23:
                # one stuck OpenCode session resent an ~98.8k-token prompt against polymath's
                # 131072-token window for several minutes; every attempt got a clear 400 from the
                # backend that this function was swallowing into a generic 502 "unreachable" --
                # true of every role, not just polymath, since fail_target is None for the other
                # three and the old code fell through to the same final 502 either way. Passing the
                # real status/body straight through lets a caller (OpenCode's own compaction logic
                # included) see the actual, actionable reason instead of a generic failure.
                log_request(role=role, status="error",
                            latency_ms=int((time.monotonic() - call_start) * 1000),
                            error_message=f"backend returned {e.response.status_code}: {e.response.text[:500]}")
                try:
                    body = e.response.json()
                except Exception:
                    body = {"error": e.response.text[:2000]}
                return JSONResponse(status_code=e.response.status_code, content=body)
            if fail_target:
                await _record_failure(fail_target, f"proxied request failed: {e!r}")

    log_request(role=role, status="error",
                latency_ms=int((time.monotonic() - call_start) * 1000),
                error_message=str(last_exc)[:500])
    return JSONResponse(status_code=502, content={
        "error": f"backend for role {role!r} unreachable: {last_exc!r}"
    })


@app.post("/v1/audio/speech")
async def audio_speech(request: Request):
    """Orator (1.5.0) -- TTS, OpenAI-compatible, not chat-completions-shaped (see module
    docstring), so this is its own endpoint rather than a chat_completions() branch. Caller passes
    `model: "orator"` like any other role name on this dispatcher; translated to Kokoro-FastAPI's
    own expected `"model": "kokoro"` before forwarding, same pattern dispatch/author already use
    for their own backend-specific model strings."""
    body = await request.json()
    role = body.get("model")
    if role != "orator":
        return JSONResponse(status_code=400, content={
            "error": f"unknown model/role {role!r} for /v1/audio/speech - expected 'orator'"
        })

    try:
        await wake_role("orator")
    except Exception as exc:
        return JSONResponse(status_code=503, content={
            "error": f"'orator' is on-demand and failed to wake: {exc!r}"
        })

    forward_body = {**body, "model": "kokoro"}
    call_start = time.monotonic()
    try:
        r = await client.post(ORATOR_SPEECH_URL, json=forward_body, timeout=60.0)
        r.raise_for_status()
        log_request(role="orator", status="ok",
                    latency_ms=int((time.monotonic() - call_start) * 1000),
                    prompt_chars=len(str(body.get("input", ""))))
        return Response(content=r.content, status_code=r.status_code,
                         media_type=r.headers.get("content-type", "audio/mpeg"))
    except Exception as e:
        log_request(role="orator", status="error",
                    latency_ms=int((time.monotonic() - call_start) * 1000),
                    error_message=str(e)[:500])
        return JSONResponse(status_code=502, content={
            "error": f"backend for role 'orator' unreachable: {e!r}"
        })


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
