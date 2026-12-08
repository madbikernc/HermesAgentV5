#!/usr/bin/env bash
# Version: 1.0.2
#
# 1.0.2 (2026-12-07) — Removed the GUARD_TOKEN fetch: dead weight found live while bringing this
# service up for HermesAgentV6 Migration_Plan.md Wave 4. hermes-logs.py itself stopped reading
# GUARD_TOKEN when HermesGuard's Layer 2 integration was stripped (2026-12-06), and the
# guard-token Vaultwarden item was permanently deleted in that same decommission (CLAUDE.md
# 1.6.0/1.7.0) — this wrapper's own best-effort fetch was one of several callers that sweep
# missed (hermes-dispatch-wrapper.sh was the first found, same fix, same reasoning).
#
# 1.0.1 (2026-08-30) — HermesAgentV5 consolidation: REPO_DIR default repointed from
# HermesAgentV4 to HermesAgentV5 as part of consolidating the fleet's tools/skills/infra
# into the new HermesAgentV5 repo.
#
# systemd ExecStart for hermes-logs.service. Fetches BUZZ_TOKEN and MEMORY_TOKEN from
# Vaultwarden, exports them, then `exec`s the log analyst — same fetch-then-exec pattern
# every other Buzz-subscriber service in this fleet already uses.
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"
VAULT_GET="$REPO_DIR/tools/vault-get-secret.sh"

export BUZZ_TOKEN
BUZZ_TOKEN="$("$VAULT_GET" buzz-token password)"

export MEMORY_TOKEN
MEMORY_TOKEN="$("$VAULT_GET" memory-token password)"

exec /usr/bin/python3 "$REPO_DIR/tools/hermes-logs.py"
