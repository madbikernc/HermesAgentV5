#!/usr/bin/env bash
# Version: 3.9.0
#
# 3.9.0 (2026-12-25) — Direct operator request: `--node spark0`. hermes-repo-sync.sh has passed that
# since Spark0 joined the fleet, and this script refused it, so every pull there reported RESTART
# FAILED and left the old code running, the `dispatch` classifier included. Spark0's list is the two
# services that run from the checkout. Everything else there runs from /opt or a container, which a
# pull does not change, so restarting it would only interrupt it. The full-fleet run now covers
# Spark0 too, after spark (it needs spark's broker, Buzz and memory).
# Also closes a hole in 3.8.0: an on-demand unit has no [Install] section, so systemd calls it
# `static`, not `disabled`, and a pull on 2026-12-22 woke Spark2's retired llama-omni. A `static` unit
# that is not running is now left alone as well. Tests: infra/hermes-repo-sync/tests/.
#
# 3.8.0 (2026-12-22) — A unit that is disabled and not running is no longer restarted. `systemctl
# restart` STARTS a stopped unit, and the lists below still name units retired on Spark1/Spark2
# (llama-dispatch, hermes-dispatch, hermes-router, llama-omni). Found right after merging
# HermesAgentV7 §3d's code: that pull would have started Spark1's old hermes-dispatch, a second classifier
# competing with Spark0's live one, and llama-dispatch, whose memory use blocked GLM's restart on
# 2026-12-15. Same principle hermes-node-health.py 1.4.0 already follows: disabled is not broken.
# Also mapped hermes_cad_common.py to the two services that import it.
#
# 3.7.0 (2026-12-22, HermesAgentV7 §3d) — HomeD13's stack gains hermes-cad-worker.service, only where
# that unit is installed, so a pull that lands before the worker is set up restarts nothing new.
#
# 3.6.0 (2026-12-21) — Correction to 3.5.0, same session: that change was unnecessary and is
# reverted here. `--node`'s accepted values (`spark`/`spark2`/`homed13`) are abstract node
# identifiers, never compared against the real OS hostname anywhere in this file -- unlike
# hermes-repo-sync.sh's `detect_node()`, which genuinely does `case "$(hostname)" in ...` and
# needed real pre-staging. `--node spark` is passed either by a human typing it, or by
# detect_node()'s own output, which stays the literal string "spark" regardless of which real
# hostname it detected -- nothing would ever pass "spark1" here. Caught before this incorrect
# version reached any host beyond the three it was already deployed to for the (otherwise
# harmless) earlier change; reverted on redeploy in the same pass.
#
# 3.5.0 (2026-12-21) — Pre-staging step for the live Spark1/Spark2 hostname rename
# (HermesAgentV7's own naming convention, brought forward per direct operator instruction):
# added `spark1` as an additional accepted `--node` token, a synonym for the existing `spark` --
# zero behavior change, deployed and verified before any real `hostnamectl` flip touches the live
# hosts, per the safe-order plan in this repo's own rename investigation. `spark2`'s own SSH alias
# already matches its target name (`spark2`, not `dgx-spark2`), so it needs no change here. Once
# both nodes are confirmed stable on their new hostnames, the old `spark` token can be retired in a
# follow-up pass -- not done yet, intentionally, so a mid-rename script invocation using either
# name still works.
#
# 3.4.0 (2026-12-06) — HermesGuard decommissioned fleet-wide: removed hermes-guard.service from
# SPARK_SERVICES and its stale SERVICE_PATHS entry (tools/hermes-guard.py infra/hermes-guard/, both
# now archived to infra/hermes-guard-archive-12-2026/). Found and fixed here, not just cosmetic:
# hermes-router.service/-dispatch.service/-media.service's own SERVICE_PATHS entries each still
# listed tools/hermes_injection_guard.py as a watched dependency even though none of the three
# import it anymore -- left as-is, the automated --since/--to repo-sync restart path
# (hermes-repo-sync.sh's autopull, every 5 minutes) would have treated this commit's own move of
# that file as "touched" and restarted all three once, harmlessly, but every mapping would then
# sit permanently stale (the path never exists at that location again, so it can never correctly
# signal a real future dependency change). Not done here, deliberately: hermes-guard.service's own
# live systemd unit on dgx-spark is untouched by this change -- removing it from this script does
# not stop, disable, or uninstall it. The live teardown must happen on its own, sequenced BEFORE
# this commit is pulled onto dgx-spark (matching how infra/hermes-scheduled-jobs-archive-12-2026/
# DECOMMISSION_INDEX.md's own 4 jobs were handled), not after -- pulling first would leave
# hermes-guard.service's unit file pointing at a tools/hermes-guard.py that has already moved,
# and the very next automated restart (this script, repo-sync-triggered) would then fail to start
# it outright, a real failure rather than the old router's merely-noisy fail-open alert.
#
# 3.3.0 (2026-11-16) — real bug fix, not comment-only: `muse` was demoted resident -> on-demand
# the same day (`infra/hermes-muse/README.md` 1.2.0), and this script was still restarting it
# unconditionally in SPARK2_SERVICES, the exact hazard already called out for super/coder ("a
# bare `systemctl restart` on a stopped unit starts it, which would wake a model this script has
# no business waking") -- every manual run or `--node spark2` run would have spuriously woken a
# sleeping muse for no reason, undoing the point of today's on-demand demotion. Moved `muse` out
# of the unconditional list into a new on-demand check (`spark2_unit_active`), same discipline
# `run_spark_stack()` already applies to `llama-super`/`llama-coder`. `omni` stays unconditional
# -- it's still genuinely always-resident, confirmed live the same day. HermesAgentV6
# `IMPLEMENTATION_PLAN.md`'s GLM-5.3-Flash prerequisite (§3.2 item 1, finding #3) cited this same
# gap; this closes the muse half of it (omni's half was never actually a bug, since it really is
# resident and restarting a resident role unconditionally is correct, not a hazard).
#
# 3.2.1 (2026-11-04) — comment-only: two notes said `super` and `coder` are "both on-demand". On
# spark today super is always-resident (enabled, Restart=always, no idle-sleep timer) and coder's
# unit is idle because coder lives on spark-2. The restart-only-if-active loop is unchanged and
# still right for both: it restarts super, and skips coder.
#
# 3.2.0 (2026-10-27) — IMPLEMENTATION_PLAN.md S44 follow-up: real cost found live while deploying
# S44's own changes -- every one of this script's `--node` auto-restarts (hermes-repo-sync.sh's
# own autopull trigger, every 5 minutes) bounces the WHOLE core stack unconditionally, including
# `hermes-buzz.service`, even when the commit that triggered it touched nothing buzz depends on
# (observed twice in one session: a pure-markdown IMPLEMENTATION_PLAN.md commit and an
# infra/hermes-muse/ README fix each produced a real ~60s window of "poll failed" errors across
# all nine Minecraft bots, which depend on Buzz continuously for cross-bot coordination). New
# optional `--since <sha> --to <sha>` (hermes-repo-sync.sh 2.1.0 now passes `$before`/`$after`,
# which it already computed): when both are given, each service in SPARK_SERVICES/
# SPARK2_SERVICES is checked against `git diff --name-only $since $to` against a new per-service
# SERVICE_PATHS map, and skipped (not restarted) if none of its own mapped paths appear in that
# diff. A service with no mapping entry (nothing in this repo it depends on is tracked, e.g.
# `llama-dispatch.service`'s own `/opt/llama.cpp/start-dispatch.sh`, still untracked per S35) is
# never skippable -- defaults to always-restart, the same as every service already behaved before
# this change. **Deliberately does NOT change the no-`--since`/`--to` behavior at all** -- a human
# running this by hand (the original design, still the documented default) always gets the full
# blanket restart it always has; this is additive, only exercised by the automated repo-sync path.
# homed13's own stack is untouched by this change (its own in-flight-job check already handles its
# real cost correctly; the gap found here was specifically Buzz/the core spark stack).
#
# 3.1.0 (2026-09-05) — direct request, part of re-imagining hermes-repo-sync.sh (2.0.0) for the
# current three-peer-node ecosystem (no more Sintra/Amy identities to fan out to; every node
# already pulls its own checkout directly via hermes-repo-autopull.timer). That redesign needed a
# way for a node to restart ONLY its own services, locally, right after its own pull moves HEAD --
# without SSHing to itself or (worse) to a peer node. Added `--node spark|spark2|homed13`: scopes
# to exactly that node's own service block and runs it locally (plain `sudo systemctl restart`,
# no SSH) instead of the default full-fleet orchestrated run. Default behavior (no --node) is
# completely unchanged -- still the same full-fleet, dependency-ordered, SSH-orchestrated restart
# this script has always done, for manual human use. The homed13 broker-job-in-flight safety check
# is unaffected either way -- confirmed live (2026-09-05) it's already location-agnostic, since
# HomeD13's own pmoney account can fetch vault-get-secret.sh secrets and reach $BROKER_URL
# directly, same as spark can.
#
# 3.0.1 (2026-08-30) — HermesAgentV5 consolidation: PMONEY_REPO repointed from
# HermesAgentV4 to HermesAgentV5.
#
# 3.0.0 (HermesAgentV5 S13/S14) — full retarget for the V5 dispatcher/presenter topology, real,
# substantive changes, not a rename pass. Everything 2.0.0 restarted no longer exists (Sintra's and
# Amy's gateways/guard daemons were stopped and disabled at S8) and several real V5 services this
# script never knew about have existed since S2-S12 without ever being in a coordinated restart:
#
# - **New spark stack, dependency-ordered:** Matrix first (presenter/broker post to it) -> the
#   `dispatch` role's own resident backend -> the broker (LUKS-dependent) -> the wake worker (needs
#   the broker) -> Buzz and hermes-memory (everything downstream needs both up) -> guard -> the
#   router (proxies to every model backend) -> hermes-dispatch (needs Buzz/memory/guard/router) ->
#   hermes-presenter (needs Buzz/memory/dispatch/Matrix). `super` (always-resident since
#   Stage 12) and spark's idle `coder` unit (coder lives on spark-2 since 2026-10-07) are restarted
#   only if active (checked, not assumed — see below); `nano` is retired since S13.
#
# - **New spark-2 stack:** `omni` and `muse` -> spark-2's own router -> `hermes-media` (S10, needs
#   Watch's Buzz/memory/broker/guard). No more Amy-specific units — confirmed live (`systemctl cat`
#   on spark-2) that every one of these already runs as `User=pmoney`, not `amy`. The `spark2-amy`
#   SSH alias (`ssh amy@spark-2` via a dedicated key) is retired from this script's own use; a new
#   plain `spark2` alias (`ssh pmoney@spark-2` via the S1 node-to-node key,
#   `~/.ssh/spark2_access`) replaces it. `hermes-repo-sync.sh` may still reference the old alias for
#   its own now-inert Sintra/Amy-specific sync paths — untouched here, out of this script's scope.
#
# - **`llama-super.service`/`llama-coder.service` restarted only if already active, never
#   unconditionally.** Both are on-demand by design — a bare `systemctl restart` on a stopped unit
#   starts it, which would silently wake a large model this script has no business waking. Checked,
#   not assumed, same discipline 2.0.0 already established for `super` — now applied to `coder` too
#   (moved to spark and gained its own idle-sleep timer since 2.0.0 was written).
#
# - **The sudoers gap 2.0.0 flagged (`/etc/sudoers.d/amy-repo-sync`, scoped to three guard-daemon
#   commands and nothing else on spark-2) is moot, not fixed forward.** This script uses pmoney's
#   own general passwordless sudo on spark-2 (confirmed live, pre-existing, unrelated to the narrow
#   amy-repo-sync grant) — there was never a real gap here once the target user is `pmoney`, only
#   when it was `amy`. The old amy-specific grant is a separate, real leftover (Amy's OS account
#   still has passwordless root on 8 units, including shared `hermes-router.service`) — closed in
#   IMPLEMENTATION_PLAN.md S14, not by this script.
#
# hermes-restart-fleet.sh — restart the fleet's core service stack, in dependency order.
#
# Two ways to run it:
#   - No flags (the original design): full-fleet restart, orchestrated from the pmoney account on
#     spark, reaching spark-2/homed13 over SSH -- a deliberate, manual, human-run step.
#   - `--node spark|spark2|homed13` (3.1.0): restart ONLY that node's own services, locally, no
#     SSH. This is what tools/hermes-repo-sync.sh (2.0.0) calls on a node right after that node's
#     own autopull moves HEAD -- each node restarts itself, never a peer.
#
# Scope: the standing daemons the fleet actually depends on — Matrix, both nodes' resident model
# backends, the broker/wake-worker, Buzz, hermes-memory, both nodes' routers,
# hermes-dispatch, hermes-presenter, hermes-media — plus HomeD13's render workers.
# Deliberately does NOT touch the periodic timers (RAG ingest, news digest, usage/pfsense reports,
# backups, canary/game-server monitors, etc.) — those are one-shot jobs, not services a restart
# order matters for.
#
# Two safety behaviours are carried over from real incidents already found in this project, not
# invented here:
#   - Services restart ONE AT A TIME with a pause between each, never in a single
#     `systemctl restart a b c`. hermes-repo-sync.sh found that several of an identity's services
#     restarting together each call vault-get-secret.sh -> `bw login` at startup, and concurrent
#     logins trip Vaultwarden's own rate limiter. See LESSONS_LEARNED.md.
#   - HomeD13's render workers are never restarted blind. hermes-repo-sync.sh established that
#     restarting hermes-render-worker(-video).service mid-job kills a real in-progress render/video
#     job (broker requeues it, but a 20+ minute job is real lost time). This script checks the
#     broker for an in-flight job of that worker's type first and skips (with a warning) rather
#     than restarting through it. --force skips this check.
#
# Service names cross-checked live (`systemctl list-units --all --type=service`) on both nodes
# before this rewrite, not re-guessed from old docs — see IMPLEMENTATION_PLAN.md S13/S14 for the
# actual live inventory this was built from. If any restart below 404s, confirm the live name with:
#   systemctl list-units --all --type=service | grep -i hermes    (on spark)
#   ssh spark2 'systemctl list-units --all --type=service | grep -i hermes'   (on spark-2)
# before assuming this script is wrong.
set -uo pipefail

