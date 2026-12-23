# hermes-dispatch — recreate checklist

**Version:** 2.0.0

The routing decision, extracted from each persona's own gateway turn (HermesAgentV5 S6,
`../../HermesAgentV5/IMPLEMENTATION_PLAN.md`). Outbound-only — polls Buzz, calls the router,
calls hermes-memory — so no inbound port, no ufw rule.

> **Live location as of 2026-12-22: Spark0**, confirmed via a real running process
> (`/home/pmoney/HermesAgentV5/tools/hermes-dispatch.py`, PPID 1, `systemctl` unit
> `hermes-dispatch.service` — the repo tracks this exact content under
> `hermes-dispatch-spark0.service` instead, the same repo-vs-deploy naming mismatch
> `infra/hermes-dispatcher/README.md`'s own 1.58.0-era note already flags for its sibling unit;
> not fixed here either, out of scope). Deployed with `Environment="BUZZ_URL=..."` /
> `Environment="MEMORY_URL=..."` pointed at Spark1 and a `CAD_ENABLED=1` drop-in
> (`infra/hermes-cad/README.md`). **§3 and §4 below describe an earlier deployment (Spark1,
> `dispatch` role = `Qwen3.6-35B-A3B-UD-Q4_K_M` on port 8097) that no longer exists — kept for
> historical/recreate reference only, not current fact.** The `dispatch` *role* itself is alive
> and current, just relocated twice since (→ HomeD13/vLLM, → **Spark0**/Hermes-4.3-36B/llama.cpp —
> `CLAUDE.md` 1.46.0/1.49.0); this classifier calls whichever backend the OpenAI-compatible
> dispatcher currently fronts, so it never needed its own code change across either move.

## 1. Deploy

```bash
sudo cp hermes-dispatch-spark0.service /etc/systemd/system/hermes-dispatch.service
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-dispatch
```

