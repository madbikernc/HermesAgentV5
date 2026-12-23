#!/usr/bin/env bash
# Temporary benchmarking instance for HermesAgentV4 Stage 1 - not installed as a service
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Nemotron-3-Nano-30B-A3B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8094 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