PAUSE_SECONDS="${PAUSE_SECONDS:-10}"
BROKER_URL="${BROKER_URL:-http://10.129.1.15:8100}"
PMONEY_REPO="${PMONEY_REPO:-/home/pmoney/HermesAgentV5}"
HOMED13_SSH="homed13"
SPARK2_SSH="spark2"
SPARK0_SSH="spark0"
FORCE=0
DRY_RUN=0
NODE_FILTER=""          # "" = full fleet (default, unchanged); spark|spark0|spark2|homed13 = that node only
RUN_LOCAL_SPARK0=0      # 1 when --node spark0: restart Spark0's own services locally, no SSH
RUN_LOCAL_SPARK2=0      # 1 when --node spark2: restart spark-2's own services locally, no SSH
RUN_LOCAL_HOMED13=0     # 1 when --node homed13: restart homed13's own services locally, no SSH
DIFF_SINCE=""           # 3.2.0: with --to, enables the skip-if-untouched check below
DIFF_TO=""

while [ $# -gt 0 ]; do
  case "$1" in
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --node)
      NODE_FILTER="${2:-}"
      case "$NODE_FILTER" in
        spark|spark0|spark2|homed13) ;;
        *) echo "ERROR: --node must be one of spark|spark0|spark2|homed13 (got '${NODE_FILTER}')" >&2; exit 2 ;;
      esac
      shift 2
      ;;
    --since) DIFF_SINCE="${2:-}"; shift 2 ;;
    --to) DIFF_TO="${2:-}"; shift 2 ;;
    *) echo "Usage: $0 [--force] [--dry-run] [--node spark|spark0|spark2|homed13] [--since <sha> --to <sha>]" >&2; exit 2 ;;
  esac
