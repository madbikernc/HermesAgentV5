#!/usr/bin/env bash
# Phase 30c — embedding backend on HomeD13 (x86_64+CUDA, RTX 3060).
# Originally bulk-ingestion only, consumed solely by tools/hermes-embed-worker.py, deliberately
# never called over the network from the Spark (so bulk podcast-archive embedding compute never
# touched the Spark's shared bus during live conversation -- IMPLEMENTATION_PLAN.md Phase 30's
# own rationale for routing that job through the broker in the first place).
#
# 2026-12-08 — that isolation reversed on purpose: this instance now ALSO serves the Spark's
# live query-time embedding (hermes-retrieve.service, hermes-memory.service, hermes-feed-reader.
# service), moved off the Spark entirely to relieve memory pressure blocking GLM-5.3-Flash
# (TensorFold TP2 needs MIN_AVAIL_GIB=100 there; this model's 9.17GB resident on the Spark was
# most of the shortfall). --host changed from 127.0.0.1 to 0.0.0.0 for this reason alone --
# the original Phase 30 bus-contention concern doesn't apply to HomeD13 itself, only to the
# Spark's own bus, which this move no longer touches. Real risk this creates: a live query now
# queues behind this same llama-server's own bulk-ingestion requests if one is running when a
# query lands, where before they never shared a request queue. Bulk ingestion is infrequent/
# manual (podcast backfill), not continuous, so accepted as a low-probability cost rather than
# running two separate instances (which would double this box's resident 8.5GB for the model).
#
# 2026-09-04 — moved to Qwen3-Embedding-8B-Q8_0, matching the Spark's query-time swap
# (start-embed.sh). **Must track that file's model choice exactly** — this and the Spark's
# instance embed into the same vectors.db/vec_chunks space; if they ever run different
# checkpoints or dimensions, every retrieval becomes a comparison across two incompatible vector
# spaces, not just a lower-quality one.
#
# **CPU, not GPU — real hardware conflict, not a default left unexamined.** An 8B model at Q8_0 is
# ~8.5GB; ComfyUI's own resident SDXL checkpoint already holds ~6.8GB of this card's 12GB
# permanently (infra/comfyui/README.md). The two don't fit together, and this backend is the one
# with headroom to give: it's an offline bulk-ingestion job with no latency requirement (unlike
# the Spark's query-time instance, which stays on GPU), so `--n-gpu-layers 0` trades ingest
# throughput for correctness/no-OOM instead of fighting ComfyUI for VRAM. Not yet measured live —
# expect bulk podcast-archive ingestion to take noticeably longer per run than the 0.6B model did;
# revisit if that turns out to matter in practice. As of 2026-12-08 this also sets query-time RAG
# latency for the whole fleet (previously GPU-side on the Spark) -- flagged, not yet separately
# benchmarked; accepted per direct operator instruction that slower embedding/reranking is fine
# as long as RAG querying overall isn't "horribly slow".
#
# LD_LIBRARY_PATH: this build's llama-server is linked against libcublas.so.12 even when
# --n-gpu-layers is 0 (loads it at startup regardless). No native libcublas-12-x package resolves
# via this box's apt/cuda-keyring setup; reusing ComfyUI's own vendored copy instead of installing
# anything new. Fragile if that venv is ever rebuilt or removed -- revisit then, not before.
#
# CUDA_VISIBLE_DEVICES="": --n-gpu-layers 0 alone does NOT stop this CUDA-linked build from
# touching the GPU -- confirmed live, it still tried to allocate a compute buffer on device 0,
# which (stacked with the reranker instance's own attempt) starved ComfyUI's card down to 342MB
# free and made this instance fail to load outright (cudaMalloc OOM). Hiding the device entirely
# is the only reliable way to force the pure-CPU path on this build.
export LD_LIBRARY_PATH="/opt/comfyui/venv/lib/python3.13/site-packages/nvidia/cublas/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export CUDA_VISIBLE_DEVICES=""
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Embedding-8B-Q8_0.gguf \
  --embedding --pooling last \
  --host 0.0.0.0 --port 8092 \
  --n-gpu-layers 0 \
  --ctx-size 2048 --ubatch-size 512
