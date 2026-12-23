# hermes-rag — recreate checklist

**Version:** 1.12.0

Ordered steps to stand up Phase 30's RAG infrastructure (`IMPLEMENTATION_PLAN.md` §7) from scratch: the
shared vector store, both embedding backends, all four corpus ingesters, the query tool, hourly source
discovery, and the browser review portal (Phase 33). Written after the fact — every piece here has been
built, deployed, and live-verified already (§7's Phase 30/31/33 entries); this file existed as the one gap
flagged and left open at the time (`IMPLEMENTATION_PLAN.md` 4.73.0's revision-history entry).

**One shared venv, one shared database.** Every script below (`hermes-rag-query.py`, all four
`hermes-rag-ingest-*.py`, `hermes-rag-source-discovery.py`, `hermes-rag-discovery-acquire.py`,
`hermes-news-digest.py`, `hermes-rag-discovery-portal.py`, `hermes-rag-mcp.py`) imports
`tools/hermes_rag_common.py` and runs under
`/opt/hermes/venvs/rag/bin/python3` — one venv, not one per tool. All of them read/write the same file,
`/mnt/hermes-data/rag/vectors.db` (SQLite + the `sqlite-vec` extension), which lives inside the Spark's
LUKS container.

## 0. Components

| Component | Host | What it is |
|---|---|---|
| `hermes-embed.service` | Spark | **Removed 2026-12-22** (disabled 2026-12-08, see §3b; unit and its Qwen3-Embedding-8B-Q8_0 weight file actually deleted from disk in a later fleet-wide sweep — `CLAUDE.md`, this date). Was the resident llama.cpp server, `127.0.0.1:8092` |
| `hermes-rerank.service` | Spark | **Removed 2026-12-22** (disabled 2026-12-08, see §3b; unit and its Qwen3-Reranker-0.6B-Q8_0 weight file actually deleted from disk in the same later sweep). Was the resident llama.cpp server, `127.0.0.1:8093` |
| `hermes-embed-homed13.service` | HomeD13 | The **only** embedding backend as of 2026-12-08 — `0.0.0.0:8092`, CPU-only. Serves both the original bulk-ingestion worker below and, since 2026-12-08, every live query-time reader that used to hit the Spark's own instance (see §3b for why and the real latency cost) |
| `hermes-embed-worker.service` | HomeD13 | Pulls `embed`-typed jobs from the broker, calls the HomeD13 backend above, reports back — originally the only consumer of `hermes-embed-homed13.service`, no longer true as of 2026-12-08 |
| `hermes-rerank-homed13.service` | HomeD13 | **Removed 2026-12-22** (disabled 2026-12-18, see §3d; unit, script, and weight file actually deleted from disk in the same later sweep). Was the RAG reranker 2026-12-08 to 2026-12-18, `0.0.0.0:8093`, CPU-only, Qwen3-Reranker-0.6B-Q8_0 |
| `hermes-embed-rag-spark0.service` | Spark0 | **The real RAG query-time embedder as of 2026-12-22** — `0.0.0.0:8111`, GPU, Qwen3-Embedding-0.6B-Q8_0. Relocated from `hermes-embed-rag-spark2.service`, below, now removed; see §3f |
| `hermes-embed-rag-spark2.service` | Spark2 | **Removed 2026-12-22** (disabled the same day it was relocated — see §3f — then actually deleted from disk later that same day in a fleet-wide sweep, `CLAUDE.md`). Was the RAG query-time embedder 2026-12-17 to 2026-12-22, `0.0.0.0:8111`, GPU, Qwen3-Embedding-0.6B-Q8_0. Before that, see `hermes-embed-rag-homed13.service` below |
| `hermes-embed-rag-homed13.service` | HomeD13 | **Removed 2026-12-22** (disabled 2026-12-17, see §3c; unit, script, and weight file actually deleted from disk in the same later sweep). Was the RAG query-time embedder 2026-12-16 to 2026-12-17, `0.0.0.0:8094`, GPU, Qwen3-Embedding-0.6B-Q8_0 |
| `hermes-rerank-rag-spark0.service` | Spark0 | **The real RAG reranker as of 2026-12-22** — `0.0.0.0:8112`, GPU, Qwen3-Reranker-0.6B-Q8_0. Relocated from `hermes-rerank-rag-spark2.service`, below, now removed; see §3f |
| `hermes-rerank-rag-spark2.service` | Spark2 | **Removed 2026-12-22** (disabled the same day it was relocated — see §3f — then actually deleted from disk later that same day in a fleet-wide sweep, `CLAUDE.md`). Was the RAG reranker 2026-12-18 to 2026-12-22, `0.0.0.0:8112`, GPU, Qwen3-Reranker-0.6B-Q8_0. Before that, see `hermes-rerank-homed13.service` above |
| `hermes-rag-ingest-podcasts.{service,timer}` | Spark | 30c — podcast-archive corpus, broker-routed bulk embedding to HomeD13 |
| `hermes-rag-ingest-ops.{service,timer}` | Spark | 30e — ops corpus (`hermes-node-health.py`'s own latest snapshot per identity) |
| `hermes-rag-ingest-kb.{service,timer}` | Spark | 30f — personal-KB corpus, `RAGDocs` NAS share |
| `hermes-rag-source-discovery.{service,timer}` | Spark | 30h — hourly scan of newly-indexed chunks for external-resource mentions, via `super` |
| `hermes-rag-discovery-acquire.{service,timer}` | Spark | S48 — fetches/chunks/indexes `archived-indexed` candidates 30h only ever recorded a decision for; offset 15min past the hour, Tavily (budgeted, 1,000 credits/month)/Brave resolution fallback via a new SSRF-safe fetch primitive in `hermes_egress_guard.py` |
| `hermes-rag-discovery-portal.service` | Spark | Phase 33 — browser review UI for 30h's candidates, plus (1.4.0) a `topics.yaml` editor for Phase 31 |
| `hermes-rag-query.py` | either | No service — a CLI, called directly or via `skills/rag-query/SKILL.md` |
| `hermes-news-digest.py` | Spark | Phase 31 — not part of this directory (`infra/hermes-news-digest/`), but reads the same `vectors.db` via `hermes_rag_common.search()` |
| `hermes-rag-mcp.py` | Spark | No service, no listening port — an MCP server over stdio, spawned per client session via SSH (§9) |

## 1. The venv

```bash
sudo mkdir -p /opt/hermes/venvs
sudo python3 -m venv /opt/hermes/venvs/rag
sudo /opt/hermes/venvs/rag/bin/pip install -r requirements.txt sqlite-vec
sudo chown -R pmoney:pmoney /opt/hermes/venvs/rag
```

**`sqlite-vec` is not listed in `requirements.txt`** despite `hermes_rag_common.py`'s `connect()` doing a
real `import sqlite_vec` — a genuine gap, flagged here rather than silently patched into `requirements.txt`
while a separate, concurrent session had that exact file open mid-edit (adding `.epub` support the same day
this README was written). Install it explicitly until that's reconciled; if `requirements.txt` gains it
later, this line becomes redundant, not wrong.

**Spark-only.** HomeD13 runs `hermes-embed-worker.py` under plain system `python3`, not this venv — its own
header comment says so explicitly, and it's true: the only thing it calls from `hermes_rag_common.py` is
the stateless `rag.embed()` HTTP helper, which needs nothing beyond the standard library.
`hermes_rag_common.connect()` (the function that actually needs `sqlite_vec`) is never reached from that
script. Every other script in the table above runs on the Spark and does need this venv.

## 2. The database directory

Same LUKS-container caveat as `hermes-broker`'s own `jobs.db` (`infra/hermes-broker/README.md` §2) — the
mount root is root-owned:

```bash
sudo mkdir -p /mnt/hermes-data/rag
sudo chown pmoney:pmoney /mnt/hermes-data/rag
```

`hermes_rag_common.connect()` creates `vectors.db` itself (schema + the `vec_chunks` virtual table) on
first non-readonly open — no separate init step. **Every service below that touches this file will fail to
start until `hermes-unlock.sh` has unlocked the container after a reboot** — `RequiresMountsFor` makes them
wait rather than crash-loop, same as `hermes-broker.service`.

## 3. Embedding backends

**Superseded 2026-12-08 for the Spark side — see §3b.** The commands below recreate the layout as it existed before that date; for current state (both backends on HomeD13 only), skip to §3b.

**Spark** (query-time, port 8092, used by every reader on this host):

```bash
sudo cp hermes-embed.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-embed
```

`start-embed.sh` points at `/mnt/hermes-data/models/Qwen3-Embedding-8B-Q8_0.gguf` (2026-09-04, up from
the 0.6B model — see that script's own changelog for the model-review rationale). Verify the file
exists (real HF source: `Qwen/Qwen3-Embedding-8B-GGUF`) before enabling.

**HomeD13** (bulk-ingestion, its own build, its own port 8092 — no host collision since these are two
different machines):

```bash
sudo cp hermes-embed-homed13.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-embed-homed13

sudo cp hermes-embed-worker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-embed-worker
```

`start-embed-homed13.sh` points at `/opt/llama.cpp/models/Qwen3-Embedding-8B-Q8_0.gguf` — a **different
path** from the Spark's copy above; don't assume they're symlinked or shared. **CPU-only
(`--n-gpu-layers 0`)** on this node specifically — an 8B model at Q8_0 (~8.5GB) doesn't fit alongside
ComfyUI's permanently-resident SDXL checkpoint (~6.8GB) on this card's 12GB, and this backend is the
one with slack to give (offline bulk job, no latency requirement, unlike the Spark's query-time
instance which stays on GPU).

**Both instances must run the same checkpoint, always.** They embed into the same
`vectors.db`/`vec_chunks` space — a mismatch between the query-time embedder and the bulk-ingestion
embedder makes every retrieval a comparison across two different vector spaces, not a subtly-worse
one. Changing one without the other is a correctness bug, not a partial upgrade.

### 3a. After changing the embedding model — required, not optional

`vec_chunks`/`vec_turns` are sqlite-vec `vec0` tables with their dimension fixed at CREATE time.
`hermes_rag_common.py` 1.7.0 and `hermes-memory.py` 1.4.0 both detect a live dimension mismatch
automatically and self-migrate (drop, recreate, re-embed every existing row) the next time each
connects — no manual reindex trigger needed, and safe to leave alone. Two things worth doing anyway:

1. **Restart both embed backends together first** (`sudo systemctl restart hermes-embed
   hermes-embed-homed13`), before anything else touches `vectors.db` or `memory.db` — the
   self-migration re-embeds through *whatever backend is currently answering on :8092*, so if the
   old 0.6B model is still running when a migration kicks off, it silently re-embeds everything
   back at the old dimension instead of the new one.
2. **Smoke-test the new backend before trusting it in production**, not just checking it's up —
   `ggml-org/llama.cpp#26044` reports Qwen3-Embedding-8B returning all-NaN embeddings on certain
   CUDA/Volta-generation inputs, permanently wedging the server until restarted. The Spark is
   GB10 Grace-**Blackwell**, not Volta, so this specific report likely doesn't apply — but that's
   an architectural inference, not a live test:
   ```bash
   curl -s http://127.0.0.1:8092/v1/embeddings -H 'Content-Type: application/json' \
     -d '{"input": "sanity check"}' | head -c 200
   # expect a real JSON array of 4096 floats, not an error or a string of "nan"
   ```

The first real request that hits each self-migration (one on `vectors.db`, one on `memory.db`) will
be noticeably slower than normal — expected, it's re-embedding every existing chunk/turn inline,
once, not a hang.

## 3b. 2026-12-08 — embed + rerank moved off the Spark entirely

**§3 above describes the pre-2026-12-08 topology and is now historical for the Spark side** — its
`hermes-embed.service`/`hermes-rerank.service` setup commands would recreate the OLD, now-disabled
layout. Current state, direct operator request to relieve memory pressure blocking GLM-5.3-Flash
(TensorFold TP2 needs `MIN_AVAIL_GIB=100` free on the Spark; these two services' combined ~16.5GB
resident RSS — 9.17GB embed + 7.33GB rerank — was most of a real, measured shortfall):

- Both backends now live **only** on HomeD13, bound to `0.0.0.0` (not loopback) on their existing
  ports: embed `10.129.1.16:8092`, rerank `10.129.1.16:8093`.
- `hermes-embed.service`/`hermes-rerank.service` are stopped + disabled on the Spark, not deleted —
  the unit files and `start-embed.sh`/`start-rerank.sh` stay in this directory as a known-good
  fallback if HomeD13 ever becomes unsuitable.
- Every caller gets the new address via two env vars `hermes_rag_common.py` already supported
  (`HERMES_RAG_EMBED_URL`, `HERMES_RAG_RERANK_URL`) — added to `hermes-retrieve.service`,
  `hermes-memory.service`, `hermes-feed-reader.service`, the three Spark-side unit files that call
  `hermes_rag_common.search()`/`embed()`/`rerank()` directly. `hermes-latency-eval.py` already had
  its own `--endpoint` override and needed no change.
- `ufw` on HomeD13 opened 8092/8093 to `10.129.1.15` (the Spark) only, matching this fleet's
  existing per-service allow-by-source-IP pattern (see rule list alongside the dispatcher's own
  8080 rule).

**Two real bugs found getting this working, not just a relocation:**

1. **`--n-gpu-layers 0` does not mean CPU-only on this CUDA-linked `llama-server` build.** It still
   allocates a CUDA compute buffer on device 0 at startup regardless. Confirmed live: the rerank
   instance alone held ~1.5GB of this card's VRAM despite `--n-gpu-layers 0`, and stacked with the
   embed instance's own attempt, that starved the card down to 342MB free and made embed fail
   outright (`cudaMalloc failed: out of memory`). Fix: `export CUDA_VISIBLE_DEVICES=""` in both
   start scripts, hiding the device entirely so the CUDA backend never initializes. Confirmed live
   afterward: zero VRAM use from either process, only ComfyUI's own ~9.99GB showing in
   `nvidia-smi --query-compute-apps`.
2. **This build needs `libcublas.so.12` to even start, even with no GPU layers requested** —
   `error while loading shared libraries: libcublas.so.12: cannot open shared object file`. No
   native `libcublas-12-x` package resolved via this box's apt/cuda-keyring setup. Fix: both start
   scripts set `LD_LIBRARY_PATH` to ComfyUI's own venv-vendored copy
   (`/opt/comfyui/venv/lib/python3.13/site-packages/nvidia/cublas/lib`) rather than installing
   anything new. **Fragile** — if that venv is ever rebuilt or removed, both backends stop starting;
   revisit then, not before.

**Real, measured latency cost — read before assuming this is free:**

| | Old (Spark, GPU) | New (HomeD13, CPU) |
|---|---|---|
| Single `search()` call, real chunk-length candidates | ~0.7–0.8s | ~18.6s |

`hermes_rag_common.py`'s `RERANK_TIMEOUT` was hardcoded at 15s — below the real ~18s CPU rerank
time, so every single real query was silently timing out on rerank and falling back to unreranked
plain-KNN order, 100% of the time, not occasionally. Raised to 30s in `hermes_rag_common.py` 1.12.0
so reranking actually runs again. The ~18.6s figure is the **accepted** cost, not a problem still
open — direct operator sign-off after being shown the measured number: "move both to HomeD13, 18.6s
is fine." If this ever needs to come back down, the cheapest lever is `RERANK_WIDEN` (candidate pool
size fed to the reranker, currently 4x `top_k`) — reranking fewer candidates costs some retrieval
quality for a roughly proportional latency cut, untried so far.

## 3c. 2026-12-16 → 2026-12-17 — a dedicated GPU RAG embedder, introduced then relocated

**§3b's `10.129.1.16:8092` CPU embed stayed exactly as described above for `memory.service` only.**
A second, separate problem surfaced independently: every *other* RAG consumer (`retrieve`,
`feed-reader`, the news-digest jobs, the MCP server) was also calling that same CPU backend for
query-time embedding, and its ~44s round trip made every `search()` call time out end-to-end. Fixed
2026-12-16 by giving RAG consumers their own, separate, GPU-backed instance of the same
Qwen3-Embedding-0.6B-Q8_0 model (`EMBED_DIMS` 4096→1024 to match its output size) — this is the
`hermes-embed-rag-homed13.service` row in §0, never written up here at the time (a gap, not a
retraction of anything above). **Design invariant since:** never point a RAG consumer at `:8092`
(the memory-only CPU backend) or a memory consumer at the RAG embedder's port — the two vector
spaces are dimensionally incompatible by design (1024 vs. the memory side's own dimension) and must
never cross.

**Relocated again 2026-12-17**, this time hosts rather than models: HomeD13's RTX 3060 was
saturated (dispatch's vLLM alone held ~9GB of its 12GB), while `dgx-spark2` had real, measured
headroom (~14GiB system-memory free against GB10's unified-memory architecture, vs. `dgx-spark`'s
~4.4GiB — the same host already responsible for the 2026-12-08 GLM-5.3-Flash memory-pressure
outage, so not a candidate here regardless of size). Same model file (copied, checksum-verified:
`06507c7b...`), same llama-server flags, new host and port:

- `dgx-spark2`, `0.0.0.0:8111` (port chosen after checking both hosts' real port registries —
  `8090-8099` and `8100-8109` are both already claimed on this fleet for other roles; verified free
  via `ss -ltnp` on `dgx-spark2` before being chosen, same discipline
  `infra/hermes-fleetops-ui/README.md`'s own "Port 8103 was verified live with `ss -ltnp` before
  being chosen" already documents for its own port pick).
- `hermes-embed-rag-homed13.service` stopped + disabled on HomeD13, not deleted — the unit, its
  `start-embed-rag-homed13.sh`, and the model file all stay in place as a known-good fallback.
- `ufw` on `dgx-spark2` opened `8111/tcp` to `10.129.1.15` (the real caller host — `hermes-retrieve`,
  `hermes-feed-reader`, the news-digest jobs, and the MCP server's own `setdefault` all run on
  `dgx-spark`, confirmed live before changing anything, not assumed from the "Spark-side" label in
  §3b above).
- Every caller's `HERMES_RAG_EMBED_URL` (or, for `hermes-rag-mcp.py`, its hardcoded
  `os.environ.setdefault` default) repointed from `http://10.129.1.16:8094/v1/embeddings` to
  `http://10.129.1.17:8111/v1/embeddings` — verified end-to-end afterward with a real
  `hermes_rag_common.embed()` + `search()` call from `dgx-spark`, not just a health check.
- Output dimension re-verified at 1024 against the new host before any caller was repointed — same
  model, so no `_migrate_vec_chunks_dims()` re-embed was triggered or needed.
- Freed ~1.48GB on HomeD13's 3060 (confirmed live: 1377MiB free → 2860MiB free), relevant to that
  card's own separate capacity planning, tracked elsewhere.

## 3d. 2026-12-18 — the reranker half of §3c's move, finished

**§3c only moved the embedder.** `hermes-rerank-homed13.service` was left exactly where §3b put it
on 2026-12-08 — CPU-only on HomeD13, port 8093. Once the embedder dropped to sub-second latency on
GPU, reranking became the *entire* real cost of a RAG query: the same ~17-18s figure §3b measured
for the whole round trip was, after §3c, attributable almost entirely to reranking alone. This was
flagged but not acted on at the time (§3c's own commit never mentions rerank) — found and closed
2026-12-18 as a direct follow-up, not a new request.

Relocated the same way §3c relocated the embedder, and to the same host rather than back onto
HomeD13's own GPU (which only had 2860MiB free post-§3c — tight for a second GGUF server when
`dgx-spark2` already has ~20GiB available and already hosts the embedder):

- Same model file (copied via this session's own machine as a relay — `homed13` has no direct SSH
  trust to `dgx-spark2`'s hostname, only its IP, and adding that trust for a one-time 639MB copy
  wasn't worth it), checksum-verified identical on both ends (`22c9979c...`) before being trusted.
- `dgx-spark2`, `0.0.0.0:8112` — `8111` is the embedder's own port on this host; verified free via
  `ss -ltnp` before being chosen, same discipline §3c's own port pick documents.
- `ufw` on `dgx-spark2` opened `8112/tcp` to `10.129.1.15` only, same per-service allow-by-source-IP
  pattern as `8111`'s own rule.
- `hermes-rerank-homed13.service` stopped + disabled on HomeD13, not deleted — the unit, its
  `start-rerank-homed13.sh`, and the model file all stay in place as a known-good fallback, same as
  every other relocation in this file.
- Every caller's `HERMES_RAG_RERANK_URL` (`hermes-retrieve.service`, `hermes-feed-reader.service`,
  the MCP server's own `setdefault`) repointed from `http://10.129.1.16:8093/rerank` to
  `http://10.129.1.17:8112/rerank`.
- `hermes_rag_common.py`'s `RERANK_TIMEOUT` restored `30 -> 15` (its value before §3b's CPU move
  required raising it) — the CPU-slow path that justified 30s no longer exists.

**Real, measured latency — read before assuming the §3b table above is still current:**

| | §3b (HomeD13, CPU) | Now (`dgx-spark2`, GPU) |
|---|---|---|
| Rerank call alone, 2-doc smoke test | ~5.5s | ~0.02s |
| Full `search()` round trip (embed + KNN + rerank), real corpus | ~18.6s | ~0.25-0.3s |

The full round trip is now *faster* than the original pre-§3b figure (~0.7-0.8s) — both backends
are smaller/faster models than what ran pre-§3b, not just restored to parity. Verified live,
twice: once via `hermes_rag_common.embed()`/`search()` called directly, and once through the real
`tools/hermes-rag-query.py` CLI against the live corpus — a *first* CLI run read ~25.6s (page-cache
cold-start reading `vectors.db` off the LUKS container after a period of disuse, mostly wall-clock
wait with low CPU — confirmed, not assumed, by a second run against a different query immediately
after, which came back in ~0.33s and stayed fast on a third run).

**Found, not fixed — out of scope for this change:** `infra/hermes-rag/README.md` §9's own
description of `hermes-rag-mcp.py`'s injection screening (Layer 1 pattern scan + Layer 2 Prompt
Guard 2 classifier) is stale — that file's own changelog (1.4.0, 2026-12-06) already records both
layers removed when HermesGuard was decommissioned fleet-wide. §9 below is NOT corrected in this
pass; flagged here for whoever next touches that section.

## 3e. 2026-12-18 — the real blocker to "RAG via Matrix": ROUTER_URL vs HERMES_ROUTER_URL

Verifying §3d's reranker relocation actually reached a real Matrix user found a second, much
older, unrelated bug: `hermes_rag_common.router_chat()` — the call that writes the final answer
from retrieved chunks, used by `hermes-retrieve.py`, `hermes-market-sync.py`, and
`hermes-rag-source-discovery.py` — read `os.environ.get("HERMES_ROUTER_URL", ...)`. Ten of twelve
fleet unit files (including `hermes-retrieve.service`, `hermes-market-sync.service`) set plain
`ROUTER_URL` instead, and `hermes-rag-source-discovery.service` set neither. All three callers had
been silently falling through to the hardcoded `http://127.0.0.1:8080` default — the dead, retired
V5 `hermes-router.py` address — since each was built. Only `hermes-news-digest-{daily,weekly}.service`
happened to set `HERMES_ROUTER_URL` correctly and were never affected.

Confirmed live before touching anything: a real Matrix user's retrieve-shaped question on
2026-12-18 got "Answer synthesis failed: Connection refused" in reply — not intermittent, not
caused by §3d's own work, deterministic every time the `retrieve` Buzz topic was actually
exercised (three injected test tasks reproduced it identically; RAG search itself always
succeeded, only the synthesis call failed). Traced past socket/firewall/venv dead ends to this
exact line by tracing `os.environ` by hand at each stage of module import until the hardcoded
default won even with the right value forced into the environment moments before import.

Fixed (`hermes_rag_common.py` 1.15.0) to check both names — `HERMES_ROUTER_URL` first (the two
working services' own convention), then plain `ROUTER_URL` (the dominant convention everywhere
else) — rather than picking one and silently re-breaking the other side. Only one unit file needed
a change beyond the already-correct ones: `hermes-rag-source-discovery.service` gained the
`ROUTER_URL` override it had never had. Verified live end-to-end after redeploy: injected a fresh
`retrieve`-topic task through the real Buzz pipeline — claimed, searched, and a real grounded
answer (citing actual indexed content) published in 3 seconds, where every attempt before the fix
failed after the full ~35s retry/backoff window. Full account: `CLAUDE.md`.

## 3f. 2026-12-22 — embed/rerank relocated again, Spark2 -> Spark0

Direct operator request, following an audit that found Spark2 was still carrying the embed/rerank
pair as its one remaining non-TP2 tenant — `HermesAgentV7/IMPLEMENTATION_PLAN.md` §2.2 calls
evacuating every non-TP2 role off Spark1/Spark2 a "required tightening step," and Spark0 (live
since 2026-12-21/22, now hosting Conductor) was the natural destination, not a new candidate host.

Checked live before moving anything, per this project's own standing discipline: Spark0's GB10
unified memory had Conductor (Hermes-4.3-36B) using ~69GiB with GPU utilization at 0%, real
headroom for two 0.6B models; ports 8111/8112 were free there; the same llama.cpp build already
running Conductor (`/opt/llama.cpp/build/bin/llama-server`) is the same GB10/Blackwell family as
Spark2's, so no fresh compile was needed. One real finding from this check: **Spark0's `ufw` is
`inactive`** — no firewall enforced on that host at all, unlike every other node in the fleet
(Spark1/Spark2/HomeD13 all run `ufw` active with explicit rules). This isn't something this change
caused, but it means no new firewall rule was added for 8111/8112 on Spark0 because there's
currently nothing to add a rule to — flagged for the operator as a separate finding, not fixed
here, since enabling `ufw` on Spark0 is a broader decision than this one relocation.

Both model files (`Qwen3-Embedding-0.6B-Q8_0.gguf`, `Qwen3-Reranker-0.6B-Q8_0.gguf`) copied
directly Spark2→Spark0 (`scp -3`, no intermediate hop) and checksum-verified byte-for-byte
identical before use. Same exact `llama-server` flags as Spark2's own start scripts — only the
host changed. New `hermes-embed-rag-spark0.service`/`hermes-rerank-rag-spark0.service` (mirroring
the Spark2 units exactly) deployed, enabled, and verified via direct `curl` against both endpoints
before any caller was touched, then again from Spark1 (the real caller host) to confirm the
network path itself works, not just that the process answers on loopback.

Five callers repointed from `10.129.1.17` to `10.129.1.14` (same ports, 8111/8112):
`hermes-retrieve.service`, `hermes-feed-reader.service`, both
`hermes-news-digest-{daily,weekly}.service`, and `tools/hermes-rag-mcp.py`'s own hardcoded
`os.environ.setdefault()` — the last of these deployed live directly to Spark1's checkout rather
than left for the next `git pull`, since it has no systemd unit and is invoked ad hoc per MCP
session, not as a running daemon. `hermes-retrieve.service` (the one long-running `Type=simple`
daemon in the group) was actually restarted; the three `Type=oneshot` timer-triggered scripts were
left un-restarted — `daemon-reload` alone is enough for their next scheduled firing, restarting
them would have re-run today's work early. Verified end-to-end with a real
`hermes_rag_common.embed()`+`search()` call from Spark1 against the new Spark0 backends (not a
health check): embedding returned the expected 1024-dim vector, and `search()` returned real,
relevant indexed results. `RERANK_TIMEOUT`/`EMBED_TIMEOUT` left unchanged (15s/30s) — Spark0 is
the same hardware class as Spark2, confirmed via `nvidia-smi`, not assumed.

Spark2's old `hermes-embed-rag-spark2.service`/`hermes-rerank-rag-spark2.service` stopped and
disabled at the time, same rollback pattern as every prior move in this chain — later actually
removed from disk the same day, along with every other superseded embed/rerank pair this chain
left behind (Spark's own original `hermes-embed`/`hermes-rerank`, HomeD13's
`hermes-embed-rag-homed13`/`hermes-rerank-homed13`), in a separate, direct-operator-requested
fleet-wide sweep for outdated roles/services still on disk — see this file's own Revision History
below and `CLAUDE.md`'s own entry for that date. `tools/hermes_rag_common.py` (1.16.0, comment-only) and
`tools/hermes-rag-mcp.py` (1.4.5) updated to match; `infra/hermes-rag/start-embed-rag-spark0.sh`,
`hermes-embed-rag-spark0.service`, `start-rerank-rag-spark0.sh`, and
`hermes-rerank-rag-spark0.service` are new tracked files mirroring the live deploy. Full account:
`CLAUDE.md`.

## 4. Ingesters (four corpora, one pattern each)

Each ingester is a `Type=oneshot` service plus a daily catch-up `.timer`. Install both together per corpus:

```bash
for name in hermes-rag-ingest-podcasts hermes-rag-ingest-ops hermes-rag-ingest-kb; do
  sudo cp "$name.service" "$name.timer" /etc/systemd/system/
done
sudo systemctl daemon-reload
sudo systemctl enable --now \
  hermes-rag-ingest-podcasts.timer \
  hermes-rag-ingest-ops.timer hermes-rag-ingest-kb.timer
```

Staggered on purpose (06:50 / 06:57 / 06:59) — sequential, not simultaneous, since they share one
`vectors.db` and one embedding backend. Run any one manually first to confirm before trusting the timer:

```bash
```

**`hermes-rag-ingest-podcasts.service` needs `TimeoutStartSec=21600`** (6 hours) — a full backfill run over
~1150 real transcripts is slow; the daily catch-up run afterward is fast (only new/changed files), but the
generous timeout stays in the unit permanently rather than being tuned down, since a future re-backfill
(a corpus reset, a parser rewrite) would hit the same wall again otherwise.

`hermes-rag-ingest-kb.py`'s `RAGDocs` root (`/mnt/nas2-hermes-backup/RAGDocs`) is a NAS share — confirm the
NFS mount is live before enabling its timer, same `RequiresMountsFor`-style caveat as the database itself,
though this one isn't declared in the unit (the NAS mount predates Phase 30 and is assumed already mounted
fleet-wide, unlike the LUKS container which is Spark-specific and unlock-gated).

## 5. Source discovery (Phase 30h)

```bash
sudo cp hermes-rag-source-discovery.service hermes-rag-source-discovery.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-rag-source-discovery.timer
```

Read-only against the RAG corpora, write-only against its own `discovery_candidates` table — never
acquires or indexes a resource itself (that's §5a below, as of S48). Boss review happens via the CLI
(`hermes-rag-source-discovery.py list` / `decide`) or the portal below; either way calls the same
`hermes_rag_common.decide_candidate()`.

## 5a. Candidate acquisition (S48)

```bash
sudo cp hermes-rag-discovery-acquire.service hermes-rag-discovery-acquire.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-rag-discovery-acquire.timer
```

The first real acquisition tool against `discovery_candidates` — §5 only ever recorded a decision.
Resolves a URL (the extractor's own optional capture, a free regex over `source_citation`, then a
search fallback — up to `SEARCH_RESOLVE_PER_RUN` resolutions per run, Tavily first while this
month's tracked usage stays under the operator's real `TAVILY_MONTHLY_BUDGET` of 1,000
credits/month, Brave as the second resolver once that's exhausted; usage is tracked persistently
in `hermes_rag_common.search_api_usage`, keyed by UTC calendar month, so it survives across every
hourly run and resets itself next month), fetches it through `hermes_egress_guard.fetch_public_url()`
(1.3.0's SSRF-safe primitive — never a raw `urllib` call, since the target originates from untrusted
LLM-extracted content), extracts text (PDF via `hermes_doc_to_markdown.py`, everything else via a
small stdlib HTML extractor), screens it through the same L1+L2 guard the retrieval/search paths
already apply to untrusted content, then chunks/embeds/inserts under a new `discovered` corpus.
`book`/`podcast` candidates only ever resolve to a page *about* the work — stated in the chunk's own
citation, never presented as the real thing. Needs a `BRAVE_API_KEY` Vaultwarden item alongside
`TAVILY_API_KEY` for the fallback to actually fire; missing it just means no fallback once Tavily's
monthly budget runs out, logged as a warning rather than failing the run.

## 6. Review portal (Phase 33)

**Vault item first** — `PORTAL_USER`/`PORTAL_PASSWORD` come from Vaultwarden, not this repo:

```text
Vaultwarden → Fleet-Service collection → New item → Login
  name: rag-discovery-portal
  username: <pick one>
  password: <generate one>
```

```bash
sudo cp hermes-rag-discovery-portal.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-rag-discovery-portal
```

**No `ufw` rule needed or present for port 8093** — checked against the Spark's real, live ruleset while
writing this (`sudo ufw status verbose`) rather than assumed: only `22`/`6167`/`8100`/`8101` have explicit
allow rules, all scoped to `10.129.1.0/24` (the LAN). The portal instead binds `100.96.59.79:8093` — the
Spark's own tailnet IP — and never `0.0.0.0` (see the script's own module docstring), so LAN/internet
interfaces can't route to it at all regardless of `ufw`; reachability over the tailnet comes from
`tailscaled`'s own interface-scoped netfilter handling of `tailscale0`, the same mechanism
`infra/muncraft-tailscale-ext/README.md`'s design notes describe for why `--netfilter-mode=off` matters on
a *second* instance. Don't add a `ufw` rule for this port by analogy with `hermes-broker`/`hermes-buzz`
above — those bind the LAN IP and genuinely need one; this one doesn't and adding one would be a no-op at
best.

Reach it at plain `http://100.96.59.79:8093/` — HTTP Basic Auth prompts immediately; the Vaultwarden item
above is what it checks against.

**Two tabs as of 1.4.0:** "Candidates" (30h's review queue, the portal's original purpose) and "Topics of
Interest" (a plain-text editor for `infra/hermes-news-digest/topics.yaml`, Phase 31 — round-trips the raw
file verbatim, same "flat list, `#` comments, blank lines ignored" contract `hermes-news-digest.py`'s own
`load_topics()` already enforces). Both tabs share this one service; no separate install step for the
second one.

**Executable bit:** if this ever gets committed from a Windows checkout again, re-check
`hermes-rag-discovery-portal.py` and `-wrapper.sh` are `100755`, not `100644` — this exact mistake took the
service down on first deploy (`ExecStart` failing `203/EXEC`, masked by `Restart=always` as a restart loop;
full incident in `IMPLEMENTATION_PLAN.md` §7 Phase 33's revision-history entry). `git update-index
--chmod=+x <path>` fixes it without a content change.

## 7. Query tool

No service — a CLI, or `skills/rag-query/SKILL.md`'s pointer for either persona:

```bash
/opt/hermes/venvs/rag/bin/python3 /home/pmoney/HermesAgentV5/tools/hermes-rag-query.py \
  "what did Security Now say about passkeys" --corpus podcasts --top-k 5
```

## 8. Verify

```bash
systemctl status hermes-embed hermes-embed-homed13 hermes-embed-worker \
  hermes-rag-discovery-portal --no-pager

curl -s http://127.0.0.1:8092/health 2>/dev/null || echo "no /health on llama-server — check journalctl instead"

sudo -u pmoney sqlite3 /mnt/hermes-data/rag/vectors.db \
  "SELECT corpus, COUNT(*) FROM chunks GROUP BY corpus;"
```

Real numbers per corpus (not zero, not an error) confirm ingestion actually ran. Then a real query:

```bash
/opt/hermes/venvs/rag/bin/python3 tools/hermes-rag-query.py "test query" --top-k 1 --json
```

## 9. MCP server (portable client access)

`hermes-rag-mcp.py` (1.1.0) exposes the same index to any MCP-speaking client — Claude Desktop,
Claude Code, or anything else that talks MCP — as four tools: `rag_search` (read-only),
`rag_list_corpora`, `rag_reindex` (runs one of §4's four ingest scripts, never a direct write to
the vector store), and `rag_reindex_progress`. No new service, no new listening port, no new
bearer token: it's an stdio server, spawned fresh per client session, reached over SSH the same
way every other remote operation on this fleet already is. **Portability is the whole point** —
any client machine with an SSH key already configured for this host runs the identical command:

```json
{
  "mcpServers": {
    "hermes-rag": {
      "command": "ssh",
      "args": [
        "<your-ssh-host-alias-for-the-Spark>",
        "/opt/hermes/venvs/rag/bin/python3",
        "/home/pmoney/HermesAgentV5/tools/hermes-rag-mcp.py"
      ]
    }
  }
}
```

Drop that into Claude Desktop's `claude_desktop_config.json` or Claude Code's own MCP config on
*any* machine that already has a working SSH config entry for the Spark — no per-machine
credential setup beyond the SSH key that already exists.

**`rag_reindex` is fire-and-forget, not a blocking call.** It launches the corpus's ingest script
detached (`start_new_session=True`, output redirected to a log file, a wrapping shell writes the
real exit code to a sidecar file once the script actually exits) and returns immediately —
podcasts alone has taken tens of minutes for a real backfill this project has already run, well
past what most MCP clients let one tool call block for. Job state lives under
`~/.hermes/state/rag-reindex/{corpus}.{json,log,exit}`, read from disk rather than kept in this
process's own memory, specifically so `rag_reindex_progress` works from a **different** MCP
session — even a different client machine — than the one that started the job; the launched
process's detachment is what lets it keep running to completion after the SSH session that
started it ends. Calling `rag_reindex` again for a corpus that's already running refuses (
`status: "already_running"`) rather than launching a second one.

**Injection screening on every returned string** — direct request, "always do injection
protection at every possible interaction." A retrieved chunk's text and citation, and a
`rag_reindex` run's captured output, are all screened before they leave the process: Layer 1
(`hermes_injection_guard.py`'s deterministic pattern scanner, scored with `role="tool"` — the same
treatment `hermes-router.py`'s own proxy path gives retrieved/tool content) for everything, plus
Layer 2 (`hermes-guard`'s resident Prompt Guard 2 classifier, `10.129.1.15:8096` — **not**
`127.0.0.1`, it binds the LAN IP explicitly, same as the broker) for a search result's chunk text
specifically. A hit on either layer redacts that one result (citation and block reason kept, text
withheld) rather than failing the whole call. `rag_search`'s response carries a `layer2_available`
flag — Layer 2 fails open on its own unreachability (a classifier hiccup must not take down every
search) but that degradation is always visible in the response, not just a server-side stderr line
no MCP client surfaces.

**Requires `guard-token` reachable from this vault** (Vaultwarden item `guard-token`, field
`password` — same item `hermes-guard-wrapper.sh` already fetches) and `hermes-guard.service`
running; if it's ever moved off `10.129.1.15:8096`, override via `HERMES_GUARD_URL` in the
environment the SSH command lands in, don't hardcode a new default here.

No systemd unit for this one — verify by hand:

```bash
ssh <host-alias> /opt/hermes/venvs/rag/bin/python3 /home/pmoney/HermesAgentV5/tools/hermes-rag-mcp.py
# then, from a second terminal, speak a minimal MCP initialize/tools-list handshake at it,
# or just point a real MCP client at the config above and check its own tool-discovery UI.
```

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.12.0 | 2026-12-22 | Direct operator request, same day, broader in scope: a fleet-wide sweep for outdated roles/services still on disk found every superseded embed/rerank pair this chain's own rollback-copy history had left behind, still stopped+disabled but never actually removed — Spark's own original `hermes-embed`/`hermes-rerank` (disabled since §3b, 2026-12-08), HomeD13's `hermes-embed-rag-homed13`/`hermes-rerank-homed13` (disabled since §3c/§3d), and Spark2's `hermes-embed-rag-spark2`/`hermes-rerank-rag-spark2` (disabled earlier the same day by 1.11.0 below). All five units, their start scripts, and their model weights actually deleted from each host's live disk this time — components table and §3f/§3d text updated to match; full account, including every other role/service this same sweep touched, in `CLAUDE.md`'s own entry for this date. |
| 1.11.0 | 2026-12-22 | New §3f: embed/rerank relocated again, Spark2 → Spark0, the last non-TP2 tenant evacuated off either Spark node per `HermesAgentV7/IMPLEMENTATION_PLAN.md` §2.2. Same models, same flags, new host — real headroom confirmed on Spark0 (Conductor using ~69GiB, 0% GPU util) before moving. Components table updated; a real, pre-existing finding surfaced (not fixed): Spark0's own `ufw` is `inactive` fleet-wide, unlike every other node. Five callers repointed and verified end-to-end with a real `embed()`+`search()` call from Spark1; Spark2's old services stopped+disabled, not deleted (later actually removed — see 1.12.0 above). Full account: `CLAUDE.md`. |
| 1.10.0 | 2026-12-18 | New §3e: found and fixed the real blocker to RAG-via-Matrix — `router_chat()` read `HERMES_ROUTER_URL`, but `hermes-retrieve.service`/`hermes-market-sync.service` set plain `ROUTER_URL` and `hermes-rag-source-discovery.service` set neither, so all three had always fallen through to the dead `127.0.0.1:8080` default. Fixed to check both names; verified live with a real published answer. Full account: `CLAUDE.md`. |
| 1.9.0 | 2026-12-18 | Finished the relocation §1.8.0/§3c left half-done: the reranker (`hermes-rerank-homed13.service`, CPU-only on HomeD13 since §3b/2026-12-08) stayed behind when the embedder moved to `dgx-spark2:8111`, leaving reranking as the entire real latency cost of a RAG query (~17-18s) even after embedding dropped to sub-second. New §3d: relocated to `dgx-spark2:8112` (GPU, same model, same host as the embedder), old HomeD13 instance stopped+disabled (not deleted), every caller's `HERMES_RAG_RERANK_URL` repointed, `hermes_rag_common.py`'s `RERANK_TIMEOUT` restored 30→15. Real measured full `search()` round trip: ~18.6s → ~0.25-0.3s, better than the original pre-§3b ~0.7-0.8s figure. Components table updated; also flags (not fixes) that §9's injection-screening description is stale against `hermes-rag-mcp.py`'s own 1.4.0 changelog. |
| 1.8.0 | 2026-12-17 | Direct operator request: documented the RAG-dedicated GPU embedder this file had never recorded (`hermes-embed-rag-homed13.service`, introduced 2026-12-16 to stop RAG `search()` calls timing out against the CPU-only memory backend) and its same-day relocation to `dgx-spark2:8111` — HomeD13's 3060 was saturated by dispatch's vLLM, `dgx-spark2` had real measured headroom where `dgx-spark` did not. New §3c; components table updated; old HomeD13 service stopped+disabled (not deleted); every caller's `HERMES_RAG_EMBED_URL`/MCP-server `setdefault` repointed and verified end-to-end (real `embed()`+`search()` call from `dgx-spark`, 1024-dim output confirmed unchanged). |
| 1.7.0 | 2026-12-08 | Direct operator request: embed + rerank backends moved off the Spark entirely to HomeD13 (CPU-only there), relieving the memory pressure that was blocking GLM-5.3-Flash restarts (MIN_AVAIL_GIB=100). New section 3b documents the move, two real bugs found doing it (--n-gpu-layers 0 not actually CPU-only on this CUDA-linked build; libcublas.so.12 missing even for CPU-only startup), and the measured ~0.7s -> ~18.6s per-query latency cost, accepted by direct operator sign-off after seeing the real number. Components table updated; hermes-embed.service/hermes-rerank.service disabled (not deleted) on the Spark. |
| 1.6.0 | 2026-12-04 | Direct operator request: §5a's resolution-budget description updated for the real Tavily monthly credit cap (1,000/month, tracked persistently) plus Brave as a second resolver once it's exhausted — matches `hermes-rag-discovery-acquire.py` 1.1.0. |
| 1.5.0 | 2026-12-03 | New §5a: `hermes-rag-discovery-acquire.{service,timer}` (S48) — the first real acquisition tool against `discovery_candidates`, closing the gap §5's own text has always named ("never acquires or indexes a resource itself"). Components table and the shared-venv list updated to include it. Also corrects this file's own header, which had drifted to 1.3.0 while the table below already recorded 1.4.0. |
| 1.4.0 | 2026-09-09 | Direct request: the `fleet-docs` corpus is retired — this repo's own documentation is no longer a RAG target. That corpus had exactly one source (`hermes-rag-ingest-docs.py --repo ~/HermesAgentV5`), so the ingester and its `.service`/`.timer` are deleted rather than disabled, `fleet-docs` is dropped from `hermes-rag-mcp.py`'s `CORPORA` and `hermes-rag-eval.py`'s corpus list, and the 946 already-indexed chunks (79 sources) are purged from `vectors.db` — a corpus removed from `CORPORA` but left in the table would still be reachable by a `corpus=None` search. |
| 1.3.0 | 2026-09-04 | §3 rewritten for the embed swap (Qwen3-Embedding-0.6B -> 8B, model-review finding: #1 on a Jan 2026 MTEB English snapshot). New §3a: `hermes_rag_common.py` 1.7.0 / `hermes-memory.py` 1.4.0 self-migrate `vec_chunks`/`vec_turns` on dimension mismatch (drop, recreate, re-embed every existing row) — documented as required-but-automatic, plus the two things worth doing by hand (restart both embed backends together first; smoke-test before trusting it, since `ggml-org/llama.cpp#26044`'s Volta NaN-embedding bug is architecturally unlikely but not live-verified against this fleet's GB10/Blackwell hardware). HomeD13's instance moved to CPU-only — the 8B model doesn't fit alongside ComfyUI's resident SDXL checkpoint in 12GB VRAM. |
| 1.2.0 | 2026-09-04 | `rag_reindex` rebuilt fire-and-forget plus a new `rag_reindex_progress` tool, direct request ("the mcp should have a 'rag reindex progress' as well") — the original blocking design (1.1.0) could exceed an MCP client's own tool-call timeout on a large podcast catch-up. Job state now on disk under `~/.hermes/state/rag-reindex/`, checkable from a different MCP session or client machine than the one that started the run. Verified live: start/already-running-refusal/poll-to-completion, plus a real (non-dry-run) fleet-docs reindex through the tool itself to pick up this same file's own 1.1.0 edit. |
| 1.1.0 | 2026-09-04 | Adds §9, `hermes-rag-mcp.py` — MCP server exposing search/reindex over stdio, portable across client machines via SSH (direct request: "the MCP ability needs to be portable enough between at least two machines"). Two-layer injection screening on every returned string per a second direct request ("always do injection protection at every possible interaction"), verified live end-to-end (initialize/tools-list/tools-call handshake, plus a real query that triggered a genuine Layer 1 block). |
| 1.0.1 | 2026-08-30 | HermesAgentV5 consolidation: Usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 1.0.0 | 2026-08-19 | Initial version — the one `infra/*` directory still missing its own README, flagged in `IMPLEMENTATION_PLAN.md` 4.73.0 and left open since. Written from the real, already-deployed unit files and scripts in this checkout, not from a fresh build — every step here reflects what Phase 30/31/33's live deployment actually needed, including the two real bugs those phases hit (the LUKS-mount root-ownership pattern shared with `hermes-broker`, and Phase 33's executable-bit deploy failure). Flags one still-open gap rather than silently fixing it: `sqlite-vec` is a real runtime import in `hermes_rag_common.py` but isn't listed in `requirements.txt`, left unpatched here since a separate, concurrent session had that exact file open the same day. |
