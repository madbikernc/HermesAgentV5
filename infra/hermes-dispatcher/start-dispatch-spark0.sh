#!/usr/bin/env bash
# Conductor/dispatch backend - Hermes-4.3-36B-Q8_0 (HermesAgentV7 Conductor role, Spark0).
# Replaces HomeD13's Qwen3-8B-AWQ (max_position_embeddings 40960, no rope_scaling): the operator
# set a hard 64k-token-minimum context floor for the dispatcher, and Qwen3-8B-AWQ's real config.json
# can't clear it without YaRN extrapolation past its trained ceiling. Hermes-4.3-36B's own real
# config.json (fetched, not from the model card) declares max_position_embeddings: 524288 with
# rope_scaling {"rope_type": "default"} - a native, trained-in ceiling, no extrapolation - and its
# model card documents a first-party "Function Calling & Tool Use" section naming the vLLM `hermes`
# tool-call parser explicitly, the same family this fleet's dispatcher already assumed. Already
# fleet-benchmarked: this exact checkpoint beat the live `super` role on fleet_log_analyst (0.750 vs
# 0.375, deployed as log-analyst 2026-11-04) - real local evidence, not just a card claim.
#
# --ctx-size 131072: 2x the operator's 64k floor (131072 was chosen over the full 524288 ceiling to
# keep the KV cache budget reasonable - fp16 KV at this size is ~32 GiB; weights at Q8_0 are 38.4 GiB;
# total ~70 GiB of Spark0's 121 GiB available, leaving real headroom). --jinja enables llama-server's
# native tool-calling (renders tool defs through the GGUF's own embedded chat template); --reasoning
# off matches this fleet's other llama.cpp-served roles (coder/muse/omni/reflector) and avoids a
# <think>-tag leak class of bug on a brand-new deployment nobody has verified handles reasoning
# stripping - revisit if reasoning is ever wanted here.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/hermes-4.3-36b-Q8_0.gguf \
  --host 127.0.0.1 --port 8001 \
  --n-gpu-layers 99 \
  --ctx-size 131072 \
  --jinja \
  --reasoning off
