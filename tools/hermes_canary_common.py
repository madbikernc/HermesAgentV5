#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-25) — Direct operator instruction: probes from 10.129.1.10 (PMWin11, already
# covered by PMWIN11_IPS below) and from 192.168.1.215 should both be associated with "known
# probes" rather than treated as a candidate attacker. The second address was missing entirely —
# it's pfSense's own DMZ-side interface IP, not a fleet node's; admin/fleet traffic reaching the
# canary's DMZ-side sensor gets NAT-hairpinned through the router and arrives there as this
# address instead of the original source IP, the same behavior already documented and allow-listed
# elsewhere in this fleet (tools/hermes-game-server-monitor.py's UFW_ALLOWED_SOURCE_NETS, skills/
# game-server-monitor/SKILL.md, skills/zomboid-admin/SKILL.md). Added PFSENSE_NAT_IPS, folded into
# get_known_infra_ips() the same way PMWIN11_IPS already is. Reports keep showing this traffic —
# this only changes it from "investigate as a possible attacker" to "known/expected probe" (see
# hermes-canary-report.py 1.8.0's build_fleet_probe_section() for where that's surfaced).
#
# 1.1.0 (2026-12-18) — Direct finding while reconciling hermes-canary-verify.py's PMWin11
# scheduled task against this module: get_known_infra_ips() only recognized Spark/HomeD13, so
# PMWin11's own daily verify-probe connections would have been treated as a non-fleet source by
# both hermes-canary-report.py and hermes-canary-probe-report.py — the latter would have launched
# a full nmap/security-scan investigation and sent a "Canary Alert" email against the user's own
# machine, every single day. Added PMWIN11_IPS, folded into get_known_infra_ips().
"""
hermes_canary_common.py — Shared helpers for the canary-monitor scripts
(hermes-canary-report.py, hermes-canary-probe-report.py). Keeps the "known
infrastructure IPs" and port -> service mapping in one place so the two
scripts can't drift apart.

Ported from v1 (HermesAgent/scripts/canary_common.py) with no logic
changes — get_homed13_ips() already used the `ssh homed13` alias this
project independently set up for Phase 13/15/16/17 work, so it needed
nothing adapted.

Named with underscores, breaking this project's usual hyphenated-filename
convention for tools/ scripts — deliberately: this file is `import`ed by
the other canary scripts, not invoked directly, and Python cannot import
a module whose filename contains a hyphen. Same reasoning v1 used.
"""
import re
import subprocess

# Honeypot port -> service name, matches HONEYPOT_TCP/HONEYPOT_UDP in
# hermes-canary-health.py. Keep in sync if the opencanary.conf module list changes.
PORT_SERVICE = {
    21: "FTP", 22: "SSH", 23: "Telnet", 80: "HTTP", 139: "SMB/NBT",
    443: "HTTPS", 445: "SMB", 1433: "MSSQL", 3306: "MySQL", 3389: "RDP",
    5900: "VNC", 6379: "Redis", 9418: "Git", 25565: "Minecraft",
    2222: "SSH-mgmt",  # canary's own management port, never a honeypot hit
    161: "SNMP", 5060: "SIP",
}

# HomeD13 has a single, stable LAN IP. Used as a fallback if the live SSH
# lookup below fails (offline node, network blip) so a report never
# misclassifies HomeD13 as a suspicious external source just because it
# couldn't be reached at report time.
HOMED13_FALLBACK_IPS = {"10.129.1.16"}

# PMWin11 runs the daily hermes-canary-verify.py probe directly from its own IP. It's a Windows
# desktop, not a fleet member with sshd exposed to the Spark, so there's no live-discovery path
# for it like HomeD13's — tracked as a plain static entry instead.
PMWIN11_IPS = {"10.129.1.10"}

# pfSense's own DMZ-side interface IP (igc0, per the pfSense integration's network-topology
# reference). It's not a fleet node, and there's no SSH-discovery path to it the way HomeD13 has —
# tracked as a plain static entry, same reasoning as PMWIN11_IPS above. Admin/fleet traffic bound
# for the canary's DMZ-side sensor gets NAT-hairpinned through the router and arrives there as
# this address rather than the original 10.129.1.x source, so a connection from here is this
# fleet's own traffic in disguise, never an outside probe.
PFSENSE_NAT_IPS = {"192.168.1.215"}


def get_spark_ips() -> set:
    """All non-loopback, non-docker IPv4 addresses on this machine (the Spark)."""
    try:
        out = subprocess.check_output(["ip", "-4", "addr", "show"], text=True)
        ips = set()
        for m in re.finditer(r"inet (\d+\.\d+\.\d+\.\d+)/", out):
            ip = m.group(1)
            if not ip.startswith("127.") and not ip.startswith("172."):
                ips.add(ip)
        return ips
    except Exception:
        return {"10.129.1.15"}


def get_homed13_ips(timeout: int = 5) -> set:
    """HomeD13's live IPv4 addresses via SSH; falls back to a static snapshot
    if HomeD13 is unreachable, so a network blip never causes it to be
    mistaken for an external attacker."""
    try:
        out = subprocess.check_output(
            ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={timeout}",
             "homed13", "ip", "-4", "addr", "show"],
            text=True, timeout=timeout + 3, stderr=subprocess.DEVNULL,
        )
        ips = {m.group(1) for m in re.finditer(r"inet (\d+\.\d+\.\d+\.\d+)/", out)
               if not m.group(1).startswith("127.")}
        return ips or set(HOMED13_FALLBACK_IPS)
    except Exception:
        return set(HOMED13_FALLBACK_IPS)


def get_known_infra_ips() -> set:
    """Every IP that belongs to the Spark, HomeD13, PMWin11, or pfSense's own DMZ-side/NAT-hairpin
    address — our own known, expected traffic (including the desktop that runs the daily
    canary-verify probe, and fleet traffic the router NATs before it reaches the canary), never an
    attacker. Anything outside this set is a candidate for hermes-node-probe +
    hermes-security-scan."""
    return get_spark_ips() | get_homed13_ips() | PMWIN11_IPS | PFSENSE_NAT_IPS
