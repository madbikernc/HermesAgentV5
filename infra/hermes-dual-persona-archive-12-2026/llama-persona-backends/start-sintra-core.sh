#!/usr/bin/env bash
# Sintra default reasoning model - GLM-4.7-Flash
# --flash-attn off per model card recommendation
# thinking disabled by default per IMPLEMENTATION_PLAN.md section 4a
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/GLM-4.7-Flash-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8088 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --flash-attn off \
  --reasoning off
