# Dual-Persona (Sintra + Amy) Architecture — Decommission Index

**Version:** 1.1.0

Direct operator request, 2026-12-21, surfaced during a fleet-health diagnosis session (see this
repo's `CLAUDE.md` 1.40.0-1.41.0): sweep for every lingering structure tied to the Amy and Sintra
personas — with one explicit exception, the live Matrix "Sintra" identity and its "Fleet" room,
which stays exactly as-is — and for anything not part of a production tool, skill, or requirement:
document, archive, remove.

## Why this whole tree, not just Amy

Everything archived here was built for a **dual-persona mutual-oversight architecture**: two
independent gateway identities (Sintra on `spark`, Amy on `spark-2`) that watched each other,
checked in with each other hourly, nudged each other over Buzz, and could request mechanical
self-remediation on each other's behalf — see `IMPLEMENTATION_PLAN.md` Stages 7, 8, and 10 for the
original design. That architecture has not existed in any live, operating sense since Stage 8
retired both personas' standing roleplay identities. Today there is exactly **one** live gateway
process (`@sintra:spark`, serving the "Fleet" Matrix room as a plain assistant, per `CLAUDE.md`
1.12.0-1.17.0) and it runs as a bare, unsupervised `gateway run` process — not through any of the
systemd units below, all of which were already confirmed `disabled` fleet-wide on both `spark` and
`spark-2` before this pass touched anything. One component (`tools/hermes-wiki-sync.py`) had
already stopped itself in-place at a prior session (its own 1.3.0 changelog: "this script's entire
data model is per-persona... both personas have been retired since S8... re-enable once a real V5
page design exists") — this pass is the final housekeeping step that changelog entry anticipated,
not a new decision.

Every item below was confirmed `disabled`/unreferenced live on `dgx-spark` and/or `dgx-spark2`
(`systemctl is-enabled`, `systemctl list-unit-files`, crontab dumps, and direct file reads) before
being archived — nothing here was stopped as part of this pass; it was already stopped, in most
cases for weeks or months, and simply never swept up.

## What's archived here

| Original location | Contents | Why dead |
|---|---|---|
| `session-guardian/` | `hermes-session-guardian-{amy,sintra}.service`, `session-guardian.sh` | Per-persona stuck-session detector. `User=sintra`/`amy` hardcoded; both units disabled fleet-wide. |
| `hermes-fabrication-guard/` | `hermes-fabrication-guard{,-amy}.service`, `hermes-fabrication-guard.sh` | Per-persona fabricated-usage-claim detector. Its own regex still targets "Weaver/Muse" — role names that predate the current V6/V7 naming (Polymath, Conductor, etc.) — and its unit depends on `hermes-router.service`, retired fleet-wide 2026-12-06 (`CLAUDE.md` 1.6.0). Disabled fleet-wide, stale even if re-enabled as-is. |
| `hermes-wiki-sync/` | `hermes-wiki-sync.{service,timer}`, `hermes-wiki-sync.py` | Publishes fleet status to each persona's own wiki page. Already self-stopped at 1.3.0 (see above) — no "Sintra's page"/"Amy's page" to publish to. |
| `hermes-wiki-checkin/` | `README.md`, `hermes-wiki-checkin-{amy,sintra}.timer`, `hermes-wiki-checkin@.service`, `hermes-wiki-checkin-trigger.sh` | Proactive "consider wiki maintenance" nudge, one timer per persona. Disabled fleet-wide; the wiki-sync job it would nudge toward is itself retired above. |
| `hermes-remediate/` | `README.md`, `allowlist.json`, `hermes-remediate-worker@.service`, `hermes-status-exchange-{amy,sintra}.timer`, `hermes-status-exchange@.service`, `hermes-remediate.sh`, `hermes-remediate-worker.py`, `hermes-remediate-worker-wrapper.sh`, `hermes-status-exchange-trigger.sh` | The mutual hourly status-exchange + mechanical self-remediation mechanism itself (Stage 10). Built explicitly "Sintra and Amy check on each other and themselves hourly" — structurally requires two live personas; disabled fleet-wide on both hosts. `allowlist.json` already referenced units from the separately-and-earlier-archived `hermes-session-cap-guard-archive-12-2026/` (1.9.0) — it was already partly dangling before this pass. |
| `hermes-buzz-dual-persona/` | `hermes-buzz-checkin-{amy,sintra}.timer`, `hermes-buzz-checkin@.service`, `hermes-buzz-watch@.service`, `hermes-buzz-checkin-trigger.sh`, `hermes-buzz-watch.sh` | Proactive/reactive "check in with the other identity over Buzz" nudges. Disabled fleet-wide. `tools/hermes-buzz-lockup-check.sh` (**not archived** — stays live) already removed its own sintra/amy-specific checks at its 1.1.0 (explicitly: "both retired with the personas") and keeps only the generic Buzz-reachability check `hermes-dispatch.py`/`hermes-presenter.py` depend on today. |
| `skills-self-remediate/` | `SKILL.md` | The human/persona-facing decision tree for the `hermes-remediate/` mechanism above. Its own description is written entirely in terms of "the other identity" and "the hourly status exchange" — no meaning with one persona and a disabled backing mechanism. No other skill references it. |

## Code changes made in the same pass (not archived, fixed in place)

- **`tools/hermes-fleet-health.py`** (1.11.0) — its `TARGETS` list still carried a live `"Amy"`
  entry reaching `spark-2` over the `spark2-amy` SSH alias. That alias started failing outright on
  2026-12-21 (same `AllowUsers pmoney` lockout `CLAUDE.md` 1.40.0 root-caused for the NFS backup —
  confirmed via `journalctl`: healthy through 2026-12-20, `UNREACHABLE — Permission denied
  (publickey)` from 2026-12-21 on). Replacing it outright (matching 1.9.0's own precedent for the
  since-removed "Sintra" entry) would have silently dropped `dgx-spark2`'s own health from this
  report entirely — a real node, hosting half of the live GLM-5.3-Flash TP2 backend, with **no
  other entry anywhere in `TARGETS` covering it**. Replaced with a `"Spark2"` entry instead,
  reached the same way `"Spark"`/`"HomeD13"` already are: as `pmoney` over the existing `spark2` SSH
  alias (not `spark2-amy`), verified live before trusting it (`ssh spark2 ... hermes-node-health.py
  --format json` → real `Healthy` report, `identity.hostname: "spark-2"`).
- **`infra/hermes-fleetops-ui/tests/test_fleetops_ui.py`** (3.18.0) — its `/status` page fixture
  updated from the `"Amy"` label to `"Spark2"` to match.
- **`tools/hermes-buzz.py`** (2.0.28) — removed `"sintra"`, `"amy"` from `KNOWN_AGENTS`. Confirmed
  no live caller publishes or claims under either identity any longer (every satellite script that
  did is archived above); same removal shape 2.0.26/2.0.27 already used for `screen`/`selfrepair`/
  `operator` once their own only callers were gone.
- **`skills/game-server-monitor/SKILL.md`** (1.1.0) — found incidentally while tracing a stray
  crontab entry below: still claimed "a daily automated check also runs on its own (06:30,
  `hermes-game-server-monitor.timer`...)" — that timer was decommissioned fleet-wide 2026-12-06
  (`CLAUDE.md` 1.5.0, `infra/hermes-scheduled-jobs-archive-12-2026/`) and confirmed absent via
  `systemctl list-unit-files`/`list-timers` on all three hosts today. Corrected to describe the
  script as skill-invoked only, no standing schedule.

## Found only while executing the live cleanup (not covered by the initial sweep)

Three more disabled, persona-dedicated units turned up on the live hosts while removing the
installed copies of everything above — none of them were ever tracked in this repo (created
directly on-host, confirmed via `grep -r` across the full tracked tree finding no unit-file
matches, only prose mentions), so the initial repo-wide sweep had nothing to find them by name:

- **`llama-sintra-core.service`** (`dgx-spark`) — a dedicated local `llama.cpp` server, "GLM-4.7-
  Flash (Sintra default reasoning model)". `disabled`/`inactive`. `IMPLEMENTATION_PLAN.md` itself
  already lists it as "disk, not running" among several other now-superseded per-role local
  backends (`llama-coder`, `llama-muse`, `llama-omni`, `llama-nano` — **not** touched here, not
  persona-named, out of scope). Confirmed superseded: the live Sintra gateway's own
  `~/.hermes/config.yaml` points `base_url` at the real V6 dispatcher (`10.129.1.16:8080`, per
  `CLAUDE.md` 1.10.0), not this port.
- **`llama-amy-core.service`** (`dgx-spark2`) — Amy's counterpart, same model, same reasoning.
  `disabled`.
- **`llama-amy-vision.service`** (`dgx-spark2`) — a second dedicated backend, "Nemotron 3 Nano Omni
  30B-A3B (Amy Vision/Omni, spark-2, Stage 7)". `disabled`.

Reference copies of all three kept at `llama-persona-backends/` in this archive (there was no
tracked source to `git mv`). Their backing scripts (`/opt/llama.cpp/start-{sintra,amy}-core.sh`,
`start-amy-vision.sh`) were deliberately **not** removed from the live hosts — that directory holds
other identities' legitimate start scripts too, and deleting the unit file already prevents any
accidental reactivation via `systemctl`; touching a shared script directory for a cosmetic second
step wasn't worth the added risk.

Also found installed-but-not-yet-removed on `dgx-spark2` at cleanup time (the repo-tracked source
had already been archived above, but the live copy lagged): `hermes-remediate-worker@.service`.
Removed the same way as everything else.

## Live-host cleanup (not tracked in git, done directly)

- **Amy's own crontab on `dgx-spark2`** (`sudo crontab -u amy -l`) carried one entry: `30 6 * * *
  ... /home/amy/HermesAgentV4/tools/hermes-game-server-monitor.py` — at the exact same 06:30 slot as
  the official timer decommissioned in `CLAUDE.md` 1.5.0, pointed at a stale **V4** checkout under
  her own deprecated account's venv. A duplicate leftover of the pre-decommission schedule that the
  1.5.0 sweep's unit/timer check never would have caught (it's a personal crontab, not a systemd
  unit). Removed outright — the real, current `game-server-monitor` skill is invoked interactively,
  on demand, from a live checkout; nothing production depended on this stray daily run.
- **`/etc/sudoers.d/amy-vault` on `dgx-spark2`** — scoped `NOPASSWD` grant letting Amy's own gateway
  wrapper decrypt her sealed Vaultwarden bootstrap credential (`vaultwarden-amy-*`) at process
  start. Her gateway never starts (`hermes-gateway-amy.service` is `disabled`, and no live Amy
  gateway process exists, unlike Sintra's). Removed — nothing decrypts that credential path any
  longer.

## Deliberately left alone — flagged for the operator, not decided here

- **Amy's Unix account, home directory, and `HermesAgentV5`/`HermesAgentV4` checkouts on
  `dgx-spark2`** — not removed. Deleting a Unix account/home directory is irreversible and higher
  blast-radius than anything else in this sweep; every *consumer* of her account that this pass
  could find (backup, health check, Buzz identity, crontab, self-remediate worker) is now gone, but
  the account itself is a separate decision for the operator to make explicitly.
- **`tools/hermes-repo-sync.sh`'s `sync_amy_checkout()`** — left untouched, grouped with the account
  question above rather than decided unilaterally: if the account stays (even dormant), an unsynced
  checkout slowly diverging is worse than one kept current by the existing mechanism; if the account
  later goes, this function goes with it in the same pass.
- **`hermes-gateway.service`/`hermes-gateway-amy.service`** (both `disabled`) — not archived. The
  Sintra unit is adjacent to the one live exception (the Fleet-room persona) rather than dead
  clutter in the same sense as everything above, even though the real process currently runs
  unsupervised outside systemd entirely rather than through this unit. That inconsistency — a
  production Matrix bot with no restart-on-crash, no boot-start — is a real operational gap worth
  the operator's attention separately, but fixing it is a different task than removing dead
  dual-persona scaffolding, so it's noted here, not acted on. The Amy variant is kept physically
  alongside it rather than separated out, since removing one half of a matched pair while leaving
  the other in an ambiguous state seemed more confusing than leaving both for a single later call.
- **`vault-get-secret.sh`'s `email-sintra` vault item**, read live by `hermes-fleet-health.py` for
  report delivery — confirmed a genuinely live, working dependency. Not touched.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-21 | Initial decommission of the dual-persona (Sintra+Amy) mutual-oversight architecture. |
| 1.1.0 | 2026-12-21 | Added the three llama.cpp persona-dedicated backends and dgx-spark2's lagging `hermes-remediate-worker@.service` copy, found only while executing the live-host cleanup (never git-tracked, so the initial sweep had no name to find them by). |
