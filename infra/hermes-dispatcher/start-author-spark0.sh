#!/usr/bin/env bash
# Author backend - Huihui-GLM-4.7-Flash-abliterated Q4_K_M (HermesAgentV7 Author role, Spark0).
# One checkpoint for both jobs: creative/evaluation (successor to retired `muse`) and
# general-purpose abliterated text generation. "Attempt first" per the operator's own decision
# (IMPLEMENTATION_PLAN.md S4 item 5) -- revisit only if it can't hold up both well in practice.
#
# Real evidence behind this pick (not a card claim): this exact checkpoint already ran live in
# this fleet as the `super` role (Canary/pfSense/game-abuse analysis, news-digest summarization)
# for real async production work (FLEET_BENCHMARK_DESIGN.md 1.13.1, verified live 2026-11-04) --
# retired only because `super` was later consolidated onto the GLM-5.3-Flash TP2 backend, not for
# a quality reason. The competing named candidate, the original Huihui-Qwen3.6-35B-A3B-abliterated
# `muse` checkpoint, lost its own fleet_muse_contract bake-off to Nemotron-3-Nano-Omni-30B by the
# largest gap in that run, and its weights no longer exist anywhere in this fleet (not on
# Spark1/Spark2, not archived to NAS2) -- would need a fresh download to even try.
#
# Real config.json (fetched, not the model card): max_position_embeddings 202752, rope_scaling
# null -- native long context, no YaRN extrapolation. 31B total params, MoE (64 routed experts,
# 4 active + 1 shared). No documented tool-calling support -- Author is not a tool-calling role.
#
# --ctx-size 32768 chosen empirically for headroom alongside Conductor + Journalist on the same
# node (see CLAUDE.md for the live free-memory check this was sized against); --reasoning off
# matches every other llama.cpp-served role in this fleet (coder/muse/omni/reflector) and this
# model documents no first-party reasoning mode to strip anyway.
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Huihui-GLM-4.7-Flash-abliterated.Q4_K_M.gguf \
  --host 127.0.0.1 --port 8113 \
  --n-gpu-layers 99 \
  --ctx-size 32768 \
  --jinja \
  --reasoning off