done

log() { echo "[hermes-restart-fleet] $*"; }

exit_code=0

# 3.2.0: per-service path prefixes this repo tracks that the named service actually depends on --
# used only when --since/--to are both given (the automated repo-sync path). A service with no
# entry here is never skippable (see service_touched()). Paths are relative to $PMONEY_REPO, same
# as `git diff --name-only` already reports them.
declare -A SERVICE_PATHS=(
  [continuwuity.service]="infra/continuwuity/"
  [hermes-broker.service]="tools/hermes-broker.py tools/hermes-broker-wrapper.sh infra/hermes-broker/"
  [hermes-model-wake-worker.service]="tools/hermes-model-wake-worker.py infra/hermes-router/"
  [hermes-model-wake-worker-spark0.service]="tools/hermes-model-wake-worker.py tools/hermes-model-wake-worker-wrapper.sh infra/hermes-router/hermes-model-wake-worker-spark0.service"
  [hermes-buzz.service]="tools/hermes-buzz.py tools/hermes-buzz-wrapper.sh infra/hermes-buzz/"
  [hermes-memory.service]="tools/hermes-memory.py infra/hermes-memory/"
  [hermes-router.service]="tools/hermes-router.py tools/hermes-router-wrapper.sh tools/hermes_alert_common.py tools/hermes_egress_guard.py tools/hermes_usage_log.py infra/hermes-router/"
  [hermes-dispatch.service]="tools/hermes-dispatch.py tools/hermes-dispatch-wrapper.sh tools/hermes_cad_common.py tools/hermes_conversation_common.py infra/hermes-dispatch/"
  [hermes-presenter.service]="tools/hermes-presenter.py tools/hermes_conversation_common.py infra/hermes-presenter/"
  [hermes-media.service]="tools/hermes-media.py tools/hermes_cad_common.py tools/hermes_conversation_common.py infra/hermes-media/"
  [llama-omni.service]="infra/hermes-omni/"
  [llama-muse.service]="infra/hermes-muse/"
)
DIFF_FILES=""
if [ -n "$DIFF_SINCE" ] && [ -n "$DIFF_TO" ]; then
  DIFF_FILES="$(git -C "$PMONEY_REPO" diff --name-only "$DIFF_SINCE" "$DIFF_TO" 2>/dev/null)"
  if [ -z "$DIFF_FILES" ]; then
    log "WARNING: --since/--to given but 'git diff --name-only' returned nothing -- treating every service as touched (fail safe, same as no entry below)"
  fi
