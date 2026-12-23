#!/usr/bin/env bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/darkc0de_Muse-Glimmer-30B-heretic-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8096 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
