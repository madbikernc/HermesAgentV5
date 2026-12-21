#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-18) — Direct operator clarification of this script's actual goal ("trigger at
# least one incident per sensor, preferably per interface, not to generate a report"): fixed three
# real bugs found evaluating the branch against that goal. (1) udp_probe()'s "sent-no-reply" status
# (a bare, unacknowledged sendto()) no longer counts toward a gating interface's reachability on
# its own — it proved nothing; only a real response or a "closed" ICMP rejection does. The UDP
# packet itself is still always sent (that's what triggers the sensor), this only changes what
# render_report() trusts as confirmation. (2) An invalid --iface override (bad IP syntax) no longer
# silently disables SSH-discovery/static fallback for that interface for the whole run — it now
# warns and falls through, same as having given no override at all. (3) record()'s dead
# hermes_security_reports_common import/hook (never actually called record_report()) removed,
# along with the now-unused REPO_DIR/REPORTS_DB_HELPER constants it was the only reader of —
# replaced with a plain comment explaining this is deliberate: this probe's job is to cause
# incidents, not to report on itself, and sharing hermes-canary-probe-report.py's "canary" source
# row would risk an ad-hoc verify run overwriting that day's real investigation.
#
# 1.1.0 (2026-12-18) — Direct operator report of the live canary interface IPs: STATIC_INTERFACE_IPS
# populated with the real known per-interface addresses (previously empty for all but Home LAN).
#
# 1.0.0 (2026-12-18) — Initial version.
"""
hermes-canary-verify.py — Daily verification probe of the OpenCanary honeypot.

Intentionally connects to every published honeypot TCP/UDP service on every
known canary interface, once per run. The goal is to trigger at least one real
canary log event per sensor, per interface (to whatever this machine can
actually reach) — not to produce a report of its own. hermes-canary-probe-report.py's
own independent daily run is what picks up and reports on whatever incidents
this generates.

Some interfaces/ports are expected to be unreachable by design (e.g. VPN-only
or intentionally-disabled segments, management port blocked off-LAN); those are
reported but do not fail the run unless a gating interface has zero reachable
honeypot services at all.

Designed to run from PMWin11 (or the Spark). Uses live interface discovery via
SSH when available; falls back to configured/static targets when SSH discovery
is unavailable so the probe still runs from machines without the canary key.

Usage:
  python hermes-canary-verify.py            # probe + print report
  python hermes-canary-verify.py --dry-run  # show targets only, no connections
  python hermes-canary-verify.py --iface Home LAN=10.129.1.75 --iface DMZ/StrangerDanger=192.168.1.x
"""

import argparse
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

CANARY_HOST = os.environ.get("CANARY_MGMT_HOST", "10.129.1.75")  # LAN mgmt IP for SSH discovery
CANARY_PORT = int(os.environ.get("CANARY_MGMT_PORT", "2222"))
CANARY_USER = os.environ.get("CANARY_MGMT_USER", "root")
CANARY_KEY_ENV = os.environ.get("CANARY_SSH_KEY", "")
CANARY_KEY = Path(CANARY_KEY_ENV) if CANARY_KEY_ENV else (Path.home() / ".ssh" / "canary")
# Default target IPs used when SSH interface discovery is unavailable (e.g. running from PMWin11
# without the canary SSH key). Override per-run with --iface Label=IP or env CANARY_*_IP.
# Defaults reflect the known canary interface IPs on home.int (2026-12-18).
STATIC_INTERFACE_IPS = {
    "Home LAN": os.environ.get("CANARY_HOME_LAN_IP", "10.129.1.75"),
    "Secure/VPN": os.environ.get("CANARY_VPN_IP", "192.168.132.49"),
    "IOT/IdiotProof": os.environ.get("CANARY_IOT_IP", "192.168.86.40"),
    "DMZ/StrangerDanger": os.environ.get("CANARY_DMZ_IP", "192.168.1.120"),
}

# Same canonical segments as hermes-canary-health.py. Gating means we expect the
# interface to exist and be reachable from the Spark's LAN vantage where routed.
KNOWN_SUBNETS = [
    ("Home LAN",           ipaddress.ip_network("10.129.1.0/24"),   True),
    ("Secure/VPN",         ipaddress.ip_network("192.168.132.0/24"), False),
    ("IOT/IdiotProof",     ipaddress.ip_network("192.168.86.0/24"),  False),
    ("DMZ/StrangerDanger", ipaddress.ip_network("192.168.1.0/24"),   True),
]

