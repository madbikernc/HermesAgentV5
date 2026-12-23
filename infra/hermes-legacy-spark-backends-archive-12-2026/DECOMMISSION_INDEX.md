# Legacy Spark1 Backends & Stale Benchmark Downloads — Decommission Index

**Version:** 1.3.0

Direct operator request, 2026-12-22: "Sweep the actual systems for outdated roles and services
(such as `omni` on Spark2) and remove them from disk. Stash them. In repo only." This covers
everything found on **Spark1 (`dgx-spark`)** that is neither persona-tied (see
`infra/hermes-dual-persona-archive-12-2026/`, which already covers Sintra/Amy-specific backends
and gained two more entries in this same pass) nor already tracked under its own dedicated
`infra/` directory (`hermes-super/`, `hermes-log-analyst/`, `hermes-dispatch/`,
`hermes-dispatcher/`, `hermes-rag/` — all of which stay where they are; only their *live Spark1
disk copies* were removed, covered in `CLAUDE.md`'s own revision history for this date, not here).

## Why these are dead

Every unit below was confirmed `disabled`/`static` and `inactive` on `dgx-spark` before anything
was touched, and none of their role names appear in that node's own current
`hermes-model-wake-worker.py` `WAKE_TARGETS` dict (`NODE == "spark"` branch) except `super` and
`log-analyst`, which were themselves stale dict entries left over from before each role was
consolidated onto the GLM-5.3-Flash TensorFold TP2 backend (`super` → Polymath,
`HermesAgentV5/CLAUDE.md` 1.52.0; `log-analyst` → one of the seven GLM-aliased dispatcher roles,
`CLAUDE.md` 1.57.0) — cleaned up in the same pass, see `tools/hermes-model-wake-worker.py`'s own
changelog. `coder`/`coder2`/`muse`/`reflector` remain genuinely live on-demand roles **on Spark2**,
confirmed directly (its wake-worker is actively polling for exactly those four targets as of this
same session) — nothing with those names on *Spark2* was touched. Spark1's own leftover
`llama-coder.service`/`llama-muse.service` shells (below) are a different, dead thing: duplicate
unit files from before `coder` moved to Spark2 on 2026-10-07, with no backing model file left on
Spark1 at all.

## `weaver/` — Weaver, the pre-Polymath coding backend

`llama-weaver.service`, `start-weaver.sh`, `start-weaver-qwen3-fallback.sh`. Served
`Qwen3.6-35B-A3B-UD-Q4_K_M.gguf` (shared with the old `dispatch` role below — one 21G file, two
dead services). Superseded by Polymath (shared GLM-5.3-Flash TP2, `CLAUDE.md` 1.52.0) once coding
consolidated off per-role standalone backends. `disabled`/`inactive`, no running process.

## `legacy-rag-spark1/` — the original Phase 30a / S16b RAG embed+rerank pair

`hermes-embed.service` + `start-embed.sh` (Qwen3-Embedding-8B-Q8_0, 7.5G — the unit's own
`Description=` still says "Qwen3-Embedding-0.6B", stale since the 2026-09-04 swap to 8B; kept
as-found, not corrected, since this is an archival snapshot of dead content) and
`hermes-rerank.service` + `start-rerank.sh` (Qwen3-Reranker-0.6B-Q8_0, 610M). This is Spark1's
*own* original RAG backend, pre-dating the `-rag-` naming convention and the eventual
Spark1→Spark2→Spark0 relocation chain documented in `infra/hermes-rag/README.md` §3c-§3f. The
8B embedder here is also the one `CLAUDE.md` 1.14.0 physically relocated to HomeD13 for
`hermes-memory.py`'s own bulk embedder — this Spark1 copy had sat orphaned since that move.
`disabled`/`inactive`, no running process, no current caller anywhere in
`hermes_rag_common.py`/`hermes-memory.py` (both point elsewhere).

## `benchmark-scripts/` — never-installed or long-superseded one-off scripts

None of these six have a systemd unit on Spark1 today (`start-coder.sh`/`start-muse.sh` did once,
per their own leftover `llama-coder.service`/`llama-muse.service` shells below, but those units'
target model files were already gone from disk before this sweep even started):

- `start-coder.sh` — Huihui-Qwen3.8-27B-abliterated. Coder's *second* predecessor (after
  Qwen3-Coder-Next crashed its own bake-off, before Qwen3-Coder-Next-UD-Q4_K_M was promoted in
  turn — `selfrepair-coding-capability-gap-20261119` memory). Model file already absent.
