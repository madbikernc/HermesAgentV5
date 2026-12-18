#!/usr/bin/env bash
# Rerank-rag - Qwen3-Reranker-0.6B-Q8_0 on GPU (RAG query-time reranking, relocated from
# HomeD13's hermes-rerank-homed13.service 2026-12-18: that service was left CPU-only (--n-gpu-layers 0)
# when embed-rag moved off HomeD13 2026-12-17 -- an unfinished half of that relocation, since embed-rag
# dropped to sub-second GPU latency while rerank stayed on the ~17-18s CPU path, making rerank the
# entire real cost of a RAG query. dgx-spark2 has real, measured headroom (~20GiB available even with
# TensorFold TP2's rank-1 container resident) and already hosts embed-rag -- same model family, same
# flags pattern, consolidated onto the one host. Port 8112: 8111 is embed-rag's own port on this host;
# verified free via ss -ltnp before being chosen.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Reranker-0.6B-Q8_0.gguf \
  --reranking --pooling rank --embedding \
  --host 0.0.0.0 --port 8112 \
  --n-gpu-layers 99 \
  --ctx-size 4096 --ubatch-size 4096
