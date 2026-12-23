# hermes-omni — recreate checklist

**Version:** 3.1.0

> **⚠ RETIRED FOR REAL (2026-12-22) — the 2.0.0 banner below was itself wrong about why, even
> though its underlying observation (the service was inactive) was correct; corrected here rather
> than quietly built on top of.** `llama-omni.service`/port 8091 being inactive at 2.0.0's own
> check was this role's normal on-demand steady state (§2a below, since 1.1.0/2026-11-19), not
> evidence it had been superseded by `hermes-dispatcher.py`'s `omni` GLM alias — those are, and
> always have been, two different things: `omni` in `dispatcher.py`'s `GLM_ALIASES` is a
> text-only legacy name onto the shared TP2 backend; this file describes the real, separate,
> vision-capable `NVIDIA-Nemotron-3.5-Bolt-74B-A9B` + mmproj checkpoint, confirmed still genuinely
> on-demand and callable on spark-2 right up until this version. As of 2026-12-22 it really is
> retired, though: this checkpoint relocated to Spark0 as **Observer** (not duplicated — the
> physical model files, systemd unit, and WAKE_TARGETS entry all moved), routed through
> `hermes-dispatcher.py`'s own `/v1/chat/completions` with `model: "observer"` (a correctly-named
> third role, distinct from both the GLM alias and this file's own history). Full account:
> `infra/hermes-observer/README.md`, `IMPLEMENTATION_PLAN.md` §4 item 13. **Kept in place,
> unarchived, for historical/recreate reference**, same pattern `infra/hermes-tts/README.md`
> already established. **Current source of truth: `infra/hermes-observer/README.md`.** Update
> (2026-12-22, same day, a separate fleet-wide sweep for outdated roles/services still on disk):
> `llama-omni.service`/`hermes-omni-idle-sleep.{service,timer}` themselves — left inactive on
> Spark2 since the relocation above rather than removed — and a stray pre-move backup copy of the
> model+mmproj at `/opt/hermes-models/` (distinct from the production copy that moved to Spark0)
> have now also been deleted from Spark2's live disk. Nothing below this banner describes a
> recreatable live state on Spark2 anymore, only history; `CLAUDE.md`'s own entry for this date
> has the full sweep account.

`omni` — **NVIDIA-Nemotron-3.5-Bolt-74B-A9B (stock)** as of IMPLEMENTATION_PLAN.md S44
(2026-10-27). Previously gemma-4-26B-A4B-it (Google, stock) — replaced after S39's dedicated
`fleet_vision_judge` suite measured the new candidate at precision 0.897, recall 0.963,
false_fail_rate 0.037, against the incumbent's precision 0.846, recall 0.407, false_fail_rate
0.593. Port 8091, `spark-2`. This file closes S35's tracking gap for this one
role, opportunistically, as part of S44 — it, and the live unit's `Description=`, were both
untracked/stale before this (the deployed unit kept naming a *different* prior candidate it hadn't
actually run since 2026-09-24; this file's own `llama-omni.service` corrects that in the same
change it was finally brought under version control).

**On-demand since 2026-11-19** (demoted from always-resident — direct operator request, S39
self-repair coding-capability follow-up). Trigger: a 45.9GiB `coder` candidate
(Qwen3-Coder-Next-UD-Q4_K_M) had nowhere to fit on spark-2 with every backend — `coder2`, `muse`,
and `omni` — pinned either resident or on-demand-but-undisplaceable. Same pattern as `muse`'s own
2026-11-16 demotion: `llama-omni.service`'s `[Install]` section and `Restart=always` are gone (now
`Restart=on-failure`, matching `llama-coder2.service`/`llama-muse.service`) — only the wake
worker's own `sudo systemctl start` should ever bring this backend up now. See §2a below.

**Flagging plainly:** `omni` backs the live `fleet_vision_judge` role — unlike `reflector`'s
idle-sleep timer, this one is a real, exercised path, not a template. A vision-judge call that
lands while `omni` is cold now pays a real wake latency (model load time) it never used to; this
hasn't been measured yet (see §3's open verification item). If that latency becomes a problem for
whatever calls `fleet_vision_judge` in practice, that's a real tradeoff to revisit, not a bug.

## 1. Model file

Model + mmproj already staged on `spark-2` at `/opt/hermes-models/` from the S39
candidate-benchmark run. Copy into production:

```bash
# On spark-2:
cp /opt/hermes-models/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf \
   /mnt/hermes-data/models/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf
cp /opt/hermes-models/mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf \
   /mnt/hermes-data/models/mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf
```

gemma-4-26B-A4B-it-UD-Q4_K_M.gguf and its mmproj are left in place (not deleted) in case this
decision is revisited.

## 2. Backend service

```bash
# On spark-2:
sudo cp start-omni.sh /opt/llama.cpp/start-omni.sh
sudo chmod +x /opt/llama.cpp/start-omni.sh
sudo cp llama-omni.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart llama-omni.service
```

