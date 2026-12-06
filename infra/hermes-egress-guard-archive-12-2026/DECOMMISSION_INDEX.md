# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-06, direct operator instruction: stop
enforcing S40 Layer 3 (the egress/tool-call guard) fleet-wide, package up everything built for it,
and remove it from the current Firmament setup. Unlike the Minecraft botworld decommission
(`services/minecraft-bots-archive-12-2026/`), this was never a standalone service — Layer 3 was a
shared library (`check_destination()`/`fetch_public_url()`/`check_tool_call()`) called inline by
real call sites inside other live services, which all keep running. This index is a map of where
things landed; `EGRESS_GUARD_DESIGN.md` (in this directory) records the full design history of
what this decommission ends.

## What moved here

| Archive path | What it was |
|---|---|
| `EGRESS_GUARD_DESIGN.md` | The target design doc (`IMPLEMENTATION_PLAN.md` S40) — all four phases, the full measured history |
| `hermes_egress_guard.py` | The library itself: `check_destination()`/Tier A (destination allowlist), `check_tool_call()`/Tier B (router response tripwire), and `fetch_public_url()` (SSRF-safe arbitrary-URL fetch, S48) |
| `firmament-tool-registry.yaml` | Tier A's own per-caller destination allowlist |
| `tests/test_egress_guard.py` | Offline unit coverage for `hermes_egress_guard.py` itself |
| `tests/test_tier_b.py` | Offline unit coverage for `hermes-router.py`'s Tier B structural tripwire (`extract_tool_calls()`/`check_tool_calls()`) — both functions were removed from that file entirely, not just un-wired, so this suite's whole subject is gone |

## Surgically trimmed, not archived (real call sites kept running)

Every real external call site that called `check_destination()` had that check removed in place,
not moved here — each file keeps its own Revision History entry recording exactly what was
removed:

- `tools/hermes-router.py` (3.0.0) — Tier B removed entirely: the buffered-response branch,
  `extract_tool_calls()`, `check_tool_calls()`, the import.
- `tools/hermes_alert_common.py` (1.4.0) — `send_email()`/`matrix_notice()`'s checks removed.
- `tools/hermes-model-scan.py` (1.8.0), `tools/hermes-model-scout.py` (1.6.0),
  `tools/hermes-model-watch.py` (1.4.0), `tools/hermes-websearch.py` (1.3.0),
  `tools/hermes-linodemercury-watch.py` (1.3.0) — each had one or more `check_destination()`
  wraps removed around a fixed, known destination.
- `tools/hermes-rag-discovery-acquire.py` (2.0.0) — its two `check_destination()` calls (fixed
  Tavily/Brave search destinations) were removed, **but** `fetch_public_url()`'s SSRF-safety (a
  different protection — rejecting private/internal/cloud-metadata targets when fetching an
  arbitrary, previously-unknown URL extracted from untrusted content) was kept: direct operator
  decision, inlined locally into that file rather than archived, since this is the only file in
  the fleet that fetches an arbitrary URL at all. See that file's own 2.0.0 entry.
- `tools/hermes-fleetops-ui.py` (2.31.0) — the whole "Egress-guard denials" report page
  (`/egress-blocks`) removed: its data source (`_record_denial()`'s writes to hermes-memory)
  stopped being written the same date, so there was nothing left for the page to show.
- `tools/hermes-self-repair-bridge.py` (2.8.0) — the "memory-turns:egress-block" self-repair
  domain (domain #2) removed entirely, along with every helper exclusive to it. Its
  `domains.json` entry removed too (see that file's own `_comment`).

## Confirmed still generic, untouched

`hermes-router.py`'s Layer 1 (`hermes_injection_guard.py`) and Layer 2
(`hermes-guard.py`/the classifier+confirm cascade) are completely unaffected — this decommission
is Layer 3 only. `hermes-self-repair-bridge.py`'s generic dispatch loop, `SOURCE_POLLERS`, and
`poll_domain_memory_turns_source()` (the "memory-turns" scheme poller) stay — they're reusable
infrastructure for any future domain, not egress-guard-specific, and degrade gracefully with zero
domains registered. `hermes_alert_common.py`'s `send_email()`/`matrix_notice()` keep working
exactly as before, minus the now-removed destination check.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-06 | Created as part of the S40 Layer 3 (egress guard) fleet-wide decommission. |
