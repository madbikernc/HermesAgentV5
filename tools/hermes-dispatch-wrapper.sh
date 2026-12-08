#!/usr/bin/env bash
# Version: 1.0.2
#
# 1.0.2 (2026-12-07) — Removed the GUARD_TOKEN fetch: dead weight found live while bringing this
# service up on homed13 for HermesAgentV6 Migration_Plan.md Wave 3. hermes-dispatch.py itself
# stopped reading GUARD_TOKEN entirely when HermesGuard's Layer 2 integration was stripped (see
# its own changelog), and the `guard-token` Vaultwarden item was permanently deleted in that same
# fleet-wide decommission (HermesAgentV5 CLAUDE.md 1.6.0/1.7.0) -- this wrapper's own best-effort
# fetch was the one caller that 16-script sweep missed. Fetching an item that no longer exists
# isn't free: vault-get-secret.sh's retry loop doesn't distinguish "genuinely not found" from a
# transient failure, so every single start of this service paid 3 full login/unlock/sync cycles
# (~80s) for a value nothing downstream has read in months. No exemption, no revival plan.
#
# 1.0.1 (2026-08-30) — HermesAgentV5 consolidation: REPO_DIR default repointed from
# HermesAgentV4 to HermesAgentV5 as part of consolidating the fleet's tools/skills/infra
# into the new HermesAgentV5 repo.
#
# systemd ExecStart for hermes-dispatch.service. Fetches BUZZ_TOKEN and MEMORY_TOKEN from
# Vaultwarden, exports them as real process environment variables, then `exec`s the dispatcher —
# replacing this shell rather than forking, so secrets exist only in the final process's
# environment block and never touch disk. Same pattern as hermes-broker-wrapper.sh.
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"
VAULT_GET="$REPO_DIR/tools/vault-get-secret.sh"

export BUZZ_TOKEN
BUZZ_TOKEN="$("$VAULT_GET" buzz-token password)"

export MEMORY_TOKEN
MEMORY_TOKEN="$("$VAULT_GET" memory-token password)"

exec /usr/bin/python3 "$REPO_DIR/tools/hermes-dispatch.py"
