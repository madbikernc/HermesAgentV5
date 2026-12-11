#!/usr/bin/env python3
# Version: 1.0.1
#
# 1.0.1 (2026-12-10) — correction, direct operator statement: "the merrill lynch accoutns are
# benefits". INSTITUTIONS["merrill-lynch"] guessed plain "Merrill" (ins_115610) over
# "Merrill Lynch - Benefits" (ins_116278) on naming convention alone (a bare name read as the
# personal brokerage, "- Benefits" read as a workplace 401(k) portal) -- wrong for this operator's
# actual accounts, which really are held through the Benefits-branded login. Retargeted to
# ins_116278; its own product list already includes both transactions and investments, so no
# other change was needed. "Ascensus - Merrill Lynch" (ins_118645) remains the one to avoid.
#
# 1.0.0 (2026-12-09) — initial version. The one-time, interactive Plaid Link consent script
# FINANCE_TRACKER_DESIGN.md §12/§14 (S47b) specifies: Plaid Link is a hosted JS widget that must
# render in a real browser (§2a's own `[RISK]`, confirmed) -- no backend-only substitute exists
# the way Intuit's OAuth redirect catch does. Run by hand once per institution (up to §2a's six),
# and again whenever an Item's own consent lapses.
#
# Mechanics: mints a real link_token via Plaid's own production /link/token/create (client_id/
# secret read from the `plaid-api` Vaultwarden item, confirmed live this same session, never
# echoed to output), serves one self-contained HTML page over plain HTTP on the tailnet
# (Tailscale's own WireGuard tunnel already encrypts the hop; this fleet's hermes-fleetops-ui and
# Grafana both already rely on plain-HTTP-over-tailnet for less sensitive pages, so this follows an
# existing precedent rather than inventing a new one for a short-lived, hand-run tool) embedding
# Plaid's own hosted Link JS SDK, and waits for Link's `onSuccess` callback to POST the resulting
# public_token back to a local /callback route. That gets exchanged for a durable access_token +
# item_id via /item/public_token/exchange, written to a new `plaid-item-<slug>` Vaultwarden item
# (which must already exist -- vault-set-secret.sh only ever sets a field on an existing item, the
# same convention every other vendor secret in this project already follows) and recorded (item_id/
# institution/vault item name only, never the token) in finance.db's new `plaid_items` table via
# hermes_finance_common.record_plaid_item() (1.2.0).
#
# Institution selection is NOT passed to Plaid: Link's own hosted search screen is what the
# operator uses to pick their real institution, deliberately -- passing an institution_id to
# pre-select was considered and dropped, since Plaid's standard /link/token/create API (confirmed
# live against the fields it actually accepts) has no documented parameter for it, and guessing at
# an undocumented one risks a confusing failure during a real linking session instead of a clean
# one at build time. INSTITUTIONS below exists only to carry the right `products` list and a
# precise on-screen hint -- critical for Merrill specifically, where Plaid's own directory lists
# three similarly-named institutions (`ins_116278 "Merrill Lynch - Benefits"`, confirmed by the
# operator 2026-12-10 to be where their real Merrill accounts actually live; `ins_115610 "Merrill"`,
# a plain-named institution that looked like the obvious pick but is NOT this operator's account;
# `ins_118645 "Ascensus - Merrill Lynch"`, a separate retirement-plan administrator) and picking the
# wrong one would link the wrong account, not fail loudly.
#
# Only one institution is linked per run, by design: the public_token Link's onSuccess callback
# hands back is single-use, and this script shuts its own server down the moment one exchange
# either succeeds or fails, rather than trying to serve a second Link session from the same
# process. Run it again with a different --plaid-link value for the next institution.

import argparse
import datetime
import http.server
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import hermes_finance_common as finance_common  # noqa: E402

VAULT_GET = str(TOOLS_DIR / "vault-get-secret.sh")
VAULT_SET = str(TOOLS_DIR / "vault-set-secret.sh")
PLAID_BASE = "https://production.plaid.com"

