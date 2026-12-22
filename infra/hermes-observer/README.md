# hermes-observer — recreate checklist

**Version:** 1.0.0

**Observer** — the vision/multimodal judge (`IMPLEMENTATION_PLAN.md` §4 item 13, naming confirmed
§3a). This is the same real checkpoint as the former `omni` role on spark-2 (`NVIDIA-Nemotron-
3.5-Bolt-74B-A9B` + mmproj) — relocated here, not re-benchmarked and not duplicated. See
`infra/hermes-omni/README.md` for the original S44 bake-off this checkpoint won (precision 0.897,
recall 0.963, false_fail_rate 0.037 on `fleet_vision_judge`, vs. the prior incumbent's 0.846/0.407/
0.593) — that history carries forward unchanged; only the host, port, and calling convention
changed.

**Not to be confused with `omni` in `hermes-dispatcher.py`'s own `GLM_ALIASES`** — a different,
legacy, text-only role name that aliases onto the shared GLM-5.3-Flash TensorFold TP2 backend.
The two have always meant different things; this relocation makes a third, correctly-named role
(`observer`) for the real vision-capable checkpoint rather than trying to repoint the confusing
existing alias, which is out of scope here and left exactly as it was.

## Why it moved

`IMPLEMENTATION_PLAN.md` §2.2's own "tighten Spark1/Spark2" direction calls for evacuating every
non-TP2 tenant off those two nodes — Journalist (RAG embed/rerank) was the first case, moved to
Spark0 2026-12-22. `omni` was the next. Spark0 can only fit it because Author, Orator, and
Transcribe all went on-demand first (§2.1's own memory accounting: ~15 GiB baseline free + ~19 GiB
(Author) + ~0.93 GiB (Orator) + ~1.5 GiB (Transcribe) ≈ 36.4 GiB against Observer's own ~33 GiB
real requirement — ~3 GiB of real but thin slack, the same order of tightness this fleet already
accepted for `reflector`'s own spark-2 entry).

## On-demand, routed through Conductor

Unlike the old `omni` deployment (bound `0.0.0.0:8091` on spark-2, reachable directly over the
LAN with no dispatcher in front of it), Observer binds `127.0.0.1:8114` — loopback only, matching
Author's own shape on Spark0. Every caller reaches it through `hermes-dispatcher.py`'s normal
`/v1/chat/completions` with `model: "observer"`, which wakes it on demand via the same
`wake_role()`/broker-job mechanism `author` already uses, then forwards the request — including
any OpenAI-shaped multimodal content (`image_url` data-URI blocks in `messages`), which the
dispatcher's own `{**body, ...}` spread was already carrying through unmodified before this change
existed. No ufw rule needed for 8114 — nothing but the co-resident dispatcher should ever reach it.

## 1. Model files

Relocated from spark-2's `/mnt/hermes-data/models/` to Spark0's `/opt/llama.cpp/models/` (the same
convention Conductor/Author's own model files already use there) — copied node-to-node via `scp -3`
through an intermediate host (Spark0 and Spark2 don't trust each other's SSH host keys, and minting
new cross-node trust is a separate, security-relevant decision, not a side effect of this move),
sha256-verified against the spark-2 originals before the originals were ever deleted.

```bash
# On Spark0:
ls -la /opt/llama.cpp/models/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf
ls -la /opt/llama.cpp/models/mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf
```

## 2. Backend service

```bash
sudo cp start-observer.sh /opt/llama.cpp/start-observer.sh
sudo chmod +x /opt/llama.cpp/start-observer.sh
sudo cp llama-observer.service /etc/systemd/system/
sudo systemctl daemon-reload
# No `enable` -- on-demand, no [Install] section. Only the wake worker starts this.
```

## 3. Wake-worker + idle-sleep

`tools/hermes-model-wake-worker.py`'s spark0 `WAKE_TARGETS` carries an `observer` entry
(`required_gib` 33, `displaces=("author", "orator", "transcribe")` — the one non-empty displace
tuple on this node, needed to actually reach the real ~33 GiB this role needs under the tight
margin above). `infra/hermes-router/hermes-observer-idle-sleep.service`/`.timer` (900s idle,
same default every other on-demand role on this node uses) stop it once unused.

## 4. Verify

```bash
# Through the dispatcher, text-only (confirms the role/wake path with no image involved):
curl -s -X POST http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"observer","messages":[{"role":"user","content":"Reply with exactly: pong"}],"max_tokens":10}'

# Through the dispatcher, with a real image (confirms multimodal content actually passes through):
curl -s -X POST http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"observer","messages":[{"role":"user","content":[
        {"type":"text","text":"Describe this image in one sentence."},
        {"type":"image_url","image_url":{"url":"data:image/png;base64,<...>"}}
      ]}],"max_tokens":100}'
```

Cold-start: `sudo systemctl stop llama-observer` (confirm `inactive`), then repeat either call
above and confirm it wakes and answers within `WAKE_TIMEOUT_S` (180s default).

## 5. `hermes-media.py`'s own caller fix

Found while building this: `hermes-media.py`'s generate→evaluate→regenerate loop (its own
`evaluate_image()`) had been silently broken since Conductor's own relocation to Spark0 — its
`ROUTER_URL` default (`127.0.0.1:8080`) assumed co-residency with the old spark-2 `omni`, which
stopped being true the moment the router/dispatcher moved off that node. Every evaluation call
since then hit a real connection refusal, caught by this agent's own fail-open design
(`evaluate_image()`'s one exception handler just ships the image unevaluated) — quiet, not loud,
so it went unnoticed. Fixed: `ROUTER_URL` now defaults to Spark0's real LAN address
(`http://10.129.1.14:8080`), and the request body's `model` field is `"observer"`, not `"omni"`.
A new Spark0 `ufw` rule allows `10.129.1.17` (spark-2, where `hermes-media.service` actually runs)
on port 8080. See `tools/hermes-media.py`'s own changelog for the full account.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial version — relocates the real vision-capable `omni` checkpoint from spark-2 to Spark0 as **Observer**, routed through `hermes-dispatcher.py` rather than reachable directly. Closes `IMPLEMENTATION_PLAN.md` §4 item 13 entirely (the last of the three Spark0 residency conversions). See `infra/hermes-omni/README.md` 3.0.0 for the retired original and the real provenance this checkpoint carries forward. |
