#!/usr/bin/env bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/hermes-models/NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning-UD-Q4_K_M.gguf \
  --mmproj /opt/hermes-models/mmproj-F16.gguf \
  --host 0.0.0.0 --port 8091 \
  --n-gpu-layers 99 \
  --ctx-size 65536
