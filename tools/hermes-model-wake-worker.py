#!/usr/bin/env python3
# Version: 1.16.0
#
# 1.16.0 (2026-12-22) — found during a fleet-wide role-naming honesty pass (dispatcher.py 2.0.0):
# `RESTORE_AFTER_DISPLACE = {"super"}` had been fully dead code since 1.15.0's own change emptied
# spark's WAKE_TARGETS branch -- `super` was that branch's last entry, and `victim in
# RESTORE_AFTER_DISPLACE` (make_room()) can only ever be checked against a name that appears in
# some other entry's own `displaces` tuple, none of which has named `super` since the always-
# resident tier it described stopped existing. Changed to an empty set with a comment explaining
# why, rather than deleted outright -- the restoration mechanism itself stays in place for a
# future always-resident role that gets displaced-and-restored logic again, it just currently has
# nothing to apply to.
#
# 1.15.0 (2026-12-22) — direct operator request to sweep the fleet for outdated roles/services
# still on disk: spark's own WAKE_TARGETS branch emptied, see that branch's own comment. Nothing
# about spark0/spark-2's own branches changed.
#
# 1.14.0 (2026-12-22) — Observer finished (IMPLEMENTATION_PLAN.md S4 item 13): `observer` added to
# spark0's WAKE_TARGETS, and spark-2's own `omni` entry (the real vision-capable backend this role
# relocates from) is removed, not duplicated -- the physical model files, `llama-omni.service`,
# and this entry's own spot in spark-2's WAKE_TARGETS all move together; see
# `infra/hermes-observer/README.md` for the full relocation account. `coder`'s own `displaces`
# tuple on spark-2 had `omni` in it -- removed too, since `make_room()` looks up
# `WAKE_TARGETS[victim]` for every name in a `displaces` tuple and would KeyError the next time
# `coder` tried to wake with a now-dangling reference. required_gib 33 is NOT re-derived here --
# it's the same byte-verified figure (22.12GiB raw x the same ~1.4535 margin ratio, confirmed
# already-correct when this checkpoint was on-demand on spark-2, see the retired entry's own prior
# comment) carried forward unchanged, since the model itself and its real memory needs did not
# change, only its host did. `displaces=("author", "orator", "transcribe")` -- unlike every other
# entry on this node, this one is NOT empty: IMPLEMENTATION_PLAN.md S2.1's own memory accounting
# ("Together ~15 + ~19 + ~0.93 + ~1.5 ≈ 36.4 GiB, against Observer's own real requirement of ~33
# GiB ... Net slack: ~3 GiB") only works out if all three of Spark0's other on-demand roles are
# actually idle/stopped at the moment Observer wants to wake, not merely "on-demand in principle" --
# so `make_room()` stops any of the three that are still up and idle before attempting the big
# wake, same mechanism `reflector`'s own entry below already established for a tight-margin case.
# None of the three need `RESTORE_AFTER_DISPLACE` (not in that set) -- all three are themselves
# on-demand and simply wake again on their own next real call, same reasoning `coder`/`coder2`
# displacing `muse` never needed a restore either.
#
# Verified live (2026-12-22), with a real finding worth recording rather than assuming the tuple
# means what it looks like it means: in practice, only `author` is ever actually displaceable by
# this mechanism. `is_busy()` builds its /slots URL as `health_url.rsplit("/health", 1)[0] +
# "/slots"` -- correct for `author` (a real llama.cpp backend whose health_url really ends in
# "/health"), but `orator`'s health_url is `/v1/models` and `transcribe`'s is `/`, neither
# containing the literal substring "/health" at all, so the rsplit is a no-op and the resulting
# URL is nonsense for both (confirmed live: a real GET to it 404s for both). `is_busy()`'s own
# except-clause then returns True (busy) unconditionally -- which happens to be the same safe
# outcome wanted here, but for an accidental reason, not a deliberate one, since neither backend
# exposes a real llama.cpp-style /slots endpoint to query in the first place (Kokoro-FastAPI and
# whisper-server have no such concept). A real displacement test (stop llama-observer, wake all
# three victims simultaneously so free memory drops to ~15GiB, then wake observer again) confirmed
# this exactly: the log read "displacing hermes-author-llama to make room for 'observer'" followed
# by "not displacing hermes-tts ... not displacing hermes-stt ... it has a request in flight" for
# both, every time, regardless of their real busy state. Left as-is rather than "fixed" -- the
# actual behavior (never touch a backend this mechanism can't verify is idle) is correct and safe;
# removing orator/transcribe from the tuple would change nothing observable, and keeping them
# documents the original intent even though it's currently inert for those two names.
#
# 1.13.0 (2026-12-22) — `orator` added to spark0's WAKE_TARGETS, the third on-demand role there.
# Direct operator decision: "Orator should go through Conductor as well, for remote and local use
# in the fleet. I expect future consumers in the fleet to be possible" — unlike the open question
# left for it in IMPLEMENTATION_PLAN.md §4 item 13 (wake-on-connect proxy vs. manual-only
# revival), this resolves it by routing Orator through `dispatcher.py`'s new `/v1/audio/speech`
# endpoint (that file's own 1.5.0), the same real scripted caller `author` already has — so this
# IS a `dispatcher.py`-proxied role now, unlike Transcribe. `required_gib` here is NOT the
# byte-size-times-~1.4535-margin figure every GPU/llama.cpp WAKE_TARGETS entry in this file uses —
# Orator is a CPU-only Docker container (Kokoro-82M via Kokoro-FastAPI) with no model file to
# byte-verify the same way weights are elsewhere. Used its own real, live `docker stats` figure
# instead: 919.6 MiB RSS (confirmed live, 2026-12-22), rounded up to 1 GiB plus a flat +1 GiB
# margin for startup variance (loading 72 voice packs at once) = 2 — a different derivation from
# every other entry's, documented as such rather than forcing an inapplicable formula onto a
# number it was never meant for. health_url is `/v1/models` (a real model list, confirmed live),
# the same liveness check `infra/hermes-tts/README.md` §5 already uses — not `/health`, which this
# backend doesn't expose. `displaces=()`: nothing yet asks this worker to stop Orator to make room
# for another role.
#
# 1.12.0 (2026-12-22) — `transcribe` added to spark0's WAKE_TARGETS, the second on-demand role
# there (IMPLEMENTATION_PLAN.md §4 item 13). Unlike `author`, Transcribe is not a
# `dispatcher.py`-proxied role — it has exactly one real caller in the whole fleet,
# `infra/hermes-stt/hermes-stt-wrapper.sh` on Spark1, which now submits its own wake job directly
# to the broker before calling the whisper.cpp server, the same claim/report protocol this file's
# own worker already serves. required_gib 3 = the real byte-verified model file size
# (1,624,555,275 bytes, 1.51GiB) times the same ~1.4535 margin ratio author/coder2/muse/omni use
# (1.51 * 1.4535 ≈ 2.20, rounded up) — small absolute margin since whisper.cpp's own runtime
# overhead is tiny next to an LLM's KV cache, but the same formula applies rather than inventing a
# different one for a smaller model. health_url is root (`/`), not `/health`: whisper-server has
# no `/health`, `/v1/models`, or GET-friendly `/inference` endpoint at all — confirmed live
# (2026-12-22) that root reliably returns 200 OK (3x retry plus a verbose curl showing `Server:
# whisper.cpp`, Content-Length 2130); is_healthy() only checks for status 200, never parses the
# body, so an HTML root response works exactly as well as a JSON one would. `displaces=()`:
# nothing yet asks this worker to stop Transcribe to make room for another role, same as Author's
# own entry.
#
# 1.11.0 (2026-12-22) — new `spark0` branch, `author` added as Spark0's first on-demand role
# (HermesAgentV7 IMPLEMENTATION_PLAN.md §4 item 13: direct operator decision that Author joins
# Orator/Transcribe in going on-demand, since Conductor is the only Spark0 backend that cannot be
# — closes the memory gap that made Observer's own eventual placement on Spark0 infeasible).
# required_gib 25 = Author's real byte-verified file size (18,132,722,048 bytes, 16.89 GiB) times
# the same ~1.4535 margin ratio super/coder2/muse/omni already use (16.89 * 1.4535 ≈ 24.55, rounded
# up) — coincidentally the same number coder2's own near-identical-sized file already uses, not
# re-derived from it. `displaces=()`: nothing yet asks this worker to stop Author to make room for
# another role — that's Observer's own future WAKE_TARGETS entry once it's actually built, not this
# one. This is the *first* on-demand role Spark0 has ever had, so this is also the first time this
# file's `NODE` dispatch needs a true three-way branch instead of if/else — `spark0` gets its own
# `elif` rather than falling into the `spark-2`-shaped `else` branch, which would have silently
# handed Spark0 `coder`/`coder2`/`muse`/`reflector`/`omni` (none of which run there) instead of
# `author` (the only role that does). Orator and Transcribe are *not* WAKE_TARGETS entries here —
# unlike Author, neither is a `dispatcher.py`-proxied role, so a request never reaches this file's
# own request path to trigger a wake; their own on-demand conversions, if built, need a different
# mechanism (a wake-before-call hook at their actual one caller, for Transcribe; Orator has no
# scripted caller at all, by design — see `IMPLEMENTATION_PLAN.md` §4 item 13's own account).
#
# 1.10.0 (2026-11-19) — `omni` added to spark-2's WAKE_TARGETS (demoted resident -> on-demand,
# hermes-router.py 2.22.0): byte-verified model+mmproj size 22,018,326,528 + 1,733,692,736 bytes
# = 23,752,019,264 bytes (22.12GiB), times the same ~1.4535 margin ratio super/coder2/muse use at
# ctx-size 65536 (22.12 * 1.4535 ≈ 32.1, rounded up to 33). `displaces=("coder", "coder2",
# "muse")`, matching reflector's own victim set — all three are already on-demand, so none need
# RESTORE_AFTER_DISPLACE. This supersedes the 1.9.0 note below about `omni` needing a manual
# `sudo systemctl stop llama-omni` every time: it's now a real WAKE_TARGETS entry, so `make_room()`
# can both start it on demand and stop it to make room for another role (`coder`'s own
# `displaces` tuple now includes it — see that entry's own comment). Driven by `coder`'s S39
# self-repair coding-capability bake-off needing a 45.9GiB candidate to fit on a node that had no
# free headroom left while every backend stayed pinned resident/on-demand-but-undisplaceable.
#
# 1.9.0 (2026-11-16) — `reflector` added to spark-2's WAKE_TARGETS (HermesAgentV6
# IMPLEMENTATION_PLAN.md GLM-5.3-Flash Paradigm A, Phase 2). required_gib 115 = 79.10 GiB real
# byte-verified weights size (84,929,450,144 bytes) times the same ~1.4535 margin ratio
# super/coder2/muse use (79.10 * 1.4535 ≈ 114.9, rounded up) -- weights-only, NOT a verified
# KV-cache figure (log-analyst's own 1.6.0->1.7.0 history already taught this project that flat
# ratio can undercount a large-context KV cache once). Re-measured live at first real wake
# instead of trusting this number blind: spark-2 free memory went 4.9Gi free -> 111Gi free
# immediately after stopping coder/coder2/muse/omni, and the model loaded successfully within
# that headroom at ctx-size 65536/parallel 4 -- essentially zero slack against spark-2's ~121GiB
# capacity, exactly the tight-margin risk this plan's own tradeoffs section flagged ahead of time.
# `displaces=("coder", "coder2", "muse")` -- `omni` is NOT a WAKE_TARGETS key (always-resident,
# on_demand=False in ROLES), so make_room() can never reach it; getting to the required headroom
# needs a manual `sudo systemctl stop llama-omni` every time, on top of whatever this
# displacement list auto-handles. None of the three displaced roles need RESTORE_AFTER_DISPLACE:
# all three are already on-demand and simply wake again on their own next call.
#
# 1.8.0 (2026-11-16) — `muse` added to spark-2's WAKE_TARGETS (HermesAgentV6
# IMPLEMENTATION_PLAN.md §6.1/§9.1: demoted resident -> on-demand). required_gib 35 = the real
# byte-verified model+mmproj size (23,887,023,552 + 1,587,540,224 bytes = 23.72GiB) times the same
# ~1.4535 margin ratio `super`/`coder2` use at this same ctx-size 65536 (23.72 * 1.4535 ≈ 34.5,
# rounded up). `displaces=("coder", "coder2")` -- unlike their own empty tuples, given spark-2 was
# measured at 118Gi/121Gi used with swap maxed (15/15Gi) at cutover time, all four spark-2 backends
# concurrently resident/awake. Neither victim needs RESTORE_AFTER_DISPLACE: both are already
# on-demand and simply wake again on their own next call. This also fixes this repo's own tracking
# gap for spark-2's wake-worker systemd unit itself -- see infra/hermes-router/README.md §3a.
#
# This also brings this file's committed state in sync with spark-2's actually-deployed
# `hermes-model-wake-worker.service` (HERMES_NODE=spark-2 in its Environment=, previously
# untracked under that name -- infra/hermes-router/hermes-model-wake-worker-spark2.service).
#
# 1.7.0 (2026-11-04) — log-analyst could never wake: spark has ~21GiB free with super, dispatch,
# embed and rerank resident, and log-analyst needs more than that at any useful context. New
# `displaces` field per WAKE_TARGETS entry: when free memory is short, the worker stops a listed
# role's backend first -- but only if that backend's /slots shows no request in flight, so a
# long-running call is never killed mid-answer. log-analyst displaces super; super displaces
# log-analyst (so a super request never waits out log-analyst's idle timer). Roles in
# RESTORE_AFTER_DISPLACE (super, the always-resident tier) are written to
# WAKE_STATE_DIR/<role>.displaced and restarted by hermes-model-idle-sleep.sh 1.1.0 when the
# displacing role idles out. log-analyst's required_gib 29 -> 25, matching its new 16k/q8_0-KV
# start-log-analyst.sh (20.27GiB weights + ~2.1GiB KV + compute) instead of a 64k-context guess
# whose 16GiB f16 KV cache the old 29 never counted.
#
# 1.6.0 (2026-10-27) — IMPLEMENTATION_PLAN.md S44: `coder2` re-added to spark-2's WAKE_TARGETS
# (GLM-4.7-Flash-Q4_K_M now, not Muse-Glimmer-30B -- see hermes-router.py 2.19.0's changelog), and
# a new `log-analyst` entry added to spark's WAKE_TARGETS (Hermes-4.3-36B-Q4_K_M, port 8098,
# `llama-log-analyst` unit) -- spark's first-ever on-demand role alongside the de-facto-resident
# `super`.
#
# 1.5.0 (2026-10-20) — `coder2` removed from spark-2's WAKE_TARGETS, direct operator request
# (IMPLEMENTATION_PLAN.md S31's coder2 follow-up). See the removed entry's own replacement
# comment for why. spark-2's WAKE_TARGETS now holds only `coder`.
#
# 1.4.0 (2026-10-07) — `coder` moved from spark's WAKE_TARGETS to spark-2's, alongside `coder2`
# (see hermes-router.py 2.14.0's changelog for the full rationale: spark's chronic ~97%
# memory/swap, coder was its biggest avoidable resident consumer).
#
# 1.3.0 (2026-09-05) — `WAKE_TARGETS` split by `HERMES_NODE` (spark vs spark-2), new `coder2` entry
# on the spark-2 branch (Muse Glimmer 30B, port 8099, llama-coder2 unit) -- spark-2's first-ever
# on-demand role, for the dual-coder review orchestrator's second reviewer. `claim()` now passes
# `roles=<this node's own WAKE_TARGETS keys>` to the broker's new filter (hermes-broker.py 1.4.0) so
# the two nodes' worker instances, polling the same central `type=wake` queue, never race each other
# for a role only the other can serve.
#
# 1.2.0 (2026-08-26) — added `coder` (Qwen3.8-27B-abliterated, port 8094, llama-coder unit) as a
# real, active WAKE_TARGETS entry -- un-retiring `coder` as on-demand rather than always-resident,
# moved from spark-2 (Qwen3-Coder-Next) to spark since that's where the winning bake-off candidate
# was already downloaded. First WAKE_TARGETS entry that's actually exercised in normal operation
# since `super` went always-resident at Stage 12.
#
# 1.1.0 — `super`'s WAKE_TARGETS entry updated for the GLM-4.7-Flash swap (Stage 12,
# 2026-08-23): required_gib 85 -> 25, matching the new model's real size. Functionally dead in
# normal operation now that `super` is always-resident; kept accurate rather than stale in case
# the narrow crash-recovery path (a request landing between a crash and systemd's automatic
# restart) ever exercises it.
#
# hermes-model-wake-worker — brings an on-demand model backend up on request
# (IMPLEMENTATION_PLAN.md §4a, §6 Stage 2).
#
# Pulls JOB_TYPE=wake jobs from the broker, same claim/report protocol
# hermes-render-worker.py already uses, and runs ONLY on the node that hosts
# the on-demand backend (today: `spark`, for `super`) — this is what keeps the
# actual privileged action (`sudo systemctl start/stop`) local to the host it
# targets. hermes-router.py submits a wake job regardless of which node's
# router instance received the original request (IMPLEMENTATION_PLAN.md §4c's
# "no LLM turn, and no general-purpose network-facing process, is ever
# load-bearing for a privileged action" — extended here from cross-node
# render/embed jobs to cross-node model-lifecycle jobs), so this worker never
# needs a cross-node credential of its own.
#
# Already-warm counts as success immediately, at whatever cost one /health
# probe takes — most wake calls hit this path, since a role only goes idle
# after IDLE_TIMEOUT_S with no requests.
#
# Also touches WAKE_STATE_DIR/<role>.last_used on every invocation (success or
# already-warm) — hermes-model-idle-sleep.sh reads that file to decide when to
# stop an idle on-demand backend. Keeping that logic in a separate, simple,
# timer-triggered script rather than a background thread in this process
# means the sleep side can be reasoned about (and tested) independently of
# whether wake jobs are actively flowing.
#
# Deliberately boring: stdlib only, same as every other worker in this fleet.
#
# Config, all from the environment (mirrors hermes-render-worker.py's own):
#   BROKER_URL         default http://10.129.1.15:8100
#   BROKER_TOKEN       required
#   WORKER_NAME        default <hostname>
#   JOB_TYPE           default wake
#   POLL_SECONDS       default 5     — jobs should be claimed fast, this isn't a media queue
#   WAKE_TIMEOUT_S     default 180  — real measured cold-load times: nano ~56s, super ~100s
#                                     (IMPLEMENTATION_PLAN.md §4a/§4b) — generous margin, not tight
#   WAKE_STATE_DIR     default ~/.hermes/state/wake
#   DISPLACE_SETTLE_S  default 30   — how long to wait for memory to free after displacing a backend
#   DISPLACE_MIN_AGE_S default 30   — never displace a role woken this recently
#
# WAKE_TARGETS below is the one thing this file hardcodes rather than reads from the
# environment — it names a real systemd unit and a real sudo command, so it gets the same
# "verify before trusting" treatment as every model choice in this plan, not silent config.

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BROKER_URL = os.environ.get("BROKER_URL", "http://10.129.1.15:8100").rstrip("/")
TOKEN = os.environ.get("BROKER_TOKEN", "")
WORKER = os.environ.get("WORKER_NAME", socket.gethostname())
JOB_TYPE = os.environ.get("JOB_TYPE", "wake")
POLL = int(os.environ.get("POLL_SECONDS", "5"))
WAKE_TIMEOUT_S = int(os.environ.get("WAKE_TIMEOUT_S", "180"))
STATE_DIR = Path(os.environ.get("WAKE_STATE_DIR", str(Path.home() / ".hermes" / "state" / "wake")))

