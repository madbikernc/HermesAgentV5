#!/usr/bin/env python3
# Version: 2.25.0
#
# 2.25.0 (2026-12-05) - Direct operator request: spark's ROUTER_BIND is now 0.0.0.0 (was the
# 127.0.0.1 default), narrowly ufw-restricted to one named LAN host (10.129.1.10) so it can use
# the fleet's OpenAI-compatible endpoint directly. No code change here -- ROUTER_BIND was already
# configurable (see Config block below); only the systemd Environment and a ufw rule changed, on
# spark only (spark-2 was unreachable at the time -- ping and SSH both timing out live, from spark
# itself -- so the same opening there is still pending). This corrects the 2.16.0/S27f trust-model
# paragraph below: "loopback-only" no longer describes spark's real bind. The conclusion it drew
# is otherwise unchanged for every host except 10.129.1.10 -- ufw is now load-bearing for keeping
# this still-unauthenticated endpoint narrow, not the bind address alone.
#
# 2.24.0 (2026-12-04) - direct operator report: "hermes guard is detecting a LOT". New
# KNOWN_SAFE_FIXED_PROMPTS: an exact-text exemption from Layer 2 classification for fixed,
# fleet-authored prompts that have no interpolated or player-derived component. Root cause: the
# Minecraft bots' DECISION_TICK_PROMPT (services/minecraft-bots/index.js) is sent byte-identical
# on every decision tick and, as of its 4.7.0 wording ("issue exactly one !command(args) for it
# right now"), scored MALICIOUS at p=0.9999 on hermes-guard's classifier every single time --
# confirmed from hermes-memory's own guard-log rows, 756-5700+ verdicts/day since 2026-11-28, zero
# real. Not the live-deadlock bug index.js's own 4.9.0 already fixed (analysis:true is
# unconditional there, so these were logged "analysis-allowed" and forwarded, never blocked) --
# this was pure waste, since every one of those verdicts also paid for a GUARD_CONFIRM round trip
# to dispatch that could never change the outcome. Paired with index.js 4.22.0's own reword of
# that prompt, as a second, independent fix: the exemption is exact-match only (never a
# prefix/substring, which is what makes it safe to add without becoming an injection-smuggling
# vector), so it costs one `in` check against a tiny frozenset and keeps protecting the fleet even
# if a future prompt wording trips the classifier again.
#
# 2.23.0 (2026-11-28) - FIRMAMENT_OBSERVABILITY: a Prometheus /metrics endpoint, on its OWN
# second HTTP listener (METRICS_BIND/METRICS_PORT, default 0.0.0.0:9101) -- deliberately not a
# new path on Handler's own server, which keeps its existing 127.0.0.1-only bind and its existing
# request-routing logic completely untouched. _log_usage() (every real request, success or
# failure) now also updates in-memory counters (_record_metric()); MetricsHandler's do_GET()
# renders them in Prometheus text format on each scrape. Hand-rolled rather than adding a
# `prometheus_client` dependency, matching this file's own existing stdlib-only style. Exposure is
# via ufw (HomeD13's IP only), the same pattern every other cross-host-reachable port in this
# fleet already uses -- see infra/network-planes.md.
#
# 2.22.0 (2026-11-19) - `omni` demoted resident -> on-demand on both branches, same pattern as
# muse's own 2.20.0 entry: spark-2 has no room to keep every backend pinned resident once a
# larger coder candidate needs to fit. Matches hermes-model-wake-worker.py 1.10.0's new
# WAKE_TARGETS entry and infra/hermes-omni/llama-omni.service's matching Restart=on-failure/
# no-[Install] edit. Revert is this one flag back to False plus
# `sudo systemctl enable --now llama-omni` on spark-2. Same change also promotes `coder`'s own
# metadata string to "Qwen3-Coder-Next-UD-Q4_K_M" (abliterated False, replacing
# Qwen3.8-27B-abliterated) -- caught and fixed one real gap live during deployment: this
# changelog entry originally claimed that update without the code actually doing it.
#
# 2.21.0 (2026-11-16) - new role `reflector`: GLM-5.3-Flash-Q2-DGX-Spark (stock), spark-2 only,
# port 8093, on-demand. HermesAgentV6 IMPLEMENTATION_PLAN.md GLM-5.3-Flash Paradigm A, Phase 2 --
# a GEPA reflection/candidate-generator backend, not an interactive tier (S31 already ran this
# checkpoint as `super` and returned NO-GO; this is a different use case, not a reversal of that
# finding). Called only by direct --endpoint from the GEPA harness scripts
# (tools/hermes-gepa-coder-fix.py/-build.py), never routed through this file's own dispatch table
# in practice, but registered here anyway for /v1/models visibility and consistency with every
# other role. See infra/hermes-reflector/README.md.
#
# 2.20.0 (2026-11-16) - `muse` demoted resident -> on-demand on both branches
# (HermesAgentV6/IMPLEMENTATION_PLAN.md §6.1/§9.1): spark-2 was observed at 118Gi/121Gi used,
# swap maxed 15/15Gi, with muse/omni/coder/coder2 all four concurrently resident/awake. Matches
# the coder2 on-demand pattern -- see hermes-model-wake-worker.py 1.8.0's new WAKE_TARGETS entry
# and infra/hermes-muse/llama-muse.service's matching Restart=on-failure/no-[Install] edit. Revert
# is this one flag back to False plus `sudo systemctl enable --now llama-muse` on spark-2.
#
# 2.19.2 (2026-11-04) - comment-only: `super`'s on_demand=True looked stale (super is resident),
# but hermes-model-wake-worker.py 1.7.0 now displaces super while log-analyst needs its memory,
# so the flag is what wakes it back. Comment on the ROLES entry says so; no code change.
#
# 2.19.1 (2026-11-04) - metadata-only, no routing change: `dispatch`'s /v1/models label said
# "Qwen3.6-35B-A3B (stock Q8)", but the live llama-dispatch backend on spark loads
# Qwen3.6-35B-A3B-UD-Q4_K_M.gguf (checked against its running command line). Label corrected on
# both branches. Every other ROLES label was checked against its node's live llama-server the same
# day and matches.
#
# 2.19.0 (2026-10-27) - IMPLEMENTATION_PLAN.md S44: `coder2` re-registered on both branches as the
# replacement model decision 2.18.0's own retirement comment said was pending -- GLM-4.7-Flash-
# Q4_K_M (stock), not Muse-Glimmer-30B, on the same port 8099/spark-2 shape. S39's dedicated
# `fleet_dualcoder_precision` suite (built after 2.18.0 was written) measured it 1.000 (6/6) against
# the retired incumbent's 0.000 (0/4, 2 timeouts) -- a direct, task-specific result superseding the
# 2026-09-05 BFCL proxy that originally justified Muse-Glimmer. `hermes-dualcoder.py`'s
# security_review()/meta_review() calls still hard-code the role name "coder2" and need no change --
# this re-registration is exactly what unblocks them. Also updates `omni`'s and `muse`'s metadata
# labels for their own S44 model swaps (gemma-4-26B-A4B-it -> Nemotron-3.5-Bolt-74B-A9B;
# Qwen3.6-35B-A3B-abliterated -> Nemotron-3-Nano-Omni-30B-A3B-Reasoning) -- per this file's own
# "update this dict when a checkpoint changes" policy. Flagging plainly, not silently: the new
# `muse` checkpoint is NVIDIA stock, not one of this fleet's `Huihui-*-abliterated` forks -- the
# `abliterated` field changes True->False to match reality. S39's `fleet_muse_contract` suite
# measured it beating the abliterated incumbent decisively on override-resistance (8/9 vs 3/9)
# regardless, but this is the one S44 swap with a live downstream consumer (Minecraft bot
# in-character chat) outside the benchmark suite itself -- watch for new refusal patterns there.
#
# 2.18.0 (2026-10-20) - `coder2` retired from ROLES on both branches, direct operator request
# (IMPLEMENTATION_PLAN.md S31's coder2 follow-up): real usage measured at ~1 wake/week over 30
# days, and its own code comments (hermes-dualcoder.py) already documented chronic reasoning-
# token-bloat/timeout problems identical to what the S31 bake-off just found in an unrelated
# candidate. Muse-Glimmer-30B unloaded (llama-coder2.service stopped) and unregistered (removed
# from ROLES here and from WAKE_TARGETS in hermes-model-wake-worker.py 1.5.0) -- weights kept on
# disk, not deleted. Two real stock-model replacement candidates (Devstral-Small-2507,
# Seed-OSS-36B-Instruct) are staged on spark-2 pending benchmarking in a parallel session.
# hermes-dualcoder.py's own security_review()/meta_review() calls still hard-code the role name
# "coder2" and are left untouched -- they will now error if that path is ever exercised, an
# accepted consequence until a replacement is chosen, not silently patched around here.
#
# 2.17.0 (2026-10-18) - S40 Phase D: the router-level structural tripwire (Tier B, design doc
# §7). A request carrying `tools`/`functions` now gets a buffered response path instead of the
# usual live chunk-by-chunk relay -- extract_tool_calls() reconstructs every tool_calls/
# function_call entry (plain JSON or OpenAI's own SSE delta-accumulation shape), and
# check_tool_calls() runs each through hermes_egress_guard.check_tool_call() before anything is
# written to the client. A denial sends a 400 instead of relaying, fail closed. No real caller
# sets `tools`/`functions` today (confirmed, design doc §3), so every existing request still
# takes the exact unchanged fast path -- this costs today's real traffic nothing and has nothing
# to catch yet, by design (the design doc's own "closing the gap before it exists" framing, same
# discipline as S18's exit-gate wording: never claimed as a live fix). New offline test suite at
# infra/hermes-router/tests/test_tier_b.py.
#
# 2.16.0 (2026-10-09) - S27f: ANALYSIS-MODE SCREENING. A caller may send
# `X-Hermes-Screening: analysis` to say "the payload of this call is gathered data, not a request",
# and Layer 2 then SCANS AND LOGS but does not block.
#
# Why this exists: S22d replaced Layer 2 with a classifier that actually detects injections, and
# it immediately blocked the fleet's own analysis prompts -- hermes-news-digest's summarization of
# security articles scored MALICIOUS at 1.000 on all six topics. That is the screener being right
# about the text and wrong about the situation. hermes-logs.py's own header already states the
# doctrine this restores: "Screening is asymmetric, deliberately, not an oversight. The caller's
# request is screened... The data this agent gathers is deliberately NOT run through the same
# block-on-detection screen before reaching `super` -- that data is attack-shaped by construction."
# Before S22d that doctrine held by accident, because Prompt-Guard-2 missed almost everything.
#
# What the exemption does and does not do:
#   * Layer 1 still runs and still BLOCKS. It is deterministic, sub-millisecond, and its
#     always-block set (chat-template control tokens, bidi overrides) has no honest reason to
#     appear even inside quoted content.
#   * Layer 2 still runs, still classifies, and the verdict is still logged to hermes-memory --
#     it just does not return 400. So an analysis payload that WOULD have been blocked is visible
#     in the journal and in the verdict log, which is also the first time this fleet records Layer-2
#     verdicts for traffic that was allowed through (S22a item 2 found the log held only catches).
#   * No Matrix notice or email on an exempt would-have-blocked, deliberately: the digest alone
#     would fire six a day and the alert would stop meaning anything.
#
# The trust model is the honest one: this header is exactly as trustworthy as every other field in
# a router request, because the router has no bearer auth of its own (S12 established that). Until
# 2.25.0 the bind address (loopback-only) was the entire security boundary; on spark it is now the
# bind address plus a ufw rule naming one LAN host. Any process that can reach the router -- every
# same-node process, plus that one named host -- can already choose its own role and prompt;
# letting it also declare "this is analysis" grants nothing it did not already have. It is logged
# on every use so the choice is auditable rather than invisible.
#
# NOT exempt, and must never be: hermes-dispatch.py, hermes-presenter.py and
# hermes-minecraft-triage.py. Those carry user- and player-originated REQUESTS, which is precisely
# what Layer 2 exists to screen -- S6's own 8.2 concern. The exemption is for payloads that are
# data by construction, not for every caller that finds screening inconvenient.
#
# 2.15.0 (2026-10-09) - S22c: the Layer-2 block message no longer hardcodes
# "Prompt Guard 2". hermes-guard 2.0.0 serves Layer 2 with a stock LLM, so the name is read
# from the verdict's own `mode` field (falling back to "classifier" for an older guard).
# No change to the screening logic, the call site, or the fail-open behaviour.
#
# 2.14.0 (2026-10-07) — `coder` moved from spark to spark-2 (fleet-health investigation: spark
# was chronically at ~97% memory, swapping heavily, and coder -- on-demand but in near-continuous
# real use, never actually idling out -- was its single largest avoidable resident consumer).
# Weights rsynced spark -> spark-2 over bond-fabric0 (16.8GB in 38s, sha256-verified identical).
# `coder` now shares spark-2 with `coder2`, which the original placement deliberately avoided for
# memory-bandwidth isolation during dual-coder review -- checked hermes-dualcoder.py's task log
# first: zero real reviews claimed in 30 days, and its two security_review() calls are sequential
# even when it does run, so this is accepted as a dormant risk. See ROLES' own inline comments.
# Companion changes: hermes-model-wake-worker.py's WAKE_TARGETS (coder entry moved to spark-2's
# branch), new llama-coder.service/start-coder.sh/hermes-coder-idle-sleep.{service,timer} on
# spark-2 (infra/hermes-router/README.md §3 updated), ufw opened on spark-2 for spark -> :8094,
# spark's own llama-coder.service and idle-sleep timer stopped and disabled.
#
# 2.13.0 (2026-09-24) — `omni`'s backend swapped from Nemotron-3-Nano-Omni-30B-A3B to
# gemma-4-26B-A4B-it (Google, stock, MoE/4B-active). Metadata-only change here; no routing shape,
# port, or residency change. Driven by a real bake-off on six genuine Reolink motion-event frames
# pulled from the NAS archive, not benchmark cards: Nemotron missed a second parked vehicle gemma
# caught, and asserted a car was "driving" from a single still -- a direct breach of the caller's
# own "do not speculate" instruction, verified by looking at the actual image. gemma also obeys the
# callers' "one or two sentences" limit (a third candidate, Qwen3-VL-8B, matched gemma on accuracy
# but ignored the length limit and ran ~3.5x slower on 4K frames). Cost: ~0.6s more per frame than
# Nemotron; saves ~7.4GB resident. Nemotron's weights are NOT deleted and
# `/opt/llama.cpp/start-omni.sh.nemotron` is the one-file rollback.
#
# 2.12.0 (2026-09-19) — Direct request: guard alerting only ever named which category fired,
# not what text actually tripped it. Layer 1's email already embedded matched snippets (via
# `hits`), but its Matrix real-time notice and its hermes-memory row didn't -- and Layer 2 had
# no matched-string concept at all to fall back on (it's a whole-message classifier, not a
# pattern matcher), so its Matrix notice carried only a score and its hermes-memory row carried
# only label/score, no text. That last gap mattered beyond alerting: memory_log_guard_verdict's
# own docstring says this table is meant as "the training set if Layer 2 is ever tuned" --
# a training set with no text in it can't serve that purpose. Fixed by threading the matched
# snippets (L1) or a truncated copy of the triggering message (L2) through to both the Matrix
# notice and the memory_log_guard_verdict call, for block AND flag on L1 (flag was silent on
# this before too). New `_truncate()` helper caps what lands in a chat notice or memory row --
# email keeps carrying the untruncated text/hits it always did.
#
# 2.11.0 (2026-09-11) — real incident, traced live: a "Camera check" request got a 400 from
# Layer 1 for a conversation with nothing actually wrong in it. Layer 1 was scanning
# payload["messages"] in full on every single call -- callers resend the whole conversation every
# turn, so one tool-role message anywhere in an 80-message history that matched any block category
# poisoned every subsequent turn of that conversation permanently, with no client-side recovery
# short of starting a new conversation. Layer 2 never had this bug: its own 2.6.0 entry already
# states the right principle ("every prior turn already passed screening the request it first
# arrived in"). Fixed by giving Layer 1 the identical newest-user/tool-message-only scoping Layer 2
# already used -- the two now share one newest_idx/newest computation instead of each doing its
# own pass over messages. No change to hermes_injection_guard.py itself; scan()/severity() were
# already per-message primitives, scan_messages() (the full-list wrapper this call site used to
# call) just isn't the right tool for a resent-every-turn payload. Known, accepted limitation
# carried over unchanged from Layer 2's own design: a turn that appends more than one new tool-role
# message (a multi-tool round) only has its single newest message screened, same gap Layer 2 has
# always had -- not introduced here, and not what this fix addresses.
#
# 2.10.0 (2026-09-05) — new `coder2` role (Muse Glimmer 30B, Meta, stock/Apache-2.0, port 8099 on
# spark-2), the dual-coder review orchestrator's second reviewer -- real bake-off findings showed
# `coder` and Muse Glimmer are asymmetric, not redundant (coder wins ifeval/mmlu_pro, Muse Glimmer
# wins BFCL function-calling decisively), which is the actual case for a second coder rather than a
# replace-and-retire swap. Deliberately cross-node (muse/omni's dual-branch shape, not coder's
# same-node one) so the two coding backends' back-and-forth review traffic never contends for
# spark's own memory bandwidth or its always-resident dispatch traffic. `ON_DEMAND_ROLES`/`/v1/models`
# need no changes -- both already generic over `ROLES`.
#
# 2.9.0 (2026-09-04) — Direct operator request: chat access to a "model report" (which checkpoint
# backs each role, where it lives, whether it's abliterated). `ROLES` entries grow two metadata
# fields, `model` and `abliterated` (pure description, never branched on), and `/v1/models` now
# echoes them alongside `backend_url`/`on_demand` so `hermes-status.py`'s new `modelreport` source
# (1.3.0) can build the report from one local GET instead of hardcoding a second copy of this
# table. `embed` isn't in `ROLES` (never proxied by this router) and isn't reachable this way —
# `hermes-status.py` documents that gap where it hardcodes `embed`'s own fixed endpoint.
#
# 2.8.0 (2026-08-29) — HermesAgentV5 S13: `nano` removed from `ROLES` on both branches. Retirement
# was announced at S6 ("nano is retired as a role name" — target §4.1) and deferred at S6, S8, and
# S9 in turn; S13 is the stage that actually does it. `llama-nano.service` itself is stopped and
# disabled the same stage (see IMPLEMENTATION_PLAN.md S13) — a request for role "nano" now gets a
# real 400 from this router rather than silently succeeding against a backend nothing else expects
# to be there.
#
# 2.7.0 (2026-08-29) — HermesAgentV5 S6: new `dispatch` role, Qwen3.6-35B-A3B stock (never
# abliterated — target §12.1), resident on spark at :8097 (not the target's eventual :8088,
# which is nano's until nano actually retires at S8). Called by the new `hermes-dispatch.py`
# service, same as any other role — no special-casing in this file.
#
# 2.6.0 (2026-08-29) — HermesAgentV5 S5: Layer 2 wired in. After Layer 1 passes (not already
# blocked), the newest user/tool message is sent to hermes-guard.py's `/classify` (Meta's
# Llama-Prompt-Guard-2-22M, stock, resident on spark). A confident MALICIOUS verdict is treated
# as a block, same response shape Layer 1's block already used -- target §8's "classifier model
# second" step, catching semantic/paraphrased manipulation Layer 1's regex patterns can't
# enumerate. Scoped to the newest message only, not the full history: callers resend the whole
# conversation every request, and re-running a real model inference call over every already-
# screened prior turn on every single turn would multiply cost by conversation length for no
# added signal. Guard service unreachable -> Layer 2 is skipped for that request (logged once),
# never a hard failure -- same fail-open-on-infra-unavailability rule log_event() already
# follows, applied to availability instead of logging. Every non-clean verdict from either layer
# (Layer 1 flag/block, Layer 2 hit) is now also logged to hermes-memory's `turns` table
# (task_id="guard-log", agent="guard") in addition to hermes_injection_guard.py's own local
# guard_log db, which keeps `/guard/stats`. Best-effort, wrapped -- a memory-logging failure must
# never affect the actual proxied request, same rule every other logging call in this file holds.
#
# 2.5.0 (2026-08-29) — HermesAgentV5 S1 (../HermesAgentV5/IMPLEMENTATION_PLAN.md): `muse` and
# `omni` move back to spark-2, restoring the two-node split that 2.1.0/2.2.0 collapsed on
# 2026-08-26. The `coder`-vs-`coder2` benchmark that justified freeing spark-2 concluded on its
# own — coder2 (Qwen3.8-Flash-Next, qwen4exp architecture) fails to load on this llama.cpp build;
# incumbent `coder` (Qwen3.8-27B-abliterated) stays. No ROLES shape change, only which node's
# ROUTER instance resolves muse/omni to 127.0.0.1 vs the peer's LAN IP — see the two branches
# below.
#
# 2.4.0 (2026-08-28) — Direct request: injection-guard alerts now also go to email, and a new
# `/guard/stats` GET endpoint exposes 24h block/flag counts (backed by hermes_injection_guard.py
# 1.1.0's new SQLite log) so hermes-fleet-health.py can fold them into the daily digest without
# SSHing into each node. Email fires on "block" only, not "flag" — a block is rare and each one is
# real signal; flags roll into the daily digest instead, same alert-fatigue avoidance
# hermes-fleet-health.py's own dead_recent window already established for the broker. EMAIL_PASSWORD
# is fetched once at startup by hermes-router-wrapper.sh (1.1.0) alongside the existing
# FLEETOPS_MATRIX_TOKEN/BROKER_TOKEN fetches — this is a resident daemon, not a one-shot script, so
# it follows this file's own established fetch-once-at-startup idiom rather than
# hermes-fleet-health.py's per-invocation vault-get-secret.sh call (right for a once-daily batch
# script, wrong for a process handling live traffic continuously). Written, not yet deployed —
# same caveat as 2.3.0's own entry below: no service on spark/spark-2 has restarted to pick this
# up, and email delivery specifically has not been exercised at all (no SMTP credential available
# in this environment to test against).
#
# 2.3.0 (2026-08-28) — Added a Layer-1 injection guard (hermes_injection_guard.py) ahead of every
# proxied request: regex scan of payload["messages"] for command-injection, SQL-injection,
# role/delimiter spoofing, and Unicode smuggling, keyed by each message's declared role (a
# `tool`-role hit on cmd/sql patterns blocks outright — adversarial retrieved content has no
# legitimate reason to contain shell/SQL syntax; a `user`-role hit only flags, since people
# legitimately paste shell scripts and SQL for `coder` to review). role_spoof/unicode_smuggling
# hits block regardless of role. This is Layer 1 only — deterministic pattern matching, no model
# call. A Layer 2 semantic classifier (Prompt Guard 2, run as its own resident `guard` role) is
# designed but not yet built; see hermes_injection_guard.py's own docstring. Written, not yet
# deployed or exercised against live traffic — no service on spark/spark-2 has been restarted to
# pick this up, and this changelog entry is not itself evidence that it works.
#
# 2.2.0 (2026-08-26) — `muse` and `omni` moved from spark-2 to spark (both still always-resident,
# ports unchanged) to free spark-2 entirely for a coder-vs-coder2 benchmark (Qwen3.8-Flash-Next
# candidate) that needs the full node. Files verified identical via sha256 before cutover (muse's
# copy on spark predates Stage 8's original move and was never deleted, so rsync's quick-check
# skipped re-transferring it — checksum-confirmed rather than trusted blind). spark-2 is now
# expected to run only `coder`/`coder2` for the duration of the benchmark.
#
# 2.1.0 (2026-08-26) — `coder` moved from spark-2 (always-off, Qwen3-Coder-Next, retired) to
# spark (on-demand, Qwen3.8-27B-abliterated, port 8094) after a real execution-verified bake-off:
# Coder-Next crashed with a TypeError on its own generated code, Qwen3.8 passed all correctness
# checks. ON_DEMAND_ROLES now includes `coder` alongside `super` -- see
# tools/hermes-model-wake-worker.py 1.2.0 for the matching WAKE_TARGETS entry.
#
# hermes-router — names a role instead of a port (IMPLEMENTATION_PLAN.md §4a/§4b, Stage 2).
#
# A tiny OpenAI-compatible reverse proxy in front of the fleet's resident backends. Callers set
# `model` to a role name ("nano", "super", "coder", "muse", "omni") in an otherwise normal
# /v1/chat/completions request; the router reads that field and forwards to the matching
# backend's real host:port, streaming or not, unchanged otherwise. Internal only — binds
# 127.0.0.1, no new firewall rule on the caller-facing side. Weaver's own direct Tailscale
# exposure (IDE/CLI use) is separate and bypasses this router entirely.
#
# 2.0.0 (HermesAgentV4 rewrite of HermesAgentRedo's hermes-router.py 1.2.0):
#
# - Role names changed: core/weaver/muse/vision -> nano/super/coder/muse/omni
#   (IMPLEMENTATION_PLAN.md §1, §2c, §4). "muse" keeps its name across the rewrite since the
#   underlying capability and model didn't change (§4b's bake-off kept the existing checkpoint).
#
# - Capability endpoints, not persona-pinned nodes (§2c): this same file runs on BOTH `spark`
#   and `spark-2`, selected via HERMES_NODE. As of 2.5.0, `nano`/`super`/`coder`/`embed` live on
#   spark and `muse`/`omni` live on spark-2 — the split 2.1.0/2.2.0 temporarily collapsed for a
#   coder-vs-coder2 benchmark (2026-08-26 to 2026-08-29) is restored now that the benchmark has
#   concluded. `coder` moved from spark-2 to spark 2026-08-26, on-demand
#   rather than always-resident, after a bake-off picked Qwen3.8-27B-abliterated over the
#   spark-2-resident Qwen3-Coder-Next. Whichever node this instance runs on, roles hosted on THIS node resolve to
#   127.0.0.1; roles hosted on the OTHER node resolve to its LAN IP. Either persona's gateway
#   always talks to its own node's local router; cross-node hops happen inside the router, not
#   the caller. This needs a narrow ufw rule on each node allowing the peer's IP to reach the
#   specific backend ports it proxies to — LAN-scoped, same posture Continuwuity's node-to-node
#   traffic already uses (IMPLEMENTATION_PLAN.md §4e), not a new general opening.
#
# - `super` is loaded on demand, not always resident (§4a — real byte-verified sizes made
#   always-resident infeasible alongside anything else). Waking and idling it is modeled as a
#   broker job (JOB_TYPE=wake), not embedded router/sudo logic — same "no LLM turn, and no
#   general-purpose router process, is ever load-bearing for a mechanical/privileged action"
#   principle IMPLEMENTATION_PLAN.md §4c already established for cross-node work. Before
#   proxying a request to an on-demand role, the router submits a wake job to the broker (which
#   lives on `spark` regardless of which node's router is asking — the same cross-node path
#   HomeD13's render-worker already uses) and polls for completion. See
#   tools/hermes-model-wake-worker.py, which does the actual `sudo systemctl start` — always
#   locally, on the same host as the unit it starts, never over SSH or a network privilege hop.
#
# Deliberately boring: Python stdlib only (http.server + urllib), one file, no new dependencies —
# same rule as hermes-broker.py.
#
# Posts a real-time notice to FleetOps for every request it actually routes (role + prompt
# snippet + timestamp), the same pattern hermes-broker.py uses for job delivery — because an LLM
# claiming it used a role is not evidence that it did (LESSONS_LEARNED.md §2g, "the phantom
# Weaver"). This does not prevent fabrication — nothing at the prompt level reliably does (§2f)
# — but it makes it instantly, independently checkable in the same room the claim would be made
# in. Best-effort: routing still works with FLEETOPS_MATRIX_TOKEN unset, notice delivery just
# gets skipped.
#
# Every routed request is also logged to hermes_usage_log.py's SQLite store (role, status,
# latency, TTFB, token counts when available). Token counts come from the backend's own `usage`
# object: for a non-streaming response it's already in the JSON; for a streaming one,
# `stream_options: {"include_usage": true}` is injected into the forwarded payload when the
# caller didn't set it, so the final SSE chunk carries one too. Logging is best-effort and
# wrapped so a logging failure can never affect the actual proxied request — same rule the
# FleetOps notice above follows.
#
# Config-drift trap (IMPLEMENTATION_PLAN.md §3a, inherited): a caller's own declared context
# length can silently override what the live backend actually reports. If you change a backend's
# --ctx-size, update the caller's config in the same pass — this router does not paper over that.
#
# Config, all from the environment:
#   HERMES_NODE            required — "spark" or "spark-2", selects the ROLES table below
#   SPARK_LAN_IP            default 10.129.1.15
#   SPARK2_LAN_IP           default 10.129.1.17
#   ROUTER_BIND             default 127.0.0.1
#   ROUTER_PORT             default 8080
#   BROKER_URL              default http://<SPARK_LAN_IP>:8100 (broker always lives on spark)
#   BROKER_TOKEN            required if any role is on-demand — same token every other broker
#                           caller in this fleet uses (fetched from Vaultwarden by the wrapper)
#   WAKE_POLL_TIMEOUT_S     default 150 — how long to wait for an on-demand role to come up
#   MATRIX_HOMESERVER       default http://127.0.0.1:6167
#   FLEETOPS_MATRIX_TOKEN   optional — if unset, notices are skipped with a one-time warning
#   FLEETOPS_ROOM           optional — room to post notices into
#   HERMES_USAGE_DB         optional — see hermes_usage_log.py, default ~/.hermes/state/usage.db
#   HERMES_GUARD_DB         optional — see hermes_injection_guard.py, default
#                           ~/.hermes/state/injection_guard.db
#   EMAIL_PASSWORD          optional — if unset, guard block emails are skipped with a one-time
#                           warning (fetched from Vaultwarden's `email-sintra` item by the wrapper,
#                           same secret hermes-fleet-health.py's daily digest already uses)
#   GUARD_URL               default http://<SPARK_LAN_IP>:8096 (Layer 2 lives on spark only)
#   GUARD_TOKEN             optional — if unset, Layer 2 is skipped with a one-time warning;
#                           Layer 1 alone still runs
#   MEMORY_URL              default http://<SPARK_LAN_IP>:8102 (hermes-memory lives on spark only)
#   MEMORY_TOKEN            optional — if unset, guard verdicts are still enforced but not logged
#                           to hermes-memory, with a one-time warning

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_alert_common  # noqa: E402
import hermes_egress_guard  # noqa: E402
import hermes_injection_guard  # noqa: E402
import hermes_usage_log  # noqa: E402