fi

# True if $1 should restart: always true without --since/--to (unchanged default behavior), true
# for any service with no SERVICE_PATHS entry (unmapped == always restart, never skippable), and
# otherwise true only if at least one of that service's own mapped paths appears in the real diff.
service_touched() {
  local svc="$1" paths p
  if [ -z "$DIFF_SINCE" ] || [ -z "$DIFF_TO" ]; then
    return 0
  fi
  paths="${SERVICE_PATHS[$svc]:-}"
  if [ -z "$paths" ]; then
    return 0
  fi
  for p in $paths; do
    if printf '%s\n' "$DIFF_FILES" | grep -qF "$p"; then
      return 0
    fi
  done
  return 1
}

# Spark services, in the order they actually depend on each other: Matrix first (presenter/broker
# post to it) -> dispatch's own resident backend -> the broker (needs the LUKS-container mount) ->
# the wake worker (needs the broker) -> Buzz and hermes-memory (everything downstream needs both
# up) -> spark's own router (proxies to every model backend) -> hermes-dispatch (needs
# Buzz/memory/router) -> hermes-presenter (needs Buzz/memory/dispatch/Matrix). `super` and
# `coder` are restarted only if already active, handled separately below. hermes-guard.service is
# no longer listed here -- HermesGuard was decommissioned fleet-wide 2026-12-06, see
# infra/hermes-guard-archive-12-2026/DECOMMISSION_INDEX.md.
SPARK_SERVICES=(
  continuwuity.service
  llama-dispatch.service
  hermes-broker.service
  hermes-model-wake-worker.service
  hermes-buzz.service
  hermes-memory.service
  hermes-router.service
  hermes-dispatch.service
  hermes-presenter.service
)

