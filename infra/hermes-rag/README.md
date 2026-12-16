# hermes-rag — recreate checklist

**Version:** 1.8.0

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
| `hermes-embed.service` | Spark | **Disabled 2026-12-08** (not deleted — see §3b). Was the resident llama.cpp server, Qwen3-Embedding-8B-Q8_0, `127.0.0.1:8092` |
| `hermes-rerank.service` | Spark | **Disabled 2026-12-08** (not deleted — see §3b). Was the resident llama.cpp server, Qwen3-Reranker-0.6B-Q8_0, `127.0.0.1:8093` |
| `hermes-embed-homed13.service` | HomeD13 | The embedding backend for `memory.service` ONLY as of 2026-12-16 (was *every* embed consumer 2026-12-08–2026-12-16; see §3c for why that split) — `0.0.0.0:8092`, CPU-only, Qwen3-Embedding-8B-Q8_0. Still also serves the original bulk-ingestion worker below |
| `hermes-embed-worker.service` | HomeD13 | Pulls `embed`-typed jobs from the broker, calls the HomeD13 backend above, reports back — originally the only consumer of `hermes-embed-homed13.service`, no longer true as of 2026-12-08 |
| `hermes-rerank-homed13.service` | HomeD13 | New 2026-12-08 — `0.0.0.0:8093`, CPU-only, Qwen3-Reranker-0.6B-Q8_0. No prior HomeD13 counterpart existed (reranking is query-time only, nothing to repurpose); see §3b |
| `hermes-embed-rag-homed13.service` | HomeD13 | New 2026-12-16 — `0.0.0.0:8094`, **GPU**, Qwen3-Embedding-0.6B-Q8_0. Every RAG-side embed consumer (`hermes-retrieve`, `hermes-feed-reader`, the RAG MCP server, every `rag-*` ingest script); `memory.service` never points here. See §3c |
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

## 3c. 2026-12-15 — RAG split onto its own GPU-backed embed endpoint

**§3b's "both embed backends live only on HomeD13" is now only true of the embed/rerank *pair itself*
sharing a host — the single embed port it describes is no longer single.** §3b's own ~18.6s-per-query
figure was for `rerank()` alone; `embed()` on that same 8B/CPU backend costs **~44s** per query-time
call, which made `rag_search` time out end-to-end in real use (not just slow — unusable). Direct
operator instruction, from the MCP-evaluation follow-up session: give RAG its own backend.

- **New:** `hermes-embed-rag-homed13.service` — `10.129.1.16:8094`, Qwen3-Embedding-0.6B-Q8_0,
  **GPU** (`--n-gpu-layers 99`), alongside `hermes-dispatch-vllm.service`'s Qwen3-8B-AWQ on the same
  12GB RTX 3060 (`infra/hermes-dispatcher/README.md`). Every RAG-side consumer — `hermes-retrieve`,
  `hermes-feed-reader`, the RAG MCP server (`hermes-rag-mcp.py` 1.4.2), every `rag-*` ingest script —
  moves here via `HERMES_RAG_EMBED_URL`.
- **Unchanged:** `hermes-embed-homed13.service` (`:8092`, 8B, CPU) stays memory.service's backend
  exclusively. Swapping it too would force `hermes-memory.py`'s own `_migrate_vec_turns_dims()` to
  re-embed all 2.16M rows of `vec_turns` inline at next connect — measured elsewhere on this project
  at ~9-15h blocking `memory.service` outright for a table this size. Not attempted.
- `hermes_rag_common.py`'s `EMBED_DIMS` moves 4096 → 1024 (the 0.6B's native output size — it was
  1024 before the 2026-09-04 8B swap, see that entry above). `_migrate_vec_chunks_dims()` handles the
  live consequence automatically: 90,275 existing chunks re-embedded against the new backend on next
  connect, a few minutes, one-time, self-contained.
- **The RAG and memory vector spaces are now dimensionally incompatible by design.** The "both
  instances must track one model choice" rule from §3/§3a still applies, just scoped *within* each
  space now instead of globally: every RAG consumer on 8094/0.6B, every memory consumer on 8092/8B,
  never crossed.
- `hermes-rag-mcp.py` (SSH stdio, no systemd unit, no environment of its own) needed its own fix
  first and separately (1.4.1): its process-level URL defaults still pointed at the pre-2026-12-08
  Spark addresses, dead since that move — `os.environ.setdefault()` ahead of the `hermes_rag_common`
  import now sets the correct post-split HomeD13 URLs, with an explicit env var from the invoking
  client still taking precedence.