# Honeypot ports (must match hermes-canary-health.py / opencanary.conf).
HONEYPOT_TCP = [
    (21,    "FTP"),
    (22,    "SSH"),
    (23,    "Telnet"),
    (80,    "HTTP"),
    (139,   "SMB/NBT"),
    (443,   "HTTPS"),
    (445,   "SMB"),
    (1433,  "MSSQL"),
    (3306,  "MySQL"),
    (3389,  "RDP"),
    (5900,  "VNC"),
    (6379,  "Redis"),
    (9418,  "Git"),
    (25565, "Minecraft"),
]
HONEYPOT_UDP = [
    (161,  "SNMP"),
    (5060, "SIP"),
]

# Management port is intentionally excluded from the "intrusion" probe.
MGMT_PORT = 2222

SSH_BASE = [
    "ssh", "-p", str(CANARY_PORT), "-i", str(CANARY_KEY),
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=accept-new",
    f"{CANARY_USER}@{CANARY_HOST}",
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def remote(cmd: str, timeout: int = 20) -> tuple[int, str]:
    try:
        r = subprocess.run(SSH_BASE + [cmd], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "SSH timed out"
    except Exception as e:
        return 1, str(e)


def discover_interfaces(overrides: dict[str, str] | None = None) -> tuple[list[dict], str]:
    """Return (interfaces, source) keyed by KNOWN_SUBNETS.

    source is 'ssh' when live-discovered from the canary; otherwise 'static'
    (configured/default targets). This allows the probe to run from PMWin11
    without the canary SSH key while still probing all known interface targets.
    """
    overrides = overrides or {}
    addrs: dict[str, tuple[str, int]] = {}
    source = "static"
    if CANARY_KEY.exists():
        code, out = remote("ip -4 -o addr show", timeout=15)
        if code == 0 and out:
            source = "ssh"
            for m in re.finditer(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", out, re.MULTILINE):
                addrs[m.group(1)] = (m.group(2), int(m.group(3)))
        else:
            source = f"static (ssh discovery unavailable: {out[:120]})"
    else:
        source = f"static (no ssh key at {CANARY_KEY})"

    interfaces = []
    for label, network, gating in KNOWN_SUBNETS:
        found = None
        override_ip = (overrides.get(label) or "").strip()
        if override_ip:
            try:
                ip_obj = ipaddress.ip_address(override_ip)
                found = {"label": label, "network": str(network), "gating": gating,
                         "ifname": None, "ip": override_ip,
                         "prefix": network.prefixlen if ip_obj in network else None,
                         "source": "override"}
            except ValueError:
                print(f"WARNING: --iface override for {label!r} is not a valid IP "
                      f"({override_ip!r}); falling back to discovery/static.", file=sys.stderr)
        if found is None:
            for ifname, (ip, prefix) in addrs.items():
                if ipaddress.ip_address(ip) in network:
                    found = {"label": label, "network": str(network), "gating": gating,
                             "ifname": ifname, "ip": ip, "prefix": prefix, "source": "ssh"}
                    break
        if found is None:
            static_ip = (STATIC_INTERFACE_IPS.get(label) or "").strip()
            if static_ip:
                try:
                    ip_obj = ipaddress.ip_address(static_ip)
                    found = {"label": label, "network": str(network), "gating": gating,
                             "ifname": None, "ip": static_ip,
                             "prefix": network.prefixlen if ip_obj in network else None,
                             "source": "static"}
                except ValueError:
                    found = {"label": label, "network": str(network), "gating": gating,
                             "ifname": None, "ip": None, "prefix": None, "source": "static-invalid"}
            else:
                found = {"label": label, "network": str(network), "gating": gating,
                         "ifname": None, "ip": None, "prefix": None, "source": "none"}
        interfaces.append(found)
    return interfaces, source


def tcp_probe(ip: str, port: int, timeout: float = 4.0) -> dict:
    """Connect to a TCP honeypot port and do a tiny interaction to ensure the
    service logs the event. Returns a result dict; never raises."""
    result = {"proto": "tcp", "port": port, "status": "error", "detail": ""}
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        result["status"] = "connected"
        # Best-effort tiny poke so services that log on data/banner exchange do so.
        try:
            s.settimeout(1.5)
            # Read banner if present (SSH/SMTP-like services), then send a harmless probe line.
            try:
                banner = s.recv(128)
                if banner:
                    result["detail"] = f"banner {len(banner)}B"
            except Exception:
                pass
            try:
                s.sendall(b"HEAD / HTTP/1.0\r\nHost: canary-verify\r\n\r\n")
            except Exception:
                pass
            try:
                data = s.recv(128)
                if data and not result["detail"]:
                    result["detail"] = f"recv {len(data)}B"
            except Exception:
                pass
        except Exception:
            pass
        return result
    except ConnectionRefusedError:
        result["status"] = "refused"
        return result
    except socket.timeout:
        result["status"] = "timeout"
        return result
    except OSError as e:
        result["status"] = "error"
        result["detail"] = str(e)[:120]
        return result
    finally:
        try:
            s.close()
        except Exception:
            pass


def udp_probe(ip: str, port: int, timeout: float = 2.0) -> dict:
    """Send a small UDP datagram to elicit a honeypot log entry."""
    result = {"proto": "udp", "port": port, "status": "sent", "detail": ""}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        payload = b"\x00\x01canary-verify"
        s.sendto(payload, (ip, port))
        try:
            data, _ = s.recvfrom(256)
            result["status"] = "responded"
            result["detail"] = f"recv {len(data)}B"
        except socket.timeout:
            # No ICMP unreachable / no response is common for UDP honeypots; packet was sent.
            result["status"] = "sent-no-reply"
        except ConnectionRefusedError:
            result["status"] = "closed"
        except OSError as e:
            result["status"] = "error"
            result["detail"] = str(e)[:120]
        return result
    except Exception as e:
        result["status"] = "error"
        result["detail"] = str(e)[:120]
        return result
    finally:
        try:
            s.close()
        except Exception:
            pass


def probe_interface(iface: dict, dry_run: bool = False) -> dict:
    ip = iface["ip"]
    out = {
        "label": iface["label"], "ip": ip, "ifname": iface["ifname"],
        "gating": iface["gating"], "skipped": False, "results": [],
        "tcp_attempted": 0, "tcp_connected": 0, "udp_attempted": 0, "udp_sent": 0,
        "udp_confirmed": 0,
    }
    if not ip:
        out["skipped"] = True
        out["skip_reason"] = "no IP discovered"
        return out

    for port, svc in HONEYPOT_TCP:
        out["tcp_attempted"] += 1
        if dry_run:
            out["results"].append({"proto": "tcp", "port": port, "service": svc, "status": "dry-run"})
            continue
        r = tcp_probe(ip, port)
        r["service"] = svc
        out["results"].append(r)
        if r["status"] == "connected":
            out["tcp_connected"] += 1

    for port, svc in HONEYPOT_UDP:
        out["udp_attempted"] += 1
        if dry_run:
            out["results"].append({"proto": "udp", "port": port, "service": svc, "status": "dry-run"})
            continue
        r = udp_probe(ip, port)
        r["service"] = svc
        out["results"].append(r)
        if r["status"] in ("sent-no-reply", "responded", "sent", "closed"):
            out["udp_sent"] += 1
        if r["status"] in ("responded", "closed"):
            # An unacknowledged send ("sent-no-reply") proves nothing was actually there;
            # only a real response or an OS-level rejection confirms it.
            out["udp_confirmed"] += 1

    return out


def render_report(run_started: str, interfaces: list[dict], iface_results: list[dict], dry_run: bool, discovery_source: str = "") -> str:
    lines = []
    lines.append("OpenCanary Daily Verification Probe")
    lines.append(f"Time (UTC start): {run_started}")
    lines.append(f"Mode: {'DRY RUN (no connections made)' if dry_run else 'LIVE (connections attempted)'}")
    lines.append(f"Runner: {os.environ.get('COMPUTERNAME') or os.environ.get('HOSTNAME') or 'unknown'}")
    if discovery_source:
        lines.append(f"Interface discovery: {discovery_source}")
    lines.append("Intent: touch every published honeypot service on every known interface")
    lines.append("        to generate canary log events and verify service responsiveness.")
    lines.append("Note: some interfaces/ports are intentionally unreachable from this vantage;")
    lines.append("      this is expected. Events sourced from Spark/HomeD13 are filtered out of")
    lines.append("      canary-report/probe-report attacker investigation by design.")
    lines.append("")
    lines.append("TARGET INTERFACES")
    for iface in interfaces:
        gate = "gating" if iface["gating"] else "non-gating"
        if iface["ip"]:
            src = iface.get("source", "?")
            ifname = iface.get('ifname') or '?'
            prefix = iface.get('prefix')
            iptxt = f"{iface['ip']}/{prefix}" if prefix else iface['ip']
            lines.append(f"  - {iface['label']:<18} {ifname:<8} {iptxt:<22} [{gate}, {src}]")
        else:
            lines.append(f"  - {iface['label']:<18} NO TARGET IP ({iface['network']})  [{gate}]")

    totals = {"tcp_attempted": 0, "tcp_connected": 0, "udp_attempted": 0, "udp_sent": 0,
              "udp_confirmed": 0}
    any_gating_reachable = False
    gating_present = False

    for r in iface_results:
        lines.append("")
        lines.append(f"== {r['label']} ({r['ip'] or 'no IP'}) ==")
        if r.get("skipped"):
            lines.append(f"  SKIPPED: {r.get('skip_reason','unknown')}")
            continue
        for k in totals:
            totals[k] += r.get(k, 0)
        if r["gating"] and r["ip"]:
            gating_present = True
            if r["tcp_connected"] > 0 or r["udp_confirmed"] > 0:
                any_gating_reachable = True
        lines.append(f"  TCP: {r['tcp_connected']}/{r['tcp_attempted']} connected   UDP: {r['udp_sent']}/{r['udp_attempted']} sent")
        for item in r["results"]:
            status = item["status"]
            detail = f" ({item['detail']})" if item.get("detail") else ""
            lines.append(f"    {item['proto'].upper():<3} {item['port']:>5} {item['service']:<12} {status}{detail}")

    lines.append("")
    lines.append("TOTALS")
    lines.append(f"  TCP connected: {totals['tcp_connected']}/{totals['tcp_attempted']}")
    lines.append(f"  UDP sent:      {totals['udp_sent']}/{totals['udp_attempted']} "
                 f"(confirmed: {totals['udp_confirmed']})")
    lines.append(f"  Interfaces probed: {sum(1 for r in iface_results if not r.get('skipped'))}/{len(iface_results)}")

    # Overall status: fail only when a gating interface existed but produced zero reachable services,
    # or when we couldn't discover interfaces at all.
    if dry_run:
        overall = "dry-run"
    elif not any(i.get("ip") for i in interfaces):
        overall = "error"
        lines.append("  Overall: ERROR (no canary interface IPs discovered)")
    elif gating_present and not any_gating_reachable:
        overall = "error"
        lines.append("  Overall: ERROR (no gating interface accepted any probe)")
    else:
        overall = "ok"
        lines.append("  Overall: OK (verification probes sent; unreachable services may be expected)")

    return "\n".join(lines), overall, totals


def record(run_started_iso: str, report_date: str, overall: str, text: str, totals: dict) -> None:
    # Deliberately not recorded in hermes_security_reports_common: this probe's job is to trigger
    # honeypot incidents, not to report on itself, and sharing hermes-canary-probe-report.py's
    # "canary" source row (upserted by date) would risk an ad-hoc verify run overwriting that
    # day's real investigation. Local state below is for operator inspection only.
    state_dir = Path.home() / ".hermes" / "state"
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "canary-verify-last.txt").write_text(text, encoding="utf-8")
        (state_dir / "canary-verify-last.json").write_text(json.dumps({
            "generated_at": run_started_iso,
            "report_date": report_date,
            "status": overall,
            "totals": totals,
        }, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"WARNING: could not write local verify state: {e}", file=sys.stderr)


def _parse_iface_overrides(items: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise SystemExit(f"--iface must be Label=IP, got: {item!r}")
        label, ip = item.split("=", 1)
        label = label.strip()
        ip = ip.strip()
        if not label or not ip:
            raise SystemExit(f"--iface must be Label=IP, got: {item!r}")
        out[label] = ip
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily OpenCanary verification probe")
    parser.add_argument("--dry-run", action="store_true", help="Discover targets and print plan only")
    parser.add_argument("--iface", action="append", default=[], metavar="LABEL=IP",
                        help="Override/set target IP for an interface label (repeatable). "
                             "Labels: " + ", ".join(label for label, _, _ in KNOWN_SUBNETS))
    args = parser.parse_args()

    run_started_dt = datetime.now(timezone.utc)
    run_started = run_started_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    report_date = run_started_dt.strftime("%Y-%m-%d")

    overrides = _parse_iface_overrides(args.iface)
    interfaces, discovery_source = discover_interfaces(overrides=overrides)
    iface_results = [probe_interface(iface, dry_run=args.dry_run) for iface in interfaces]
    report, overall, totals = render_report(run_started, interfaces, iface_results, args.dry_run, discovery_source=discovery_source)
    print(report)

    if not args.dry_run:
        record(run_started_dt.isoformat(), report_date, overall, report, totals)

    # Exit nonzero only on hard error (no interfaces / no gating reachability).
    return 0 if overall in ("ok", "dry-run") else 1


if __name__ == "__main__":
    raise SystemExit(main())