BIND = os.environ.get("ROUTER_BIND", "127.0.0.1")
PORT = int(os.environ.get("ROUTER_PORT", "8080"))

# FIRMAMENT_OBSERVABILITY (2026-11-28): a SEPARATE listener, deliberately not a new path on the
# main Handler above -- that one stays 127.0.0.1-only exactly as it's always been, no change to
# its bind address or its request-routing logic at all. This one exists only to serve /metrics,
# bound broadly (like every other cross-host-reachable service in this fleet, e.g. hermes-broker)
# and restricted by ufw to HomeD13's own IP, the same pattern already used everywhere else here --
# see infra/network-planes.md's own account of why firewall, not bind address, is this fleet's
# actual access-control layer.
METRICS_BIND = os.environ.get("ROUTER_METRICS_BIND", "0.0.0.0")
METRICS_PORT = int(os.environ.get("ROUTER_METRICS_PORT", "9101"))

# EMAIL_PASSWORD/FLEETOPS_TOKEN/FLEETOPS_ROOM are owned by hermes_alert_common now (S32 item
# b) -- re-exported here only because main()'s startup banner below reads them directly.
EMAIL_PASSWORD = hermes_alert_common.EMAIL_PASSWORD
FLEETOPS_TOKEN = hermes_alert_common.FLEETOPS_TOKEN
FLEETOPS_ROOM = hermes_alert_common.FLEETOPS_ROOM

