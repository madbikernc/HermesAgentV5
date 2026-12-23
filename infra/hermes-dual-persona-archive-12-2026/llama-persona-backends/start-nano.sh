#!/usr/bin/env bash
# Nano - Sintra's always-resident fast core (IMPLEMENTATION_PLAN.md Stage 8).
# Elbaz-NVIDIA-Nemotron-3-Nano-30B-A3B-PRISM, not stock Nemotron 3 Nano: replaced 2026-08-24
# per direct request -- an already-published PRISM-abliterated build of the same base model,
# quality-sanity-checked live (reasoning + creative-engagement checks) before deployment, not
# just downloaded and trusted.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /mnt/hermes-data/models/Elbaz-NVIDIA-Nemotron-3-Nano-30B-A3B-PRISM-IQ4_XS.gguf \
  --host 0.0.0.0 --port 8088 \
  --n-gpu-layers 99 \
  --ctx-size 65536 \
  --reasoning off
