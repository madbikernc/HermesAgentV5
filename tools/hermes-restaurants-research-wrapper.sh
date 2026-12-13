#!/usr/bin/env bash
# Version: 1.0.0
#
# systemd ExecStart for hermes-restaurants-research.service (Type=oneshot). Fetches
# TAVILY_API_KEY from Vaultwarden, exports it, then execs the research tool -- the same
# fetch-then-exec pattern hermes-websearch-wrapper.sh already uses for the same vault item,
# since this tool also runs a Tavily web search. No BUZZ_TOKEN/MEMORY_TOKEN fetch here: unlike
# hermes-websearch.py, this tool is a one-shot DB-writer, not a Buzz subscriber, and never talks
# to hermes-memory.
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"
VAULT_GET="$REPO_DIR/tools/vault-get-secret.sh"

export TAVILY_API_KEY
TAVILY_API_KEY="$("$VAULT_GET" TAVILY_API_KEY password)"

exec /usr/bin/python3 "$REPO_DIR/tools/hermes-restaurants-research.py"