**Real bug found and fixed same day, before this was ever committed:** the new service's first
rollout used `--ctx-size 2048` with the implicit default of one request slot (`--parallel` unset).
Real concurrent load (the retrieve/feed-reader/MCP-server/migration callers named above landing on
this port close together) produced exactly the failure that shape predicts — confirmed live in this
service's own log, `failed to find a memory slot` / `failed to find free space in the KV cache`, and
a real `hermes-feed-reader.service` crash hitting this port mid-migration
(`RuntimeError: embedding backend ... unreachable: urlopen timed out`). Every chunk this backend
embeds is already bounded by an ingest-side `MAX_CHUNK_CHARS` of 1800-2000
(`hermes-feed-reader.py`/`hermes-rag-ingest-*.py`/`hermes-rag-discovery-acquire.py`) — nowhere near
token-expensive even in the worst case, so the fix is about slot count, not per-sequence length:
`start-embed-rag-homed13.sh` 1.1.0 sets `--parallel 4` (one slot per named caller category) with
`--ctx-size 4096` (1024 tokens/slot) — a 2x total-context increase, not an arbitrary jump to the
unrelated vLLM dispatcher's 8192/16384 scale. Verified live: 6 real concurrent embedding requests
against the restarted service all returned `200` with zero slot/context errors in the journal
afterward (every prior instance of that error in the log predates the restart).