# role -> (health_url, systemd unit name, required free memory in GiB before starting)
# The memory figure is the real byte-verified model size (IMPLEMENTATION_PLAN.md §4a) plus a
# margin for KV cache and process overhead — not a guess. This exists because of a real incident
# (2026-08-21): starting `super` (76.9GB, Nemotron 3 Super at the time) while spark's three
# legacy backends (61GB) were still resident pushed total demand to 137.9GB against a 121GB+15GB
# swap ceiling, and the node became fully unresponsive over the network — not just slow,
# unreachable — requiring a hard reboot and a manual LUKS unlock to recover. This worker must
# refuse to start a model rather than trust that "it'll probably fit," the same "verify before
# trusting" rule this whole project already applies to model choices, extended to memory headroom.
#
# `super` is now GLM-4.7-Flash (Stage 12, 2026-08-23) and always-resident (Restart=always), not
# on-demand — this table only still matters for the narrow crash-recovery race where a caller
# requests `super` in the gap between a crash and systemd's own restart. 25 = 17.2GB byte-verified
# file size (18,474,983,296 bytes) plus the same margin proportion the 76.9GB->85GiB figure above
# used, rounded up.
#
# 2026-09-05 — split by HERMES_NODE: this same file now also runs on spark-2, for `coder2` (Muse
# Glimmer 30B, the dual-coder review orchestrator's second reviewer) — spark-2's first-ever
# on-demand role. Each node's own WAKE_TARGETS only lists what it can actually
# `sudo systemctl start` locally; claim() also passes `roles=<this node's own WAKE_TARGETS keys>`
# to the broker (hermes-broker.py 1.4.0's new filter) so the two nodes' instances, polling the same
# central `type=wake` queue, never race each other for a role only the other one can serve.
#
# 1.7.0: a 4th field, `displaces` -- roles this one may stop to make room (see run_job()).
NODE = os.environ.get("HERMES_NODE", "spark")
if NODE == "spark":
    # 1.15.0 (2026-12-22) -- `super` and `log-analyst` removed. Both roles fully consolidated onto
    # the shared GLM-5.3-Flash TensorFold TP2 backend (`super` -> Polymath, CLAUDE.md 1.52.0;
    # `log-analyst` -> one of the seven GLM-aliased dispatcher roles, CLAUDE.md 1.57.0) and this
    # node's own hermes-model-wake-worker.service has been disabled since 2026-12-07 (the same
    # blanket stop CLAUDE.md 1.20.0 documents) -- neither entry had a path to ever wake again.
    # llama-super/llama-log-analyst units and their model files (Huihui-GLM-4.7-Flash-abliterated,
    # NousResearch_Hermes-4.3-36B-Q4_K_M) removed from spark's disk in the same pass; see
    # infra/hermes-legacy-spark-backends-archive-12-2026/DECOMMISSION_INDEX.md for the full
    # account. Spark currently hosts no on-demand llama.cpp role of its own.
    WAKE_TARGETS = {}
