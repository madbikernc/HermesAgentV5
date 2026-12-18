# hermes-canary-verify

Daily verification probe for the OpenCanary honeypot.

## Purpose

`tools/hermes-canary-verify.py` intentionally touches every published honeypot
service on every known canary interface once per day. The goal is to:

- generate at least one real canary log event per day (proof the canary is
  logging),
- exercise the daily canary report path with fresh signal,
- trigger downstream host-probe/security-scan investigation when those events
  are surfaced by `hermes-canary-probe-report.py`.

Some interfaces/ports are expected to be unreachable by design (VPN-only or
intentionally-disabled segments, firewalling, routing). The probe records those
results but does not treat them as failures. A hard failure is only raised when
no canary interface IPs can be discovered, or when a gating interface accepts
no probe at all.

## What it probes

- **Interfaces (discovered live over SSH each run, by subnet):** Home LAN
  `10.129.1.0/24` (gating), Secure/VPN `192.168.132.0/24` (non-gating),
  IOT/IdiotProof `192.168.86.0/24` (non-gating), DMZ/StrangerDanger
  `192.168.1.0/24` (gating).
- **TCP honeypot services:** 21/FTP, 22/SSH, 23/Telnet, 80/HTTP, 139/SMB/NBT,
  443/HTTPS, 445/SMB, 1433/MSSQL, 3306/MySQL, 3389/RDP, 5900/VNC, 6379/Redis,
  9418/Git, 25565/Minecraft.
- **UDP honeypot services:** 161/SNMP, 5060/SIP.
- **Not probed:** management SSH `2222` (admin path, not a honeypot service).

Port/interface lists are kept in sync with `tools/hermes-canary-health.py` and
`tools/hermes_canary_common.py`.

## Schedule / install (Spark)

Runs on the Spark (pmoney) as a systemd user-less service (root not required;
uses the existing `~/.ssh/canary` key). Suggested time: **07:30 daily** (after
nightly noise settles, before the 08:00 `hermes-canary-probe-report` so the
verification events exist in the window it summarizes).

```bash
cp infra/hermes-canary-verify/hermes-canary-verify.service ~/.config/systemd/user/  # or /etc/systemd/system/
cp infra/hermes-canary-verify/hermes-canary-verify.timer   ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now hermes-canary-verify.timer
systemctl --user start hermes-canary-verify.service   # manual run
```

(Use system units under `/etc/systemd/system/` if installed the same way as the
other hermes-canary timers on this host.)

## Local state

Each live run writes:

- `~/.hermes/state/canary-verify-last.txt` — human-readable last report
- `~/.hermes/state/canary-verify-last.json` — machine-readable status/totals

## Notes

- The probe source will be the Spark's own IP; `hermes-canary-report.py`
  intentionally filters Spark/HomeD13 fleet IPs out of "attacker" investigation.
  That means this probe verifies canary logging/reachability, but the
  probe-report's "investigate non-fleet sources" path is exercised by real
  external hits (or by temporarily lifting the filter in a controlled test).
  The canary log itself will still contain the connection events.
- Manual dry-run (no connections): `python3 tools/hermes-canary-verify.py --dry-run`