# spark-2 services, same dependency-order logic: omni (vision/audio, always resident) -> spark-2's
# own router -> hermes-media (S10, needs Watch's Buzz/memory/broker). Restarted over SSH via
# the plain `spark2` alias (pmoney, S1's node-to-node key) — every one of these runs as
# User=pmoney (confirmed live), so no sudo/elevated grant is needed at all. `muse` was
# always-resident when this list was last written (3.2.1) but was demoted to on-demand
# 2026-11-16 (`infra/hermes-muse/README.md` 1.2.0) — moved out of this unconditional list, see
# `run_spark2_stack()`'s own on-demand check below.
SPARK2_SERVICES=(
  llama-omni.service
  hermes-router.service
  hermes-media.service
)

# Spark0 services that run from this checkout. NOT listed, because a pull does not change what they
# run: hermes-dispatcher (runs /opt/hermes-dispatch/dispatcher.py, a hand-deployed copy) and every
# model backend (/opt start scripts or a container).
SPARK0_SERVICES=(
  hermes-model-wake-worker-spark0.service
  hermes-dispatch.service
)

# llama-dispatch.service and hermes-broker.service both live inside the LUKS container at
# /mnt/hermes-data, which is never auto-mounted (IMPLEMENTATION_PLAN.md §3a: "The Spark's LUKS
# container is never auto-mounted"). If it's not mounted, systemd's RequiresMountsFor makes both
# units wait and retry harmlessly rather than crash-loop -- not fatal, but worth surfacing rather
# than silently restarting into a wait state.
check_luks_mount() {
  if ! mountpoint -q /mnt/hermes-data 2>/dev/null; then
    log "WARNING: /mnt/hermes-data is not mounted. llama-dispatch.service and"
    log "  hermes-broker.service will start but sit waiting on the mount rather"
    log "  than come up. Run hermes-unlock.sh first if this is a post-reboot restart."
  fi
}