elif NODE == "spark0":
    WAKE_TARGETS = {
        # author = Huihui-GLM-4.7-Flash-abliterated.Q4_K_M, byte-verified 18,132,722,048 bytes
        # (16.89GiB). 25 = 16.89GiB * the same ~1.4535 margin ratio super/coder2/muse/omni use —
        # see this file's own 1.11.0 changelog entry above for the full derivation.
        "author": ("http://127.0.0.1:8113/health", "hermes-author-llama", 25, ()),
        # transcribe -- see this file's own 1.12.0 changelog entry above for the full derivation
        # (required_gib and the root-path health check both explained there).
        "transcribe": ("http://127.0.0.1:8096/", "hermes-stt", 3, ()),
        # orator -- see this file's own 1.13.0 changelog entry above for the full derivation
        # (required_gib is a live docker-stats figure + flat margin, not the byte-size formula
        # every other entry uses).
        "orator": ("http://127.0.0.1:8098/v1/models", "hermes-tts", 2, ()),
        # observer -- see this file's own 1.14.0 changelog entry above for the full derivation
        # (required_gib carried forward unchanged from its prior spark-2 entry; displaces is the
        # one non-empty tuple on this node, needed for the tight real memory margin).
        "observer": ("http://127.0.0.1:8114/health", "llama-observer", 33,
                     ("author", "orator", "transcribe")),
    }
