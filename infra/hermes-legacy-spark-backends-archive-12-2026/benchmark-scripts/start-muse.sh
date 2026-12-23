#!/usr/bin/env bash
# Muse - Huihui-Qwen3.6-35B-A3B-abliterated (creative writing, uncensored backend).
# Moved from spark-2 back to spark to free spark-2 for the coder/coder2 benchmark, direct request.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Huihui-Qwen3.6-35B-A3B-abliterated.Q4_K_M.gguf \
  --host 0.0.0.0 --port 8090 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
