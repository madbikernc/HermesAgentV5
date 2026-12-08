#!/usr/bin/env bash
# Version: 1.0.2
#
# 1.0.2 (2026-12-07) — Removed the GUARD_TOKEN fetch: dead weight found live while bringing this
# service up for HermesAgentV6 Migration_Plan.md Wave 4. hermes-retrieve.py itself stopped
# reading GUARD_TOKEN when HermesGuard's Layer 2 integration was stripped (2026-12-06), and the
# guard-token Vaultwarden item was permanently deleted in that same decommission (CLAUDE.md
# 1.6.0/1.7.0) — this wrapper's own best-effort fetch was one of several callers that sweep
# missed (hermes-dispatch-wrapper.sh was the first found, same fix, same reasoning).
#
# 1.0.1 (2026-08-30) — real bug found on this agent's very first live run: exec'd
# /usr/bin/python3, which has no sqlite_vec, so the very first claimed task failed with "No
# module named 'sqlite_vec'". Fixed to exec the RAG venv's interpreter, same one every other
# rag-* systemd unit already uses.
#
# systemd ExecStart for hermes-retrieve.service. Fetches BUZZ_TOKEN and MEMORY_TOKEN from
# Vaultwarden, exports them, then `exec`s the retrieval agent — same fetch-then-exec pattern
# every other Buzz-subscriber service in this fleet already uses.
#
# Runs under the RAG venv, not the system interpreter — hermes_rag_common.py needs sqlite_vec,
# which only exists there (same interpreter hermes-rag-ingest-docs.service and every other
# rag-* unit already uses). Real bug found on this agent's very first live run: it started fine
# under /usr/bin/python3, then failed its first real claim with "No module named 'sqlite_vec'".
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"
VAULT_GET="$REPO_DIR/tools/vault-get-secret.sh"

export BUZZ_TOKEN
BUZZ_TOKEN="$("$VAULT_GET" buzz-token password)"

export MEMORY_TOKEN
MEMORY_TOKEN="$("$VAULT_GET" memory-token password)"

exec /opt/hermes/venvs/rag/bin/python3 "$REPO_DIR/tools/hermes-retrieve.py"
