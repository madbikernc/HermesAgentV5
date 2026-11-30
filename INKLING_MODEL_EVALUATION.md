# Evaluation: Inkling (Thinking Machines Lab) Against the Firmament Fleet

**Version:** 1.0.0

Evaluates whether any variant of Thinking Machines Lab's "Inkling" model family is a viable
benchmark candidate for a current Firmament fleet role, per direct operator request. **Conclusion:
not viable today — a hard infrastructure blocker, not a quality judgment.** The fleet's own
`hermes-model-scout.py` independently reached the same no-go for every Inkling candidate it found.
Details below; re-check trigger named in §5.

## 1. What Inkling actually is

Three distinct releases exist, easy to conflate:

| Release | Date | Size | Weights | Notes |
|---|---|---|---|---|
| Inkling (gen 1) | 2026-07-15 | 276B total / 12B active (MoE) | Apache 2.0, open | Agent/multimodal focus (text, image, audio), up to 1M context |
| Inkling 2 Small | 2026-11-05 | 594B total / 17B active (MoE) | **Not released** — hosted/API only (Databricks Unity AI Gateway) | Strongest of the three per third-party trackers (AA-Briefcase ~1,527 Elo, reportedly ahead of Claude Sonnet 5.5 medium) |
| Inkling 2 Mini | 2026-11-20 | 26.4B total / 3.4B active (MoE) | Apache 2.0, open | Designed to run on a single desktop GPU or a 32GB MacBook Pro; 1M context |

Only **Inkling (gen 1)** and **Inkling 2 Mini** have downloadable weights at all. Inkling 2 Small is
disqualified outright for this fleet regardless of anything else below — it isn't self-hostable,
and this fleet's entire model roster runs on its own GPU hardware (dgx-spark/dgx-spark2), never a
hosted API, for every live role. Inkling 2 Mini — small, agentic/coding-framed, single-GPU-sized —
is the one plausible candidate, so the rest of this evaluation is about it specifically.

## 2. The fleet already found this, independently, for itself

`hermes-model-scout.py`'s daily Hugging Face scan has already proposed **60+ Inkling-2-Mini-derived
repos** across five roles (`omni`, `coder`, `dispatch`, `muse`, `super`) — confirmed live against
`memory.db`'s real backlog, not assumed. None has been promoted past `proposed`; `is_promising()`
recommends none of them (`recommended=0` on every one checked).

The overwhelming majority of those 60+ repos are low-trust community re-uploads — names like
`*-Uncensored-GGUF`, `*-Heretic`, `*-Abliterated-APEX-I-*`, `*-AGI-NEO-GGUF`, `*-WARMIND` — not
candidates a production fleet should run regardless of anything else. The two worth naming
specifically:

- `rao-studios/Inkling-2-Mini` (proposed for `coder`) — scout's own verdict: *"comfortable fit and a
  GGUF build exist, but the publisher has published no formal eval numbers to weigh it against"*
  (`~19.8GB Q4 (dense)`).
- `bartowski/thinkingmachines_Inkling-2-Mini-GGUF` (proposed for `omni`) — the one upload from a
  well-known, trusted GGUF quantizer, of the official base model. Scout's own verdict: **"no GGUF
  build found — llama.cpp likely cannot serve this candidate yet"** (`~19.6GB Q4 (MoE)`).

That second finding is the real story.

## 3. The hard blocker: llama.cpp has no upstream Inkling support

This fleet's only inference engine is `/opt/llama.cpp/build/bin/llama-server` — confirmed live on
dgx-spark, stock build (`build 291, commit a94d563`). Checked directly, not assumed:

- **The installed binary has zero Inkling support.** `strings` against the live binary for the
  literal architecture name turns up nothing.