else:
    WAKE_TARGETS = {
        # coder = Huihui-Qwen3.8-27B-abliterated, byte-verified 16,810,714,400 bytes (15.65GiB).
        # Moved here from spark 2026-10-07 (fleet-health investigation: spark was chronically at
        # ~97% memory/swapping; coder was its single largest avoidable resident consumer) -- was
        # itself moved to spark from spark-2's retired Qwen3-Coder-Next after a real
        # execution-verified bake-off (2026-08-26): Coder-Next crashed on its own generated code,
        # Qwen3.8 passed all correctness checks. On-demand rather than always-resident since coding
        # tasks tolerate the wake latency. 23 = 15.65GiB real size * the same ~1.45 margin ratio
        # super's own 17.2GB->25GiB figure used.
        # coder = Qwen3-Coder-Next-UD-Q4_K_M, byte-verified 49,301,055,488 bytes (45.92GiB) --
        # promoted 2026-11-19 over the former Huihui-Qwen3.8-27B-abliterated (15.65GiB) after the
        # S39 self-repair coding-capability bake-off found zero timeouts on fleet_coder_fix/
        # fleet_coder_build vs. the old model's 4/10 and 4/8 (see
        # infra/model-benchmark/spark2-candidate-results.md Phase 7). 67 = 45.92GiB * the same
        # ~1.4535 margin ratio super/coder2/muse/omni use at ctx-size 65536 (45.92 * 1.4535 ≈
        # 66.76, rounded up). `displaces=("muse", "omni")` -- deliberately NOT `coder2`, since the
        # dualcoder draft/review loop needs both coder and coder2 alive together; stopping coder2
        # right as coder wakes would thrash the one workflow this promotion is for. `omni` removed
        # from this tuple 1.14.0 -- that entry relocated to spark0 as `observer`; a dangling name
        # here would KeyError the next time `coder` actually tried to displace it.
        "coder": ("http://127.0.0.1:8094/health", "llama-coder", 67, ("muse",)),
        # S44 (2026-10-27): "coder2" re-added -- GLM-4.7-Flash-Q4_K_M now, not Muse-Glimmer-30B
        # (see hermes-router.py 2.19.0's changelog), the replacement model decision 1.5.0's own
        # removal comment said was pending. Byte-verified 18,474,983,296 bytes (17.2GiB) -- the
        # same file size as `super`'s own 17.2GB->25GiB figure, so reusing 25 directly rather than
        # re-deriving it.
        "coder2": ("http://127.0.0.1:8099/health", "llama-coder2", 25, ()),
        # muse = NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning + mmproj, byte-verified
        # 23,887,023,552 + 1,587,540,224 bytes (23.72GiB). 35 = 23.72GiB * the same ~1.4535 margin
        # ratio super/coder2 use at ctx-size 65536 (34.5, rounded up). Demoted resident -> on-demand
        # 2026-11-16 (IMPLEMENTATION_PLAN.md §6.1/§9.1) after spark-2 was measured at 118Gi/121Gi
        # used, swap maxed -- displaces coder/coder2 (both on-demand, no restore needed) rather than
        # the empty tuple they use for each other, since spark-2 has shown it can't always fit all
        # four backends awake at once.
        "muse": ("http://127.0.0.1:8090/health", "llama-muse", 35, ("coder", "coder2")),
        # reflector = GLM-5.3-Flash-Q2-DGX-Spark, byte-verified 84,929,450,144 bytes (79.10GiB) --
        # see this file's own 1.9.0 changelog entry above for the required_gib derivation. The
        # `omni` manual-stop caveat that entry originally flagged is resolved -- see the 1.10.0
        # entry above and omni's own WAKE_TARGETS entry below.
        "reflector": ("http://127.0.0.1:8093/health", "llama-reflector", 115, ("coder", "coder2", "muse")),
        # omni (NVIDIA-Nemotron-3.5-Bolt-74B-A9B + mmproj) removed 1.14.0 -- relocated to spark0 as
        # `observer`, not duplicated. See that version's own changelog entry and
        # infra/hermes-observer/README.md for the full account; this node no longer hosts it at
        # all, the physical model files moved with it.
    }