# Confirmed live 2026-12-09 against the operator's own real Plaid account
# (FINANCE_TRACKER_DESIGN.md §2a/§2d) -- Wells Fargo and Truliant FCU are plain bank accounts
# (Transactions only); Fidelity and Merrill are brokerages (Transactions + Investments).
INSTITUTIONS = {
    "wells-fargo": {
        "label": "Wells Fargo",
        "hint": "search for and select \"Wells Fargo\"",
        "products": ["transactions"],
    },
    "truliant-fcu": {
        "label": "Truliant Federal Credit Union",
        "hint": "search for and select \"Truliant Federal Credit Union\"",
        "products": ["transactions"],
    },
    "fidelity": {
        "label": "Fidelity",
        "hint": "search for and select \"Fidelity\" (ins_12)",
        "products": ["transactions", "investments"],
    },
    "merrill-lynch": {
        "label": "Merrill Lynch - Benefits",
        "hint": ("search for \"Merrill\" and select \"Merrill Lynch - Benefits\" (ins_116278) -- "
                 "direct operator confirmation 2026-12-09: the operator's real Merrill accounts "
                 "ARE held through this Benefits-branded login, not the plain \"Merrill\" "
                 "(ins_115610) result guessed at first. NOT \"Ascensus - Merrill Lynch\""),
        "products": ["transactions", "investments"],
    },
}

