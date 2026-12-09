# hermes-presenter — recreate checklist

**Version:** 1.1.0

The fleet's one interactive voice, thin (HermesAgentV5 S7, `../../HermesAgentV5/IMPLEMENTATION_PLAN.md`).
**Builds the seam, not the voice** — no styling model call exists yet; every reply is passthrough
(operator direction, deferred as a separate decision — see the plan's §4.4). Note: this section
describes the 1.0.0/S7 state; `hermes-presenter.py` has since grown a real styling pass
(`style_reply()`, §1.5 on) and other features this file was never updated to cover — see that
file's own version header for the real current behavior. §1.2.0 below documents one specific,
previously-silent bug in that styling pass, found and fixed 2026-12-08; it does not attempt to
bring the rest of this file current.

## 1.2.0 (2026-12-08) — styling pass was silently dead since the V6 router retirement

`style_reply()` posts to `{ROUTER_URL}/v1/chat/completions`, and `ROUTER_URL` had no override in
this unit — it fell back to the code's own stale default, `http://127.0.0.1:8080`, the old V5
`hermes-router.py`'s address, retired earlier in the V6 migration. Every styling call failed with
`Connection refused` and fell back to raw text (`style_reply()`'s own fail-open design, by
construction never user-visible, never alerting) — found live only by reading this service's own
journal after an unrelated test. `hermes-status.service` already carries the correct override
(`ROUTER_URL=http://10.129.1.16:8080`, HomeD13, the real V6 dispatcher's OpenAI-compatible
endpoint) for its own `modelreport` source; this unit never got the same fix when that one did.
Added the identical `Environment=` line here. Verified live: the dispatcher endpoint answers a
real `model: "dispatch"` chat-completion request correctly; a user-sent chat-shaped reply through
Matrix was not separately re-verified in this pass (would have required sending as a real human
account), but the only thing that changed is the destination address the already-tested code
calls.

## 1. Matrix account

Already provisioned this stage, following `infra/continuwuity/README.md` §4's own recipe exactly
(temporarily flip `allow_registration = true`, register via the config's `registration_token`,
flip it back, restart): `@hermes-presenter:spark`, credentials in the `matrix-presenter` vault
item (`username` = full user ID, `password` = access token, `homeserver` field).

## 2. Deploy

```bash
sudo cp hermes-presenter.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-presenter
```

No inbound port — long-polls Matrix `/sync`, calls Buzz/hermes-memory outbound only. No ufw rule.

## 3. Verify — invite it to a room and watch the seam work

Nothing subscribes to any specialist topic yet (S6's own state), so a real request will time out
after `TASK_TIMEOUT_SECONDS` (default 300s) with an honest "no specialist responded" message —
expected, not a defect. To verify the full mechanism without waiting on a real specialist,
complete a task manually the way a future one eventually will:

```bash
# 1. Invite @hermes-presenter:spark to a room, send it any text message, let it dispatch.
# 2. Find the task_id it created (its own log line names it).
MT="$(vault-get-secret.sh memory-token password)"
curl -s -X POST http://10.129.1.15:8102/turns -H "Authorization: Bearer $MT" \
  -H 'Content-Type: application/json' \
  -d '{"task_id":"<task_id>","agent":"code","role":"assistant","raw":"raw result","presented":"styled result"}'
curl -s -X POST http://10.129.1.15:8102/tasks -H "Authorization: Bearer $MT" \
  -H 'Content-Type: application/json' -d '{"id":"<task_id>","agent":"code","state":"done"}'
# 3. Within POLL_SECONDS, the presenter posts "styled result" back into the room.
```

## 4. What's still ahead

- No styling pass. `format_reply()` is pure passthrough plus an optional debug prefix
  (`DEBUG_ATTRIBUTION=1` → `[dispatch→code] ...`), off by default.
- Sintra's and Amy's gateways are untouched — this is a parallel, independently-verifiable path,
  not yet anything real users are routed through. That's S8.
- `agent_state` entries this process writes (`pending:<task_id>`) are never deleted, only marked
  `delivered`. Harmless clutter for now; pruning is a later-stage concern if it ever matters.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-08-29 | Initial version — S7: `hermes-presenter.py` built and deployed, Matrix account provisioned, verified end to end with a manually-completed task. |
| 1.1.0 | 2026-12-08 | Found live while reviewing a round of user test messages in the new "Fleet Tools" room: this unit had no `ROUTER_URL` override, so `style_reply()`'s styling pass had been silently failing against the retired V5 router's old address and falling back to raw text since the V6 migration, unnoticed because the fallback is fail-open by design. Added `Environment="ROUTER_URL=http://10.129.1.16:8080"`, matching `hermes-status.service`'s already-correct override for the same real dispatcher endpoint. Deployed and restarted live on `dgx-spark`; the endpoint itself verified directly with a real chat-completion request. |
