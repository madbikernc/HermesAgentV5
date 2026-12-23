#!/usr/bin/env bash
# Muse - Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated (creative writing, uncensored backend,
# IMPLEMENTATION_PLAN.md Stage 4). Must not pre-censor a creative request before it reaches the
# diffusion model, per the fleet's own stated requirement for this backend.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated.Q4_K_M.gguf \
  --host 127.0.0.1 --port 8090 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
