#!/usr/bin/env bash
# Amy vision/omni backend - Nemotron 3 Nano Omni 30B-A3B.
# Moved from spark-2 to spark to free spark-2 for the coder/coder2 benchmark, direct request.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/NVIDIA-Nemotron-3-Nano-Omni-30B-A3B-Reasoning-UD-Q4_K_M.gguf \
  --mmproj /mnt/hermes-data/models/mmproj-F16.gguf \
  --host 0.0.0.0 --port 8091 \
  --n-gpu-layers 99 \
  --ctx-size 65536
