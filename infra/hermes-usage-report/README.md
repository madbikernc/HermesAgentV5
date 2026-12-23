# hermes-usage-report — recreate checklist

**Version:** 1.1.2

Weekly digest of the fleet's model-usage log, emailed to The Boss — per-role request volume and its
trend against the prior week, latency percentiles, token throughput, and error rate, with idle and
high-error roles called out explicitly. Not part of the 11-22 roadmap — a standalone weekly task, same
tier as `hermes-model-scan.timer`.

Built in direct response to: "propose a way for the Spark to actively monitor model usage, so I can
make data driven decisions on the choice of models used over time" (2026-08-14), originally against
`hermes-router.py`'s own local usage log (V5). **As of 1.3.0 (2026-12-18) the data source is the V6
dispatcher's live `GET /usage/rows` endpoint** (`infra/hermes-dispatcher/dispatcher.py` 1.1.0), not a
local SQLite file — found broken with the identical root cause as `hermes-fleetops-ui.py`'s own Call
Volume table (see that component's README): `hermes-router.py` is fully retired, every real V6 caller
goes through the dispatcher instead, and nothing had ever taught the dispatcher to log a
single request until this fix. **This timer is currently disabled fleet-wide** (confirmed live,
2026-12-18) — this fix makes the script correct again if and when it's re-enabled; it does not
re-enable it. **The dispatcher itself ran on HomeD13 at the time of this fix; it relocated to Spark0
on 2026-12-22** (`CLAUDE.md` 1.49.0) — every "homed13" reference below is updated to Spark0 to match.

Deliberately no LLM call in the report itself — see `tools/hermes-usage-report.py`'s own docstring:
the content is a small set of exact counts already computed in plain code, and asking the router for a
closing brief would itself be a `core` request landing in the very log being summarized.

## Install

```bash
sudo cp hermes-usage-report.service hermes-usage-report.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-usage-report.timer
```

Runs Monday 08:15, shortly after the 08:00 `hermes-model-scan.timer`. Adjust `OnCalendar` if a
different day/time is wanted — nothing else depends on the specific slot. **As of 2026-12-18 this
timer is disabled fleet-wide** — `enable --now` above is what re-enabling it looks like, a decision
left to the operator, not done by this fix.

The usage log itself has no separate install step on this script's own side — `dispatcher.py` 1.1.0
creates `~/.hermes/state/usage.db` on **Spark0** (not wherever this script itself runs) the moment it
starts, and starts writing a row per real proxied request from then on. The dispatcher must actually
be running 1.1.0 or later for `GET /usage/rows` to exist at all; a 404 from that endpoint means the
dispatcher hasn't been restarted onto the version that added it.

## Manual trigger (testing)

```bash
sudo -u pmoney ROUTER_URL=http://10.129.1.14:8080 /home/pmoney/HermesAgentV5/tools/hermes-usage-report.py --dry-run
sudo -u pmoney ROUTER_URL=http://10.129.1.14:8080 /home/pmoney/HermesAgentV5/tools/hermes-usage-report.py
```

`ROUTER_URL` is required on the command line here because the timer's own `Environment=` override
(the unit file) isn't in effect for a direct manual invocation; its default
(`http://127.0.0.1:8080`) only works for a process running on Spark0 itself.

`--dry-run` prints the report instead of emailing it. Safe to run repeatedly — unlike the pfSense/
canary reports, this one has no state file to disturb; it always recomputes from two fixed trailing
7-day windows fetched fresh from the dispatcher, so a rerun is idempotent by construction. Expect an
all-zero/IDLE report until the dispatcher has been logging real traffic for a while.

## Verify

```bash
systemctl list-timers hermes-usage-report.timer
journalctl -u hermes-usage-report.service --no-pager
# On Spark0, not wherever this script runs -- that's where the log actually lives:
ssh spark0 "sqlite3 ~pmoney/.hermes/state/usage.db \"select role, status, latency_ms, total_tokens, ts from usage_log order by ts desc limit 20;\""
```

## Requires

- `tools/hermes-usage-report.py`, `tools/vault-get-secret.sh` wherever this unit runs. Standard
  library only — no venv needed, and as of 1.3.0 no `tools/hermes_usage_log.py` import either (that
  module stays in the tree for V5-router historical reference only).
- The V6 dispatcher (`infra/hermes-dispatcher/dispatcher.py`) running **1.1.0 or later** on Spark0 —
  earlier versions never write a usage log or serve `GET /usage/rows` at all.
- Vault item `email-sintra` (already provisioned — same one `hermes-fleet-health.py` and
  `hermes-pfsense-report.py` use).

## Real bug found on the first live run (2026-08-14)

`hermes-usage-report.py` 1.0.0 assumed the log's SQLite schema always existed by the time it ran,
since `hermes-router.py`'s own `main()` creates it. On a freshly pulled checkout where the router
hadn't yet been restarted onto 1.2.0, running the report first hit `sqlite3.OperationalError: no such
table: usage_log` instead of just reporting an empty week. Fixed in 1.0.1 — the report script now
creates the schema itself too (`CREATE TABLE IF NOT EXISTS`, safe to call from both processes under
WAL mode). Superseded by 1.3.0 below, which removes this script's local SQLite access entirely.

## The V5→V6 cutover silently broke this report (found and fixed 2026-12-18)

`hermes-router.py`'s full retirement during the V6 migration left this script reading a local
`usage.db` that nothing had written to since 2026-12-15 — every run since would have reported every
role IDLE, not because traffic had actually stopped but because the one process that used to log it
no longer existed. Found while investigating an unrelated, direct operator question about
`hermes-fleetops-ui.py`'s own Call Volume table, which had the identical bug (see that component's own
README). Not currently user-visible, since this timer has been disabled the whole time — but silently
wrong all the same, and the kind of thing that would have stayed wrong indefinitely the next time
someone re-enabled it expecting real numbers. Fixed by pointing `fetch_range()` at the V6 dispatcher's
new `GET /usage/rows` endpoint instead of a local SQLite file — the dispatcher is the only process
that ever sees a real request from any caller post-cutover, so as of its own 1.1.0 it is also the only
place a usage log can be written at all. `ROLES` was also stale (V5-era `super/coder/muse/omni/
dispatch`) and brought in sync with the dispatcher's real current role set. Verified with a local HTTP
stub standing in for `/usage/rows` (not yet against the live dispatcher endpoint, which ships in the
same commit) — a `--dry-run` against it produced a correctly-grouped digest for both a real and an
idle role. The timer stays disabled; re-enabling it is the operator's call, not implied by fixing what
it would report if it ran.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.1.0 | 2026-12-18 | The V5→V6 cutover silently broke this report's own data source the same way it broke `hermes-fleetops-ui.py`'s Call Volume table — `fetch_range()` now reads live from the V6 dispatcher's new `GET /usage/rows` instead of a local, long-dead SQLite file; `ROLES` synced to the dispatcher's real current role set; timer left disabled, not re-enabled. See `tools/hermes-usage-report.py` 1.3.0's own changelog for the full account. |
| 1.1.1 | 2026-12-22 | Patch only: the `--dry-run`/real-run example commands' `ROUTER_URL` updated from `10.129.1.16:8080` (HomeD13) to `10.129.1.14:8080` (Spark0), matching the dispatcher relocation in `CLAUDE.md`'s entry for this date. Timer remains disabled, unchanged by this edit. |
| 1.1.2 | 2026-12-22 | Follow-up to 1.1.1, found during a fleet-wide sweep for living references to retired roles/locations: that patch only fixed the example commands' own `ROUTER_URL` — six other spots in this same file (the intro, Install, Manual trigger, Verify, and Requires sections) still named `homed13` as the dispatcher's current host, unchanged since before the 2026-12-22 relocation. All six corrected to Spark0; a one-line note added to the intro recording that the dispatcher ran on HomeD13 at the time of the 1.1.0/1.3.0 fix and relocated since. Timer remains disabled, unchanged by this edit. |
| 1.0.1 | 2026-08-30 | HermesAgentV5 consolidation: Usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 1.0.0 | 2026-08-14 | Initial version — written after the fact to close a real gap: every other `infra/` tool in this project ships a README with an install checklist, and this one didn't when first committed. |
