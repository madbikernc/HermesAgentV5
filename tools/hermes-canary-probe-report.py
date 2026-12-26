#!/usr/bin/env python3
# Version: 1.5.0
#
# 1.5.0 (2026-12-25) -- direct operator instruction: probes from 10.129.1.10 (PMWin11) and from
# pfSense's own DMZ-side/NAT-hairpin address, 192.168.1.215, should both be associated with
# "known probes" -- the latter was missing from hermes_canary_common.get_known_infra_ips()
# entirely (fixed there, 1.2.0; no code change needed in this file, since it already trusts
# whatever that function returns via the child script). Reworded this script's own print/help
# text to say "expected probes" plainly rather than "recognized fleet system(s)", matching the
# same language change in hermes-canary-report.py 1.8.0.
#
# 1.4.0 (2026-12-18) -- direct operator correction: fleet-recognized (Spark/HomeD13/PMWin11)
# honeypot probes should not be ignored, they should be reported as probes in the fleetops-ui
# Security tab's canary report. hermes-canary-report.py 1.6.0 now reports them separately instead
# of filtering them out before by_src ever reaches this script -- run_canary_report() picks up
# its new "fleet_probes" JSON key alongside by_src (now 3-tuple return). by_src itself is already
# external-only by construction once more (the child partitions it, not this script), so the
# `actionable = {ip: ... if ip not in infra_ips}` re-filter here was fully redundant and is
# removed -- by_src IS actionable now, for either --include-infra setting, since the child already
# applies that same flag identically. New "probed" status (hermes_security_reports_common.py
# 1.2.0) for the common daily case of zero external activity but real fleet-probe traffic --
# distinct from true "quiet" (nothing at all). fleet_probes counts are now carried into
# record_report()'s raw_json on every branch that has any (quiet-but-probed, probed-and-ok), read
# by the new render_canary_probes() in hermes-fleetops-ui.py 4.15.0.
#
# 1.3.0 (2026-12-18) -- --include-infra flag: includes Spark/HomeD13 fleet IPs as
# actionable investigation targets instead of filtering them out. Off by default.
# Intended for controlled end-to-end verification (confirm hermes-canary-verify.py
# probes were logged AND that the node-probe/security-scan investigation path fires).
# Never use on the scheduled daily timer -- routine fleet traffic is not an incident.
#
# 1.2.0 (2026-12-18) -- every run (quiet, error, or a full investigation) now records itself
# into hermes_security_reports_common's shared history store, read by the new Security tab in
# hermes-fleetops-ui.py -- same pattern hermes-pfsense-report.py's own 1.7.0 adds. There is no
# --dry-run flag on this script, so every real invocation records.
#
# 1.1.1 (2026-08-30) — HermesAgentV5 consolidation: REPO_DIR default repointed from
# HermesAgentV4 to HermesAgentV5 as part of consolidating the fleet's tools/skills/infra
# into the new HermesAgentV5 repo.
#
# 1.1.0 — two security-review fixes: vault_get() now catches
# subprocess.TimeoutExpired instead of crashing on a complete Vaultwarden
# outage; run_canary_report()'s own subprocess timeout raised 60s→240s to
# actually cover its child's worst-case runtime (~210s: a 30s SSH pull plus
# up to 180s for a reasoning-model call), also now caught gracefully instead
# of crashing.
"""
hermes-canary-probe-report.py — Canary event report + full investigation of
every non-fleet source IP (Phase 18, IMPLEMENTATION_PLAN.md §7).

For every unique source IP in the canary events since the last report
(excluding this fleet's own known/expected sources -- see hermes_canary_common.py):
  - Runs a full hermes-node-probe (DNS/reverse-DNS, MAC/vendor, exhaustive
    nmap OS + service scan)
  - Runs a full hermes-security-scan pass (whois, exhaustive nmap all-ports
    scan)
Both run synchronously so everything lands in one combined email — a full
port sweep can take 10-30 minutes per target, so this script is meant for a
scheduled/background run, not an interactive one.

Ported from v1 (HermesAgent/scripts/canary-probe-report.py). Only real
change: SMTP credentials moved to Vaultwarden, same as the other canary
scripts.

Usage:
  python3 hermes-canary-probe-report.py [--to recipient@domain]

Recommended timer (daily at 08:00): see hermes-canary-probe-report.timer.
"""

import argparse
import importlib.util
import json
import os
import smtplib
import subprocess
import sys
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_DIR = os.environ.get("HERMES_REPO_DIR", str(Path.home() / "HermesAgentV5"))
VAULT_SCRIPT = f"{REPO_DIR}/tools/vault-get-secret.sh"
sys.path.insert(0, str(SCRIPT_DIR))
import hermes_security_reports_common as security_reports  # noqa: E402

