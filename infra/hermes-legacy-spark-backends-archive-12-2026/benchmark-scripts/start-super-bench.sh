#!/usr/bin/env bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/NVIDIA-Nemotron-3-Super-120B-A12B-UD-Q4_K_M-00001-of-00003.gguf \
  --host 127.0.0.1 --port 8095 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