# True if a unit is deliberately off: disabled, masked, gone, or on-demand (`static`: no [Install]
# section, started only when wanted), AND not running. $1 is the unit,
# the rest is a command prefix for reaching its node (`env` locally, `ssh <alias>` remotely). An empty
# answer (SSH down) is not "retired": the restart below then fails and says so, as it always did.
unit_retired() {
  local svc="$1" enabled; shift
  enabled="$("$@" systemctl is-enabled "$svc" 2>/dev/null || true)"
  case "$enabled" in
    disabled|masked|masked-runtime|not-found|static) ! "$@" systemctl is-active --quiet "$svc" 2>/dev/null ;;
    *) return 1 ;;
  esac
}

restart_unit() {
  local svc="$1"
  if ! service_touched "$svc"; then
    log "SKIPPED $svc: nothing in its own mapped paths changed between $DIFF_SINCE and $DIFF_TO"
    return 0
  fi
  if unit_retired "$svc" env; then
    log "SKIPPED $svc: switched off or on-demand, and not running -- restarting would start it"
    return 0
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    log "DRY RUN: would restart $svc"
    return 0
  fi
  if sudo systemctl restart "$svc"; then
    log "restarted $svc"
  else
    log "ERROR: restart failed for $svc — check: systemctl status $svc"
    exit_code=1
    return 1
  fi
}

restart_spark2_unit() {
  local svc="$1"
  if ! service_touched "$svc"; then
    log "SKIPPED $svc: nothing in its own mapped paths changed between $DIFF_SINCE and $DIFF_TO"
    return 0
  fi
  local -a reach=(ssh "$SPARK2_SSH")
  [ "$RUN_LOCAL_SPARK2" -eq 1 ] && reach=(env)
  if unit_retired "$svc" "${reach[@]}"; then
    log "SKIPPED spark-2:$svc: switched off or on-demand, and not running -- restarting would start it"
    return 0
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    if [ "$RUN_LOCAL_SPARK2" -eq 1 ]; then
      log "DRY RUN: would restart $svc (local)"
    else
      log "DRY RUN: would restart spark-2:$svc"
    fi
    return 0
  fi
  # RUN_LOCAL_SPARK2=1 (--node spark2, added 3.1.0): invoked ON spark-2 itself, by that node's own
  # hermes-repo-sync.sh right after ITS OWN pull moved HEAD -- no SSH needed for a node to restart
  # its own services. Default (0): the original design, invoked FROM spark to restart spark-2 over
  # SSH -- unchanged, still how a full manual `hermes-restart-fleet.sh` run works.
  if [ "$RUN_LOCAL_SPARK2" -eq 1 ]; then
    if sudo systemctl restart "$svc"; then
      log "restarted $svc (local)"
    else
      log "ERROR: restart failed for $svc — check: systemctl status $svc"
      exit_code=1
      return 1
    fi
    return 0
  fi
  # pmoney's own passwordless sudo on spark-2 (confirmed live, general, not the narrow
  # amy-repo-sync grant) covers this — no per-unit allowlist to maintain here.
  if ssh "$SPARK2_SSH" "sudo systemctl restart $svc"; then
    log "restarted spark-2:$svc"
  else
    log "ERROR: restart failed for spark-2:$svc — check: ssh $SPARK2_SSH systemctl status $svc"
    exit_code=1
    return 1
  fi
}

