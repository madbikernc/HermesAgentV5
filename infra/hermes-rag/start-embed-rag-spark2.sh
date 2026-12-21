#!/usr/bin/env bash
# Embed-rag - Qwen3-Embedding-0.6B-Q8_0 on GPU (RAG query-time embedding, relocated from
# HomeD13's hermes-embed-rag-homed13.service 2026-12-17: the 3060 there was saturated by
# dispatch's vLLM, and this fleet's own dgx-spark2 had real, measured headroom (~14GiB free)
# while dgx-spark did not (~4.4GiB free, already the site of the 2026-12-08 GLM-5.3-Flash
# memory-pressure outage) -- same model, same flags, new host. Port 8111: 8090-8099 and
# 8100-8109 are both already claimed on this fleet (muse/omni/reflector/coder/coder2 here;
# broker/buzz/memory/fleetops-ui/minecraft-rag/restaurants-api/fitness-api on spark),
# verified free via ss -ltnp on this host before being chosen.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Embedding-0.6B-Q8_0.gguf \
  --embedding --pooling last \
  --host 0.0.0.0 --port 8111 \
  --n-gpu-layers 99 \
  --ctx-size 4096 \
  --parallel 4 \
  --ubatch-size 512
