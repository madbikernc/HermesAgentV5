#!/usr/bin/env bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/hermes-models/Qwen3-Coder-Next-UD-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8093 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