# True if the broker has a job of $1 (render|video) in state 'running'.
# Fails safe: broker/token unreachable is treated as busy (skip), same
# convention as hermes-repo-sync.sh's broker_job_type_running().
broker_job_type_running() {
  local jtype="$1" token resp count
  token="$("$PMONEY_REPO/tools/vault-get-secret.sh" broker-token 2>/dev/null)"
  if [ -z "$token" ]; then
    log "WARNING: could not fetch broker-token to check homed13's $jtype queue -- treating as busy (fail safe)"
    return 0
  fi
  resp="$(printf 'header = "Authorization: Bearer %s"\n' "$token" | curl -s -K - --max-time 15 "$BROKER_URL/jobs" 2>/dev/null)"
  count="$(echo "$resp" | jq -e --arg t "$jtype" '[.jobs[]? | select(.type==$t and .state=="running")] | length' 2>/dev/null)"
  if [ -z "$count" ]; then
    log "WARNING: could not read broker /jobs to check homed13's $jtype queue -- treating as busy (fail safe)"
    return 0
  fi
  [ "$count" -gt 0 ]
}

restart_homed13_unit() {
  local svc="$1" jtype="${2:-}"
  # broker_job_type_running() itself is location-agnostic -- confirmed live (2026-09-05) that
  # HomeD13's own pmoney account can fetch vault-get-secret.sh secrets and reach $BROKER_URL
  # directly, same as spark can -- so the in-flight-job safety check applies identically whether
  # this runs centrally from spark or locally on homed13 via --node homed13.
  if [ -n "$jtype" ] && [ "$FORCE" -eq 0 ] && broker_job_type_running "$jtype"; then
    log "SKIPPED $svc: a $jtype job is in flight on the broker — rerun with --force to override"
    return 0
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    if [ "$RUN_LOCAL_HOMED13" -eq 1 ]; then
      log "DRY RUN: would restart $svc (local)"
    else
      log "DRY RUN: would restart homed13:$svc"
    fi
    return 0
  fi
  # RUN_LOCAL_HOMED13=1 (--node homed13, added 3.1.0): invoked ON homed13 itself, by that node's
  # own hermes-repo-sync.sh right after ITS OWN pull moved HEAD -- no SSH needed. Default (0):
  # unchanged, invoked FROM spark over SSH, exactly as a full manual restart-fleet run always has.
  if [ "$RUN_LOCAL_HOMED13" -eq 1 ]; then
    if sudo systemctl restart "$svc"; then
      log "restarted $svc (local)"
    else
      log "ERROR: restart failed for $svc — check: systemctl status $svc"
      exit_code=1
      return 1
    fi
    return 0
  fi
  if ssh "$HOMED13_SSH" "sudo systemctl restart $svc"; then
    log "restarted homed13:$svc"
  else
    log "ERROR: restart failed for homed13:$svc — check: ssh $HOMED13_SSH systemctl status $svc"
    exit_code=1
    return 1
  fi
}

run_spark_stack() {
  log "== Spark: core service stack =="
  check_luks_mount
  for svc in "${SPARK_SERVICES[@]}"; do
    restart_unit "$svc"
    sleep "$PAUSE_SECONDS"
  done

  # On-demand — restart only if it's actually running right now. A bare `systemctl restart` on a
  # stopped unit starts it, which would wake a model this script has no business waking.
  for svc in llama-super.service llama-coder.service; do
    if systemctl is-active --quiet "$svc" 2>/dev/null; then
      restart_unit "$svc"
    else
      log "$svc is not active (on-demand, normal) — not restarting/waking it"
    fi
  done
}

# True if $1 (a spark-2 unit) is active right now -- local check under --node spark2, over SSH
# otherwise, same local-vs-remote split restart_spark2_unit() already uses.
spark2_unit_active() {
  if [ "$RUN_LOCAL_SPARK2" -eq 1 ]; then
    systemctl is-active --quiet "$1" 2>/dev/null
  else
    ssh "$SPARK2_SSH" "systemctl is-active --quiet $1" 2>/dev/null
  fi
}

