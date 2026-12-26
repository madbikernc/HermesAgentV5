# hermes-nextdns-report — recreate checklist

**Version:** 1.3.0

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
sudo -u pmoney ROUTER_URL=http://10.129.1.14:8080/v1/chat/completions \
  /usr/bin/python3 /home/pmoney/HermesAgentV5/tools/hermes-nextdns-report.py --dry-run
sudo -u pmoney ROUTER_URL=http://10.129.1.14:8080/v1/chat/completions \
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

## Per-category blocked-domain lists (1.3.0)

The "top blocked domains" section is still domains blocked for any reason (almost always the
routine ads/tracker blocklist, since that's by far this profile's highest-volume category) — but a
second, per-reason breakdown scopes a dedicated domain list to every block reason *except* Ads &
Trackers and Parked Domains (too noisy to be worth a per-domain look, direct operator request),
via NextDNS's own `/analytics/domains?reason=<id>&status=blocked` filter. This file used to claim
that filter doesn't exist ("no filter to scope a domain list to one specific block reason") — that
was wrong, checked against the current API docs (docs.nextdns.io) and verified live against this
profile before building anything on it: an unknown reason id returns an empty list, not an error.
`EXCLUDED_REASON_IDS` matches this profile's own real reason ids for the two excluded categories
(`blocklist:nextdns-recommended`, `parked-domains`), not a name-substring guess — "Rotating Ad
Domains" and "Disguised Third-Party Trackers" both share words with "ads"/"trackers" but are
distinct reason ids, so they stay in the per-category breakdown. Surfaced on the fleetops-ui
`/security` NextDNS subtab as one collapsed-by-default `<details>` per category
(`hermes-fleetops-ui.py` 4.16.0).

**Separately found and flagged, not fixed:** none of this profile's real reason ids are ever
prefixed `security:` (`high-risk-tlds`, `parked-domains`, `rotating-ad-domains`,
`disguised-trackers`, `blocklist:nextdns-recommended` — all unprefixed, confirmed live against the
real API), so `hermes-nextdns-report.py`'s own `SECURITY_REASON_PREFIX`-based SECURITY BLOCKS
section has likely never matched anything for this profile, despite real activity in categories
like High-Risk TLDs. A different, pre-existing categorization bug, out of scope for this change.

## Stacked-bar-by-reason chart (1.4.0)

Direct operator follow-up: "update the time series graph to be a stacked bar showing why each
block of sites was blocked." `fetch_status_series()` (and its single-series `blocked_series`
field) is gone, replaced by `fetch_reasons_series()`, which calls NextDNS's own
`/analytics/reasons;series` endpoint — confirmed live to exist and to return exactly what's
needed: one hourly query-count array per reason id, all aligned to the same `times` array
`/analytics/status;series` already used. Also checked live whether `/analytics/status;series`
itself takes a `reason` filter the way `/analytics/domains` does — it does not; NextDNS rejects it
outright as an "extraneous" parameter, so the dedicated `;series` endpoint per reason is the real
mechanism, not a parameter bolted onto the one this file already called. New `reasons_series` JSON
field: `{"times": [...], "reasons": [{"id","name","queries": [...]}]}`. Same best-effort-never-
raises contract as the function it replaces — a dead endpoint, an empty response, or a too-new
profile with no bucketed history yet just means the fleetops-ui chart falls back to its own "not
enough data yet" message, not a crashed report.

Documented, not hidden: NextDNS allows one query to match more than one reason, so summing every
reason's count at a given hour can slightly exceed that hour's real blocked-query total — inherent
to the API's own counting semantics, not something this report can correct without ground truth
NextDNS itself doesn't expose per-bucket.

Rendered on the fleetops-ui `/security` NextDNS subtab as a real stacked bar
(`hermes-fleetops-ui.py` 4.17.0, `render_stacked_bar_chart()`) — one segment per reason per hour,
top 6 categories by whole-period volume with the remainder folded into "Other," a legend with each
category's period total/share, native per-segment tooltips. Verified live end to end: a real
(non-dry-run) run produced a `reasons_series` with 3 reasons across 7 hourly buckets, and the
`/security?report=nextdns` page correctly rendered 9 stacked segments across those buckets,
including two hours where a second, smaller reason (`Rotating Ad Domains`, `High-Risk TLDs`) stacks
on top of the dominant `NextDNS Ads & Trackers Blocklist` segment with its own correct per-segment
percentage.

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
| 1.1.0 | 2026-12-18 | Direct operator request: per-category blocked-domain lists, excluding Ads & Trackers / Parked Domains (`hermes-nextdns-report.py` 1.3.0, `hermes-fleetops-ui.py` 4.16.0). Replaced the "Known limitation" section (its claim that NextDNS's domains endpoint has no per-reason filter was wrong, verified live) with the real mechanism and its own excluded-category list. Also documents a separately-found, pre-existing, unfixed bug: this profile's reason ids are never `security:`-prefixed, so SECURITY BLOCKS has likely never fired. |
| 1.2.0 | 2026-12-18 | Direct operator follow-up: the "when blocks occurred" time series is now a stacked bar by block reason (`hermes-nextdns-report.py` 1.4.0 `fetch_reasons_series()` / `/analytics/reasons;series`, `hermes-fleetops-ui.py` 4.17.0 `render_stacked_bar_chart()`). Replaces `fetch_status_series()`/`blocked_series` outright. Verified live end to end with a real (non-dry-run) run and a real fetch of the rendered `/security?report=nextdns` page. |
| 1.2.1 | 2026-12-22 | Patch only: the `--dry-run` example commands' `ROUTER_URL` updated from `10.129.1.16:8080` (HomeD13) to `10.129.1.14:8080` (Spark0), matching the dispatcher relocation in `CLAUDE.md`'s entry for this date. No behavior change — the script itself reads `ROUTER_URL` from the environment either way. |
| 1.3.0 | 2026-12-25 | Documents a profile change this file's own §15 ("Background") Allowlist/Denylist state didn't previously record: `tweetfeed.live`/`api.tweetfeed.live` added to this profile's Allowlist (`POST /profiles/29d52a/allowlist`), direct operator decision after confirming High-Risk TLDs correctly flags the `.live` TLD — this is an intentional exception for the fleet's own `hermes-botnet-intel-sync.timer` OSINT source, not a finding that the category itself is wrong. Found while investigating that timer's health: its TweetFeed source had failed every run since 2026-12-18 (`Connection refused`/`Temporary failure in name resolution`, root-caused to this profile's HighRiskTlds block resolving the domain to `::`). Verified live, not assumed from NextDNS's own docs (which state Allowlist beats Denylist but are silent on whether it overrides the profile-wide `highRiskTlds` security toggle specifically): a stale local `systemd-resolved` cache on spark1 served `::` immediately after the allowlist write, which first looked like the override not working at all — `resolvectl flush-caches` cleared it, then `tweetfeed.live`/`api.tweetfeed.live` resolved to real Cloudflare addresses and a real sync run reached 4/4 sources. Full account in `infra/hermes-botnet-intel-sync/README.md` 1.1.0. No code in this report changed. |
