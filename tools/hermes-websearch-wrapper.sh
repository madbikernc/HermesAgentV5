#!/usr/bin/env bash
# Version: 1.0.1
#
# 1.0.1 (2026-12-07) — Removed the GUARD_TOKEN fetch: dead weight found live while bringing this
# service up for HermesAgentV6 Migration_Plan.md Wave 4. hermes-websearch.py itself stopped
# reading GUARD_TOKEN when HermesGuard's Layer 2/Layer 3 integration was stripped (2026-12-06),
# and the guard-token Vaultwarden item was permanently deleted in that same decommission
# (CLAUDE.md 1.6.0/1.7.0) — this wrapper's own best-effort fetch was one of several callers that
# sweep missed (hermes-dispatch-wrapper.sh was the first found, same fix, same reasoning).
#
# systemd ExecStart for hermes-websearch.service. Fetches BUZZ_TOKEN, MEMORY_TOKEN, and
# TAVILY_API_KEY from Vaultwarden, exports them, then `exec`s the internet-search fallback
# agent — same fetch-then-exec pattern every other Buzz-subscriber service in this fleet already
# uses. TAVILY_API_KEY is the one existing vault item, `password` field, no per-node scoping —
# same shared, non-`<node>`-suffixed item name tools/hermes-gateway-wrapper.sh already fetches for
# the retired v1-era gateway's built-in `web` toolset.
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"
VAULT_GET="$REPO_DIR/tools/vault-get-secret.sh"

export BUZZ_TOKEN
BUZZ_TOKEN="$("$VAULT_GET" buzz-token password)"

export MEMORY_TOKEN
MEMORY_TOKEN="$("$VAULT_GET" memory-token password)"

export TAVILY_API_KEY
TAVILY_API_KEY="$("$VAULT_GET" TAVILY_API_KEY password)"

exec /usr/bin/python3 "$REPO_DIR/tools/hermes-websearch.py"