- `start-muse.sh` / `start-muse-qwen3-fallback.sh` — Huihui-Qwen3.6-35B-A3B-abliterated /
  Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated. Muse predecessors, both already superseded
  (`s39-nemotron-omni-beats-muse-contract` memory). Model files already absent.
- `start-glimmer-bench.sh` — `darkc0de_Muse-Glimmer-30B-heretic`, a bake-off candidate that lost.
  Never installed as a unit. Model file already absent.
- `start-super-bench.sh` — references the orphaned `NVIDIA-Nemotron-3-Super-120B-A12B` triple
  (see below), the pre-2026-08-23 `super` candidate before GLM-4.7-Flash-abliterated replaced it.
  Never installed as a unit.
- `start-nano-bench.sh` — its own comment says "Temporary benchmarking instance for
  HermesAgentV4 Stage 1 - not installed as a service." References
  `Nemotron-3-Nano-30B-A3B-Q4_K_M.gguf`, nano's pre-2026-08-24 predecessor (deleted, see below).
- `start-coder-bench.sh` (1.2.0; this one's on **`dgx-spark2`**, not Spark1 like the other six —
  grouped here anyway since it's the same never-installed-benchmark-script shape, with no persona
  tie of its own to belong in the dual-persona archive instead) — references
  `/opt/hermes-models/Qwen3-Coder-Next-UD-Q4_K_M.gguf`, which turned out, once the deletion was
  actually attempted, to already be absent from that path (the live `coder` role's own file lives
  at the separate, still-present `/mnt/hermes-data/models/Qwen3-Coder-Next-UD-Q4_K_M.gguf` instead
  — not touched). Confirmed `llama-coder-bench` reports `not-found` — never installed as a unit,
  and its one referenced model path was already dead too.

## `llama-coder.service` / `llama-muse.service` on Spark1 (not archived — no unique content)

Both found `static`/`disabled`, `inactive`, with no backing model file left on disk at all — dead
duplicate shells from before `coder` moved to Spark2 (2026-10-07). Removed from
`/etc/systemd/system/` directly; no file content worth preserving beyond what `start-coder.sh`/
`start-muse.sh` above already capture (their own `ExecStart=` targets).

## Weight files deleted (no systemd unit, or unit's own script already archived above)

| File | Size | Why dead |
|---|---|---|
| `Huihui-GLM-4.7-Flash-abliterated.Q4_K_M.gguf` | 17G | `llama-super`'s model. Duplicated live and verified working as Author on Spark0, and archived to NAS2, both before `CLAUDE.md` 1.52.0/1.53.0 — this Spark1 copy was a pure, confirmed-redundant duplicate. |
| `Qwen3.6-35B-A3B-UD-Q4_K_M.gguf` | 21G | Shared by `llama-weaver` and the old Spark1 `llama-dispatch` (see `CLAUDE.md`'s own entry for this date — Conductor on Spark0 replaced `dispatch`, a different model, `NousResearch/Hermes-4.3-36B`). |
| `Nemotron-3-Nano-30B-A3B-Q4_K_M.gguf` | 23G | `nano`'s pre-2026-08-24 predecessor, replaced by the Elbaz-PRISM build before Sintra's persona itself retired. |
| `NousResearch_Hermes-4.3-36B-Q4_K_M.gguf` | 21G | `log-analyst`'s own on-demand backend (a Q4_K_M quant distinct from Conductor's own Spark0 deployment of the same base model). Abandoned when `log-analyst` was folded into the GLM-aliased dispatcher roles, not relocated — no live counterpart uses this exact file. |
| `NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning-UD-Q4_K_M.gguf` + `mmproj-F16.gguf` | 23G + 1.5G | `llama-omni`'s model — Amy's own vision/omni backend (see `infra/hermes-dual-persona-archive-12-2026/`, this pair archived there instead of here). |
| `Qwen3-Embedding-8B-Q8_0.gguf` | 7.5G | `hermes-embed`'s model, see `legacy-rag-spark1/` above. |
| `Qwen3-Reranker-0.6B-Q8_0.gguf` | 610M | `hermes-rerank`'s model, see `legacy-rag-spark1/` above. |
| `Qwen3-Embedding-0.6B-Q8_0.gguf` | 610M | Orphan — no systemd unit on Spark1 referenced this filename at all (not even a dead one). Same model RAG's embed role now serves from Spark0; this was an unreferenced leftover copy, most likely from early RAG experimentation before the role settled onto a single host per generation. |
| `NVIDIA-Nemotron-3-Super-120B-A12B-UD-Q4_K_M-0000{1,2,3}-of-00003.gguf` | 7.6M + 47G + 31G ≈ 78G | `super`'s own pre-2026-08-23 predecessor, before GLM-4.7-Flash-abliterated replaced it (see `start-super.sh`'s own comment, still live in `infra/hermes-super/`). Referenced only by the never-installed `start-super-bench.sh` above. |
| `NVIDIA-Nemotron-3.5-Lightning-30B-A3B-UD-Q4_K_M.gguf` | 24G | No script, unit, or doc anywhere on Spark1 or in this repo referenced this filename. A stale benchmark-candidate download that was never wired to any role. |
| `omni-muse-migrate.log` | small | Leftover log from an undated migration event touching the omni/muse role names on this host; no current meaning, pure clutter. |