- **Upstream llama.cpp has no merged Inkling support at all.** The architecture lives in
  `ggml-org/llama.cpp` PR **#25731** ("Add TML Inkling architecture," opened 2026-07-15 by
  `danielhanchen`) — confirmed, as of its last visible activity (~2026-11-13), still **Draft**, not
  merged. It adds the safetensors→GGUF converter, the graph build, a banded flash-attention op, a
  chat template, and mmproj vision/audio support — real, substantial work, just not landed.
- **Every "Inkling-*-GGUF" repo on Hugging Face exists because of third-party llama.cpp *forks***
  (`unslothai`, `AtomicBot-ai`, `oobabooga`, among others) that merged PR #25731 into their own
  trees before upstream did. None of that is compatible with this fleet's stock `ggml-org/llama.cpp`
  build, and adopting a community fork instead of upstream would be a real, standing maintenance
  decision this fleet has never made for any other model — not something to back into quietly for
  one candidate.

In other words: the repo names say "GGUF," but this fleet's actual llama.cpp cannot load any of
them. This is exactly what `bartowski`'s own scout verdict already said, independently confirmed
here by reading the PR itself and checking the live binary.

## 4. If the blocker didn't exist

Worth recording, since the blocker is the kind of thing that resolves itself on its own schedule
(a PR merging), not a permanent disqualification:

- **Hardware fit is fine.** Inkling 2 Mini's own `~19.6–19.8GB` Q4 GGUF size fits comfortably
  against either node's current headroom — dgx-spark2 (`free -h`, live): 76GiB free / 82GiB
  available; dgx-spark: 11GiB free / 27GiB available (tighter, since `dispatch` runs always-resident
  there).
- **The one role where its own positioning actually matches a real fleet decision: `coder`.**
  Thinking Machines frames the whole Inkling line as excelling at "coding and agentic reasoning
  workflows" — and `coder` is the one role this fleet deliberately promoted just 10 days before this
  evaluation (2026-11-19, `Qwen3-Coder-Next-UD-Q4_K_M`, after finding and fixing a real coding-
  capability gap). That's the natural first bake-off target once it's actually servable — not
  `omni`/`muse`, whose current incumbents (Nemotron-3.5-Bolt-74B, Nemotron-3-Nano-Omni-30B) were
  themselves S39 bake-off winners by large margins (recall vs. 0.407/0.704 for their predecessors)
  against dedicated multimodal models, a harder bar for a coding-framed generalist to clear on
  vision specifically.
- A real bake-off would still need `rao-studios`' "no formal eval numbers" gap closed some other
  way (the fleet's own `fleet_coder_fix`/`fleet_coder_build` corpus, per
  `FLEET_BENCHMARK_DESIGN.md` §6.7/§6.8), same as every other coder-role candidate.

## 5. Recommendation

**Do nothing now.** Not a quality verdict on Inkling 2 Mini — a plain infrastructure gate this fleet
cannot currently open, confirmed by code (the live binary), not by assumption.

**Re-check trigger:** once `ggml-org/llama.cpp` PR #25731 merges into upstream master (or the
operator makes the separate, bigger decision to track a maintained fork instead of upstream — not
recommended to back into for one model), re-run this evaluation against `bartowski`'s official
quantization specifically, targeting `coder` first. Until then, model-scout's daily scan will keep
finding more Inkling derivatives automatically; none of them changes this conclusion regardless of
how many accumulate in the backlog, since the blocker is the engine, not the weights.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-11-29 | Initial evaluation, direct operator request. Found Inkling 2 Small has no downloadable weights (disqualified outright); Inkling 2 Mini is self-hostable in principle but blocked by llama.cpp having no merged upstream architecture support (PR #25731, confirmed Draft; confirmed the live dgx-spark binary has zero Inkling support compiled in) — the same conclusion `hermes-model-scout.py`'s own `is_promising()` heuristic already reached independently for all 60+ Inkling candidates already in its backlog. Named `coder` as the role worth a real bake-off once/if the blocker clears, given Inkling's own agentic/coding framing and that role's own recent (2026-11-19) promotion history. |
