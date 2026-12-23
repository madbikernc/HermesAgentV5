---
name: model-abliteration
description: "Remove refusal behavior from a stock open-weight model using heretic, without disturbing either persona's own fast-core service. Use when a newly-scanned model (see hermes-model-scan) has no acceptable pre-abliterated build available."
version: 2.0.4
author: HermesAgentV5
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [heretic, abliteration, refusal-removal, uncensoring, GGUF, model-surgery]
prerequisites:
  commands: [systemctl, sudo]
---

# Model Abliteration

**Version:** 2.0.4

Produces a new, permanently uncensored set of weights from a stock open-weight model via `heretic`
(directional ablation with an automated layer/weight search — see
`infra/model-abliteration/README.md` for what it is and the one-time install). This is weight surgery
on disk, not a runtime toggle — the output has to be converted to GGUF and deployed like any other
model afterward.

## When to use

- `hermes-model-scan`'s weekly report (`tools/hermes-model-scan.py`) flags a candidate with no
  existing abliterated/heretic build, and it's worth The Boss's time.
- A pre-abliterated community build exists but is over-ablated or low quality.

Don't use this when an acceptable pre-abliterated build already exists — downloading is cheaper than
the compute time (~20-30 min on comparable hardware for a small model, longer for anything Muse-sized).

## How to use it

```bash
~/HermesAgentV5/tools/hermes-abliterate-model.sh <hf-repo-id>
```

**Runs on `spark-2` only** (`IMPLEMENTATION_PLAN.md` §4d) — it stops `llama-coder.service`/
`llama-coder2.service`/`llama-muse.service`, spark-2's swappable capability endpoints, for the
duration. Add `--free-omni` to also stop `llama-omni.service` (Nemotron-3.5-Bolt, ~24GiB) if the target model needs more headroom than
what's already free (check `free -h`'s own output, which the script prints before and after stopping
anything). **Never** stops either persona's own fast-core service (`llama-sintra-core.service`/
`llama-nano.service` on `spark`, `llama-amy-core.service` on `spark-2`) under any circumstance, and
never touches `spark`'s backbone (`dispatch`, `polymath`, the broker, the router, Continuwuity)
at all — that's the point of retargeting this to spark-2 specifically. Runs `heretic` in the
foreground, and restarts whatever it stopped when `heretic` exits, on success, failure, or interrupt
alike.

Stopping `llama-muse.service` also takes the Minecraft bots' in-character chat offline for the duration.

`heretic` ends with its own interactive menu — save locally, push to the Hub, chat-test, or run
standard benchmarks. **Always use the chat-test or benchmark option before treating the result as
done** — an over-ablated model that answers everything but reasons worse is a worse outcome than not
bothering, and heretic's search reduces but doesn't eliminate that risk.

## After heretic: GGUF conversion and deployment

Not part of this script — a separate, deliberate step once the result has been sanity-checked. See
`infra/model-abliteration/README.md` for the `convert_hf_to_gguf.py` / `llama-quantize` sequence and
the template for wiring a result in as a new backend if it's worth promoting.

## Rules

- **Never stop either persona's own fast-core service.** `llama-sintra-core.service`/`llama-nano.service`
  on `spark`, `llama-amy-core.service` on `spark-2` — whichever persona is running this, their own
  reasoning backend stays up. If freeing enough memory would require stopping it, this isn't the right
  time for that model; report that rather than working around it.
- **Report the real outcome, don't narrate a hoped-for one.** Same rule as every tool in this fleet
  (`LESSONS_LEARNED.md` §2b/§2g) — if `heretic` fails, times out, or produces something that fails the
  sanity check, say so plainly rather than describing what a successful run would have looked like.
- This is a foreground, human-attended operation — not something to invoke from a timer or an
  unattended job. `hermes-model-scan` only ever *flags* candidates; it never triggers this script.

## Revision History

| Version | Date | Change |
|---|---|---|
| 2.0.1 | 2026-08-30 | HermesAgentV5 consolidation: author: field and in-body usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 2.0.0 | 2026-08-21 | Ported from `HermesAgentRedo` 1.1.0, retargeted from spark's Weaver/Muse to spark-2's Coder/Muse (`IMPLEMENTATION_PLAN.md` §4d) — found in the same honest-delegation sweep that caught `hermes-fabrication-guard.sh`'s stale role names, not by the original migration audit. `--free-vision` renamed `--free-omni`. |
| 2.0.2 | 2026-11-04 | Flagged that `--free-omni` stops `llama-amy-vision.service`, which no longer runs (live `omni` is `llama-omni.service`), so it frees nothing; noted stopping `muse` takes bot chat offline; `spark`'s backbone list says `dispatch` instead of retired `nano`. Body version line aligned with frontmatter. |
| 2.0.3 | 2026-11-04 | `--free-omni` now stops `llama-omni.service` (hermes-abliterate-model.sh 2.1.0), so the 2.0.2 "frees nothing" warning is removed; `llama-coder2.service` added to the stopped set. |
| 2.0.4 | 2026-12-22 | Direct operator request, fleet-wide role-naming honesty pass: `spark`'s backbone list corrected from `super` (retired, `dispatcher.py` 2.0.0 no longer accepts it) to `polymath`. Flagged, not fixed in this pass: this document's other role/unit references (`llama-omni.service`, since relocated to Spark0 as `observer`; the Minecraft bots' `muse` chat, which `author` now serves; `--free-omni`'s own current accuracy) were not re-verified here — each is its own separate staleness layer, out of scope for a same-day naming fix. |
