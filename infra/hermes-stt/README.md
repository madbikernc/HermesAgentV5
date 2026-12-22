# hermes-stt — recreate checklist

**Version:** 1.0.0

HermesAgentV7's **Transcribe** role: speech-to-text, deployed on Spark0. Unifies two prior STT
designs that were never reconciled with each other and never built: (a) the never-deployed `asr`
role (`HermesAgentV5/IMPLEMENTATION_PLAN.md` §4.1 — port 8096 reserved, Parakeet-TDT vs.
Whisper-large undecided), and (b) `HermesAgentV6/LOCAL_BEE_DESIGN.md` §4's whisper.cpp STT worker
(`large-v3-turbo`, wired via Hermes's own `HERMES_LOCAL_STT_COMMAND` seam) for the planned Bee-clone
pipeline. One service, one model decision, not two — per `HermesAgentV7/IMPLEMENTATION_PLAN.md` §3.

**Scope of this deploy: the STT backend and the Hermes wiring only.** The rest of the Bee-clone
design (recorder app, `bee-intake` directory discovery scan, the `transcript` Buzz topic,
summarization call-out, `hermes-memory`/RAG ingestion, audio retention timer) is separate, larger,
not-yet-built work — `LOCAL_BEE_DESIGN.md`'s own phase table still carries those as `not started`.
This checklist only gets the STT backend itself live and reachable, so that pipeline (and anything
else that wants local STT) has something real to call when it's built.

## 1. Model and host

[large-v3-turbo](https://huggingface.co/ggerganov/whisper.cpp) (~1.5 GiB ggml) via
[ggerganov/whisper.cpp](https://github.com/ggerganov/whisper.cpp)'s own `whisper-server` — chosen
per `LOCAL_BEE_DESIGN.md` §4's own reasoning (bursts fine on GB10 GPU, small enough to not contest
Spark0's other residents) rather than Parakeet-TDT, the `asr` spec's other named option: Parakeet
is NVIDIA NeMo-based, a heavier toolkit dependency with its own ARM64/Blackwell support uncertainty
(same class of risk the Kokoro-FastAPI GPU image hit on this exact hardware, per
`infra/hermes-tts/README.md` §1) — not evaluated further once whisper.cpp's own build was confirmed
working natively on this chip.

**Deployed on Spark0, not Spark1/Spark2** — deliberately, per `IMPLEMENTATION_PLAN.md` §2.1's own
Bee-clone note: the original Bee design assumed "stealing cycles from whichever Spark node is
running TP2"; moving Transcribe to Spark0 removes that contention entirely rather than working
around it.

**Built from source, not copied from another host.** whisper.cpp's CUDA kernels are
architecture-specific; a real DGX Spark build report found copying a whisper.cpp binary built
elsewhere into a GB10 host produces `CUDA error: no kernel image is available for execution on the
device`. llama.cpp's own cross-host binary reuse elsewhere in this fleet (e.g. `dispatcher.py`'s
backend) is a different codebase with different packaging and was not assumed to carry the same
guarantee here without checking — built in place on Spark0 instead.

**GB10 is compute capability 12.1 (`sm_121`), not `sm_120`** — confirmed live via
`nvidia-smi --query-gpu=compute_cap`. Targeting only `120` is a real, documented failure mode (same
"no kernel image" error) on this exact chip.

## 2. Build

```bash
mkdir -p /opt/whisper.cpp/models
git clone --depth 1 https://github.com/ggerganov/whisper.cpp.git /opt/whisper.cpp/src
cd /opt/whisper.cpp/src
CUDACXX=/usr/local/cuda/bin/nvcc cmake -B build \
  -DGGML_CUDA=ON \
  -DCMAKE_CUDA_ARCHITECTURES="120;121" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_EXE_LINKER_FLAGS="-L/usr/local/cuda/lib64/stubs -lcuda"
cmake --build build --target whisper-server -j$(nproc)
```

`nvcc` lives at `/usr/local/cuda/bin/nvcc` on Spark0 but is not on the default `PATH` — set
`CUDACXX` explicitly or the configure step fails with "No CMAKE_CUDA_COMPILER could be found."
CMake silently upgrades `120`/`121` to `120a`/`121a` and detects `121a-real` natively — expected,
not an error. Building only the `whisper-server` target (not a full `cmake --build build`) avoids
needing `libcuda.so.1` (a driver library, not present at build time) beyond the explicit stub-link
flag above.

Download the model:

```bash
sh ./models/download-ggml-model.sh large-v3-turbo /opt/whisper.cpp/models
# -> /opt/whisper.cpp/models/ggml-large-v3-turbo.bin
```

Then wire in the systemd unit:

```bash
sudo cp start-stt-spark0.sh /opt/whisper.cpp/
sudo cp hermes-stt.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-stt
```

## 3. Firewall

Scoped to the one real caller — Spark1, where the Matrix gateway process (and thus the
`HERMES_LOCAL_STT_COMMAND` wrapper, §5) actually runs — not a broad LAN/tailnet rule the way
Orator's TTS is (that one explicitly needs reachability from independent tailnet harnesses;
Transcribe doesn't have that requirement today):

```bash
sudo ufw allow from 10.129.1.15 to any port 8096 proto tcp comment 'HermesAgentV7 Transcribe STT API, Spark1'
```

## 4. API

whisper.cpp's own HTTP API — **not OpenAI-compatible** (checked directly against
`examples/server/server.cpp`'s route registration; no `/v1/audio/transcriptions` exists in this
project). Real routes:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/inference` | Multipart upload (`file`, plus `language`, `response_format` [`json`\|`verbose_json`\|`text`\|`srt`\|`vtt`], `temperature`, etc.) → transcript |
| `POST` | `/load` | Swap the loaded model at runtime |

```bash
curl -s http://10.129.1.14:8096/inference \
  -F file=@sample.wav \
  -F response_format=text
```

## 5. Hermes wiring (`HERMES_LOCAL_STT_COMMAND`)

The fleet's Matrix gateway (`hermes-gateway.service`, a `systemd --user` unit on Spark1) already
carries `stt.enabled: true` / `stt.local.model: base` in its `~/.hermes/config.yaml` — aspirational
until now, since no local STT path existed. `_get_local_command_template()`
(`speech/transcription/local.py`) checks `HERMES_LOCAL_STT_COMMAND` first, then a Hermes-managed
whisper.cpp, then a bare `whisper` binary on `PATH`; none of those reach a *remote* host, so a thin
wrapper script is the only way to point this at Spark0 rather than running STT inline on whatever
host the gateway process happens to be on (exactly the TP2-contention problem §1 avoids).

`hermes-stt-wrapper.sh` is that wrapper — invoked as
`<script> {input_path} {output_dir} {language}` (all three already shell-quoted by the caller),
curls Spark0's `/inference` with `response_format=text`, and writes the body straight to
`{output_dir}/transcript.txt` — the exact contract `_transcribe_local_command()` reads back (globs
`*.txt` in `output_dir`; stdout is not read on this path).

Deploy and wire on Spark1:

```bash
cp hermes-stt-wrapper.sh ~/HermesAgentV5/infra/hermes-stt/   # already here if repo is current
chmod +x ~/HermesAgentV5/infra/hermes-stt/hermes-stt-wrapper.sh
systemctl --user edit hermes-gateway.service   # add under [Service]:
#   Environment="HERMES_LOCAL_STT_COMMAND=/home/pmoney/HermesAgentV5/infra/hermes-stt/hermes-stt-wrapper.sh {input_path} {output_dir} {language}"
systemctl --user daemon-reload
systemctl --user restart hermes-gateway
```

## 6. Verify

```bash
# Spark0, the backend itself:
curl -s http://127.0.0.1:8096/health
curl -s http://127.0.0.1:8096/inference -F file=@/opt/whisper.cpp/src/samples/jfk.wav -F response_format=text

# Spark1, over the LAN (what the wrapper actually does):
curl -s http://10.129.1.14:8096/health

# Spark1, the wrapper script itself, end to end:
out=$(mktemp -d)
~/HermesAgentV5/infra/hermes-stt/hermes-stt-wrapper.sh /opt/whisper.cpp/src/samples/jfk.wav "$out" en
cat "$out/transcript.txt"
```

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial deploy, direct operator request ("Orator and Transcribe"). Built whisper.cpp from source on Spark0 (GB10, ARM64, CUDA 13, `sm_121`) rather than copying a binary from elsewhere in the fleet — confirmed live that GB10 is compute capability 12.1, not 12.0, and that the project's server has no OpenAI-compatible endpoint (checked against the real `server.cpp` route table, not assumed from a third-party blog post that claimed otherwise). `large-v3-turbo` downloaded via the project's own `download-ggml-model.sh`. Verified live end to end before considering this done: a real GPU-accelerated transcription of the project's own `jfk.wav` sample (`ggml_cuda_init` log confirms CUDA0/compute capability 12.1 actually used, not a silent CPU fallback), then the same sample through the `hermes-stt-wrapper.sh` script itself from Spark1 over the real LAN path. Wired into the Matrix gateway's `HERMES_LOCAL_STT_COMMAND` env var, making that config's own long-standing `stt.enabled: true` setting real for the first time. Scope deliberately limited to the STT backend and this wiring — the rest of `LOCAL_BEE_DESIGN.md`'s pipeline (recorder app, intake scan, Buzz topic, RAG ingestion, retention timer) is separate, larger, not-yet-built work, unchanged by this entry. |
