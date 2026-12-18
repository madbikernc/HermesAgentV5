#!/usr/bin/env python3
# Version: 1.0.0
"""
hermes_nextdns_common.py — Shared NextDNS API v1 client helpers for
hermes-nextdns-report.py. Same vault-backed-credential pattern as
hermes_pfsense_common.py/hermes_canary_common.py, minus certificate
pinning: NextDNS's API is a public HTTPS endpoint with a real CA-signed
certificate (ZeroSSL), not a self-signed LAN box, so default TLS
verification is the right (and simpler) answer here — no TOFU pin needed.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO_DIR = os.environ.get("HERMES_REPO_DIR", str(Path.home() / "HermesAgentV5"))
VAULT_SCRIPT = f"{REPO_DIR}/tools/vault-get-secret.sh"
VAULT_ITEM = "Hermes NextDNS"

BASE_URL = "https://api.nextdns.io"


def vault_get(field):
    # Retry once: a stale local `bw` cache on a node that didn't just touch this
    # item is a known, real, transient cause of a spurious empty result — same
    # reasoning hermes_pfsense_common.vault_get() documents.
    for _ in range(2):
        try:
            result = subprocess.run(
                [VAULT_SCRIPT, VAULT_ITEM, field], capture_output=True, text=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            continue
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    return ""


def get_api_key():
    return vault_get("api_key")


def get_profile_id():
    return vault_get("profile_id")


def api_get(path, api_key, profile_id, params=None, timeout=15):
    url = f"{BASE_URL}/profiles/{profile_id}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-Api-Key": api_key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
            errs = body.get("errors") or []
            msg = "; ".join(x.get("code", "?") for x in errs) or f"HTTP {e.code}"
            return None, msg
        except Exception:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, str(e)