FROM_ADDR = "mercury@canislupisnc.net"
SMTP_HOST = "mail.hover.com"
SMTP_USER = "mercury@canislupisnc.net"
DEFAULT_TO = "notifications@canislupisnc.net"

JSON_START = "###EVENTS_JSON_START###"
JSON_END = "###EVENTS_JSON_END###"

# hermes-security-scan.py sends its own email in main() — import its reusable
# pieces directly instead of invoking the CLI, so this script controls the
# one combined email itself.
_spec = importlib.util.spec_from_file_location("hermes_security_scan", SCRIPT_DIR / "hermes-security-scan.py")
hermes_security_scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hermes_security_scan)


def vault_get(item, field):
    # timeout=60, not 30: vault-get-secret.sh 1.2.0 retries internally up to 3x on a real
    # transient bw/Vaultwarden failure; a 30s timeout could kill it mid-recovery.
    # Security-review fix: a *complete* outage (both this call and the internal
    # retries exhausting the full 60s) previously raised TimeoutExpired uncaught.
    try:
        result = subprocess.run(
            [VAULT_SCRIPT, item, field], capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def run_canary_report(include_infra: bool = False, since_hours: float | None = None) -> tuple[str, dict, dict]:
    """Run hermes-canary-report.py; return (human-readable text, {ip: [event dicts]} external,
    {ip: [event dicts]} fleet-probe). by_src is already external-only (the child partitions it
    now, see its own 1.6.0) for either include_infra setting, since that flag is passed through
    identically -- no re-filtering needed on this side."""
    # timeout=240, not 60: the child's own worst case is ~210s (pull_logs()'s
    # timeout=30 SSH pull + ask_llm()'s timeout=180 reasoning-model call), so a
    # 60s parent timeout would kill a legitimately slow-but-healthy run mid-way
    # -- found in a security review alongside the matching uncaught-TimeoutExpired
    # bug this same fix also closes.
    cmd = ["python3", str(SCRIPT_DIR / "hermes-canary-report.py")]
    if include_infra:
        cmd.append("--include-infra")
    if since_hours is not None:
        cmd.extend(["--since-hours", str(since_hours)])
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        return "[hermes-canary-report error]\ntimed out after 240s", {}, {}
    stdout = result.stdout
    if result.returncode != 0 and not stdout:
        return f"[hermes-canary-report error]\n{result.stderr.strip()}", {}, {}

    if JSON_START in stdout and JSON_END in stdout:
        human = stdout.split(JSON_START)[0].strip()
        raw_json = stdout.split(JSON_START, 1)[1].split(JSON_END)[0].strip()
        try:
            data = json.loads(raw_json)
            return human, data.get("by_src", {}), data.get("fleet_probes", {})
        except json.JSONDecodeError:
            return human, {}, {}
    return stdout.strip(), {}, {}


def format_connections(events: list) -> str:
    """Human-readable per-IP connection detail: service/port/timestamps."""
    from collections import defaultdict
    groups = defaultdict(list)
    for e in events:
        groups[(e["port"], e["service"], e["type"])].append(e["time"])
    lines = []
    for (port, service, etype), times in sorted(groups.items(), key=lambda x: -len(x[1])):
        shown = [t.split(".")[0] for t in times[:20]]
        more = f" (+{len(times) - 20} more)" if len(times) > 20 else ""
        lines.append(f"  {service}/{port} ({etype}): {len(times)}x at "
                     f"{', '.join(shown)} UTC{more}")
    return "\n".join(lines)


def run_node_probe(ip: str) -> str:
    """Full node-probe: DNS/reverse-DNS, MAC/vendor, exhaustive nmap OS+service scan."""
    result = subprocess.run(
        ["python3", str(SCRIPT_DIR / "hermes-node-probe.py"), ip],
        capture_output=True, text=True, timeout=1900,
    )
    out = result.stdout.strip()
    err = result.stderr.strip()
    return out or err or "(no output)"


def run_security_scan(ip: str, event_desc: str) -> str:
    """Full security-scan: whois + exhaustive nmap all-ports scan. Returns
    formatted text; does not send its own email (see hermes_security_scan import)."""
    whois_text = hermes_security_scan.whois_lookup(ip)
    nmap_text, _ = hermes_security_scan.run_nmap(ip, xml_path="/dev/null")
    return (
        f"Event: {event_desc}\n\n"
        f"{'=' * 55}\nWHOIS / OWNERSHIP\n{'=' * 55}\n{whois_text}\n\n"
        f"{'=' * 55}\nNMAP (all 65535 ports, service detection)\n{'=' * 55}\n{nmap_text}"
    )


def send_email(to: str, subject: str, body: str) -> None:
    msg = MIMEMultipart()
    msg["From"]    = FROM_ADDR
    msg["To"]      = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))
    try:
        password = vault_get("email-sintra", "password")
        with smtplib.SMTP(SMTP_HOST, 587, timeout=30) as s:
            s.starttls()
            s.login(SMTP_USER, password)
            s.sendmail(FROM_ADDR, [to], msg.as_string())
    except Exception as e:
        print(f"Email failed: {e}", file=sys.stderr)