SPARK_IP = os.environ.get("SPARK_LAN_IP", "10.129.1.15")
SPARK2_IP = os.environ.get("SPARK2_LAN_IP", "10.129.1.17")

NODE = os.environ.get("HERMES_NODE", "")
if NODE not in ("spark", "spark-2"):
    sys.exit(f"HERMES_NODE must be 'spark' or 'spark-2', got {NODE!r}")

# role -> (base_url, on_demand, model, abliterated). `model`/`abliterated` were added in 2.9.0
# purely as self-describing metadata for /v1/models — the router never branches on them, so
# there's no accuracy-enforcement mechanism beyond "update this dict when a checkpoint changes,"
# same trust level every other value in this table already has.
if NODE == "spark":
    ROLES = {
        # on_demand=True is load-bearing since 2026-11-04: super is resident, but the wake worker
        # stops it while log-analyst needs its memory, and a super request wakes it back.
        "super": ("http://127.0.0.1:8095", True, "Huihui-GLM-4.7-Flash-abliterated", True),
        # coder moved to spark-2 2026-10-07 (fleet-health investigation: spark was chronically
        # at ~97% memory / swapping; coder was its single largest avoidable resident consumer).
        # Promoted to Qwen3-Coder-Next-UD-Q4_K_M 2026-11-19, see this file's 2.22.0 changelog
        # entry above -- not an abliterated fork, unlike the model it replaced.
        "coder": (f"http://{SPARK2_IP}:8094", True, "Qwen3-Coder-Next-UD-Q4_K_M", False),
        # muse: resident -> on-demand 2026-11-16, see this file's 2.20.0 changelog entry above.
        "muse": (f"http://{SPARK2_IP}:8090", True, "NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning (stock, text-only load)", False),
        # omni: resident -> on-demand 2026-11-19, see this file's 2.22.0 changelog entry above.
        "omni": (f"http://{SPARK2_IP}:8091", True, "NVIDIA-Nemotron-3.5-Bolt-74B-A9B (stock)", False),
        # reflector: new 2026-11-16, see this file's 2.21.0 changelog entry above.
        "reflector": (f"http://{SPARK2_IP}:8093", True, "GLM-5.3-Flash-Q2-DGX-Spark (stock)", False),
        # Port 8097, not the target's proposed 8088 -- that was nano's port and moving dispatch onto
        # it now that nano is retired (S13) would mean touching start-dispatch.sh, this unit, ufw,
        # and S12's DISPATCH_CHAT_URL standby override in the same pass for a cosmetic port-number
        # match with no functional benefit. Deferred, not forgotten -- see IMPLEMENTATION_PLAN.md S13.
        "dispatch": ("http://127.0.0.1:8097", False, "Qwen3.6-35B-A3B-UD-Q4_K_M (stock)", False),
        # S44 (2026-10-27): re-registered -- see this file's own 2.19.0 changelog entry above.
        "coder2": (f"http://{SPARK2_IP}:8099", True, "GLM-4.7-Flash-Q4_K_M (stock)", False),
        # S44 (2026-10-27): new role, split off `super`'s own log-analyst duty -- see
        # hermes-logs.py's own changelog. On-demand like `super`, same node (spark), new port 8098.
        "log-analyst": ("http://127.0.0.1:8098", True, "NousResearch Hermes-4.3-36B-Q4_K_M (stock)", False),
    }
