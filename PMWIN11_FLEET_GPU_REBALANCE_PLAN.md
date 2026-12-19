# PMWin11 / HomeD13 GPU rebalance — candidate plan

**Version:** 1.0.0

**Status: candidate plan, not yet approved for execution.** No hardware has been moved, no OS has been
reinstalled, and no fleet config has been touched. Everything below is written so execution can start
without re-deriving any of it.

## 1. Problem statement

HomeD13's `dispatch` role (`hermes-dispatch-vllm.service`, Qwen3-8B-AWQ) runs on its only GPU, an RTX 3060
12GB. Live-confirmed 2026-12-18:

```
nvidia-smi on homed13: NVIDIA GeForce RTX 3060, 9069 MiB used / 12288 MiB total / 2860 MiB free
```

This is the sole GPU-memory consumer on that host — confirmed via `nvidia-smi --query-compute-apps`,
one process (`VLLM::EngineCore`, 9052 MiB). `hermes-embed-homed13.service` (a second, independent
bulk-ingestion embedder, distinct from the RAG query-time embedder) is CPU-only and does not compete for
VRAM. The two prior relocations this session (RAG query-time embedder → `dgx-spark2:8111`, 2026-12-17; RAG
reranker → `dgx-spark2:8112`, 2026-12-18) both helped dgx-spark2's headroom but did not touch this card —
headroom on HomeD13's 3060 only moved from 1377 MiB free (pre-embed-move) to 2860 MiB free today, because
neither of those services ever ran on HomeD13's GPU in a way that mattered here. `dispatch`'s own model is,
and has been, the actual constraint.

## 2. Scope

**In scope:** the `dispatch` role, GLM-5.3-Flash TP2 (as the other major fleet VRAM consumer whose own
headroom this plan incidentally affects), and the RAG query-time embed/rerank services.

**Explicitly out of scope, by direct instruction during this plan's design conversation:**
- Any Anvil/mesh-generation role on PMWin11. `IMPLEMENTATION_PLAN.md` S19 describes this as built and
  live-verified (2026-10-08), but per the operator directly: **Anvil was not realized** — disregard that
  history for this plan. PMWin11's existing GPU is treated as unclaimed.
- Resuming Kiln/ComfyUI (SDXL/FLUX.2 Klein/Wan2.1) on HomeD13 — considered as an alternative design, not
  selected.
- Any other V6 dispatcher role (`coder`, `coder2`, `super`, `omni`, `nano`, etc.) not named above.

## 3. Target architecture

### 3.1 PMWin11 → Debian 13, dedicated fleet GPU host

PMWin11 (`10.129.1.10`, ASUS ROG Strix Z690-E Gaming WiFi, 1050W PSU — operator-confirmed headroom for the
three-GPU load below) stops being the operator's primary Windows desktop; that role moves to a new
machine, PMwin11-2. Nothing on the current PMWin11 install needs to be preserved.

Three GPUs, one role-cluster per card:

| Slot | Card | Role | Rationale |
|---|---|---|---|
| Existing (full-bandwidth) | RTX 5060 Ti 16GB | `dispatch` vLLM — Qwen3-8B-AWQ, ~9GB resident | Every fleet chat-completion request transits this; wants full PCIe bandwidth. ~7GB free for context/concurrency, vs. 2.86GB today on the 3060. |
| New, slot 2 (full-bandwidth) | RTX 5060 Ti 16GB (to be purchased/installed) | Abliterated-muse variant — `Huihui-Qwen3.8-27B-abliterated`, **UD-Q3_K_XL quant, 13GB** (already on disk, no download needed: `/mnt/nas2-hermes-backup/Private/LMStudioModels/huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF/Huihui-Qwen3.8-27B-abliterated-UD-Q3_K_XL.gguf`) | Only one of three real candidates that fits a 16GB card resident (see §4). ~3GB free for context. |
| Relocated from HomeD13, slot 3 (less-capable/lower-bandwidth) | RTX 3060 12GB | RAG embed + RAG rerank (moved off `dgx-spark2`) + new `asr` role | All three are small (sub-2GB / sub-2GB / ~3GB) and load-once-resident; a bandwidth-constrained slot costs model *load* time, not steady-state inference. |

Also hosts, CPU-only: `hermes-dispatcher.service` (LAN endpoint + health monitor) and `hermes-dispatch.service`
(Buzz topic classifier) — colocated with the backend they front, the same pattern HomeD13 uses today.

