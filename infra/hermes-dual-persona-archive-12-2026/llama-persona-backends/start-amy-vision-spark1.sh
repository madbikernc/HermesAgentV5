#!/usr/bin/env bash
# Amy's vision backend - Qwen3-VL-8B-Instruct-abliterated-v2 (Creative Fidelity Check)
# Migrated from HomeD13 per IMPLEMENTATION_PLAN.md Stage 2. No cache-type/flash-attn
# quantization flags: those were a 12GB-VRAM accommodation on HomeD13's RTX 3060,
# unnecessary on the Spark's 121GB unified memory.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Qwen3-VL-8B-Instruct-abliterated-v2.Q6_K.gguf \
  --mmproj /mnt/hermes-data/models/Qwen3-VL-8B-Instruct-abliterated-v2.mmproj-Q8_0.gguf \
  --host 127.0.0.1 --port 8091 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --image-min-tokens 1024
