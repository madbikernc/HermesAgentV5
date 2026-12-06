# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-06, direct operator instruction, following a
read-only audit that found these 4 scheduled jobs still fully live despite being marked `Defer` in
`HermesAgentV6/V5_CAPABILITY_REIMPLEMENTATION_PLAN.md`. The operator chose to decommission them
now regardless of V6's own timeline. This is the first (smallest) of 3 phases of that decision —
see `HermesAgentV6/Revision_Histories.md`'s `V5_CAPABILITY_REIMPLEMENTATION_PLAN.md` section for
the other two (HermesGuard, Self-Repair Pipeline).

## What moved here

| Archive path | What it was |
|---|---|
| `tools/hermes-model-scout.py`, `-wrapper.sh`, `-gate.py`, `-gate-wrapper.sh` | Daily model-discovery scheduled job + its own always-on `Restart=always` FleetOps-decision-gate daemon |
| `infra/hermes-model-scout/README.md`, `.service`, `.timer` (×2 units), `tests/test_model_scout.py` | Its systemd units' repo copies + install docs + tests |
| `tools/hermes-model-watch.py` | Weekly llama.cpp engine-support watch for watched model families |
| `infra/model-watch/README.md`, `alert-state.json`, `.service`, `.timer` | Its systemd units' repo copies + install docs + its small persisted alert-dedup state file |
| `tools/hermes-linodemercury-watch.py` | The **fleet-side puller half** of LinodeMercury Watch (daily security check of the fleet's one external Linode node) |
| `infra/hermes-linodemercury-watch/README.md`, `.service`, `.timer` | Its systemd units' repo copies + install docs |
| `infra/hermes-game-server-monitor/README.md`, `.service`, `.timer` | Just the scheduled job's systemd units + install docs — **not** the script (see below) |

## Explicitly NOT archived — stays live

- **`infra/linodemercury/`** (the Linode-side half: `aide`, `bundle`, `cve-scan`, `lynis` scan
  units that run on the external node itself) — decommissioning the fleet-side puller is small and
  reversible; stopping the Linode-side scans too would reduce that node's own security posture, a
  separate, bigger decision not made here.
- **`tools/hermes-game-server-monitor.py`** — the exact same file backs the still-active, not
  selected for removal, `game-server-monitor` on-demand skill (`skills/game-server-monitor/
  SKILL.md` calls it directly). Only its scheduled-job systemd units were removed; the script
  itself was not moved, edited, or touched.
- **`hermes_alert_common.py`, `hermes_egress_guard.py`** — shared modules `hermes-model-watch.py`
  and `hermes-linodemercury-watch.py` called into; other still-active jobs use these too, so only
  the archived scripts' own calls into them went away, not the modules.
- **`hermes-fleetops-ui.py`** — needed no edit. Its own import of `hermes-model-scout-gate.py`
  already fails closed by design (a `try`/`except` around the import, documented in its own
  comments): with that file now archived, the backlog page's "recommended for benchmarking"
  section simply stops rendering rather than erroring.
- **`hermes_benchmark_common.py`'s `is_promising()`** — becomes harmless dead code now that
  nothing calls it; left in place rather than touched in this pass.
- **`hermes-node-baseline-scan.py`** — shares a recommendation-lifecycle schema in hermes-memory
  with LinodeMercury Watch, but only reads/writes its own rows; unaffected by the puller's removal.

## What was deleted outright, not archived

Live infrastructure installs on `dgx-spark`, not repo-tracked files:
- `/etc/systemd/system/hermes-model-scout.timer`, `.service`, `-gate.service`
- `/etc/systemd/system/hermes-model-watch.timer`, `.service`
- `/etc/systemd/system/hermes-linodemercury-watch.timer`, `.service`
- `/etc/systemd/system/hermes-game-server-monitor.timer`, `.service`

All stopped, disabled, and their installed unit files removed (not just stopped) before this
commit was pulled onto the node.

## Confirmed untouched

`hermes-router.py` (zero references to any of these 4 jobs), the `minecraft-admin`/`zomboid-admin`
skills, `hermes-model-scan.py` (the separate, still-`Target` weekly hardware-fit digest that
`hermes-model-scout.py` reused but did not own), and every other active scheduled job.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-06 | Created as part of this 4-job decommission. |