**Total reclaimed on Spark1: ~237 GB.** None of these weight files are unique data — every one is
a public, re-downloadable Hugging Face checkpoint, and every retired role either has a confirmed
live replacement elsewhere (Author, Polymath/TP2, Conductor, Observer, the Spark0 RAG embed/
rerank pair) or was never deployed as a real role at all (the two pure benchmark orphans). None
were separately archived to NAS2 before deletion — that discipline is reserved in this project for
an active relocation where the exact same file needs to keep working somewhere else (Author's and
Observer's own moves both did this); a retirement with no further live use of the specific file
doesn't carry the same risk, since the checkpoint itself is recoverable from its origin at any time.

## Dead caches/candidates deleted, same pass, no owning service (1.1.0)

None of these ever had a systemd unit at all — they are model-cache directories, not
infrastructure — so there is nothing to archive; this section records what was removed and why,
in place of a code-change or unit-removal entry.

| Item | Size | Why dead |
|---|---|---|
| `mdeberta-prompt-injection/` | 1.1G | HermesGuard's Layer 1 classifier model. HermesGuard itself was fully removed fleet-wide 2026-12-06 (`CLAUDE.md` 1.6.0/1.7.0); grepped the live repo and confirmed the only remaining references anywhere are inside the already-fully-archived `infra/hermes-guard-archive-12-2026/` tree. |
| `prompt-guard-2-22m/` | 279M | HermesGuard's Layer 2 classifier model — same removal, same reasoning as the row above. |
| `bakeoff/Muse-Glimmer-30B-Q4_K_M.gguf` | 17G | A `muse` bake-off candidate that lost (a non-"heretic" variant, distinct from the already-removed `darkc0de_Muse-Glimmer-30B-heretic-Q4_K_M.gguf`). Zero live references found; `muse` has run as Nemotron-3-Nano-Omni-30B since `s39-nemotron-omni-beats-muse-contract`. |
| `flux2-lora-candidates/NSFW_V3-flux2klein-lora.safetensors` | 1.5G | A stale FLUX.2 LoRA evaluation download. Zero code/doc references anywhere in the repo, and this host runs no image-generation service at all (that pipeline lives on HomeD13/Spark2 — `comfyui-homed13.service`, `hermes-broker.service`, `hermes-render-worker.service`, `hermes-media.service`, per `CLAUDE.md` 1.50.0) — an orphaned candidate with no caller on this host even in principle. |
| `flux2-text-encoder-candidates/` | ~0 | Empty sibling directory to the row above, removed alongside it. |

Deliberately **left alone**, found during this same inventory but out of scope for "outdated
roles and services": `hf-cache/` (2.6G, a generic Hugging Face download cache — not evaluated
further, low priority, ordinary cache churn rather than a retired capability) and, far more
significantly, **`paradigm-b/` (831G)** — this is *not* retired production infrastructure. It is
the deliberately-preserved staging data for the HermesAgentDual "Paradigm B" dual-Spark TensorFold
proof-of-concept, demoted to opportunistic/background priority when the fleet's scope pivoted
(`hermesagentv6-fleet-scope-pivot` memory) but never formally killed, and explicitly flagged in
project memory (`dualspark-source1-assets-complete-20261118`) as data to keep in case that PoC
resumes. Left untouched and flagged to the operator as a separate, much larger finding — a
decision about dormant research data, not about a dead role or service.

## The Spark2 candidate-model pool, closed out (1.3.0)

Direct operator follow-up, same day: "Backup the model files to NAS2 as usual, then remove from
Spark2." This closes the large, deliberately-unresolved finding the original 1.0.0 sweep's own
close (above, "Deliberately left alone...") flagged but never acted on: the bulk of Spark2's
`/opt/hermes-models/` candidate pool, which 1.2.0's note about persona-tied/already-tracked
findings never actually covered — it was untouched for a different reason, stated plainly at the
time: not confirmed dead the way everything else in this file was.