run_spark2_stack() {
  if [ "$RUN_LOCAL_SPARK2" -eq 1 ]; then
    log "== Spark-2: model backends + router + media (local) =="
  else
    log "== Spark-2: model backends + router + media (over SSH) =="
  fi
  for svc in "${SPARK2_SERVICES[@]}"; do
    restart_spark2_unit "$svc"
    sleep "$PAUSE_SECONDS"
  done

  # On-demand — restart only if it's actually running right now, same discipline as
  # llama-super/llama-coder on spark (run_spark_stack). A bare `systemctl restart` on a stopped
  # unit starts it, which would spuriously wake a model this script has no business waking --
  # exactly what would happen to muse's idle-sleep every time this runs otherwise.
  if spark2_unit_active llama-muse.service; then
    restart_spark2_unit llama-muse.service
  else
    log "llama-muse.service is not active (on-demand, normal) — not restarting/waking it"
  fi
  sleep "$PAUSE_SECONDS"
}

run_spark0_stack() {
  local svc
  local -a reach=(ssh "$SPARK0_SSH")
  [ "$RUN_LOCAL_SPARK0" -eq 1 ] && reach=(env)
  log "== Spark0: classifier + wake worker (via ${reach[0]}) =="
  for svc in "${SPARK0_SERVICES[@]}"; do
    if ! service_touched "$svc"; then
      log "SKIPPED spark0:$svc: nothing in its own mapped paths changed between $DIFF_SINCE and $DIFF_TO"
      continue
    fi
    # Both are meant to be installed, so a missing one is a fault to report, not a retired unit.
    if [ "$("${reach[@]}" systemctl is-enabled "$svc" 2>/dev/null)" != "not-found" ] \
        && unit_retired "$svc" "${reach[@]}"; then
      log "SKIPPED spark0:$svc: switched off or on-demand, and not running -- restarting would start it"
      continue
    fi
    if [ "$DRY_RUN" -eq 1 ]; then
      log "DRY RUN: would restart spark0:$svc"
      continue
    fi
    if "${reach[@]}" sudo systemctl restart "$svc"; then
      log "restarted spark0:$svc"
    else
      log "ERROR: restart failed for spark0:$svc — check on Spark0: systemctl status $svc"
      exit_code=1
    fi
    sleep "$PAUSE_SECONDS"
  done
}

homed13_unit_installed() {
  if [ "$RUN_LOCAL_HOMED13" -eq 1 ]; then
    systemctl cat "$1" >/dev/null 2>&1
  else
    ssh "$HOMED13_SSH" "systemctl cat $1" >/dev/null 2>&1
  fi
}

run_homed13_stack() {
  if [ "$RUN_LOCAL_HOMED13" -eq 1 ]; then
    log "== HomeD13: render workers (local) =="
  else
    log "== HomeD13: render workers (over SSH) =="
  fi
  # comfyui-homed13.service first -- both render workers declare
  # After=comfyui-homed13.service in their unit files.
  restart_homed13_unit comfyui-homed13.service
  sleep "$PAUSE_SECONDS"
  restart_homed13_unit hermes-render-worker.service render
  sleep "$PAUSE_SECONDS"
  restart_homed13_unit hermes-render-worker-video.service video
  # Optional: a fleet that has not installed the cad worker must not report a failed restart.
  if homed13_unit_installed hermes-cad-worker.service; then
    sleep "$PAUSE_SECONDS"
    restart_homed13_unit hermes-cad-worker.service cad
  fi
}

# NODE_FILTER dispatch (added 3.1.0): empty (default) runs the full fleet exactly as this script
# always has, orchestrated from spark. --node scopes to exactly one node's own services, run
# locally on that node -- the shape tools/hermes-repo-sync.sh needs (2.0.0) to restart only what
# ITS OWN pull just changed, without a peer node ever reaching across to another over SSH.
case "$NODE_FILTER" in
  "")
    run_spark_stack
    run_spark0_stack
    run_spark2_stack
    run_homed13_stack
    ;;
  spark)
    run_spark_stack
    ;;
  spark0)
    RUN_LOCAL_SPARK0=1
    run_spark0_stack
    ;;
  spark2)
    RUN_LOCAL_SPARK2=1
    run_spark2_stack
    ;;
  homed13)
    RUN_LOCAL_HOMED13=1
    run_homed13_stack
    ;;
esac

if [ "$exit_code" -eq 0 ]; then
  log "done — all restarts succeeded (skips from --force checks are not failures)"
else
  log "done — one or more restarts FAILED, see ERROR lines above"
fi
exit "$exit_code"
