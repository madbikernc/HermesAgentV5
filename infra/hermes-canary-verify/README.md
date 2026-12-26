# hermes-canary-verify

**Version:** 1.5.0

Daily verification probe for the OpenCanary honeypot.

## Purpose

`tools/hermes-canary-verify.py` intentionally touches every published honeypot
service on every known canary interface once per day. The goal is to trigger at
least one real canary log event per sensor, per interface — to whatever the
running machine can actually reach. This is **not** a report-generating script;
it deliberately does not write into `hermes_security_reports_common`'s shared
history store, so it can never collide with (or overwrite) a real day's
investigation that `hermes-canary-probe-report.py` records independently.
Whatever incidents this generates are picked up by that script's own,
unrelated daily run.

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
  Currently known live IPs (confirmed 2026-12-18 — DHCP-leased, not static,
  so treat as a point-in-time reference, not a guarantee; live SSH discovery
  is the source of truth when it's available):
  - Home LAN: `10.129.1.75`
  - Secure/VPN: `192.168.132.49`
  - IOT/IdiotProof: `192.168.86.40`
  - DMZ/StrangerDanger: `192.168.1.120`

  These are the same values `tools/hermes-canary-verify.py`'s
  `STATIC_INTERFACE_IPS` falls back to when SSH discovery is unavailable
  (e.g. running from PMWin11 without the canary SSH key).
- **TCP honeypot services:** 21/FTP, 22/SSH, 23/Telnet, 80/HTTP, 139/SMB/NBT,
  443/HTTPS, 445/SMB, 1433/MSSQL, 3306/MySQL, 3389/RDP, 5900/VNC, 6379/Redis,
  9418/Git, 25565/Minecraft.
- **UDP honeypot services:** 161/SNMP, 5060/SIP.
- **Not probed:** management SSH `2222` (admin path, not a honeypot service).

Port/interface lists are kept in sync with `tools/hermes-canary-health.py` and
`tools/hermes_canary_common.py`.

## Schedule / install (PMWin11 — primary target)

The actual goal of this script is to probe from PMWin11's own network vantage
(a different segment than the Spark's), so whatever it can and can't reach from
there is itself part of the signal. It needs no canary SSH key to do this — it
falls back to `STATIC_INTERFACE_IPS` automatically.

Installed as a Windows Task Scheduler task, confirmed live 2026-12-18:

```powershell
# Find your own python.exe path first: python -c "import sys; print(sys.executable)"
$py = "<path to python.exe>"
$script = "<repo path>\tools\hermes-canary-verify.py"
schtasks /create /tn "HermesCanaryVerify" /tr "`"$py`" `"$script`"" /sc DAILY /st 07:30 /f
```

Runs daily at **07:30 local time** as the installing user (no elevation
needed), ahead of the Spark's own 08:00 `hermes-canary-probe-report`. Verified
live: Home LAN and DMZ/StrangerDanger (both gating, both on/routed-to
PMWin11's own LAN segment) got all 14 TCP honeypot sensors genuinely connected
in one run; Secure/VPN and IOT/IdiotProof (both non-gating) correctly timed
out rather than erroring, as expected for intentionally-unreachable segments.
Check with `schtasks /query /tn "HermesCanaryVerify" /fo LIST /v`.

## Schedule / install (Spark — alternate/secondary)

Can also run on the Spark (pmoney) as a systemd user-less service (root not
required; uses the existing `~/.ssh/canary` key for live SSH discovery instead
of the static fallback). Same suggested time, **07:30 daily**.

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

- The probe source is now PMWin11's own IP (primary deployment) or the Spark's
  (secondary). Both are in `hermes_canary_common.get_known_infra_ips()`'s
  fleet allowlist — `hermes-canary-report.py` and `hermes-canary-probe-report.py`
  both use it to skip "attacker" investigation for known-fleet sources. This
  was a real, live bug found and fixed 2026-12-18: PMWin11 wasn't in that
  allowlist until this session added it, which would have made
  `hermes-canary-probe-report.py` launch a full nmap/security-scan
  investigation and send a "Canary Alert" email against this probe's own
  daily run, every day. That means this probe verifies canary
  logging/reachability, but the probe-report's "investigate non-fleet
  sources" path is exercised only by real external hits (or by temporarily
  lifting the filter with `--include-infra` in a controlled test). The canary
  log itself will still contain the connection events either way.
- 2026-12-25 direct operator instruction: pfSense's own DMZ-side interface IP, `192.168.1.215`,
  is now in `get_known_infra_ips()`'s allowlist too (`hermes_canary_common.py` 1.2.0), alongside
  PMWin11's `10.129.1.10`. It's not this probe's own source address, but admin/fleet traffic
  bound for the canary's DMZ-side sensor gets NAT-hairpinned through the router and arrives there
  as this address instead of the real source — the same behavior already documented and
  allow-listed for SSH elsewhere in this fleet (`skills/game-server-monitor/SKILL.md`,
  `tools/hermes-game-server-monitor.py`). Without this, a connection that actually originated from
  this fleet (including, potentially, this very probe's own DMZ-side hits under some network
  paths) could have shown up as an uninvestigated external source. The report wording for this
  whole category was also reworded from "KNOWN-SYSTEM VERIFICATION PROBES" to "EXPECTED PROBES
  (KNOWN SYSTEMS)" (`hermes-canary-report.py` 1.8.0) and the fleetops-ui heading from
  "Verification probes (recognized systems)" to "Expected probes (known systems)"
  (`hermes-fleetops-ui.py` 4.18.1) — same events, same "not a threat" meaning, plainer language.
- 2026-12-18 correction: this probe's own events used to be invisible anywhere once logged --
  `hermes-canary-report.py` silently dropped them before even the daily report, let alone the
  fleetops-ui Security tab, ever saw them. Fixed (`hermes-canary-report.py` 1.6.0,
  `hermes-canary-probe-report.py` 1.4.0): they're now reported separately as "expected probes,"
  and a real run of this probe shows up the same day as a `"probed"` row on
  the Security tab's OpenCanary subtab (a new status distinct from a true quiet day), with a
  per-system event count -- see `infra/hermes-fleetops-ui/README.md` §4.
- Manual dry-run (no connections): `python3 tools/hermes-canary-verify.py --dry-run`

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-18 | Initial version. |
| 1.1.0 | 2026-12-18 | Direct operator report of the live canary interface IPs — documented the currently known live IPs for all four interfaces alongside their subnets, and noted they match `hermes-canary-verify.py`'s `STATIC_INTERFACE_IPS` fallback values. |
| 1.2.0 | 2026-12-18 | Direct operator clarification of this script's actual goal (trigger incidents per sensor/interface, not generate a report) — corrected the Purpose section to match and made explicit that this deliberately doesn't write into the shared report history store. Added the PMWin11 Task Scheduler install as the primary deployment (confirmed live: Home LAN + DMZ/StrangerDanger fully reachable, 28 real TCP honeypot connections in one run), demoted the Spark systemd install to secondary/alternate. |
| 1.3.0 | 2026-12-18 | Reconciling docs against the new PMWin11 deployment surfaced a real bug: `hermes_canary_common.get_known_infra_ips()` didn't know about PMWin11, so its own daily probe would have been treated as a non-fleet "attacker" by `hermes-canary-probe-report.py` — a full nmap/security-scan investigation plus a false "Canary Alert" email, every day. Fixed in `tools/hermes_canary_common.py` (1.1.0); corrected this file's Notes section, which had still assumed the Spark was the probe source. |
| 1.4.0 | 2026-12-18 | Direct operator correction, same session: the daily canary report should not ignore recognized-system probes, it should report them. `hermes-canary-report.py` (1.6.0) used to drop this probe's own events outright; now reports them separately as "KNOWN-SYSTEM VERIFICATION PROBES," and `hermes-canary-probe-report.py` (1.4.0) carries them into a new `"probed"` status visible on the fleetops-ui Security tab's OpenCanary subtab. Added a Notes bullet pointing at the full account in `infra/hermes-fleetops-ui/README.md` §4 rather than duplicating it here. |
| 1.5.0 | 2026-12-25 | Direct operator instruction: pfSense's own DMZ-side/NAT-hairpin address, `192.168.1.215`, added to `hermes_canary_common.get_known_infra_ips()`'s allowlist alongside PMWin11's `10.129.1.10` — both are now "known probes," never hidden from a report but flagged as expected rather than investigated as a candidate attacker (`hermes_canary_common.py` 1.2.0). The "KNOWN-SYSTEM VERIFICATION PROBES"/"Verification probes (recognized systems)" wording used throughout this report chain reworded to "expected probes" in the same change (`hermes-canary-report.py` 1.8.0, `hermes-canary-probe-report.py` 1.5.0, `hermes-fleetops-ui.py` 4.18.1) — same events, same meaning, plainer language. Updated this file's own Notes section to match. |
