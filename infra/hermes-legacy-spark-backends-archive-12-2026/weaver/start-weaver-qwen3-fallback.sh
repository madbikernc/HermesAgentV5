#!/usr/bin/env bash
# Weaver - Qwen3-Coder-30B-A3B-Instruct (coding backend, IMPLEMENTATION_PLAN.md Stage 4)
# --reasoning off per the fleet's standing rule (Instruct variant, no hidden reasoning to disable
# in practice, but kept explicit and consistent with every other backend)
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8089 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
