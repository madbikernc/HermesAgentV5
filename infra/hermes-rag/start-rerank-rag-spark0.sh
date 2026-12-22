#!/bin/bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Reranker-0.6B-Q8_0.gguf \
  --reranking --pooling rank --embedding \
  --host 0.0.0.0 --port 8112 \
  --n-gpu-layers 99 --ctx-size 4096 --ubatch-size 4096