**Departure from this file's own 1.0.0-era reasoning (line ~106 above): archived to NAS2 this
time, unlike every other retirement here.** That reasoning was for a *confirmed* pure retirement
with a known live replacement; this pool was explicitly *unconfirmed* when left alone the first
time, several of its entries are the literal losing side of a documented S39 bake-off (not a
random download), and the operator's own instruction named the archive step explicitly ("as
usual") rather than leaving it to this session's judgment — so the stronger discipline applied.

Checked via the fleet's existing `tools/hermes-model-archive.py` and its pre-existing
`~/.hermes/config/model-archive-roles.json` on `dgx-spark2` (not newly written — this config
already existed and covered nearly the entire pool under correct Hugging Face IDs, evidence this
pool had been staged for exactly this kind of cleanup before, just never finished). A `--dry-run`
found 24 of 25 relevant entries **already** archived on NAS2 (byte-exact size match); the one
gap — `huihui-ai/Huihui-Qwen3.6-35B-A3B-abliterated` — had a stale `source` path left over from
before this file's own 1.0.0 sweep moved things around, fixed in place, then genuinely archived
(21,166,758,784 bytes, sha256 `fbaa4eb3e2365a...991e92b`, confirmed matching the live source
byte-for-byte via the tool's own post-copy manifest hash, not just a size check).

Deleted from live disk once backup was confirmed, enumerated explicitly (no wildcard deletes):
the entire `/opt/hermes-models/` pool (14 top-level files + the 3-shard `qwen3.8-flash-next/`
directory — Claude-Opus-abliterated ×2, Ministral-8B, the Super-VL-120B mmproj + 3 shards,
Qwen3VL-30B mmproj, a stray `NousResearch_Hermes-4.3-36B-Q4_K_M.gguf` distinct from Conductor's
own Spark0 file, phi-4, Qwen3-4B, Qwen3-8B, Qwen3VL-30B-A3B-Instruct, and the newly-archived
Huihui-Qwen3.6-35B-A3B-abliterated) plus the confirmed-dead remainder of `/mnt/hermes-data/models/`
(`coder2-candidates/` whole directory — Seed-OSS-36B + Devstral-Small-2507, both S44 bake-off
losers to GLM-4.7-Flash — the empty `bakeoff/` directory, `gemma-4-26B-A4B-it-UD-Q4_K_M.gguf`, and
`Muse-Glimmer-30B-Q4_K_M.gguf`). **~300GB reclaimed on `/` (2.6T→2.3T used), ~68GB reclaimed on
`/mnt/hermes-data` (634G→702G avail)**, confirmed via `df` before/after. `/opt/hermes-models`
itself was left as an empty directory — `rmdir` hit a permission error removing it (the parent
`/opt` isn't pmoney-writable); not worth a `sudo` escalation for a cosmetic empty directory.

Every file's role-backend status was cross-checked directly against each live role's own
`start-coder.sh`/`start-coder2.sh`/`start-muse.sh`/`start-reflector.sh` `--model` line before
anything was touched — confirmed untouched and verified present afterward:
`Qwen3-Coder-Next-UD-Q4_K_M.gguf` (`coder`), `GLM-4.7-Flash-Q4_K_M.gguf` (`coder2`),
`NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning-UD-Q4_K_M.gguf` + its mmproj (`muse`), and the whole
`glm-5.3-flash-bakeoff/` directory (`reflector`) — all four still present, byte-identical, in
`/mnt/hermes-data/models/`. `paradigm-b/` (547G, the Spark2 twin of this same host's Spark1
`paradigm-b/` already flagged above) also confirmed untouched.

**A significant architecture finding surfaced while doing this cross-check, flagged to the
operator rather than acted on**: reading `/opt/hermes-dispatch/dispatcher.py`'s actual routing
code (not just its role-name set) on Spark0 shows that `coder`/`coder2`/`muse`/`super`/`reflector`/
`log-analyst`/the legacy `omni` alias are **all** forwarded to the one shared GLM-5.3-Flash TP2
backend (`GLM_CHAT_URL`), with the request body's own `model` field overwritten to
`"GLM-5.3-Flash"` before forwarding — deliberate, per the dispatcher's own design comment ("seven
alias onto the shared GLM-5.3-Flash backend... rather than requiring a coordinated client-side
change at cutover"). Practical effect: the four live backends confirmed untouched above are never
actually reached by a real request through the dispatcher's OpenAI-compatible surface under their
own role names — only a caller hitting Spark2's `:8094`/`:8099`/muse's own port directly (the
fleet benchmark eval scripts, `hermes-coder-build-eval.py` and siblings, do exactly this) still
exercises them for real. The one production consumer that depended on `coder` ≠ `coder2` being
genuinely different models, `hermes-dualcoder.service`, is confirmed `disabled`/`inactive`
everywhere in the fleet today, so there's no live daily impact — but this is why these four files
were kept rather than treated as provably dead: whether the fix is "route these roles to their own
backends" or "formally retire them now that the alias consolidation is the real design," is a real
decision with tradeoffs this session didn't make unilaterally. See `CLAUDE.md`'s own entry for this
date for the full account.

## Code change made in the same pass (not archived, fixed in place)

- **`tools/hermes-model-wake-worker.py`** — the `NODE == "spark"` branch's `WAKE_TARGETS` dict
  still listed `super` and `log-analyst` as wakeable, even though both roles have been fully
  consolidated onto the shared TP2 backend and Spark1's own `hermes-model-wake-worker.service` has
  been disabled since 2026-12-07 (the same blanket stop `CLAUDE.md` 1.20.0 already documents).
  Removed, with a comment explaining why, mirroring the precedent `omni`'s own removal from
  Spark2's branch set at that file's 1.14.0. See that file's own changelog for the version bump.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial archive: Weaver, the original Phase 30a/S16b RAG embed+rerank pair, six dead/never-installed benchmark scripts, two fileless duplicate unit shells (`llama-coder`/`llama-muse`), and ~237GB of orphaned model weights, all found on Spark1 during a direct-operator-requested fleet-wide sweep for outdated roles/services still on disk. |
| 1.1.0 | 2026-12-22 | Same sweep, same host, continued: removed both HermesGuard classifier model caches (`mdeberta-prompt-injection/`, `prompt-guard-2-22m/`, ~1.4G combined — HermesGuard itself retired 2026-12-06), a losing `muse` bake-off candidate (`bakeoff/Muse-Glimmer-30B-Q4_K_M.gguf`, 17G), and a stale, zero-reference FLUX.2 LoRA candidate pair (`flux2-lora-candidates/`+`flux2-text-encoder-candidates/`, ~1.5G) — none had a systemd unit, so nothing to archive, only this record. Brings Spark1's total reclaimed this sweep to ~257GB (confirmed via `df`: 1.4T used → 1.2T used at 1.0.0, then 753G avail → 772G avail at this step). Explicitly left alone and flagged instead: `hf-cache/` (2.6G, ordinary cache) and `paradigm-b/` (831G, deliberately-preserved dormant research data, not a retired role/service — a separate finding for the operator's own decision). |
| 1.2.0 | 2026-12-22 | Same sweep, moved to `dgx-spark2`: found and archived `start-coder-bench.sh` (never-installed, same shape as this file's own six Spark1 benchmark scripts), then removed it from that host's disk — its one referenced model path turned out to already be absent, nothing to reclaim there. `dgx-spark2`'s own much larger set of findings (Amy's persona-tied scripts/weights, the retired `omni` role, the old RAG embed/rerank pair, ~64G total) are recorded in `infra/hermes-dual-persona-archive-12-2026/` (1.3.0) and `CLAUDE.md`'s own revision history for this date instead, since those are either persona-tied or already tracked under their own dedicated `infra/` directories. |
| 1.3.0 | 2026-12-22 | Same day, direct operator follow-up: "Backup the model files to NAS2 as usual, then remove from Spark2" — closes the one finding this file's own 1.0.0 entry left genuinely open (the large, not-confirmed-dead `/opt/hermes-models/` candidate pool). Archived the one missing entry (`huihui-ai/Huihui-Qwen3.6-35B-A3B-abliterated`, 21G, sha256-verified) via the fleet's existing `hermes-model-archive.py`/config — 24 of 25 relevant entries were already on NAS2 from an earlier, unfinished pass. Deleted the entire confirmed-dead `/opt/hermes-models/` pool plus the remaining dead portion of `/mnt/hermes-data/models/` (`coder2-candidates/`, `bakeoff/`, `gemma-4-26B-A4B-it`, `Muse-Glimmer-30B`) — ~300GB + ~68GB reclaimed. Unlike every prior entry in this file, this one archived to NAS2 before deleting, a deliberate departure from the 1.0.0-era "no archival for a confirmed pure retirement" reasoning, since this pool was never confirmed dead the same way and the operator asked for the archive step explicitly. The four live role backends (`coder`/`coder2`/`muse`/`reflector`) and `paradigm-b/` were re-verified untouched. See the new "The Spark2 candidate-model pool, closed out" section above for the full account, including a significant dispatcher-routing finding (all seven GLM-aliased role names, including these four, resolve to one shared backend through the live dispatcher) flagged to the operator rather than acted on. |