# Displaced roles that must come back once the displacing role idles out -- the always-resident
# tier. An on-demand role that gets displaced simply stays down until its next wake. Empty as of
# 1.16.0: `super` (this set's last member) no longer exists as a WAKE_TARGETS entry or a
# displacement victim anywhere in this file, since it consolidated onto the shared always-resident
# GLM-5.3-Flash backend under the honest name `polymath`, which this worker never displaces.
RESTORE_AFTER_DISPLACE = set()
DISPLACE_SETTLE_S = int(os.environ.get("DISPLACE_SETTLE_S", "30"))
DISPLACE_MIN_AGE_S = int(os.environ.get("DISPLACE_MIN_AGE_S", "30"))


def log(msg):
    print(f"[hermes-model-wake-worker] {msg}", flush=True)


def available_gib():
    """Real MemAvailable from /proc/meminfo, in GiB — the kernel's own estimate of what can be
    given to a new process without swapping existing ones out, not a naive free-memory count."""
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                kib = int(line.split()[1])
                return kib / (1024 * 1024)
    raise RuntimeError("MemAvailable not found in /proc/meminfo")


def request(method, path, data=None, headers=None):
    req = urllib.request.Request(
        f"{BROKER_URL}{path}", data=data, method=method,
        headers={"Authorization": f"Bearer {TOKEN}", **(headers or {})})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def claim():
    try:
        roles_qs = ",".join(WAKE_TARGETS)
        return request(
            "GET", f"/jobs/claim?type={JOB_TYPE}&worker={WORKER}&roles={roles_qs}"
        ).get("job")
    except urllib.error.URLError as exc:
        log(f"broker unreachable ({exc}) — retrying in {POLL}s")
        return None
    except Exception as exc:
        log(f"claim failed: {exc}")
        return None


