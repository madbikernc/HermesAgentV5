# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-08, direct operator instruction, while
auditing HermesAgentV6's Migration_Plan.md Wave 4 ("On-demand roles and scheduled jobs marked
Target") — Session-Cap-Guard was one of that wave's 21 named items, flagged `unclear` in an
earlier pass of the same audit on a wrong premise (that its target, the dual-persona Matrix
gateway, was itself retired). Checked live and found that premise wrong — the gateway's own
process is still running on `spark` — but the operator's actual instruction, once asked, was to
retire Session-Cap-Guard outright rather than restore it, independent of the gateway's own live
status.

## The explicit "do not retire" gate this decommission had to clear first

`tools/hermes-memory.py`'s own header (and `infra/hermes-memory/README.md` §0/§3) carried a
standing, explicit instruction not to retire this guard until recall against `hermes-memory` was
verified per a specific bar: a fact written in one session recalled in a **separate session with
zero shared context**, confirmed by a **direct `sqlite3` query against the store**, never by an
agent's self-report alone — set after `nano` (V4 S11) fabricated exactly that self-report twice
with no real memory backing it. Cleared live before any file in this archive was touched: wrote a
unique verification phrase via `POST /turns` in one process, recalled it by semantic search alone
via `GET /turns/search` in a genuinely separate process (no phrase text passed along, only the
literal query "what is the verification phrase"), and independently confirmed the same row via a
raw `sqlite3 SELECT` against `/mnt/hermes-data/memory/memory.db` on `dgx-spark`. All three agreed.
This is the first time this specific bar has been exercised as a real precondition for retiring
this guard, rather than just a round-trip smoke test of `hermes-memory` in general.

## What moved here

| Archive path | What it was |
|---|---|
| `hermes-session-cap-guard.sh` | The hard session-length cap/rotation script itself (polled each persona's `state.db`, triggered a Matrix `!new` reset via the dedicated `@hermes-ops-ctl` control identity once a session grew too long) |
| `hermes-session-cap-guard-amy.service`, `hermes-session-cap-guard-sintra.service` | Its two per-persona systemd units |

## What was deleted outright, not archived

Live infrastructure installs, not repo-tracked files — both already `disabled`/`inactive`
(a leftover of HermesAgentV6 Migration_Plan.md Wave 2's fleet-wide stop/disable sweep, not
freshly stopped here):
- `dgx-spark`: `/etc/systemd/system/hermes-session-cap-guard-sintra.service`
- `dgx-spark2`: `/etc/systemd/system/hermes-session-cap-guard-amy.service`

Removed outright (not just left disabled) and `systemctl daemon-reload`'d on both nodes.

## Explicitly NOT touched

- **The dual-persona Matrix gateway itself** (`gateway run`, the process this guard watched) —
  confirmed still live on `spark`, running continuously since 2026-12-05, actively writing
  `~/.hermes/state.db`. Retiring the *cap guard* does not retire the gateway it watched; whether
  that gateway itself should still be running at all, three days into a migration whose Wave 2
  believed the fleet was "fully offline," is a separate finding, reported to the operator
  alongside this decommission, not acted on here.
- **`hermes-baseline-authorize-watch.service`** (enabled earlier in the same Wave 4 pass) — shares
  the same `@hermes-ops-ctl` control-identity pattern and FleetOps room as this guard did, but is
  functionally unrelated (routes node-baseline security recommendations, not session caps); not
  affected by this removal.
- **`tools/hermes-nous-judge.py`, `tools/hermes-wiki-checkin-trigger.sh`** — each cites this
  guard's poll/cap/state-file pattern or its `!new`-via-dedicated-identity pattern as a *design
  precedent* in a comment, not a functional call into it. Left untouched; the comments now refer
  to an archived file, same as other precedent-citing comments elsewhere in this codebase do for
  other archived capabilities.
- **`tools/hermes-node-health.py`** — already listed this guard among four "now-dormant S8
  daemons" it expects to be gone; this decommission makes that expectation permanently true,
  nothing to change there.

## Updated to reflect the retirement, not just left stale

- **`tools/hermes-memory.py`** (version bump, own changelog entry) — the header's "do not retire
  that guard until..." instruction rewritten past tense: bar cleared, guard retired, date and
  method recorded.
- **`infra/hermes-memory/README.md`** (version bump) — §0/§3 updated the same way.
- **`HermesAgentV5/CLAUDE.md`** (version bump, Revision History row) — records the decommission.
- **`HermesAgentV6/V5_CAPABILITY_REIMPLEMENTATION_PLAN.md`** — Session-Cap-Guard's Decision column
  flipped `Target` → `Drop`.
- **`HermesAgentV6/Migration_Plan.md`** — Wave 4's own Session-Cap-Guard item resolved (retired,
  not restored); this was the wave's last open item, so its phase-status row closes `done`.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-08 | Created as part of this decommission. |