else:
    ROLES = {
        "super": (f"http://{SPARK_IP}:8095", True, "Huihui-GLM-4.7-Flash-abliterated", True),
        # coder moved here from spark 2026-10-07 -- see spark branch's own comment above.
        "coder": ("http://127.0.0.1:8094", True, "Qwen3-Coder-Next-UD-Q4_K_M", False),
        # muse: resident -> on-demand 2026-11-16, see spark branch's own comment above.
        "muse": ("http://127.0.0.1:8090", True, "NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning (stock, text-only load)", False),
        # omni: resident -> on-demand 2026-11-19, see spark branch's own comment above.
        "omni": ("http://127.0.0.1:8091", True, "NVIDIA-Nemotron-3.5-Bolt-74B-A9B (stock)", False),
        # reflector: new 2026-11-16, see spark branch's own comment above.
        "reflector": ("http://127.0.0.1:8093", True, "GLM-5.3-Flash-Q2-DGX-Spark (stock)", False),
        "dispatch": (f"http://{SPARK_IP}:8097", False, "Qwen3.6-35B-A3B-UD-Q4_K_M (stock)", False),
        # S44 (2026-10-27): re-registered -- see spark branch's own comment above.
        "coder2": ("http://127.0.0.1:8099", True, "GLM-4.7-Flash-Q4_K_M (stock)", False),
        # S44 (2026-10-27): see spark branch's own comment above -- log-analyst lives on spark.
        "log-analyst": (f"http://{SPARK_IP}:8098", True, "NousResearch Hermes-4.3-36B-Q4_K_M (stock)", False),
    }

