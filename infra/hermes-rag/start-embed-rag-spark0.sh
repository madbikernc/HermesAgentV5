#!/bin/bash
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Embedding-0.6B-Q8_0.gguf \
  --embedding --pooling last \
  --host 0.0.0.0 --port 8111 \
  --n-gpu-layers 99 --ctx-size 4096 --parallel 4 --ubatch-size 512
