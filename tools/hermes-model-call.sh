#!/usr/bin/env bash
# Version: 2.1.0
#
# A raw model call to one of the fleet's other resident backends, via the Conductor dispatcher
# (IMPLEMENTATION_PLAN.md §4, §6 Stage 2). No session, no persona, no Matrix — just a single
# completion, same as calling any other tool.
#
# 2.1.0 (2026-12-22) — direct operator request, fleet-wide role-naming honesty pass: the role
# list below (last updated for nano/super/coder/muse/omni) named seven names
# (super/coder/coder2/muse/omni/reflector/log-analyst) the dispatcher no longer accepts at all
# (infra/hermes-dispatcher/dispatcher.py 2.0.0) — `super` and `coder` had quietly consolidated
# onto one shared backend and were renamed `polymath`; `muse`'s capability folded into the new
# `author` role; `omni`'s real vision capability now lives under `observer`. `nano` stays retired.
# `author`/`observer` are on-demand now, not `polymath` — `polymath`'s own TP2 backend is
# always-resident.
#
# 2.0.0: role names changed from HermesAgentRedo's core/weaver/muse/vision to
# nano/super/coder/muse/omni (IMPLEMENTATION_PLAN.md §1, §2c) — every role is now a capability
# endpoint reachable by either persona's own local router, not owned by one persona.
#
# Usage: hermes-model-call.sh <role> "<prompt>" ["<system prompt>"]
#   role: dispatch | polymath | author | observer   (observer also needs an image — not this
#         script's job; author/observer are on-demand, up to ~150s on a cold wake)
#
# Prints only the completion text to stdout. Prints the real error and exits non-zero on
# failure — never fabricates a response.
set -euo pipefail

ROLE="${1:?usage: hermes-model-call.sh <role> \"<prompt>\" [\"<system prompt>\"]}"
PROMPT="${2:?usage: hermes-model-call.sh <role> \"<prompt>\" [\"<system prompt>\"]}"
SYSTEM="${3:-}"

ROUTER_URL="${ROUTER_URL:-http://127.0.0.1:8080}"

log() { echo "[hermes-model-call] $*" >&2; }

MESSAGES="$(jq -n --arg sys "$SYSTEM" --arg user "$PROMPT" '
  (if $sys != "" then [{role: "system", content: $sys}] else [] end)
  + [{role: "user", content: $user}]
')"

BODY="$(jq -n --arg role "$ROLE" --argjson messages "$MESSAGES" \
  '{model: $role, messages: $messages, stream: false}')"

RESP="$(curl -s --max-time 180 -X POST "$ROUTER_URL/v1/chat/completions" \
  -H 'Content-Type: application/json' -d "$BODY")"

ERR="$(echo "$RESP" | jq -r '.error.message // empty')"
if [ -n "$ERR" ]; then
  log "ERROR: $ERR"
  exit 1
fi

CONTENT="$(echo "$RESP" | jq -r '.choices[0].message.content // empty')"
if [ -z "$CONTENT" ]; then
  log "ERROR: no content in response: $RESP"
  exit 1
fi

printf '%s\n' "$CONTENT"
