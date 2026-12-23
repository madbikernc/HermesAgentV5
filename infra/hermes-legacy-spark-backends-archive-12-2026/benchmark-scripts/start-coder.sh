#!/usr/bin/env bash
# Coder - Huihui-Qwen3.8-27B-abliterated (dense, on-demand coding backend, spark).
# Won a real, execution-verified bake-off against Qwen3-Coder-Next-abliterated (MoE, formerly
# spark-2): Coder-Next crashed with a real TypeError on its own generated LRU-cache demos code
# (tuple-unpack mismatch), Qwen3.8 passed all 12 independent correctness checks. Slower
# (12.2 tok/s vs 53.9 tok/s) but coding tasks are latency-tolerant in a way chat roles are not --
# on-demand, not always-resident, so the speed cost is paid only while actively in use.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Huihui-Qwen3.8-27B-abliterated-Q4_K.gguf \
  --host 0.0.0.0 --port 8094 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