def is_healthy(health_url):
    try:
        with urllib.request.urlopen(health_url, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def touch_last_used(role):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / f"{role}.last_used").write_text(str(time.time()))


def is_busy(health_url):
    """True if any llama-server slot is mid-request -- or if /slots can't be read, since a backend
    that can't be confirmed idle must not be stopped out from under a caller."""
    try:
        with urllib.request.urlopen(health_url.rsplit("/health", 1)[0] + "/slots", timeout=3) as resp:
            return any(slot.get("is_processing") for slot in json.load(resp))
    except Exception:
        return True


def woken_recently(role):
    """A role woken in the last DISPLACE_MIN_AGE_S may have a request on its way that /slots
    can't see yet -- the router forwards only after the wake job reports back."""
    try:
        last = float((STATE_DIR / f"{role}.last_used").read_text())
    except (OSError, ValueError):
        return False
    return time.time() - last < DISPLACE_MIN_AGE_S


def unit_active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0


def record_displaced(role, unit):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / f"{role}.displaced"
    units = set(path.read_text().split()) if path.exists() else set()
    path.write_text("\n".join(sorted(units | {unit})) + "\n")


def clear_restored(unit):
    """`unit` is running again, so no displacing role still owes it a restart."""
    for path in STATE_DIR.glob("*.displaced"):
        units = set(path.read_text().split()) - {unit}
        if units:
            path.write_text("\n".join(sorted(units)) + "\n")
        else:
            path.unlink()