PAGE_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Hermes Finance -- Link {label}</title></head>
<body style="font-family:sans-serif;max-width:640px;margin:48px auto;">
<h2>Linking: {label_escaped}</h2>
<p><b>{hint_escaped}</b></p>
<p id="status">Opening Plaid Link...</p>
<script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
<script>
var handler = Plaid.create({{
  token: {link_token_json},
  onSuccess: function(public_token, metadata) {{
    document.getElementById('status').innerText = 'Success -- finishing setup...';
    fetch('/callback', {{method: 'POST', headers: {{'Content-Type':'application/json'}},
                         body: JSON.stringify({{public_token: public_token}})}})
      .then(function(r) {{ return r.text(); }})
      .then(function(t) {{ document.getElementById('status').innerText = t; }})
      .catch(function(e) {{ document.getElementById('status').innerText = 'Error posting back: ' + e; }});
  }},
  onExit: function(err, metadata) {{
    document.getElementById('status').innerText = err
      ? ('Exited with error: ' + JSON.stringify(err))
      : 'Exited without linking. Close this tab and re-run the script to try again.';
  }}
}});
handler.open();
</script>
</body></html>"""


def _html_escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def vault_get(item, field):
    out = subprocess.run([VAULT_GET, item, field], capture_output=True, text=True)
    value = out.stdout.strip()
    if out.returncode != 0 or not value:
        raise RuntimeError(f"could not read {field!r} from vault item {item!r}: "
                            f"{out.stderr.strip() or 'empty result'}")
    return value


def vault_set(item, field, value):
    out = subprocess.run([VAULT_SET, item, field], input=value, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"could not write {field!r} to vault item {item!r} "
                            f"(does the item exist yet? vault-set-secret.sh only sets fields on an "
                            f"item that's already been created): {out.stderr.strip()}")


def plaid_post(path, payload):
    """client_id/secret are read fresh from vault on every call and merged in here -- never
    logged, never part of any exception message below."""
    body = dict(payload)
    body["client_id"] = vault_get("plaid-api", "username")
    body["secret"] = vault_get("plaid-api", "password")
    req = urllib.request.Request(
        PLAID_BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8"))


def create_link_token(products):
    resp = plaid_post("/link/token/create", {
        "client_name": "Hermes Finance Tracker",
        "language": "en",
        "country_codes": ["US"],
        "user": {"client_user_id": "hermes-operator-1"},
        "products": products,
    })
    if "error_code" in resp:
        raise RuntimeError(f"link/token/create failed: {resp['error_code']} - "
                            f"{resp.get('error_message')}")
    return resp["link_token"]


def exchange_public_token(public_token):
    resp = plaid_post("/item/public_token/exchange", {"public_token": public_token})
    if "error_code" in resp:
        raise RuntimeError(f"item/public_token/exchange failed: {resp['error_code']} - "
                            f"{resp.get('error_message')}")
    return resp["access_token"], resp["item_id"]


def tailnet_ip():
    out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True)
    ip = out.stdout.strip()
    return ip if out.returncode == 0 and ip else None


class LinkHandler(http.server.BaseHTTPRequestHandler):
    link_token = None
    label = None
    hint = None
    slug = None
    result = None

    def log_message(self, fmt, *args):
        pass  # keep the terminal to this script's own print()s; nothing here is secret either way

    def _send(self, status, content_type, body_bytes):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):
        if self.path != "/":
            self._send(404, "text/plain; charset=utf-8", b"not found")
            return
        html = PAGE_TEMPLATE.format(
            label=self.label, label_escaped=_html_escape(self.label),
            hint_escaped=_html_escape(self.hint),
            link_token_json=json.dumps(self.link_token),
        )
        self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))

    def do_POST(self):
        if self.path != "/callback":
            self._send(404, "text/plain; charset=utf-8", b"not found")
            return
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        public_token = data["public_token"]
        slug = LinkHandler.slug
        try:
            access_token, item_id = exchange_public_token(public_token)
            vault_item = f"plaid-item-{slug}"
            vault_set(vault_item, "access_token", access_token)
            vault_set(vault_item, "item_id", item_id)
            finance_common.record_plaid_item(item_id, slug, LinkHandler.label, vault_item)
            msg = (f"Linked {LinkHandler.label} and saved to Vaultwarden item '{vault_item}'. "
                   f"You can close this tab.")
            LinkHandler.result = {"ok": True, "item_id": item_id}
        except Exception as e:
            vault_item = f"plaid-item-{slug}"
            msg = (f"Exchange/save failed: {e}\n\n"
                   f"If this says vault item '{vault_item}' doesn't exist: create an empty item "
                   f"named exactly that in Vaultwarden first, then re-run "
                   f"'--plaid-link {slug}' -- the public_token from this run is single-use and "
                   f"already consumed, so this run itself can't be retried.")
            LinkHandler.result = {"ok": False, "error": str(e)}
        self._send(200, "text/plain; charset=utf-8", msg.encode("utf-8"))
        threading.Thread(target=self.server.shutdown).start()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plaid-link", choices=sorted(INSTITUTIONS), required=True,
                         help="Which institution to link via a real Plaid Link session.")
    parser.add_argument("--port", type=int, default=8781)
    parser.add_argument("--bind", default="0.0.0.0")
    args = parser.parse_args()

    slug = args.plaid_link
    info = INSTITUTIONS[slug]

    print(f"Minting a Plaid link_token for {info['label']} (products={info['products']})...")
    link_token = create_link_token(info["products"])
    print(f"Got link_token, expires in a few hours.")

    LinkHandler.link_token = link_token
    LinkHandler.label = info["label"]
    LinkHandler.hint = info["hint"]
    LinkHandler.slug = slug

    ip = tailnet_ip() or "<this host's tailnet IP>"
    print(f"\nOpen this URL in your browser: http://{ip}:{args.port}/")
    print(f"IMPORTANT, inside Plaid Link: {info['hint']}")
    print("\nWaiting for you to complete Link in your browser (Ctrl+C to abort)...")

    server = http.server.HTTPServer((args.bind, args.port), LinkHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAborted -- no changes saved.")
        sys.exit(1)

    if LinkHandler.result and LinkHandler.result.get("ok"):
        print(f"Done. item_id={LinkHandler.result['item_id']}")
    else:
        print(f"Failed: {LinkHandler.result.get('error') if LinkHandler.result else 'unknown'}")
        sys.exit(1)


if __name__ == "__main__":
    main()