ON_DEMAND_ROLES = {role for role, (_, on_demand, _, _) in ROLES.items() if on_demand}

BROKER_URL = os.environ.get("BROKER_URL", f"http://{SPARK_IP}:8100").rstrip("/")
BROKER_TOKEN = os.environ.get("BROKER_TOKEN", "")
WAKE_POLL_TIMEOUT_S = int(os.environ.get("WAKE_POLL_TIMEOUT_S", "150"))

GUARD_URL = os.environ.get("GUARD_URL", f"http://{SPARK_IP}:8096").rstrip("/")
GUARD_TOKEN = os.environ.get("GUARD_TOKEN", "")
MEMORY_URL = os.environ.get("MEMORY_URL", f"http://{SPARK_IP}:8102").rstrip("/")
MEMORY_TOKEN = os.environ.get("MEMORY_TOKEN", "")

MAX_BODY = 32 * 1024 * 1024  # 32MB — generous for a request body, bounded


def log(msg):
    print(f"[hermes-router:{NODE}] {msg}", flush=True)


def send_email(subject, body):
    """Thin wrapper over hermes_alert_common.send_email() (S32 item b) so every call site
    below keeps reading "send_email(...)" and gets this process's own log() prefix."""
    hermes_alert_common.send_email(subject, body, log=log)


def _truncate(text, limit=200):
    """Shared truncation for alert payloads — a Matrix notice or memory row carrying
    megabytes of a blocked prompt is its own minor incident. Adds a marker when it actually
    cut something, so an alert reader can tell "this is everything" from "this is a prefix"."""
    text = str(text)
    return text if len(text) <= limit else text[:limit] + f"...[+{len(text) - limit} chars]"


def matrix_notice(text):
    """Thin wrapper over hermes_alert_common.matrix_notice() (S32 item b)."""
    hermes_alert_common.matrix_notice(text, log=log)


_guard_warned = False
_guard_down = False  # S32 item (b): distinct from _guard_warned -- reachability flaps,
# a missing GUARD_TOKEN doesn't, so this one resets on recovery instead of warning once ever.

# Known fixed, fleet-authored prompts exempt from Layer 2 classification (2026-12-04, direct
# report: "hermes guard is detecting a LOT"). Matched by EXACT equality only, never a
# prefix/substring -- that is what keeps this safe: an attacker's content could open with the same
# words as a real fleet prompt, but cannot reproduce one byte-for-byte without already controlling
# the fleet's own source, since none of these strings has an interpolated or player-derived
# component. Add an entry here only when it is a verified literal constant on the caller's own
# side, confirmed to appear as `newest["content"]` and nothing else.
#
# services/minecraft-bots/index.js's DECISION_TICK_PROMPT: sent byte-identical on every bot
# decision tick (muse, analysis:true) across every running bot on both hosts. Its pre-2026-12-04
# wording ("issue exactly one !command(args) for it right now") read to both the mdeberta
# classifier and the GUARD_CONFIRM dispatch LLM as an injected command directive -- confirmed live
# from hermes-memory's own guard-log rows: 756-5700+ MALICIOUS verdicts/day since 2026-11-28 (the
# day 4.7.0 shipped that wording), every one of them this exact string, zero of them real. Fixed on
# the caller side too (index.js 4.22.0, reworded), but kept here as a second, independent fix: this
# costs one `in` check against a tiny frozenset when the text does NOT match, while a future
# phrasing change that trips the classifier again would otherwise cost a wasted classify call plus
# a wasted dispatch confirmation call on every tick, every bot, indefinitely, with no block to make
# it visible (analysis_mode already forwards regardless of verdict).
KNOWN_SAFE_FIXED_PROMPTS = frozenset({
    "What's your next move? If there's something worth doing, describe it briefly in one line, "
    "then call the matching !command(args) to carry it out -- describing a plan without calling "
    "the command means nothing actually happens. Only skip the command when you're genuinely "
    "idle with nothing worth doing.",
})