def restore_displaced(role):
    """`role` failed to come up after displacing others -- give back what it took."""
    path = STATE_DIR / f"{role}.displaced"
    if not path.exists():
        return
    for unit in path.read_text().split():
        log(f"restarting {unit}: {role!r} failed to start after displacing it")
        subprocess.run(["sudo", "systemctl", "start", unit], capture_output=True, text=True)
    path.unlink()


def make_room(role, required_gib):
    """Stop this role's idle `displaces` backends until required_gib is free. Returns the free GiB
    afterwards; if it still isn't enough, every stopped backend is started again."""
    stopped = []
    for victim in WAKE_TARGETS[role][3]:
        victim_health, victim_unit = WAKE_TARGETS[victim][:2]
        if not unit_active(victim_unit):
            continue
        if is_busy(victim_health) or woken_recently(victim):
            log(f"not displacing {victim_unit} for {role!r}: it has a request in flight")
            continue
        log(f"displacing {victim_unit} to make room for {role!r}")
        subprocess.run(["sudo", "systemctl", "stop", victim_unit], capture_output=True, text=True)
        stopped.append((victim, victim_unit))
    free_gib = available_gib()
    deadline = time.monotonic() + DISPLACE_SETTLE_S
    while stopped and free_gib < required_gib and time.monotonic() < deadline:
        time.sleep(2)
        free_gib = available_gib()
    if free_gib < required_gib:
        for _, victim_unit in stopped:
            subprocess.run(["sudo", "systemctl", "start", victim_unit], capture_output=True, text=True)
        return free_gib
    for victim, victim_unit in stopped:
        if victim in RESTORE_AFTER_DISPLACE:
            record_displaced(role, victim_unit)
    return free_gib


