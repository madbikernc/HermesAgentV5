#!/usr/bin/env bash
# Phase 30-plus — query-time reranking backend on HomeD13 (x86_64+CUDA, RTX 3060), CPU-only.
# Companion to start-embed-homed13.sh's repurposing: both moved here 2026-12-08 to relieve
# memory pressure on the Spark for GLM-5.3-Flash (TensorFold TP2 needs MIN_AVAIL_GIB=100 there;
# this model's 7.3GB resident on the Spark was part of the shortfall). No prior HomeD13 reranker
# existed -- reranking is query-time only, never needed by bulk ingestion, so there was nothing
# to repurpose, unlike embedding.
#
# CPU, not GPU, same reason as start-embed-homed13.sh: ComfyUI's resident SDXL checkpoint already
# holds ~6.8GB of this card's 12GB. Same GGUF as the Spark's own instance
# (ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF, not a third-party conversion -- see start-rerank.sh's
# own comment on why that distinction matters).
#
# LD_LIBRARY_PATH: this build's llama-server is linked against libcublas.so.12 even when
# --n-gpu-layers is 0 (loads it at startup regardless). No native libcublas-12-x package resolves
# via this box's apt/cuda-keyring setup; reusing ComfyUI's own vendored copy instead of installing
# anything new. Fragile if that venv is ever rebuilt or removed -- revisit then, not before.
#
# CUDA_VISIBLE_DEVICES="": --n-gpu-layers 0 alone does NOT stop this CUDA-linked build from
# touching the GPU -- confirmed live, it still allocated a ~1.5GB compute buffer on device 0 and
# that alone, stacked with the embed instance's own attempt, starved ComfyUI's card down to
# 342MB free and made the embed instance fail to load outright (cudaMalloc OOM). Hiding the
# device entirely is the only reliable way to force the pure-CPU path on this build.
export LD_LIBRARY_PATH="/opt/comfyui/venv/lib/python3.13/site-packages/nvidia/cublas/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export CUDA_VISIBLE_DEVICES=""
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Reranker-0.6B-Q8_0.gguf \
  --reranking --pooling rank --embedding \
  --host 0.0.0.0 --port 8093 \
  --n-gpu-layers 0 \
  --ctx-size 4096 --ubatch-size 4096