**Unverified, flagged rather than assumed:** the Z690-E Strix's exact per-slot PCIe lane allocation —
confirm from the board manual before buying/installing the second 5060 Ti, so "slot 2 full-bandwidth /
slot 3 less-capable" is based on the real spec, not a guess from memory. The existing 5060 Ti's current
reading (8509/16311 MiB used, live 2026-12-18) reflects today's Windows/desktop-era processes and is
irrelevant once the card is on a clean, headless Debian 13 install.

### 3.2 HomeD13 → fully vacated, repurposed as an OpenCode/ARTEX agent-tooling host

Per direct instruction: if the 3060 moves, **all** fleet-serving functions move off HomeD13, not just
`dispatch`.

- `hermes-dispatch-vllm.service`, `hermes-dispatch.service`, `hermes-dispatcher.service` — stopped,
  disabled, removed; superseded by the PMWin11 deployment above.
- `hermes-embed-homed13.service` (CPU-only bulk-ingestion embedder) — disposition not yet decided (stays as
  a CPU utility job, or relocates); not blocked by this plan either way since it never used HomeD13's GPU.
- **OpenCode** relocates here from PMWin11 (installed there 2026-12-15 per `CLAUDE.md` 1.23.0, pointed at
  the fleet dispatcher). Its `hermes` provider config needs repointing at PMWin11's new dispatcher address
  once §3.1 is live.
- **ARTEX** (`ARTEX-sandboxed-trial-runbook.md`, sibling repo at the GitHub root, 2026-10-11 — status:
  documentation-only, never executed) becomes genuinely viable to run here: a dedicated host with no
  competing ComfyUI/dispatch load, better than the runbook's own original assumption of running "alongside
  ComfyUI." Its existing isolation design (internal-only Docker network, host relay scoped to `coder2`'s
  endpoint, `nft` egress lock) stands unchanged. **Running it live is a separate decision from this infra
  move** — this plan only restores the host it was always going to run on.
- SWE-bench Docker and `hermes-node-baseline-scan@homed13` — unrelated to this plan's scope; disposition to
  be confirmed separately, not blocking.

### 3.3 dgx-spark / dgx-spark2 → unchanged role set, relieved of RAG VRAM competition

GLM-5.3-Flash TP2 (both ranks) and every other V6 dispatcher role continue exactly as today. Moving RAG
embed+rerank off `dgx-spark2` restores headroom there toward the ~14GiB free measured before the 2026-12-17
RAG move landed on it — directly working against the kind of memory-pressure risk that caused the Dec 8 and
Dec 14 GLM-5.3-Flash outages (`CLAUDE.md` 1.14.0, 1.23.0).

## 4. Abliterated-muse-variant model choice — real sizes checked, not assumed

Three real candidates, sizes confirmed live via `ls -lh` on `dgx-spark`'s NAS2 mounts (none are estimates):

| Checkpoint | Quant | Real size | Fits new 16GB card resident? |
|---|---|---|---|
| `Huihui-Qwen3.6-35B-A3B-abliterated` (the original `muse`, retired at S44) | Q4_K_M | **20GB** | No — 4GB over before any context |
| `Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated` | Q4_K_M | **18GB** | No — 2GB over before any context |
| `Huihui-Qwen3.8-27B-abliterated` (dense, formerly `coder`) | UD-Q3_K_XL | **13GB** | **Yes** — ~3GB free for context |

Only the 27B/UD-Q3_K_XL candidate fits without CPU offload. It's already on disk (no transfer needed) but
is a different model (dense, not MoE) at a quant nobody has benchmarked for a creative/override-resistance
task — it was only ever measured in this fleet as `coder`'s dense-27B role, at a heavier Q4 quant, doing
code generation. **This plan proceeds on that candidate per direct instruction**, with its own benchmark
run treated as a precondition for production routing (§6).

The alternative — keeping the exact original 35B-A3B checkpoint via CPU-offloaded/partial-GPU-layer
inference — was considered and set aside in favor of this candidate; revisit if the 27B bakeoff result is
unacceptable.

## 5. Migration blast radius