def divider(title: str = "", width: int = 62) -> str:
    if title:
        pad = width - len(title) - 4
        return f"{'─' * 2} {title} {'─' * max(pad, 2)}"
    return "─" * width


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--to", default=DEFAULT_TO, help="Report recipient email")
    parser.add_argument("--include-infra", action="store_true",
                        help="Include Spark/HomeD13/PMWin11/pfSense-NAT fleet IPs as investigation targets (controlled verification only; never on the daily timer)")
    parser.add_argument("--since-hours", type=float, default=None,
                        help="Override canary-report lookback window (hours); ad-hoc use only, does not advance canary-report state")
    parser.add_argument("--no-email", action="store_true", help="Print/report locally; do not send email")
    args = parser.parse_args()

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    run_started = datetime.now(timezone.utc)
    report_date = run_started.strftime("%Y-%m-%d")
    print(f"[hermes-canary-probe-report] {now}")

    print("[1/3] Running canary-report...")
    canary_output, by_src, fleet_probes = run_canary_report(include_infra=args.include_infra, since_hours=args.since_hours)
    is_error = canary_output.startswith("[hermes-canary-report error]")
    probe_raw_json = json.dumps({"fleet_probes": fleet_probes}) if fleet_probes else ""

    if not by_src and not fleet_probes:
        print("[hermes-canary-probe-report] No events — exiting silently.")
        security_reports.record_report(
            source="canary", report_date=report_date,
            status="error" if is_error else "quiet",
            generated_at=run_started.isoformat(), summary_text=canary_output)
        return

    # by_src is already external-only (or, with --include-infra, the child's own fully-merged
    # set) -- hermes-canary-report.py partitions it now (1.6.0), so no re-filtering is needed here.
    actionable = by_src
    if args.include_infra:
        print(f"      Found {len(by_src)} source IP(s); --include-infra set, treating all "
              f"(including fleet IPs) as actionable.")
    else:
        print(f"      Found {len(by_src)} external source IP(s); {len(fleet_probes)} known/"
              f"expected system(s) reported separately below as expected probes, not actionable.")

    if not actionable:
        if fleet_probes:
            print("[hermes-canary-probe-report] No external activity -- only expected probes "
                  "from recognized systems this period -- exiting silently.")
            security_reports.record_report(
                source="canary", report_date=report_date, status="probed",
                generated_at=run_started.isoformat(), summary_text=canary_output,
                raw_json=probe_raw_json)
        else:
            print("[hermes-canary-probe-report] All source IPs belong to known/expected fleet "
                  "systems (Spark/HomeD13/PMWin11/pfSense-NAT) -- exiting silently.")
            security_reports.record_report(
                source="canary", report_date=report_date, status="quiet",
                generated_at=run_started.isoformat(), summary_text=canary_output)
        return

    print(f"[2/3] Investigating {len(actionable)} source IP(s) (node-probe + security-scan, "
          f"this can take a while)...")
    ip_sections: list[str] = []
    for ip, events in actionable.items():
        print(f"      {ip}: {len(events)} connection attempt(s)")
        event_desc = f"OpenCanary honeypot hits at {now} ({len(events)} attempt(s))"

        print(f"        node-probe {ip}...")
        probe_out = run_node_probe(ip)

        print(f"        security-scan {ip}...")
        scan_out = run_security_scan(ip, event_desc)

        ip_sections.append(
            f"{divider(f'SOURCE IP — {ip}')}\n\n"
            f"Connections:\n{format_connections(events)}\n\n"
            f"{divider('NODE PROBE')}\n{probe_out}\n\n"
            f"{divider('SECURITY SCAN')}\n{scan_out}\n"
        )

    print("[3/3] Sending combined report email...")

    lines = [
        "Canary + Full Investigation Report",
        f"Generated : {now}",
        f"Spark     : home-spark",
        "",
        divider("CANARY EVENTS"),
        "",
        canary_output,
        "",
        divider("INVESTIGATED SOURCE IPs (external only)"),
        "",
    ]
    lines += ip_sections

    body    = "\n".join(lines)
    subject = f"Canary Alert — {len(actionable)} source IP(s) investigated — {now}"

    if args.no_email:
        print("[hermes-canary-probe-report] --no-email set; skipping email send (report printed above).")
    else:
        send_email(args.to, subject, body)
        print(f"[+] Report sent to {args.to}")

    security_reports.record_report(
        source="canary", report_date=report_date, status="ok",
        generated_at=run_started.isoformat(), summary_text=body,
        raw_json=probe_raw_json)


if __name__ == "__main__":
    main()
