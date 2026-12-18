# hermes-nextdns-report — recreate checklist

**Version:** 1.0.0

Daily digest of the fleet's NextDNS profile activity (`tools/hermes-nextdns-report.py`), emailed to
The Boss. Pulls real analytics from NextDNS's own API since the last successful run, splits block
reasons into SECURITY BLOCKS (malware/threat-intel/cryptojacking/etc. — the actual point of this
filtering setup) vs. routine ads/tracker blocklist noise, and asks the fleet's own router
(`model: "dispatch"`) for a concise brief. Same tier/vein as `hermes-pfsense-report.timer` and
`hermes-canary-report`/`hermes-canary-health.timer`.

Built in direct response to a request to monitor NextDNS activity "in the same vein" as the
existing OpenCanary/pfSense report services (2026-12-18).

## Background — why this profile exists

The fleet's pfSense box (`infra/hermes-pfsense-report/`) forwards all DNS (`.` zone) to NextDNS over
DNS-over-TLS via a custom Unbound `forward-zone` option, not through pfSense's simple System DNS
Server Settings. The profile originally configured there (`45c334`) turned out to be orphaned — no
Vaultwarden credential, no record in this project's history, and pfSense's own config-change
history (capped at 30 retained revisions) didn't go back far enough to show who set it up or when.
Rather than try to recover an account with no known login, a fresh profile (`29d52a`) was created
2026-12-17 and pfSense's forward-zone repointed to it. Credentials are now stored in Vaultwarden
(`Hermes NextDNS` — fields `profile_id`, `api_key`) so this doesn't go undocumented again.

Security-category toggle state as of setup (`GET /profiles/{id}/security`) — on by default: threat
intelligence feeds, AI threat detection, cryptojacking, DNS rebinding, DNS payload delivery,
high-risk TLDs, domain parking, CSAM. Off by default: Google Safe Browsing, IDN homographs,
typosquatting, DGA, newly-registered/newly-active domains, algorithmically-generated domains, free
hosting domains, DDNS, tunneling endpoints, data drop services, residential hosting, untrusted
certificates, fast-flux networks, DNS data exfiltration, decentralized web gateways. Worth
revisiting if broader malware/phishing coverage is wanted — this report will surface anything that
actually fires under SECURITY BLOCKS regardless of which of these end up enabled, but it can't flag
a category that's off, since NextDNS doesn't block on a disabled filter in the first place.

## Install

```bash
sudo cp hermes-nextdns-report.service hermes-nextdns-report.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-nextdns-report.timer
```

Runs at 06:45, right after the 06:15 `hermes-pfsense-report.timer` and before the 07:30
`hermes-nfsensei-watch.timer` — same security-digest cluster. Adjust `OnCalendar` if a different
time is wanted — nothing else depends on the specific hour.

## Manual trigger (testing)

```bash
sudo -u pmoney ROUTER_URL=http://10.129.1.16:8080/v1/chat/completions \
  /usr/bin/python3 /home/pmoney/HermesAgentV5/tools/hermes-nextdns-report.py --dry-run
sudo -u pmoney ROUTER_URL=http://10.129.1.16:8080/v1/chat/completions \
  /usr/bin/python3 /home/pmoney/HermesAgentV5/tools/hermes-nextdns-report.py
```

`--dry-run` prints the report instead of emailing it and leaves the state file untouched — safe to
run repeatedly while testing. Only advances the state marker if the email actually sends, so a
failed send gets retried over the same window next time rather than silently skipped.

## Verify

```bash
systemctl list-timers hermes-nextdns-report.timer
journalctl -u hermes-nextdns-report.service --no-pager
cat ~pmoney/.hermes/state/nextdns-report-state.json
```

## Requires

- `tools/hermes-nextdns-report.py`, `tools/hermes_nextdns_common.py`, `tools/vault-get-secret.sh` on
  the Spark. Standard library only — no venv needed.
- `hermes-dispatcher.service` reachable (via `ROUTER_URL`, same endpoint every other report tool in
  this fleet already targets).
- Vault items `Hermes NextDNS` (custom fields `profile_id`, `api_key`) and `email-sintra` (already
  provisioned — same mailbox `hermes-pfsense-report.py`/`hermes-fleet-health.py` use).

## Known limitation

NextDNS's `/analytics/domains` endpoint has no filter to scope a domain list to one specific block
*reason* — so the "top blocked domains" section is domains blocked for any reason (almost always the
routine ads/tracker blocklist in practice), not specifically the domains behind a SECURITY BLOCKS
hit. The reasons breakdown itself is exact; only the domain-to-reason link for a given blocked query
isn't exposed by this API surface.

## Real verification (2026-12-18)

Three live runs against the real NextDNS API and real dispatcher before being considered done: a
`--dry-run` with no `ROUTER_URL` override (confirmed the data-fetch/analysis path works, AI section
correctly reports "router unreachable" rather than silently failing), a `--dry-run` with the real
`ROUTER_URL` (confirmed the LLM brief), and a real run (confirmed email delivery to
`notifications@canislupisnc.net` and that the state marker only advances on success). All three
reflect real traffic on the new profile (1,983 queries, 422 blocked, all routine ads/tracker —
zero SECURITY BLOCKS, correctly reported as Low risk).

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-18 | Initial version. Built in direct response to "setup a service to query and report on NextDNS activity in the same vein" as the existing OpenCanary/pfSense report services. Verified live against the real NextDNS API and real dispatcher (see above) before being considered done. |
