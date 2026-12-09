# hermes-dispatcher — recreate checklist

**Version:** 1.0.0

HermesAgentV6's dispatcher: an OpenAI-compatible LAN endpoint on `homed13`, standing in for V5's
retired `hermes-router.py`. Not to be confused with `../hermes-dispatch/`, V5's `dispatch` Buzz-topic
classifier — same word, two unrelated systems (one predates V6 entirely).

## 0. Components

| Component | Host | What it is |
|---|---|---|
| `dispatcher.py` | HomeD13 | The dispatcher itself — `0.0.0.0:8080`, OpenAI-compatible, aliases seven legacy V5 role names onto the shared GLM-5.3-Flash backend, answers `dispatch` directly from this host's own local vLLM. Standing health monitor polls GLM's rank-0 `/health` every 60s, escalates via `hermes_alert_common` after 2 consecutive failures. |
| `hermes-dispatcher.service` | HomeD13 | Its systemd unit. `Environment=MATRIX_HOMESERVER=http://10.129.1.15:6167` is required — `hermes_alert_common.py`'s loopback default (`127.0.0.1:6167`) only resolves on `spark`, the node actually running `continuwuity`. Without it, every alert from this service's health monitor silently fails with `Connection refused` (found live 2026-12-08, during the GLM-5.3-Flash outage this was supposed to catch — see `Migration_Plan.md` 1.20.0). |
| `hermes-dispatch-vllm.service` | HomeD13 | The `dispatch` role's own backend — vLLM, Qwen3-8B-AWQ. Needs `--enable-auto-tool-choice --tool-call-parser hermes` for real tool-calling conversations; without it, any request carrying a `tools` array gets a flat 400 from vLLM, which this dispatcher surfaces as a misleading 502 (`Migration_Plan.md` 1.16.0). |

## 1. Deploy

```bash
sudo cp dispatcher.py /opt/hermes-dispatch/dispatcher.py
sudo cp hermes-dispatcher.service hermes-dispatch-vllm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart hermes-dispatcher hermes-dispatch-vllm
```

`dispatcher.py` runs from a dedicated venv at `/opt/hermes-dispatch/venv/` (not tracked here —
rebuild from whatever `requirements.txt` the live checkout has at deploy time, not pinned here).

## 2. Verify

```bash
curl -s http://10.129.1.16:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"super","messages":[{"role":"user","content":"Say OK and nothing else."}],"max_tokens":10}'
```

Expect a real completion routed through to GLM-5.3-Flash (`model` in the response will read
`GLM-5.3-Flash`, not `super` — the alias is resolved server-side).

## 3. Known gaps

- No diagnostic-log rotation on `/opt/hermes-dispatch/400-debug.log` — grows unboundedly, flagged
  not fixed (`Migration_Plan.md` 1.19.0).
- `venv/` isn't tracked here; a clean rebuild's exact dependency set isn't pinned anywhere yet.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-08 | Initial check-in, direct operator request — closes a gap flagged twice before (`Migration_Plan.md` 1.16.0, 1.19.0: this component had no git-tracked source anywhere in V5 or V6). `dispatcher.py`, `hermes-dispatcher.service`, and `hermes-dispatch-vllm.service` added as deployed, already carrying several live fixes made before this directory existed (see `dispatcher.py`'s own 1.0.0 changelog comment for the full list). |
