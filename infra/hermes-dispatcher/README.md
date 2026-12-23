# hermes-dispatcher — recreate checklist

**Version:** 1.4.0

HermesAgentV6/V7's dispatcher: an OpenAI-compatible LAN endpoint, standing in for V5's retired
`hermes-router.py`. Not to be confused with `../hermes-dispatch/`, V5's `dispatch` Buzz-topic
classifier — same word, two unrelated systems (one predates V6 entirely).

**Live host as of 2026-12-22: Spark0** (`10.129.1.14:8080`) — relocated from HomeD13
(`10.129.1.16:8080`), full account in `CLAUDE.md`'s entries for 2026-12-21/22. HomeD13's old trio
(`hermes-dispatcher.service`/`hermes-dispatch-vllm.service`) was stopped+disabled at cutover, kept
as a rollback path, then actually removed from HomeD13's disk — unit files, the `dispatch`-topic
Buzz classifier's own `hermes-dispatch.service`, and the `/opt/hermes-dispatch/` vLLM
venv/HF-cache — in a later, direct-operator-requested fleet-wide sweep for outdated roles/services
still on disk (`CLAUDE.md`'s entry for this date). §0a below is the current, live Spark0 setup; §0
(HomeD13) is now historical reference only — nothing there can be recreated by copying a live
host anymore, only by re-reading this section's own description.

## 0a. Components (current — Spark0)

| Component | Host | What it is |
|---|---|---|
| `dispatcher.py` | Spark0 | The dispatcher itself — `0.0.0.0:8080`, OpenAI-compatible. As of 2.0.0 (2026-12-22, direct operator role-naming-honesty request), the role set is exactly four honest names: `polymath` (the shared GLM-5.3-Flash TensorFold TP2 backend — the seven legacy V5 names that used to alias onto it, `super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst`, are no longer accepted at all, not even as a mask), `dispatch` (this host's own local llama.cpp, Hermes-4.3-36B, native 128K+ context, no YaRN — see `CLAUDE.md` 1.46.0 for why this replaced HomeD13's old Qwen3-8B/vLLM backend), `author`, and `observer`. Any other role name, including every retired one, gets a fail-closed 400. Standing health monitor polls GLM's rank-0 `/health` every 60s, escalates via `hermes_alert_common` after 2 consecutive failures. |
| `hermes-dispatcher.service` (tracked here as `hermes-dispatcher-spark0.service`) | Spark0 | Its systemd unit. `Environment=MATRIX_HOMESERVER=http://10.129.1.15:6167` is required — `hermes_alert_common.py`'s loopback default (`127.0.0.1:6167`) only resolves on `spark1`, the node actually running `continuwuity`. |
| `hermes-dispatch-llama.service` | Spark0 | The `dispatch` role's own backend — llama.cpp, Hermes-4.3-36B-Q8_0, `--ctx-size 131072 --jinja --reasoning off`. Reasoning suppressed server-side via the flag, not via a `chat_template_kwargs` request field (that was a vLLM+Qwen3-specific extension the old backend needed). |
| `hermes-author-llama.service` (`start-author-spark0.sh`) | Spark0 | The `author` role's own backend (HermesAgentV7 Author seat, `IMPLEMENTATION_PLAN.md` §3/§4 item 5) — llama.cpp, `huihui-ai/Huihui-GLM-4.7-Flash-abliterated` Q4_K_M, loopback `:8113`, `--ctx-size 32768 --jinja --reasoning off`. One checkpoint for both the creative/evaluation job and the general-purpose abliterated text-generation requirement, "attempt first" per the operator's own decision. Picked by real-evidence check, not a fresh bake-off: this checkpoint already ran live in this fleet as the `super` role for real async production work (Canary/pfSense/game-abuse analysis, news-digest summarization — `FLEET_BENCHMARK_DESIGN.md` 1.13.1, verified live 2026-11-04); weights were already on Spark1, no download needed. The competing named candidate (the original `Huihui-Qwen3.6-35B-A3B-abliterated` `muse` checkpoint) lost its own `fleet_muse_contract` bake-off by the largest gap in that run and its weights no longer exist anywhere in this fleet. Full account: `CLAUDE.md`'s entry for 2026-12-22. |
| `llama-observer.service` (`start-observer.sh`, see `infra/hermes-observer/`) | Spark0 | The `observer` role's own backend — vision/multimodal judge, relocated from spark-2's old `omni` role (same checkpoint, `NVIDIA-Nemotron-3.5-Bolt-74B-A9B` + mmproj, not re-benchmarked). On-demand, loopback `:8114`. Never previously listed in this table despite being live since `dispatcher.py` 1.6.0 — added here as part of the same role-naming-honesty pass that produced 2.0.0, not a new deploy. |

## 0. Components (historical — HomeD13, pre-2026-12-22, removed from disk 2026-12-22)

| Component | Host | What it is |
|---|---|---|
| `dispatcher.py` | HomeD13 | The dispatcher itself — `0.0.0.0:8080`, OpenAI-compatible, aliases seven legacy V5 role names onto the shared GLM-5.3-Flash backend, answers `dispatch` directly from this host's own local vLLM. Standing health monitor polls GLM's rank-0 `/health` every 60s, escalates via `hermes_alert_common` after 2 consecutive failures. |
| `hermes-dispatcher.service` | HomeD13 | Its systemd unit. `Environment=MATRIX_HOMESERVER=http://10.129.1.15:6167` is required — `hermes_alert_common.py`'s loopback default (`127.0.0.1:6167`) only resolves on `spark`, the node actually running `continuwuity`. Without it, every alert from this service's health monitor silently fails with `Connection refused` (found live 2026-12-08, during the GLM-5.3-Flash outage this was supposed to catch — see `Migration_Plan.md` 1.20.0). |
| `hermes-dispatch-vllm.service` | HomeD13 | The `dispatch` role's own backend — vLLM, Qwen3-8B-AWQ. Needs `--enable-auto-tool-choice --tool-call-parser hermes` for real tool-calling conversations; without it, any request carrying a `tools` array gets a flat 400 from vLLM, which this dispatcher surfaces as a misleading 502 (`Migration_Plan.md` 1.16.0). |

## 1. Deploy

```bash
sudo cp dispatcher.py /opt/hermes-dispatch/dispatcher.py
sudo cp hermes-dispatcher-spark0.service hermes-dispatch-llama.service hermes-author-llama.service /etc/systemd/system/
sudo cp ../hermes-observer/llama-observer.service /etc/systemd/system/
sudo cp start-dispatch-spark0.sh start-author-spark0.sh /opt/llama.cpp/
sudo cp ../hermes-observer/start-observer.sh /opt/llama.cpp/
sudo systemctl daemon-reload
sudo systemctl restart hermes-dispatcher hermes-dispatch-llama hermes-author-llama
```

(`llama-observer.service` is on-demand — don't `restart` it here; it starts itself on first real
request via `hermes-model-wake-worker.py`, same as `hermes-author-llama.service` does.)

`dispatcher.py` runs from a dedicated venv at `/opt/hermes-dispatch/venv/` (not tracked here —
rebuild from whatever `requirements.txt` the live checkout has at deploy time, not pinned here).

## 2. Verify

```bash
curl -s http://10.129.1.14:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"polymath","messages":[{"role":"user","content":"Say OK and nothing else."}],"max_tokens":10}'
```

Expect a real completion routed through to GLM-5.3-Flash (`model` in the response will read
`GLM-5.3-Flash`, not `polymath` — the name is resolved server-side). Swap `"model":"author"` to
test the local Author backend instead (response `model` field will read the GGUF's own file path,
same as `dispatch` does). A request with `"model":"super"` (or any other retired name) should get
a clean 400, not a silent redirect — that's the fix this version exists to make, so it's worth
checking on purpose, not just assuming.

## 3. Known gaps

- No diagnostic-log rotation on `/opt/hermes-dispatch/400-debug.log` — grows unboundedly, flagged
  not fixed (`Migration_Plan.md` 1.19.0).
- `venv/` isn't tracked here; a clean rebuild's exact dependency set isn't pinned anywhere yet.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-08 | Initial check-in, direct operator request — closes a gap flagged twice before (`Migration_Plan.md` 1.16.0, 1.19.0: this component had no git-tracked source anywhere in V5 or V6). `dispatcher.py`, `hermes-dispatcher.service`, and `hermes-dispatch-vllm.service` added as deployed, already carrying several live fixes made before this directory existed (see `dispatcher.py`'s own 1.0.0 changelog comment for the full list). |
| 1.1.0 | 2026-12-22 | Direct operator instruction to move "the Hermes instance" from HomeD13 to Spark0 — this closes the final cutover step `CLAUDE.md` 1.46.0 had deliberately left open pending its own go-ahead. All ~18 live fleet callers (systemd units on spark1, PiG/OpenCode on PMWin11, the Matrix gateway's config on spark1) repointed from `10.129.1.16:8080` to `10.129.1.14:8080`; full account in `CLAUDE.md`'s entry for this date. Added §0a describing the current live Spark0 setup; §0 (HomeD13) kept as historical/rollback reference rather than deleted, since the old trio is stopped+disabled, not removed. Verify example in §2 updated to the new address. |
| 1.2.0 | 2026-12-22 | Added the `author` role — HermesAgentV7's Author seat, a new local-only backend class alongside `dispatch`, following up on `IMPLEMENTATION_PLAN.md` §4 item 5's "attempt first" decision. `dispatcher.py` 1.3.0, new `start-author-spark0.sh`/`hermes-author-llama.service` tracked here. §0a's component table and §1/§2 deploy/verify steps updated to match. Full real-evidence account (why this checkpoint over the plan's other named candidate, and a documentation-conflation finding about the plan's own citation) in `dispatcher.py`'s own 1.3.0 changelog and `CLAUDE.md`'s entry for this date. |
| 1.3.0 | 2026-12-22 | Direct operator request, same day, broader in scope: a fleet-wide sweep for outdated roles/services still on disk found HomeD13's old trio (and the `dispatch`-topic Buzz classifier's own separate `hermes-dispatch.service`) still stopped+disabled from 1.1.0's cutover but never actually removed — all three unit files, the `/opt/hermes-dispatch/` vLLM venv/HF-cache (9.4G), and their config deleted from HomeD13's live disk this time. §0's intro text and header updated to reflect that it is now purely historical, no longer a live rollback path. Full account, including every other role/service this same sweep touched fleet-wide, in `CLAUDE.md`'s own entry for this date. |
| 1.4.0 | 2026-12-22 | Direct operator request, same day, fleet-wide role-naming honesty pass: `dispatcher.py` 2.0.0 dropped the seven legacy V5 alias names (`super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst`) outright — they had quietly consolidated onto the shared GLM-5.3-Flash backend under different names, and continuing to accept them was masking, not routing. `polymath` is the one honest name for that backend now; `observer` (already live since `dispatcher.py` 1.6.0 but never previously documented here) added to §0a's component table. §2's verify example updated from `super` to `polymath`, with a new check that a retired name now gets a clean 400. Full account, including every other file this same pass touched fleet-wide, in `CLAUDE.md`'s own entry for this date. |