def run_job(job):
    role = (job.get("payload") or {}).get("role", "")
    target = WAKE_TARGETS.get(role)
    if target is None:
        return 2, f"unknown wake role {role!r} — expected one of {sorted(WAKE_TARGETS)}"
    health_url, unit, required_gib, _ = target

    if is_healthy(health_url):
        touch_last_used(role)
        return 0, ""

    free_gib = available_gib()
    if free_gib < required_gib:
        free_gib = make_room(role, required_gib)
    if free_gib < required_gib:
        return 1, (f"refusing to start {unit}: needs ~{required_gib}GiB free, only "
                    f"{free_gib:.1f}GiB available after trying to displace "
                    f"{list(target[3]) or 'nothing'} — stop another resident backend first "
                    f"(see LESSONS_LEARNED-equivalent note in IMPLEMENTATION_PLAN.md §9, "
                    f"2026-08-21 incident)")

    log(f"job {job['id']}: {role!r} ({unit}) not healthy — {free_gib:.1f}GiB free, starting")
    proc = subprocess.run(["sudo", "systemctl", "start", unit], capture_output=True, text=True)
    if proc.returncode != 0:
        restore_displaced(role)
        return 1, f"sudo systemctl start {unit} failed: {(proc.stderr or '').strip()[:500]}"

    deadline = time.monotonic() + WAKE_TIMEOUT_S
    while time.monotonic() < deadline:
        if is_healthy(health_url):
            touch_last_used(role)
            clear_restored(unit)
            return 0, ""
        time.sleep(3)
    subprocess.run(["sudo", "systemctl", "stop", unit], capture_output=True, text=True)
    restore_displaced(role)
    return 1, f"{unit} did not become healthy within {WAKE_TIMEOUT_S}s of starting (stopped again)"


def report(job_id, exit_code, error):
    headers = {
        "Content-Type": "application/octet-stream",
        "X-Exit-Code": str(exit_code),
        "X-Sha256": "",
        "X-Filename": "",
        "X-Error": (error or "").replace("\n", " ")[:900].encode("ascii", "replace").decode("ascii"),
        "X-Caption": "",
    }
    result = request("POST", f"/jobs/{job_id}/result", data=b"", headers=headers)
    log(f"job {job_id}: reported exit={exit_code} -> {result.get('state')}")


def main():
    if not TOKEN:
        sys.exit("BROKER_TOKEN is required")
    log(f"polling {BROKER_URL} every {POLL}s as '{WORKER}' for type='{JOB_TYPE}' jobs "
        f"(targets: {sorted(WAKE_TARGETS)})")
    while True:
        job = claim()
        if not job:
            time.sleep(POLL)
            continue
        try:
            exit_code, error = run_job(job)
            report(job["id"], exit_code, error)
        except Exception as exc:
            log(f"job {job['id']}: worker error: {exc}")
            try:
                report(job["id"], 1, f"worker exception: {exc}")
            except Exception as inner:
                log(f"job {job['id']}: could not report failure either: {inner}")


if __name__ == "__main__":
    main()
