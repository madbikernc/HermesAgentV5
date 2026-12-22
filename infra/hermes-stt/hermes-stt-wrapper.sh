#!/usr/bin/env bash
# Version: 1.1.0
#
# 1.1.0 (2026-12-22) — Transcribe went on-demand (IMPLEMENTATION_PLAN.md §4 item 13, direct
# operator decision: Orator/Transcribe are infrequent enough for on-demand). Transcribe is not a
# `dispatcher.py`-proxied role like Author — this script is its one real caller in the whole
# fleet, so the wake-before-call hook lives here instead, submitting straight to the broker. Own
# inline submit/poll rather than a shared helper: no existing bash wake helper was found anywhere
# in tools/*.sh or infra/*/*.sh (only render/video/mesh job helpers, none reusable for a `type:
# wake` job), and `tools/hermes-render-request.sh`'s own `submit_and_wait()` is shaped for
# render/video/mesh jobs (artifact + sha256 fields) a wake job never has. Budget 75 tries * 2s =
# 150s, matching `dispatcher.py`'s own WAKE_POLL_TIMEOUT_S for the same broker-side job. A fast
# path skips the broker round-trip entirely when Transcribe is already warm (the common case,
# matching hermes-model-wake-worker.py's own "already-warm counts as success immediately" logic)
# so this hook costs nothing once Transcribe has been used recently.
#
# HERMES_LOCAL_STT_COMMAND target for the Hermes gateway process (runs on Spark1, calls
# Transcribe's whisper.cpp server on Spark0 over the LAN) -- keeps STT load off whichever Spark
# node is running TensorFold TP2, per HermesAgentV7/IMPLEMENTATION_PLAN.md S2.1's Bee-clone note
# ("this also removes the original design's implicit assumption of stealing cycles from whichever
# Spark node is running TP2 -- Bee's STT/summarization load now has a dedicated home instead").
#
# Invoked by speech/transcription/local.py's `_transcribe_local_command()` as:
#   <this script> {input_path} {output_dir} {language}
# via shlex.split() on the rendered HERMES_LOCAL_STT_COMMAND template -- all three placeholders
# are already shell-quoted by the caller. Contract: must write a `.txt` file into `{output_dir}`
# (that function globs `*.txt` and reads the first match back) -- stdout is not read on this path.
#
# Requires: $HERMES_REPO_DIR/tools/vault-get-secret.sh (for the broker-token vault item, unless
# BROKER_TOKEN is already set in the environment), curl, jq.
set -euo pipefail
input_path="$1"
output_dir="$2"
language="${3:-en}"

BROKER_URL="${BROKER_URL:-http://10.129.1.15:8100}"
REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"

log() { echo "[hermes-stt-wrapper] $*" >&2; }

wake_transcribe() {
  # Fast path: already warm, skip the broker round-trip entirely.
  if curl -sf --max-time 3 http://10.129.1.14:8096/ -o /dev/null; then
    return 0
  fi
  local token resp job_id job state tries=0 budget=75  # 75*2s=150s, matches dispatcher.py's WAKE_POLL_TIMEOUT_S
  token="${BROKER_TOKEN:-$("$REPO_DIR/tools/vault-get-secret.sh" broker-token password)}"
  resp="$(curl -s -X POST "$BROKER_URL/jobs" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
    -d '{"type":"wake","payload":{"role":"transcribe"}}')"
  job_id="$(echo "$resp" | jq -r '.id // empty')"
  if [ -z "$job_id" ]; then
    log "ERROR: broker rejected wake submission: $resp"
    return 1
  fi
  log "submitted wake job $job_id for transcribe, waiting..."
  while [ "$tries" -lt "$budget" ]; do
    job="$(curl -s "$BROKER_URL/jobs/$job_id" -H "Authorization: Bearer $token")"
    state="$(echo "$job" | jq -r '.state')"
    case "$state" in
      done) return 0 ;;
      dead) log "ERROR: wake job $job_id dead-lettered: $(echo "$job" | jq -r '.error')"; return 1 ;;
    esac
    sleep 2
    tries=$((tries + 1))
  done
  log "ERROR: wake job $job_id did not finish within $((budget * 2))s"
  return 1
}

if ! wake_transcribe; then
  log "ERROR: transcribe failed to wake -- not attempting the transcription request"
  exit 1
fi

curl -sf --max-time 60 http://10.129.1.14:8096/inference \
  -F file="@${input_path}" \
  -F language="${language}" \
  -F response_format=text \
  -o "${output_dir}/transcript.txt"
