# Decommission index

**Version:** 1.0.0

Everything in this directory moved here on 2026-12-05, direct operator instruction: stop all nine
Minecraft bots, decommission and archive every file/service/plan that existed only to support
them, delete the bot-sandbox Minecraft server instance itself, and prevent any of it from
restarting — while leaving every capability for running and administering the **default,
human-player** Minecraft world (`minecraft-neoforge.service` on `192.168.1.221`) completely
intact. This is a full, final decommission of the fleet this project built, not a restructure like
`../minecraft-bots-archive-11-2026/`'s own move (see that directory's own `ARCHIVE_INDEX.md`,
carried forward unchanged below) — nothing from this generation stays live anywhere.

`MINECRAFT_BOTS_RESTART_PLAN.md` (in this directory) records the full history of the fleet this
decommission ends, including its own final phase entry describing this exact action. This file is
only a map of where things landed and what was deleted outright instead of archived.

## What moved here

| Archive path | What it was |
|---|---|
| Everything at this directory's root that isn't listed below (the ~90 files of `services/minecraft-bots/`: `index.js`, `skills.js`, `commands.js`, `modes.js`, `world.js`, `curriculum.js`, `base-goals.js`, `shelter-skills.js`, `ranching-skills.js`, `progression-skills.js`, `pathfinding.js`, `swim-movements.js`, `arbiter.js`, `equipment.js`, `shelter.js`, `action-vocab.js`, `faults.js`, `buzz.js`, `matrix.js`, `roles.js`, `run-bot.sh`, `README.md`, `ARCHIVE_INDEX.md` (the Nov-2026 one), `tests/`, `history/`) | The live bot runtime, in the exact state it was decommissioned in |
| `MINECRAFT_BOTS_RESTART_PLAN.md`, `MINECRAFT_SERVER_UPGRADE_PLAN.md` (misleadingly named — its content is the bot server, not the default world), `MINECRAFT_PROXY_TRAVEL_PLAN.md` (archived whole — its entire subject, default↔bot-world travel via a Velocity proxy, is moot now that both are gone) | Root-level plan docs |
| `agents/minecraft-common.json`, `agents/minecraft-{amy,babs,bob,dale,luke,mark,mayor,nell,wade}/`, `agents/minecraft-mbprobe/` | The 9 bot personas, their shared prompt preamble, and the `live-bot.test.mjs` probe persona |
| `docs/minecraft-bots-history.md`, `docs/2026-09-24-minecraft-bots-review.md`, `docs/2026-09-24-minecraft-bots-repro.mjs`, `docs/minecraft-local-agent-evaluation.md` | Change history, a past code review + its repro script, and a research review comparing this fleet against other local-model Minecraft agent projects |
| `infra/minecraft-bots/`, `infra/minecraft-bots-backup/`, `infra/minecraft-bots-mobcap/`, `infra/minecraft-bots-tests/`, `infra/minecraft-bots-triage/`, `infra/minecraft-bots-activity-log/`, `infra/minecraft-rag-server/`, `infra/hermes-minecraft-bots-{control,history,status}/` | Deployed systemd unit files + install docs for the bot clients and their supporting services |
| `infra/firmament-observability/grafana/dashboards/{minecraft-bots.json,minecraft.json}` | Both confirmed bot-sandbox dashboards (the second is titled "Firmament — Minecraft bot sandbox" despite its generic filename) |
| `tools/minecraft-handshake-injector.py`, `tools/minecraft-handshake-relay.py`, `tools/hermes-minecraft-triage.py`, `tools/hermes-minecraft-rag-server.py`, `tools/hermes-rag-search-minecraft.py`, `tools/hermes-rag-ingest-minecraft.py`, `tools/hermes-minecraft-bots-{control,history,status}.py`, `tools/hermes-minecraft-bots-stop-all.sh` | Bot-only tool scripts |

## What was deleted outright, not archived

Live infrastructure installs, not repo-tracked files — archiving them wasn't possible or
meaningful:
- The bot-sandbox Minecraft server instance itself: `/home/zomboid-admin/minecraft-bots/` on
  `192.168.1.221` (world files, server jar, ~20 reseed/restore-point backups, configs). Deleted
  outright, no backup taken first — direct operator decision.
- The Velocity proxy: `/opt/velocity/` on the same box (disabled trial, never went live). Removed
  entirely rather than just stripping its bot-world backend entry, since its only purpose was
  bridging default↔bot-world travel — direct operator decision.
- Every systemd unit on `192.168.1.221`, `dgx-spark`, and `dgx-spark2` that ran any of the above:
  stopped, disabled, and its unit file removed (not just stopped — several had `Restart=always` or
  their own timers, so removal was the only way to actually prevent a restart).

## Surgically trimmed, not archived (shared files, default-world capability kept intact)

These files served both the bot fleet and default-world/host-level purposes; only the bot-specific
sections were removed, in place, not moved here: `tools/hermes-minecraft-admin.py`,
`tools/hermes-game-admin.py`, `skills/minecraft-admin/SKILL.md`,
`infra/firmament-observability/prometheus/prometheus.yml`,
`infra/firmament-observability/prometheus/rules/firmament.yml`,
`infra/firmament-observability/README.md`, `FARMERS_DELIGHT_EQUIVALENT_PLAN.md`,
`tools/hermes-game-server-monitor.py`, `skills/game-server-monitor/SKILL.md`,
`tools/hermes-fleetops-ui.py`, `tools/hermes-self-repair-bridge.py`, `tools/hermes-buzz.py`,
`tools/hermes-rag-mcp.py`, `infra/hermes-fleetops-ui/README.md`, `CLAUDE.md` (both copies),
`AGENTS.md`. Each has its own Revision History entry (where it carries one) recording the removal.

## Confirmed untouched

The default, human-player Minecraft world — `minecraft-neoforge.service` + `/opt/minecraft-neoforge/`
on `192.168.1.221`, port 25565 — was confirmed still running, unaffected, both before and after
every step above. `minecraft-backup.service/.timer`, `minecraft-monitor.service`,
`tools/hermes-minecraft-backup-pull.py` + `infra/hermes-minecraft-backup-pull/`,
`MINECRAFT_NEOFORGE_EVALUATION.md`, `tools/minecraft-chests/`, `services/minecraft-axis-hud/`, and
`services/minecraft-closest-finder/` were never touched.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-05 | Created as part of the full botworld decommission. |
