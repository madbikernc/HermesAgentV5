#!/usr/bin/env bash
# Version: 1.0.0
#
# systemd ExecStart for hermes-dispatcher-spark0.service. Fetches the broker token from
# Vaultwarden and execs dispatcher.py, so the token never touches disk and is never an
# Environment= literal in the unit file -- same pattern tools/hermes-model-wake-worker-wrapper.sh
# already uses. Needed as of dispatcher.py 1.4.0, when `author` became on-demand and this process
# started submitting `wake` jobs to the broker.
set -euo pipefail

REPO_DIR="${HERMES_REPO_DIR:-$HOME/HermesAgentV5}"

export BROKER_TOKEN
BROKER_TOKEN="$("$REPO_DIR/tools/vault-get-secret.sh" broker-token password)"

exec /opt/hermes-dispatch/venv/bin/python3 /opt/hermes-dispatch/dispatcher.py