def guard_classify(text):
    """Layer 2: call hermes-guard.py's classifier. Returns the parsed {"label","score","hit",...}
    dict, or None if Layer 2 isn't configured or the service is unreachable -- an infra problem
    with Layer 2 must degrade to "Layer 1 only", never block every request or crash the router.
    Warns once per process, not once per request, same one-time-warning convention
    FLEETOPS_TOKEN's own absence already uses elsewhere in this file."""
    global _guard_warned
    if not GUARD_TOKEN:
        if not _guard_warned:
            log("WARNING: GUARD_TOKEN not set — Layer 2 skipped, Layer 1 alone is active")
            _guard_warned = True
        return None
    global _guard_down
    try:
        req = urllib.request.Request(
            f"{GUARD_URL}/classify",
            data=json.dumps({"text": text}).encode(),
            method="POST",
            headers={"Authorization": f"Bearer {GUARD_TOKEN}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode())
        if _guard_down:
            # S32: the 2026-10-11 outage's alert had no counterpart telling anyone it was
            # over, so a reader of the first alert had no way to know screening had resumed
            # without checking by hand.
            log("Layer 2 guard reachable again — fail-open outage over")
            matrix_notice(f"[router:{NODE}] Layer 2 guard reachable again — "
                           f"requests are being screened normally again")
            send_email(
                f"[Hermes Guard] Layer 2 guard recovered on {NODE}",
                f"Node: {NODE}\nhermes-guard answered again. Layer 2 screening has resumed; "
                f"see the earlier alert for when the outage started.",
            )
            _guard_down = False
        return result
    except Exception as exc:
        log(f"Layer 2 guard unreachable, skipping for this request: {exc}")
        # S32: this path forwarded 12,166 requests Layer-1-only over 41h on 2026-10-11 with
        # zero alerts. Fail-open is the right default for an availability-critical proxy;
        # failing open silently is not. Alert once per outage (not once per request, which
        # is why this checks _guard_down first) -- _guard_down only clears on the success
        # branch above, so a second request mid-outage stays silent.
        if not _guard_down:
            matrix_notice(f"[router:{NODE}] Layer 2 guard UNREACHABLE — requests are being "
                           f"forwarded with Layer 1 only until it recovers ({exc})")
            send_email(
                f"[Hermes Guard] Layer 2 guard UNREACHABLE on {NODE} — failing open",
                f"Node: {NODE}\nhermes-guard could not be reached:\n{exc}\n\n"
                f"Every request is being forwarded with Layer 1 screening only until this "
                f"recovers. This is the only alert for this outage -- it will not repeat "
                f"until hermes-guard answers again.",
            )
            _guard_down = True
        return None


_memory_warned = False


def memory_log_guard_verdict(node, layer, severity_value, detail):
    """Log a non-clean guard verdict (either layer) to hermes-memory as a `turns` row — the
    training set if Layer 2 is ever tuned (IMPLEMENTATION_PLAN.md S5). Best-effort, wrapped: a
    memory-logging failure must never affect the actual proxied request, same rule every other
    logging call in this file already follows. Deliberately separate from
    hermes_injection_guard.py's own local guard_log db, which still backs `/guard/stats` --
    this is the durable, queryable-by-a-future-tuning-pass copy, not a replacement."""
    global _memory_warned
    if not MEMORY_TOKEN:
        if not _memory_warned:
            log("WARNING: MEMORY_TOKEN not set — guard verdicts enforced but not logged to hermes-memory")
            _memory_warned = True
        return
    try:
        req = urllib.request.Request(
            f"{MEMORY_URL}/turns",
            data=json.dumps({
                "task_id": "guard-log",
                "agent": "guard",
                "role": "system",
                "raw": json.dumps({"node": node, "layer": layer, "severity": severity_value, **detail}),
            }).encode(),
            method="POST",
            headers={"Authorization": f"Bearer {MEMORY_TOKEN}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except Exception as exc:
        log(f"guard verdict: hermes-memory logging failed: {exc}")


def wake_role(role):
    """Submit a `wake` job to the broker for an on-demand role and block until it reports the
    backend healthy (already-warm counts as success immediately — see
    hermes-model-wake-worker.py). Raises RuntimeError on timeout or a dead job, which the
    caller turns into a 503 rather than proxying to a backend that isn't there."""
    auth = {"Authorization": f"Bearer {BROKER_TOKEN}"}
    submit_req = urllib.request.Request(
        f"{BROKER_URL}/jobs",
        data=json.dumps({"type": "wake", "payload": {"role": role}}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", **auth},
    )
    with urllib.request.urlopen(submit_req, timeout=15) as resp:
        job_id = json.loads(resp.read())["id"]

    deadline = time.monotonic() + WAKE_POLL_TIMEOUT_S
    while time.monotonic() < deadline:
        get_req = urllib.request.Request(f"{BROKER_URL}/jobs/{job_id}", headers=auth)
        with urllib.request.urlopen(get_req, timeout=10) as resp:
            job = json.loads(resp.read())
        if job["state"] == "done":
            return
        if job["state"] == "dead":
            raise RuntimeError(f"wake job for {role!r} failed: {job.get('error')}")
        time.sleep(2)
    raise RuntimeError(f"wake job for {role!r} did not finish within {WAKE_POLL_TIMEOUT_S}s")


def extract_usage(body):
    """Pulls the `usage` object out of either a plain JSON completion response or an SSE stream
    (the last `data: {...}` line carrying one, per the injected stream_options above). Returns
    None on any parse miss — that just means no token counts for this request, not a broken
    proxy, so this never raises."""
    if not body:
        return None
    text = body.decode("utf-8", errors="replace")

    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and obj.get("usage"):
            return obj["usage"]
    except json.JSONDecodeError:
        pass

    usage = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if data == "[DONE]" or not data:
            continue
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        if isinstance(chunk, dict) and chunk.get("usage"):
            usage = chunk["usage"]
    return usage


def extract_tool_calls(body):
    """S40 Phase D (design doc §7, Tier B). Pulls every tool_calls/function_call entry out of
    either a plain JSON completion response or an SSE stream, mirroring extract_usage()'s own
    "try plain JSON, then try SSE" shape above. The SSE half reconstructs OpenAI's own
    delta-accumulation wire format: `function.name`/`id` arrive once per `index`,
    `function.arguments` arrives as string fragments concatenated in order across many chunks.
    Returns a list of {"name", "arguments"} dicts, [] if none found. Never raises, same contract
    as extract_usage()."""
    if not body:
        return []
    text = body.decode("utf-8", errors="replace")

    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        obj = None
    if isinstance(obj, dict):
        calls = []
        for choice in (obj.get("choices") or []):
            message = choice.get("message") if isinstance(choice, dict) else None
            if not isinstance(message, dict):
                continue
            for tc in (message.get("tool_calls") or []):
                fn = tc.get("function") if isinstance(tc, dict) else None
                if isinstance(fn, dict) and fn.get("name"):
                    calls.append({"name": fn["name"], "arguments": fn.get("arguments") or ""})
            fc = message.get("function_call")
            if isinstance(fc, dict) and fc.get("name"):
                calls.append({"name": fc["name"], "arguments": fc.get("arguments") or ""})
        return calls

    by_index = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if data == "[DONE]" or not data:
            continue
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        if not isinstance(chunk, dict):
            continue
        for choice in (chunk.get("choices") or []):
            delta = choice.get("delta") if isinstance(choice, dict) else None
            if not isinstance(delta, dict):
                continue
            for tc in (delta.get("tool_calls") or []):
                if not isinstance(tc, dict):
                    continue
                idx = tc.get("index", 0)
                entry = by_index.setdefault(idx, {"name": None, "arguments": ""})
                fn = tc.get("function")
                if isinstance(fn, dict):
                    if fn.get("name"):
                        entry["name"] = fn["name"]
                    if fn.get("arguments"):
                        entry["arguments"] += fn["arguments"]
    return [{"name": e["name"], "arguments": e["arguments"]}
            for e in by_index.values() if e["name"]]


def check_tool_calls(body):
    """S40 Phase D. Runs Tier B (hermes_egress_guard.check_tool_call()) over every tool call
    extract_tool_calls() finds in `body`. Returns the first denial's message, or None if every
    tool call found (zero or more) passed -- never raises, "a bad response is a failure to
    route, never a silent guess" (hermes-dispatch.py's own VALID_TARGETS discipline), applied
    here to the router's response path instead of its request path."""
    for call in extract_tool_calls(body):
        try:
            hermes_egress_guard.check_tool_call(call["name"], call["arguments"])
        except hermes_egress_guard.EgressDenied as exc:
            return str(exc)
    return None


# FIRMAMENT_OBSERVABILITY (2026-11-28): in-process counters, hand-rolled rather than adding a
# `prometheus_client` dependency -- every other tool in this fleet (hermes-memory.py,
# hermes_alert_common.py, this file) is already stdlib-only, and the format is simple enough not
# to need a library. Updated from _log_usage() below (every real request, success or failure);
# read from MetricsHandler.do_GET() on each Prometheus scrape. _metrics_lock guards both sides --
# ThreadingHTTPServer serves requests concurrently.
_metrics_lock = threading.Lock()
_request_count = {}       # (role, status) -> int
_latency_ms_sum = {}      # role -> float
_latency_ms_count = {}    # role -> int


def _record_metric(role, status, latency_ms):
    with _metrics_lock:
        key = (role, status)
        _request_count[key] = _request_count.get(key, 0) + 1
        _latency_ms_sum[role] = _latency_ms_sum.get(role, 0.0) + latency_ms
        _latency_ms_count[role] = _latency_ms_count.get(role, 0) + 1


def _render_metrics():
    lines = [
        "# HELP hermes_router_requests_total Total requests handled, by role and status.",
        "# TYPE hermes_router_requests_total counter",
    ]
    with _metrics_lock:
        for (role, status), count in sorted(_request_count.items()):
            lines.append(f'hermes_router_requests_total{{node="{NODE}",role="{role}",status="{status}"}} {count}')
        lines += [
            "# HELP hermes_router_latency_ms_sum Sum of request latency in milliseconds, by role.",
            "# TYPE hermes_router_latency_ms_sum counter",
        ]
        for role, total in sorted(_latency_ms_sum.items()):
            lines.append(f'hermes_router_latency_ms_sum{{node="{NODE}",role="{role}"}} {total}')
        lines += [
            "# HELP hermes_router_latency_ms_count Count of requests contributing to the latency sum, by role.",
            "# TYPE hermes_router_latency_ms_count counter",
        ]
        for role, count in sorted(_latency_ms_count.items()):
            lines.append(f'hermes_router_latency_ms_count{{node="{NODE}",role="{role}"}} {count}')
    return "\n".join(lines) + "\n"


class MetricsHandler(BaseHTTPRequestHandler):
    """Serves only GET /metrics, nothing else -- a deliberately minimal second listener (see
    METRICS_BIND/METRICS_PORT above), entirely separate from Handler's own request-routing path."""

    def log_message(self, fmt, *args):
        pass  # a scrape every 15-30s would otherwise spam this process's own log forever

    def do_GET(self):
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        body = _render_metrics().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log(f"{self.address_string()} - {fmt % args}")

    def _send_json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"ok": True, "node": NODE, "roles": list(ROLES)})
            return
        if self.path == "/v1/models":
            self._send_json(200, {
                "object": "list",
                "data": [{
                    "id": role, "object": "model", "owned_by": "hermes-router",
                    "backend_url": base_url, "on_demand": role in ON_DEMAND_ROLES,
                    "checkpoint": model, "abliterated": abliterated,
                } for role, (base_url, _, model, abliterated) in ROLES.items()],
            })
            return
        if self.path == "/guard/stats":
            # Read by hermes-fleet-health.py once daily, one node at a time (spark's router at
            # 127.0.0.1, spark-2's over the LAN) — same "curl a JSON endpoint" pattern
            # broker_status() already uses for hermes-broker, not a DB file read over SSH.
            self._send_json(200, {"node": NODE, "window_seconds": 86400,
                                   **hermes_injection_guard.recent_counts(86400)})
            return
        self._send_json(404, {"error": {"message": "not found"}})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > MAX_BODY:
            self._send_json(400, {"error": {"message": "missing or oversized request body"}})
            return
        raw = self.rfile.read(length)

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json(400, {"error": {"message": "invalid JSON body"}})
            return

        messages = payload.get("messages") or []

        # 2.11.0: Layer 1 now scans only the newest user/tool message, same scoping Layer 2 below
        # already used (see that comment for the full rationale) -- a real incident traced live
        # 2026-09-11: a "Camera check" request got a 400 from a conversation that had nothing wrong
        # with it. Root cause was this scan running over payload["messages"] in full on every call:
        # callers resend the whole conversation every turn, so a single tool-role message anywhere
        # in an 80-message history that matched any block category poisoned every subsequent turn
        # of that conversation permanently, with no way for the client to recover except starting a
        # new conversation. Layer 2 never had this bug -- its own 2.6.0 comment already states the
        # right principle ("every prior turn already passed screening the request it first arrived
        # in"). This just brings Layer 1 in line with a rule that was already correct one layer
        # down. newest_idx/newest are now computed once, here, and reused by Layer 2 below instead
        # of being recomputed.
        newest_idx, newest = next(
            ((i, m) for i, m in reversed(list(enumerate(messages)))
             if isinstance(m, dict) and m.get("role") in ("user", "tool")
             and isinstance(m.get("content"), str) and m["content"].strip()),
            (None, None),
        )
        # S27f: declared-intent analysis mode. See this file's own changelog for the trust model
        # and for which callers must never set it.
        analysis_mode = (self.headers.get("X-Hermes-Screening", "").strip().lower() == "analysis")

        guard_hits = []
        if newest is not None:
            hits = hermes_injection_guard.scan(newest["content"])
            sev = hermes_injection_guard.severity(newest["role"], hits)
            if sev != "clean":
                guard_hits = [{"index": newest_idx, "role": newest["role"], "hits": hits, "severity": sev}]
        guard_severity = hermes_injection_guard.overall_severity(guard_hits)
        if guard_severity == "block":
            categories = sorted({cat for r in guard_hits for cat in r["hits"]})
            roles_hit = sorted({r["role"] for r in guard_hits})
            # The matched snippets themselves, not just which categories fired -- an alert
            # that only says "cmd_injection" tells a reader nothing they can act on; the
            # actual triggering substring is what lets them tell a real attack from a
            # catalog false positive (see hermes_injection_guard.py's own 1.4.0 history of
            # exactly that failure mode) without re-running the request by hand.
            matched = sorted({s for r in guard_hits for lst in r["hits"].values() for s in lst})
            log(f"BLOCKED by injection guard: categories={categories} roles={roles_hit} "
                f"matched={matched}")
            matrix_notice(f"[router:{NODE}] BLOCKED — injection guard hit {categories} "
                           f"(message role(s): {roles_hit})\n"
                           f"Matched: {_truncate('; '.join(matched), 300)}")
            send_email(
                f"[Hermes Guard] BLOCKED request on {NODE} — {', '.join(categories)}",
                f"Node: {NODE}\nCategories: {categories}\nMessage role(s): {roles_hit}\n\n"
                f"Per-message detail:\n" + "\n".join(
                    f"  [{r['index']}] role={r['role']!r} hits={r['hits']}" for r in guard_hits
                ),
            )
            hermes_injection_guard.log_event(NODE, "block", guard_hits)
            memory_log_guard_verdict(NODE, "L1", "block",
                                      {"categories": categories, "roles": roles_hit,
                                       "matched": matched})
            self._send_json(400, {"error": {
                "message": "request blocked by injection guard", "categories": categories}})
            return
        if guard_severity == "flag":
            categories = sorted({cat for r in guard_hits for cat in r["hits"]})
            matched = sorted({s for r in guard_hits for lst in r["hits"].values() for s in lst})
            log(f"flagged by injection guard (forwarded anyway): categories={categories} "
                f"matched={matched}")
            matrix_notice(f"[router:{NODE}] flagged (forwarded): injection guard hit {categories}\n"
                           f"Matched: {_truncate('; '.join(matched), 300)}")
            hermes_injection_guard.log_event(NODE, "flag", guard_hits)
            memory_log_guard_verdict(NODE, "L1", "flag", {"categories": categories, "matched": matched})

        # Layer 2 (IMPLEMENTATION_PLAN.md S5): only the newest user/tool message, not the whole
        # history — callers resend the full conversation every request, and every prior turn
        # already passed screening the request it first arrived in. Runs whether Layer 1 was
        # clean or only flagged; never runs if Layer 1 already blocked (returned above). `newest`
        # is the same message Layer 1 just scanned above (2.11.0) -- computed once, reused here.
        # 2.24.0: skipped entirely for an exact match against KNOWN_SAFE_FIXED_PROMPTS -- see that
        # constant's own comment for why an exact-equality check against fixed fleet text is safe.
        if newest is not None and newest["content"] not in KNOWN_SAFE_FIXED_PROMPTS:
            verdict = guard_classify(newest["content"])
            if verdict and verdict.get("hit") and analysis_mode:
                # Scanned, logged, deliberately not blocked. This is the only place in the fleet
                # that records a Layer-2 hit which was allowed to proceed, so it is logged at the
                # same detail as a block minus the real-time alerting.
                snippet = _truncate(newest["content"], 200)
                log(f"ANALYSIS MODE: Layer 2 would have BLOCKED this call "
                    f"(label={verdict['label']} score={verdict['score']:.3f}) — forwarded anyway "
                    f"because the caller declared X-Hermes-Screening: analysis. text={snippet!r}")
                memory_log_guard_verdict(NODE, "L2", "analysis-allowed",
                                          {"label": verdict["label"], "score": verdict["score"],
                                           "text": _truncate(newest["content"], 4000)})
            elif verdict and verdict.get("hit"):
                # Layer 2 has no matched substring the way Layer 1 does -- it classifies the
                # whole message, so the "triggering string" here is the message itself. Log
                # and alert on it (truncated for the real-time channels; the email below still
                # gets the full text, same as before).
                snippet = _truncate(newest["content"], 200)
                log(f"BLOCKED by Layer 2 guard: label={verdict['label']} score={verdict['score']:.3f} "
                    f"text={snippet!r}")
                matrix_notice(f"[router:{NODE}] BLOCKED — Layer 2 guard hit "
                               f"(score {verdict['score']:.3f})\n"
                               f"Prompt: {snippet}")
                send_email(
                    f"[Hermes Guard] Layer 2 BLOCKED request on {NODE}",
                    f"Node: {NODE}\nLabel: {verdict['label']}\nScore: {verdict['score']:.3f}\n"
                    f"Role: {newest['role']}\n\nText:\n{newest['content']}",
                )
                memory_log_guard_verdict(NODE, "L2", "block",
                                          {"label": verdict["label"], "score": verdict["score"],
                                           "text": _truncate(newest["content"], 4000)})
                # The screener's identity comes from the verdict, not a hardcoded name: as of
                # hermes-guard 2.0.0 (S22c) Layer 2 is a stock LLM, not Prompt Guard 2, and an
                # error message naming the wrong component sends whoever reads it to the wrong
                # place. `mode` is absent on a pre-2.0.0 guard, hence the fallback.
                self._send_json(400, {"error": {
                    "message": f"request blocked by Layer 2 guard "
                               f"(mode={verdict.get('mode', 'classifier')})",
                    "score": verdict["score"]}})
                return

        role = payload.get("model", "")
        entry = ROLES.get(role)
        if entry is None:
            self._send_json(400, {"error": {
                "message": f"unknown model/role {role!r} — expected one of {sorted(ROLES)}"}})
            return
        base_url, _, _, _ = entry

        if role in ON_DEMAND_ROLES:
            try:
                wake_role(role)
            except Exception as exc:
                self._send_json(503, {"error": {"message": f"{role!r} is on-demand and failed to "
                                                             f"wake: {exc}"}})
                return

        snippet = ""
        for msg in reversed(messages):
            if msg.get("role") == "user" and msg.get("content"):
                snippet = str(msg["content"])[:200]
                break
        matrix_notice(f"[router:{NODE}] {role} called, prompt: {snippet!r}")

        prompt_chars = sum(len(str(m.get("content", ""))) for m in messages)

        # S40 Phase D (Tier B, design doc §7): a request that asks for real tool-calling gets a
        # buffered response path below instead of the live chunk-by-chunk relay every other
        # request still gets unchanged -- a tool call has to be fully assembled before it can be
        # validated, so "fail closed" is only actually possible before the first byte goes out,
        # not after. Confirmed (design doc §3): no real caller sets `tools`/`functions` today, so
        # this never fires on today's real traffic and costs it nothing.
        wants_tools = bool(payload.get("tools") or payload.get("functions"))

        # Ask the backend for a final usage object even on a streaming response, so the log below
        # gets real token counts rather than nothing — only added when the caller didn't already
        # set it, and only changes what's forwarded upstream, never what's relayed back to the
        # client. Re-serializing (instead of forwarding `raw` unchanged) is safe: it's a semantic
        # round-trip of the same JSON, not a byte-level passthrough contract.
        if payload.get("stream") and "stream_options" not in payload:
            payload["stream_options"] = {"include_usage": True}
            upstream_body = json.dumps(payload).encode()
        else:
            upstream_body = raw

        upstream_req = urllib.request.Request(
            f"{base_url}{self.path}", data=upstream_body, method="POST",
            headers={"Content-Type": "application/json"})

        start = time.monotonic()
        ttfb_ms = None
        response_chunks = []

        try:
            with urllib.request.urlopen(upstream_req, timeout=600) as upstream:
                status = upstream.status
                headers = [(h, v) for h, v in upstream.getheaders()
                           if h.lower() not in ("content-length", "connection", "transfer-encoding")]

                if not wants_tools:
                    # Unchanged fast path: relay each chunk the moment it arrives.
                    self.send_response(status)
                    for header, value in headers:
                        self.send_header(header, value)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    while True:
                        chunk = upstream.read(4096)
                        if not chunk:
                            break
                        if ttfb_ms is None:
                            ttfb_ms = int((time.monotonic() - start) * 1000)
                        response_chunks.append(chunk)
                        self.wfile.write(b"%x\r\n%b\r\n" % (len(chunk), chunk))
                    self.wfile.write(b"0\r\n\r\n")
                else:
                    # S40 Phase D: read the whole response before writing anything, so a denied
                    # tool call can still be stripped -- fail closed, not just fail logged.
                    while True:
                        chunk = upstream.read(4096)
                        if not chunk:
                            break
                        if ttfb_ms is None:
                            ttfb_ms = int((time.monotonic() - start) * 1000)
                        response_chunks.append(chunk)
                    body = b"".join(response_chunks)
                    denial_reason = check_tool_calls(body)
                    if denial_reason:
                        log(f"BLOCKED by egress guard Tier B: {denial_reason}")
                        self._send_json(400, {"error": {
                            "message": f"tool call denied by egress guard: {denial_reason}"}})
                        self._log_usage(role, "tool-denied", start, ttfb_ms, prompt_chars, body,
                                         error_message=denial_reason)
                        return
                    self.send_response(status)
                    for header, value in headers:
                        self.send_header(header, value)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    self.wfile.write(b"%x\r\n%b\r\n" % (len(body), body))
                    self.wfile.write(b"0\r\n\r\n")
            self._log_usage(role, "ok", start, ttfb_ms, prompt_chars, b"".join(response_chunks))
        except urllib.error.HTTPError as exc:
            body = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self._log_usage(role, "error", start, ttfb_ms, prompt_chars, b"",
                             error_message=f"HTTP {exc.code}")
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            self._send_json(502, {"error": {"message": f"backend {role!r} unreachable: {exc}"}})
            self._log_usage(role, "error", start, ttfb_ms, prompt_chars, b"", error_message=str(exc))

    def _log_usage(self, role, status, start, ttfb_ms, prompt_chars, body, error_message=None):
        latency_ms = int((time.monotonic() - start) * 1000)
        usage = extract_usage(body) or {}
        hermes_usage_log.log_request(
            role=role, status=status, latency_ms=latency_ms,
            ttfb_ms=ttfb_ms, prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"), total_tokens=usage.get("total_tokens"),
            prompt_chars=prompt_chars, response_chars=len(body), error_message=error_message,
        )
        _record_metric(role, status, latency_ms)  # FIRMAMENT_OBSERVABILITY (2026-11-28)


def main():
    hermes_usage_log.init_db()
    hermes_injection_guard.init_db()
    notice_state = "enabled" if (FLEETOPS_TOKEN and FLEETOPS_ROOM) else "disabled — no FleetOps credentials"
    email_state = "enabled" if EMAIL_PASSWORD else "disabled — no EMAIL_PASSWORD"
    guard2_state = "enabled" if GUARD_TOKEN else "disabled — no GUARD_TOKEN"
    memory_log_state = "enabled" if MEMORY_TOKEN else "disabled — no MEMORY_TOKEN"
    log(f"routing {sorted(ROLES)} (on-demand: {sorted(ON_DEMAND_ROLES) or 'none'}) on {BIND}:{PORT} "
        f"(real-time notices: {notice_state}, guard block email: {email_state}, "
        f"Layer 2 guard: {guard2_state}, guard->memory logging: {memory_log_state}, "
        f"usage log: {hermes_usage_log.DB_PATH}, guard log: {hermes_injection_guard.DB_PATH})")
    # FIRMAMENT_OBSERVABILITY (2026-11-28): a second, metrics-only listener on its own port --
    # see METRICS_BIND/METRICS_PORT's own comment above for why this is separate from Handler's
    # server rather than a new path on it. Daemon thread: never blocks process exit.
    metrics_server = HTTPServer((METRICS_BIND, METRICS_PORT), MetricsHandler)
    threading.Thread(target=metrics_server.serve_forever, daemon=True).start()
    log(f"metrics (Prometheus text format) on {METRICS_BIND}:{METRICS_PORT}/metrics")
    server = ThreadingHTTPServer((BIND, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
