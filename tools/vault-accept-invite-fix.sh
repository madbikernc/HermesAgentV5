#!/usr/bin/env bash
# Version: 1.0.0 (2026-12-21 — new tool, direct operator request after this exact bug recurred for
# Spark0's onboarding (CLAUDE.md 2026-12-21 entries). Works around a known, recurring Vaultwarden/
# Bitwarden web-vault CLIENT bug, not a server-side problem: the web UI's own JavaScript sometimes
# fails to parse the hash-fragment accept-organization URL from an invite email, producing "Unable
# to accept invitation" / "Unable to accept invite. Please send a new one" against a fresh, valid
# invite. First diagnosed in HermesAgentRedo/LESSONS_LEARNED.md (Vaultwarden/Bitwarden section):
# replaying the underlying API call directly -- POST /api/organizations/{org_id}/users/{member_id}/
# accept with the invite's own JWT as the body, authenticated as the INVITED account's own live
# session -- succeeds immediately every time this has been seen, because the server, the JWT, and
# the database were never actually the problem. Recurred 2026-07-31 (HomeD13 render-worker account)
# and 2026-12-21 (Spark0, HermesAgentV5/V7) before this script existed; both times fixed by hand with
# a one-off curl command built from scratch. This script automates that exact command.)

set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: vault-accept-invite-fix.sh <vaultwarden-base-url> <invite-link> <bearer-token>

  <vaultwarden-base-url>  e.g. https://10.129.1.167:8222 -- the real address to send the API call
                          to. Use the LAN IP you already reach the server on, not necessarily the
                          instance's own configured DOMAIN (that may be a Tailscale/public hostname
                          this node can't route to directly).

  <invite-link>           The FULL "Click here to join" URL from the invite email, pasted whole.
                          organizationId, organizationUserId and the invite token are all parsed
                          out of it automatically -- don't extract them by hand.

  <bearer-token>          The INVITED account's own live web-vault session token, not the master
                          password and not an API key. Get it from the browser: log into the web
                          vault as the invited account, open DevTools -> Network tab -> filter to
                          Fetch/XHR -> reload -> click any /api/... request -> Headers -> copy the
                          value after "Authorization: Bearer ". A leading "Bearer " prefix on what
                          you paste here is fine either way, it gets stripped.

On success (HTTP 200): the invite is accepted server-side. Go confirm the member on the org's
People page next -- accept and confirm are still two separate steps.

On anything other than 200: this is probably a REAL server-side rejection (expired token, wrong
account, org policy), not the client bug this script works around. Don't assume this script fixes
every "unable to accept" case -- it only fixes the specific one described above.
EOF
  exit 1
}

[[ $# -eq 3 ]] || usage

BASE_URL=$1
INVITE_LINK=$2
BEARER=${3#Bearer }
BEARER=${BEARER# }

if [[ "$INVITE_LINK" != *'?'* ]]; then
  echo "Could not find a '?' in the invite link -- is this the full URL from the email?" >&2
  exit 1
fi

QS=${INVITE_LINK#*\?}

get_param() {
  local name=$1
  printf '%s' "&${QS}&" | grep -oP "(?<=[&?]${name}=)[^&]*" | head -n1
}

ORG_ID=$(get_param "organizationId")
MEMBER_ID=$(get_param "organizationUserId")
TOKEN=$(get_param "token")

if [[ -z "$ORG_ID" || -z "$MEMBER_ID" || -z "$TOKEN" ]]; then
  echo "Could not parse organizationId / organizationUserId / token out of the invite link." >&2
  echo "Make sure you pasted the FULL link, including everything after '?' and up to the end." >&2
  exit 1
fi

echo "org_id:    $ORG_ID"
echo "member_id: $MEMBER_ID"
echo "Replaying accept call against: $BASE_URL"

RESPONSE=$(curl -sk -w '\nHTTP_STATUS:%{http_code}' -X POST \
  "${BASE_URL%/}/api/organizations/${ORG_ID}/users/${MEMBER_ID}/accept" \
  -H "Authorization: Bearer ${BEARER}" \
  -H 'Content-Type: application/json' \
  -d "{\"token\": \"${TOKEN}\"}")

BODY=${RESPONSE%HTTP_STATUS:*}
STATUS=${RESPONSE##*HTTP_STATUS:}

echo "HTTP status: $STATUS"
[[ -n "$BODY" ]] && echo "Response body: $BODY"

if [[ "$STATUS" == "200" ]]; then
  echo "Accepted successfully. Now go Confirm this member on the org's People page."
  exit 0
else
  echo "Did not get a 200 -- this may be a real server-side rejection, not the known client bug." >&2
  exit 1
fi
