#!/usr/bin/env bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/hermes-models/GLM-4.7-Flash-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8088 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --flash-attn off \
  --reasoning off
