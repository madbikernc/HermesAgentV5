#!/usr/bin/env bash
# Version: 1.0.0 (2026-12-21/22 -- new tool, formalizing infra/vaultwarden/README.md step 5 after a
# real bug surfaced sealing Spark0's own machine account: that step's documented `sudo chmod 600
# .../vaultwarden-<node>-*` / `sudo chown root:root .../vaultwarden-<node>-*` glob is expanded by the
# calling user's OWN unprivileged shell before sudo ever runs. When /etc/credstore.encrypted ends up
# 700 root:root (as it did for Spark0, and as homed13's already-sealed creds from 2026-07-31 turned
# out to have been the whole time -- found and fixed live in the same pass), the unprivileged shell
# can't read into the directory to expand the glob, sudo gets the literal unexpanded string, chmod
# errors "No such file or directory", and -- since the README's own code block has no `set -e` to
# stop it there -- a hand-run copy of those lines just silently no-ops past a real failure. This
# script chmods/chowns each file by its exact known path instead of a glob, so it can never depend on
# whether the directory happens to be readable to the unprivileged caller. spark1/spark2's own sealed
# creds happened to come out 600 already (umask luck, not something this bug's absence proves), so
# this was never guaranteed to work by accident -- fixing the one Spark0 hit doesn't mean the next
# node won't.)
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: seal-vault-creds.sh <node>

  <node>  Short node name this machine account is registered under in Vaultwarden
          (e.g. spark0, homed13) -- matches infra/vaultwarden/README.md step 5's <node>.

Run this ON the consuming node itself, never on the Vaultwarden host. Prompts for the
client_id/client_secret (from that node's machine account: web vault -> Settings ->
Security -> Keys -> View API Key) and its master password, seals all three with
systemd-creds (TPM-backed if this node has a TPM, host-key sealed otherwise), fixes
permissions by exact path (not a glob), then verifies the whole pipeline with a real
`bw login`/`unlock` before reporting success.
EOF
  exit 1
}

[[ $# -eq 1 ]] || usage
NODE=$1

quote() {
  # Wrap $1 in real single quotes, escaping any embedded single quotes the standard way --
  # the only safe way to protect special characters through the later `eval` in
  # tools/vault-get-secret.sh (LESSONS_LEARNED.md).
  printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

echo "=== Vaultwarden machine-account credentials for node: $NODE ==="
echo "(Create the machine account first at the real Vaultwarden LAN address if you haven't yet --"
echo " register it, log in once, then Settings -> Security -> Keys -> View API Key.)"
echo

read -rp "client_id: " CLIENT_ID
read -rsp "client_secret (hidden): " CLIENT_SECRET
echo
read -rsp "master password (hidden): " MASTER_PW
echo

sudo mkdir -p /etc/credstore.encrypted

APIKEY_PATH="/etc/credstore.encrypted/vaultwarden-${NODE}-apikey"
MASTERPW_PATH="/etc/credstore.encrypted/vaultwarden-${NODE}-masterpw"

{
  echo "BW_CLIENTID=$(quote "$CLIENT_ID")"
  echo "BW_CLIENTSECRET=$(quote "$CLIENT_SECRET")"
} | sudo systemd-creds encrypt --name="vaultwarden-${NODE}-apikey" - "$APIKEY_PATH"
sudo chmod 600 "$APIKEY_PATH"
sudo chown root:root "$APIKEY_PATH"

printf 'BW_PASSWORD=%s\n' "$(quote "$MASTER_PW")" | \
  sudo systemd-creds encrypt --name="vaultwarden-${NODE}-masterpw" - "$MASTERPW_PATH"
sudo chmod 600 "$MASTERPW_PATH"
sudo chown root:root "$MASTERPW_PATH"

unset CLIENT_ID CLIENT_SECRET MASTER_PW

echo
echo "Sealed, permissions fixed by exact path. Verifying the pipeline now (will call out to the"
echo "real Vaultwarden server) ..."
NODE_EXTRA_CA_CERTS=/etc/hermes/vw-lan.crt bash -c "
  set -a
  eval \"\$(sudo systemd-creds decrypt '$APIKEY_PATH' -)\"
  eval \"\$(sudo systemd-creds decrypt '$MASTERPW_PATH' -)\"
  set +a
  bw login --apikey
  bw unlock --passwordenv BW_PASSWORD
  bw lock
"
echo "If the above printed a real unlocked session (not an error) before the final lock, sealing succeeded."
