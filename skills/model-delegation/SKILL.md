---
name: model-delegation
description: "Get a raw completion from Polymath (deep reasoning/planning/coding) or Author (creative writing and persona voice) — the fleet's other resident backends. Use this for a real task that specifically benefits from a different model, not for general conversation."
version: 3.0.0
author: HermesAgentV5
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [llama.cpp, dispatcher, coding, creative-writing, reasoning, delegation]
prerequisites:
  commands: [curl, jq]
---

# Model Delegation

**Version:** 3.0.0

You already house a Polymath and an Author — this skill is what makes that literally true rather
than a personality description (`HermesAgentV7/IMPLEMENTATION_PLAN.md` §3). These are real,
separate, resident backends reachable through the fleet's Conductor dispatcher on Spark0
(`10.129.1.14:8080`).

**This is a single completion call, not a sub-agent.** No session, no persona, no Matrix message,
no tool access for the called model — it gets your prompt, returns text, and that's it. Do not
confuse this with `delegate_task` (that spawns a full child agent session; wrong tool for this).

## When to use which

- **`polymath`** (GLM-5.3-Flash, TensorFold TP2, dual-Spark) — a genuinely hard planning or
  reasoning problem, or a real coding question (writing or reviewing a nontrivial function,
  debugging a stack trace, explaining unfamiliar code) where your own default model's
  speed/depth trade-off isn't enough. Always-resident — no cold-wake delay. This is the single
  honest name for what used to be two separately-named roles, `super` and `coder`: both had
  quietly consolidated onto this same backend before the name was corrected (2026-12-22), so
  there is no longer a reason to pick one over the other for reasoning vs. coding. Don't reach
  for it for anything you could already answer directly; it exists for the cases that actually
  need it.
- **`author`** (Huihui-GLM-4.7-Flash-abliterated, Spark0, on-demand) — creative writing: fiction,
  worldbuilding, dialogue, persona voice. Deployed 2026-12-22 as the honest replacement for the
  retired `muse` role, which it inherits the creative/evaluation axis from (`fleet_muse_contract`
  Tier 1 coverage). On-demand: if it has been idle, the first call can take up to ~150 seconds
  while it wakes, on top of normal generation time. Abliterated — unlike the stock Nemotron `muse`
  briefly ran (2026-10-27 to 2026-12-22), it should not refuse or hedge on ordinary creative
  requests; if it still does, report that rather than rephrasing to get around it.

`observer` (the vision judge), `dispatch` (Conductor's own distinct backend), and `orator`/
`transcribe` (speech, not chat) are not called through this skill: they serve fixed pipelines or
a different I/O shape, not ad-hoc delegation. `nano`, `coder2`, `log-analyst`, and `reflector` are
retired — the dispatcher no longer accepts any of those names (`infra/hermes-dispatcher/
dispatcher.py` 2.0.0).

## How to use it

```bash
~/HermesAgentV5/tools/hermes-model-call.sh <role> "<prompt>" ["<system prompt>"]
```

`<role>` is `polymath` or `author`. The optional third argument sets a system prompt for that one
call only — it does not touch your own.

On success, prints only the completion text to stdout. On failure, prints the real error to
stderr and exits non-zero — there is no result to relay if it doesn't print one.

## Rules

- **If the call fails or times out, report the failure and stop — never write a replacement
  script or fabricate what the other model "would have said."** Same rule as every other tool in
  this fleet (`LESSONS_LEARNED.md` §2b): a missing or failing tool is something to report, not
  something to fake.
- Pass the called model everything it needs in the prompt itself — it has no memory of this
  conversation and never will.
- A slow `author` response on its first call after idle is expected (see above), not a hang —
  don't retry or route around it just because it's taking longer than `polymath` (always-resident)
  does.

## Revision History

| Version | Date | Change |
|---|---|---|
| 2.0.1 | 2026-08-30 | HermesAgentV5 consolidation: author: field and in-body usage-example paths repointed from HermesAgentV4 to HermesAgentV5. |
| 2.0.2 | 2026-11-04 | Role → model names corrected to the live fleet: `super` is Huihui-GLM-4.7-Flash-abliterated (resident in practice), `coder` is Huihui-Qwen3.8-27B-abliterated, `muse` is now stock Nemotron-3-Nano-Omni (no longer abliterated — refusals possible). `nano` marked retired. Also aligned the body version line with the frontmatter. |
| 3.0.0 | 2026-12-22 | Direct operator request, fleet-wide role-naming honesty pass: `super` and `coder` had quietly consolidated onto the same shared GLM-5.3-Flash backend and are now one honest role, `polymath`; `muse` is retired, its creative-writing duty folded into the new `author` role; `coder2`/`log-analyst`/`reflector`/`omni` (as a chat-delegation target) are gone from this skill's own role list, matching `infra/hermes-dispatcher/dispatcher.py` 2.0.0, which no longer accepts any of those names at all — restructured rather than patched, since the entire "When to use which" section described roles that no longer exist as named. |
