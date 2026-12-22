#!/usr/bin/env bash
# observer - NVIDIA-Nemotron-3.5-Bolt-74B-A9B (stock, vision-judge backend, Spark0, on-demand).
# 2026-12-22, IMPLEMENTATION_PLAN.md S4 item 13: relocated from spark-2's `omni` role, not a new
# deployment -- same checkpoint, same flags, moved host+port only. See infra/hermes-omni/README.md
# for the original S44 bake-off this checkpoint won (precision 0.897, recall 0.963 on
# fleet_vision_judge, vs. the incumbent's 0.846/0.407) and infra/hermes-observer/README.md for the
# relocation itself.
#
# --reasoning off carried forward unchanged from start-omni.sh's own copy of this flag -- a
# reasoning-capable model without it can spend the caller's entire max_tokens budget in
# reasoning_content and return an EMPTY content string, confirmed live for an earlier incumbent.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf \
  --mmproj /opt/llama.cpp/models/mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf \
  --host 127.0.0.1 --port 8114 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