(`hermes-dispatch.service` in this directory is the original V5/Spark1 version, kept for
historical reference — deploy `hermes-dispatch-spark0.service`'s content instead, as above.)

Requires `buzz-token` and `memory-token` (already provisioned, S2/S3) plus `guard-token`
(S5) — no new vault items for this stage.

## 2. Verify — publish a pointer envelope by hand, watch it route

Nothing publishes to the `dispatch` Buzz topic in production yet (S7's presenter and S8's
cutover do that). Verify the pipeline directly:

```bash
BT="$(vault-get-secret.sh buzz-token password)"
MT="$(vault-get-secret.sh memory-token password)"

# 1. Put raw text somewhere hermes-memory can hydrate it from.
TURN=$(curl -s -X POST http://10.129.1.15:8102/turns -H "Authorization: Bearer $MT" \
  -H 'Content-Type: application/json' \
  -d '{"task_id":"verify-s6","agent":"verify","role":"user","raw":"Can you review this Python function for bugs?"}')
echo "$TURN"   # {"id": N, "task_id": "verify-s6"}

# 2. Publish the pointer envelope to the dispatch topic — no inline content.
curl -s -X POST http://10.129.1.15:8101/messages -H "Authorization: Bearer $BT" \
  -H 'Content-Type: application/json' \
  -d '{"from":"sintra","topic":"dispatch","task_id":"verify-s6","memory_ref":"turn:N"}'

# 3. Watch it land on the chosen topic (poll a few seconds later).
curl -s -H "Authorization: Bearer $BT" 'http://10.129.1.15:8101/messages/poll?topic=code&since=0'

# 4. Confirm the task's state updated in hermes-memory.
curl -s http://10.129.1.15:8102/tasks/verify-s6 -H "Authorization: Bearer $MT"
```

Expect: the pointer lands on `code` (a code-review request), the task's `state` becomes
`dispatched` with `topic: "code"`, and no inline content ever appears in the Buzz message body —
only `task_id`/`memory_ref`.

## 3. What's still ahead (historical — describes the Spark1 deployment, retired; see the banner above)

- No real specialist subscribes to `retrieve`/`screen`/`logs`/`train` yet — dispatched pointers sit
  unclaimed until something does (`code`/`vision` have a real consumer via the coder/vision-review
  path, `media` has been served by `hermes-media.py` since S10). Filling the rest is later work,
  not a defect here.
- `dispatch` role runs `Qwen3.6-35B-A3B-UD-Q4_K_M.gguf` (stock), not the target's proposed Q8
  (already on disk, zero download cost) — a follow-up, not a blocker. Verified live 2026-11-04:
  spark `:8097`, `--ctx-size 65536 --parallel 4 --reasoning off`. Its `llama-dispatch.service` and
  `start-dispatch.sh` are tracked in this directory as of 2026-11-04, copied from spark as deployed
  (installed at `/etc/systemd/system/` and `/opt/llama.cpp/`).
- Port 8097 stays, though `nano` (and its `:8088`) was retired in S13 — moving dispatch onto
  `:8088` was deferred as cosmetic (`tools/hermes-router.py`'s `ROLES` comment).

## 4. Failover (S12, target §11.2) — historical, the standby mechanism below is confirmed dead

`hermes-dispatch-standby-check.timer` on spark-2 is `disabled`/`inactive` (confirmed live,
2026-12-22) — this whole rung-2/rung-3 scheme assumed the Spark1 deployment above and was never
rebuilt for Spark0. The classifier's own systemd `Restart=always` (rung 1) is still real and
current; nothing below it is.

Rung 1 (systemd auto-restart) is already the deployed `.service` file above (`Restart=always`,
`RestartSec=10`) — handles a crash, not a hang or a full Node A outage.

Rung 2 (idle standby on Forge, alerting on heartbeat loss) is `hermes-dispatch-standby-check.sh` +
`hermes-dispatch-standby-check.service`/`.timer`, deployed **on spark-2**, polling every 2 minutes:

```bash
# On spark-2:
sudo cp hermes-dispatch-standby-check.service hermes-dispatch-standby-check.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-dispatch-standby-check.timer
```

One firewall opening, on **spark**, narrowly scoped to spark-2's IP — the same shape as every
existing cross-node role rule from S1, not a new precedent:

```bash
sudo ufw allow from 10.129.1.17 to any port 8097 proto tcp comment 'HermesAgentV5 S12: standby dispatch failover, Forge -> dispatch model'
```

It deliberately does not open `hermes-router`'s own `:8080` cross-node — that port is loopback-only
*and has no bearer-auth of its own* (its whole security boundary is the bind address), unlike every
other service in this fleet. A standby instead calls the `dispatch` role's own `llama-server` port
directly via `DISPATCH_CHAT_URL`, the same "talk to the backend, not the router" shape S11's
benchmark harness already established for the identical reason.

**Detection is automatic. Promotion is one command a human runs, not an automatic action** — same
call this fleet has made everywhere else a live-topology change has real blast radius (pfSense
stays read-only, `hermes-forge-residency.py`'s drain/restore stays a CLI, S8's account
deactivations stayed manual). Buzz's claim exclusivity makes two simultaneously-active dispatchers
*safe* (no double-processing), but safe isn't the bar used elsewhere in this fleet for "so just
automate it." When `hermes-dispatch-standby-check.sh` alerts a stale heartbeat, its FleetOps notice
includes the exact command:

```bash
ssh spark-2 'cd ~/HermesAgentV5 && CLAIMANT=hermes-dispatch-standby \
  ROUTER_URL=http://10.129.1.15:8080 \
  DISPATCH_CHAT_URL=http://10.129.1.15:8097/v1/chat/completions \
  BUZZ_URL=http://10.129.1.15:8101 MEMORY_URL=http://10.129.1.15:8102 GUARD_URL=http://10.129.1.15:8096 \
  BUZZ_TOKEN=$(./tools/vault-get-secret.sh buzz-token password) \
  MEMORY_TOKEN=$(./tools/vault-get-secret.sh memory-token password) \
  GUARD_TOKEN=$(./tools/vault-get-secret.sh guard-token password) \
  python3 tools/hermes-dispatch.py'
```

`ROUTER_URL` is passed through even though `DISPATCH_CHAT_URL` overrides the one call that would
otherwise use it — kept for clarity/log messages only in this mode, harmless either way.

**Standing back down** once the primary on Watch recovers: `Ctrl-C` the standby process (or
`systemctl stop` it, if it was ever promoted to a real unit rather than run ad hoc — not done by
default, on purpose, so a promotion doesn't quietly become permanent infrastructure by accident).
Both instances write the same heartbeat key with a different `value` (`hermes-dispatch` vs.
`hermes-dispatch-standby`), so `curl .../state/dispatch/heartbeat` always shows which one is
currently live.

Rung 3 (any node can respawn a replacement, resyncing from `results`) needed no new code — S6's
non-negotiable #3 (dispatch holds no routing state anywhere but Buzz/hermes-memory) already
guarantees it structurally. Live-verified as part of S12: the promotion command above *is* rung 3's
proof, run for real against a stopped primary — see `IMPLEMENTATION_PLAN.md`'s S12 section for the
actual test transcript.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.1.1 | 2026-08-30 | HermesAgentV5 consolidation: Usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 1.0.0 | 2026-08-29 | Initial version — S6: `hermes-dispatch.py` built and deployed, verified end to end with a manually-published pointer envelope. |
| 1.1.0 | 2026-08-29 | S12: failover up target §11.2's escalation ladder. Added §4 (heartbeat-based standby detection on Forge, manual promotion command, why promotion isn't automatic). Corrected §3's stale claim that no specialist topic has a real subscriber — `media` has since S10. |
| 1.2.0 | 2026-11-04 | Model-assumption sweep: §3 now names the live checkpoint (`Qwen3.6-35B-A3B-UD-Q4_K_M`, ctx 65536, parallel 4, verified 2026-11-04), notes its unit/start script exist only on spark, and drops the stale "nano until S8" port note (nano retired S13). |
| 1.3.0 | 2026-11-04 | `llama-dispatch.service` and `start-dispatch.sh` now tracked in this directory, copied from spark as deployed. |
| 1.4.0 | 2026-12-22 | `hermes-dispatch.py` 1.7.0: with `CAD_ENABLED=1`, CAD requests go to `media` by rule, before the classifier. Off by default, and then the routing prompt is unchanged. Setup: `infra/hermes-cad/README.md`. |
| 2.0.0 | 2026-12-22 | Direct operator request, part of a fleet-wide sweep for living references to retired roles/locations: this file had never been updated past its original Spark1 deployment, despite the classifier itself having moved to HomeD13 (`CLAUDE.md` 1.18.0) and then to **Spark0** (1.46.0/1.49.0) in between — confirmed live (a real running process, PPID 1, systemd unit `hermes-dispatch.service`, `BUZZ_URL`/`MEMORY_URL` pointed at Spark1, `CAD_ENABLED=1`). Added a banner; §1's deploy command corrected to the current-content file (`hermes-dispatch-spark0.service`, already tracked here since 2026-12-21 but never referenced by §1); §3 and §4 marked historical — §4's standby-failover mechanism confirmed `disabled`/`inactive` on spark-2, never rebuilt for the Spark0 move. Major bump — reframes most of the document from current to historical. |