**GPU-headroom math, checked before and after, because this card is shared with a live production
chat-completions path:** `hermes-dispatch-vllm.service` caps itself at `--gpu-memory-utilization
0.85`, i.e. a hard ≤10,444MiB target on this 12,288MiB card — leaving a **structural ≥1,844MiB
ceiling for everything else**, regardless of what else is running, as long as that everything-else
stays under it. Measured live: this service's footprint grew from 1,258MiB (the original
`--ctx-size 2048`/1-slot rollout) to 1,476MiB (`--ctx-size 4096`/4-slot fix) — comfortably inside
that 1,844MiB ceiling with ~368MiB to spare, confirmed via `nvidia-smi --query-compute-apps` before
and after, without restarting `hermes-dispatch-vllm.service` itself. **Flagged, not fixed, as a
separate and already-pre-existing risk:** this GPU's vLLM instance (`--max-model-len 16384`,
`infra/hermes-dispatcher/hermes-dispatch-vllm.service`) failed its own first boot attempt the same
day on a KV-cache OOM (`2.25 GiB needed, 2.03 GiB available`) and only succeeded on systemd's
automatic retry, with barely more margin the second time (304 KV blocks, 1.19x concurrency
headroom) — *before this new service existed to compete for anything*. That fragility sits in
vLLM's own startup profiling on this specific card at this `max-model-len`, independent of
`hermes-embed-rag-homed13.service`; this entry does not touch or resolve it, since doing so would
mean restarting a live, healthy production path to test a change, which this session deliberately
avoided per its own stated caution.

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
| 1.8.0 | 2026-12-15 | Direct operator instruction, from the MCP-evaluation follow-up session: new §3c documents `hermes-embed-rag-homed13.service` (`:8094`, Qwen3-Embedding-0.6B-Q8_0, GPU) — RAG's own embed backend, split off because the 8B/CPU backend's ~44s/query made `rag_search` time out end-to-end, while `memory.service` keeps the 8B/CPU backend exclusively to avoid a ~9-15h inline re-embed of `vec_turns`. `hermes_rag_common.py` (1.13.0) and `hermes-rag-mcp.py` (1.4.2) updated to match; `EMBED_DIMS` moves 4096→1024. Same-day fix, found under real concurrent load before this was ever committed: the new service's original `--ctx-size 2048` with no `--parallel` set gave it exactly one request slot, producing real "failed to find a memory slot" errors and one `hermes-feed-reader.service` crash; fixed to `--parallel 4`/`--ctx-size 4096` (`start-embed-rag-homed13.sh` 1.1.0), verified live via a clean 6-way concurrent request test. GPU-headroom math checked against `hermes-dispatch-vllm.service`'s own 0.85-utilization structural ceiling (≥1,844MiB) without restarting that live service; its own pre-existing, same-day KV-cache-OOM-on-first-boot fragility is flagged, not fixed, here. Components table updated. |
| 1.7.0 | 2026-12-08 | Direct operator request: embed + rerank backends moved off the Spark entirely to HomeD13 (CPU-only there), relieving the memory pressure that was blocking GLM-5.3-Flash restarts (MIN_AVAIL_GIB=100). New section 3b documents the move, two real bugs found doing it (--n-gpu-layers 0 not actually CPU-only on this CUDA-linked build; libcublas.so.12 missing even for CPU-only startup), and the measured ~0.7s -> ~18.6s per-query latency cost, accepted by direct operator sign-off after seeing the real number. Components table updated; hermes-embed.service/hermes-rerank.service disabled (not deleted) on the Spark. |
| 1.6.0 | 2026-12-04 | Direct operator request: §5a's resolution-budget description updated for the real Tavily monthly credit cap (1,000/month, tracked persistently) plus Brave as a second resolver once it's exhausted — matches `hermes-rag-discovery-acquire.py` 1.1.0. |
| 1.5.0 | 2026-12-03 | New §5a: `hermes-rag-discovery-acquire.{service,timer}` (S48) — the first real acquisition tool against `discovery_candidates`, closing the gap §5's own text has always named ("never acquires or indexes a resource itself"). Components table and the shared-venv list updated to include it. Also corrects this file's own header, which had drifted to 1.3.0 while the table below already recorded 1.4.0. |
| 1.4.0 | 2026-09-09 | Direct request: the `fleet-docs` corpus is retired — this repo's own documentation is no longer a RAG target. That corpus had exactly one source (`hermes-rag-ingest-docs.py --repo ~/HermesAgentV5`), so the ingester and its `.service`/`.timer` are deleted rather than disabled, `fleet-docs` is dropped from `hermes-rag-mcp.py`'s `CORPORA` and `hermes-rag-eval.py`'s corpus list, and the 946 already-indexed chunks (79 sources) are purged from `vectors.db` — a corpus removed from `CORPORA` but left in the table would still be reachable by a `corpus=None` search. |
| 1.3.0 | 2026-09-04 | §3 rewritten for the embed swap (Qwen3-Embedding-0.6B -> 8B, model-review finding: #1 on a Jan 2026 MTEB English snapshot). New §3a: `hermes_rag_common.py` 1.7.0 / `hermes-memory.py` 1.4.0 self-migrate `vec_chunks`/`vec_turns` on dimension mismatch (drop, recreate, re-embed every existing row) — documented as required-but-automatic, plus the two things worth doing by hand (restart both embed backends together first; smoke-test before trusting it, since `ggml-org/llama.cpp#26044`'s Volta NaN-embedding bug is architecturally unlikely but not live-verified against this fleet's GB10/Blackwell hardware). HomeD13's instance moved to CPU-only — the 8B model doesn't fit alongside ComfyUI's resident SDXL checkpoint in 12GB VRAM. |
| 1.2.0 | 2026-09-04 | `rag_reindex` rebuilt fire-and-forget plus a new `rag_reindex_progress` tool, direct request ("the mcp should have a 'rag reindex progress' as well") — the original blocking design (1.1.0) could exceed an MCP client's own tool-call timeout on a large podcast catch-up. Job state now on disk under `~/.hermes/state/rag-reindex/`, checkable from a different MCP session or client machine than the one that started the run. Verified live: start/already-running-refusal/poll-to-completion, plus a real (non-dry-run) fleet-docs reindex through the tool itself to pick up this same file's own 1.1.0 edit. |
| 1.1.0 | 2026-09-04 | Adds §9, `hermes-rag-mcp.py` — MCP server exposing search/reindex over stdio, portable across client machines via SSH (direct request: "the MCP ability needs to be portable enough between at least two machines"). Two-layer injection screening on every returned string per a second direct request ("always do injection protection at every possible interaction"), verified live end-to-end (initialize/tools-list/tools-call handshake, plus a real query that triggered a genuine Layer 1 block). |
| 1.0.1 | 2026-08-30 | HermesAgentV5 consolidation: Usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 1.0.0 | 2026-08-19 | Initial version — the one `infra/*` directory still missing its own README, flagged in `IMPLEMENTATION_PLAN.md` 4.73.0 and left open since. Written from the real, already-deployed unit files and scripts in this checkout, not from a fresh build — every step here reflects what Phase 30/31/33's live deployment actually needed, including the two real bugs those phases hit (the LUKS-mount root-ownership pattern shared with `hermes-broker`, and Phase 33's executable-bit deploy failure). Flags one still-open gap rather than silently fixing it: `sqlite-vec` is a real runtime import in `hermes_rag_common.py` but isn't listed in `requirements.txt`, left unpatched here since a separate, concurrent session had that exact file open the same day. |
