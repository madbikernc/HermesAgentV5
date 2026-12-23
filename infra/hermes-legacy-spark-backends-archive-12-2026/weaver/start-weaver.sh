#!/usr/bin/env bash
# Weaver - Qwen3.6-35B-A3B (coding backend, IMPLEMENTATION_PLAN.md Stage 4)
# Upgraded 2026-08-19 from Qwen3-Coder-30B-A3B-Instruct -- direct request. No separate
# "-Coder-" variant exists for 3.6 (unified into one model, itself strong on coding
# benchmarks) unlike Qwen3. Old model + this script's pre-upgrade version preserved as
# start-weaver-qwen3-fallback.sh -- restore that if 3.6 is found defective, don't delete
# the old .gguf. --reasoning off per the fleet's standing rule (Instruct variant, no hidden
# reasoning to disable in practice, but kept explicit and consistent with every other backend)
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8089 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