**Verify `start-omni.sh`'s `--reasoning off` against this specific candidate's real behavior
before trusting it as final** — copied from the incumbent's own script on the same "a reasoning
model without it can return empty content" reasoning, not re-derived from a fresh check of this
exact checkpoint.

## 2a. On-demand wake/idle-sleep (2026-11-19)

```bash
# On spark-2:
sudo cp hermes-omni-idle-sleep.service hermes-omni-idle-sleep.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-omni-idle-sleep.timer
sudo systemctl restart hermes-model-wake-worker.service   # picks up the new WAKE_TARGETS entry
```

(`.service`/`.timer` files live in `infra/hermes-router/`, same as every other role's idle-sleep
pair — see that directory's own README §3a.) `hermes-model-wake-worker.py`'s spark-2
`WAKE_TARGETS["omni"]` entry: `required_gib` 33, derived from the model+mmproj's real
byte-verified combined size (22,018,326,528 + 1,733,692,736 = 23,752,019,264 bytes = 22.12GiB)
times the same ~1.4535 margin ratio `super`/`coder2`/`muse` use at `ctx-size 65536`
(22.12 * 1.4535 ≈ 32.1, rounded up). `displaces=("coder", "coder2", "muse")`, matching
`reflector`'s own victim set — all three are already on-demand, so none need
`RESTORE_AFTER_DISPLACE`.

## 3. Verify

```bash
# From spark-2 itself:
curl -s http://127.0.0.1:8091/health

# Through the router (either node):
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"omni","messages":[{"role":"user","content":"hi"}],"max_tokens":20}'
```

**On-demand round trip (2026-11-19):** after cutover, confirm `systemctl is-active llama-omni`
goes inactive once idle (watch `hermes-omni-idle-sleep.timer`'s ticks, or force one early run via
`systemctl start hermes-omni-idle-sleep.service` once `omni.last_used` is old enough), then send
the router call above again and confirm it wakes within `WAKE_TIMEOUT_S` (180s default) and
answers — not just that the unit *starts*, but that `/v1/chat/completions` actually succeeds once
it's up. Not yet measured: the real wake latency a `fleet_vision_judge` caller now pays on a cold
hit, now that this role isn't guaranteed resident.

## Revision History

| Version | Date | Change |
|---|---|---|
| 3.1.0 | 2026-12-22 | Same day, a separate fleet-wide sweep for outdated roles/services still on disk: `llama-omni.service`/`hermes-omni-idle-sleep.{service,timer}` (left inactive, not removed, by 3.0.0's own relocation) and a stray pre-move backup copy of the model+mmproj at `/opt/hermes-models/` actually deleted from Spark2's live disk. Banner updated in place rather than adding a new one — full sweep account in `CLAUDE.md`'s entry for this date. |
| 3.0.0 | 2026-12-22 | Corrects 2.0.0's own wrong conclusion, found while actually relocating this role for real: the service being inactive was this role's normal on-demand steady state (§2a, since 1.1.0), not evidence it had been superseded by the unrelated `dispatcher.py` GLM alias of the same name — confirmed live on spark-2 that `llama-omni.service`/port 8091 and its WAKE_TARGETS entry were both still genuinely real and callable right up until this version. Now actually retired, for real: relocated to Spark0 as **Observer**, model files moved not duplicated, routed through `hermes-dispatcher.py`'s `/v1/chat/completions` with `model: "observer"`. See `infra/hermes-observer/README.md`. Major bump — reverses 2.0.0's own claim. |
| 2.0.0 | 2026-12-22 | Direct operator sweep for stale fleet-model awareness: added a superseded banner — `llama-omni.service`/port 8091 confirmed inactive live via SSH, `omni` now aliases `hermes-dispatcher.py`'s shared GLM-5.3-Flash TensorFold TP2 backend (131072 ctx / 32768 out, confirmed live). `fleet_vision_judge`'s own real routing not independently re-verified this pass. Kept in place as a recreate/historical reference, not archived. Major bump — scope changes from current to historical. **Superseded by 3.0.0**: the "superseded" conclusion itself was wrong — inactive meant idle (on-demand), not retired. |
| 1.1.0 | 2026-11-19 | Demoted `omni` resident -> on-demand (direct operator request, S39 self-repair coding-capability follow-up): spark-2 had no free headroom for a 45.9GiB `coder` candidate while every backend stayed pinned resident/undisplaceable. Added §2a (wake-worker `WAKE_TARGETS` entry, idle-sleep timer install) and a verify step for the wake/sleep round trip. `llama-omni.service` lost its `[Install]` section and `Restart=always` -> `on-failure`, matching `llama-coder2.service`/`llama-muse.service`. |
| 1.0.0 | 2026-10-27 | Initial version — S44's `omni` model swap (gemma-4-26B-A4B-it to NVIDIA-Nemotron-3.5-Bolt-74B-A9B), closing S35's tracking gap for this role opportunistically and fixing the live unit's stale `Description=` in the same change. |