- **Dispatcher address** (`10.129.1.16:8080` today) moves to PMWin11's address. A fleet-wide grep for
  `10.129.1.16` / `ROUTER_URL` / `DISPATCHER_URL` inside `HermesAgentV5` returned 94 file hits — this needs
  a filtered audit (exclude archived `*-archive-*` directories, confirm each is a live config value and not
  an old changelog mention) before being treated as a literal to-do list.
- **RAG endpoint vars** (`HERMES_RAG_EMBED_URL` / `HERMES_RAG_RERANK_URL`, currently `dgx-spark2:8111`/`8112`)
  repoint to PMWin11's 3060.
- **OpenCode config** relocation + repoint (§3.2).
- **New role wiring:** `asr` (port 8096 per existing §4.1 spec in `IMPLEMENTATION_PLAN.md`, never deployed)
  and the muse-variant (new role name/port, TBD) both need dispatcher routing added, not just the backend
  process.

## 6. Open decisions / not yet resolved

1. Exact PCIe lane allocation for the Z690-E Strix's slots 2/3 — confirm from the board manual before
   purchase/install.
2. `asr`'s exact model — Parakeet-TDT vs. Whisper-large, both named as options in the existing spec,
   neither chosen yet.
3. Muse-variant benchmark: needs its own `fleet_muse_contract`-style run (or a new scenario, per the
   benchmark-evaluation call below) before being trusted with real traffic.
4. `hermes-embed-homed13` disposition (stays on a GPU-free HomeD13 as a CPU job, or relocates).
5. SWE-bench Docker + `hermes-node-baseline-scan@homed13` disposition on a repurposed HomeD13.
6. Whether the ARTEX trial actually gets executed — separate go/no-go from this infra move.

**Benchmark-evaluation call (per this project's own standing rule):** both `asr` and the muse-variant are
new capabilities for a Firmament-shaped role and each need an explicit `FLEET_BENCHMARK_DESIGN.md` §4
gap-structure evaluation before production routing. Recorded here as needed, not yet performed — `asr` has
no existing coverage anywhere in that document (new gap); the muse-variant can likely reuse the existing
`fleet_muse_contract` suite muse's current stock model already runs against, re-run against this candidate
instead of built fresh.

## 7. Staged execution outline (not yet started)

1. **Hardware:** install the second 5060 Ti in slot 2; physically relocate the 3060 from HomeD13 to slot 3;
   confirm clearance/thermals live once both are seated.
2. **OS:** reinstall PMWin11 as Debian 13; stand up the base toolchain (CUDA drivers, llama.cpp/vLLM builds)
   mirroring the existing fleet nodes.
3. **Backend bring-up on PMWin11:** `dispatch` vLLM, RAG embed/rerank relocation, `asr`, muse-variant —
   benchmark `asr` and the muse-variant (§6) before routing any real traffic to either.
4. **Dispatcher/classifier relocation + the §5 address migration** — staged with explicit confirmation
   before each cutover step, matching how every other relocation in this project has been done (embed,
   rerank, Matrix base_url, etc.).
5. **HomeD13 teardown:** stop/disable/remove the old `dispatch`/`dispatcher`/classifier units; resolve
   §6 items 4–5; stand up the relocated OpenCode and, if separately authorized, the ARTEX trial.
6. **Verification:** live round-trip tests for every relocated/new role, confirm `dgx-spark2` headroom
   recovery, confirm no GLM TP2 regression — the same "verify live, don't assume" standard used throughout
   this project's other relocations.

## 8. Phase status

| Stage | Status | Date | Notes |
|---|---|---|---|
| Design | done | 2026-12-18 | This document. |
| 1 — Hardware | not started | | |
| 2 — OS (PMWin11 → Debian 13) | not started | | |
| 3 — Backend bring-up + benchmarks | not started | | |
| 4 — Dispatcher/address migration | not started | | |
| 5 — HomeD13 teardown + repurpose | not started | | |
| 6 — Verification | not started | | |

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-18 | Initial candidate plan, compiled from a multi-turn design conversation: HomeD13's VRAM-headroom problem confirmed live (dispatch's vLLM, 9069/12288 MiB, 2860 MiB free); Anvil and Kiln/ComfyUI resumption ruled out of scope; landed on a three-GPU PMWin11 layout (existing 5060 Ti = dispatch, new 5060 Ti = abliterated-muse variant, relocated 3060 = RAG + new `asr` role) with HomeD13 repurposed as an OpenCode/ARTEX host. Muse-variant candidate chosen from three real, disk-verified file sizes, not estimates. |
