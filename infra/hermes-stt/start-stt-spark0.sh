#!/usr/bin/env bash
# Transcribe backend - whisper.cpp whisper-server, large-v3-turbo (HermesAgentV7 Transcribe role,
# Spark0). Unifies the never-deployed `asr` role (HermesAgentV5/IMPLEMENTATION_PLAN.md S4.1, port
# 8096 reserved, Parakeet-TDT vs. Whisper-large undecided) and HermesAgentV6/LOCAL_BEE_DESIGN.md
# S4's whisper.cpp STT worker spec -- one service, model choice decided once (large-v3-turbo), not
# twice. Built from source directly on Spark0 (GB10, ARM64, CUDA 13, compute capability 12.1 /
# sm_121) rather than copying a binary across hosts -- whisper.cpp's own CUDA kernels are
# architecture-specific in a way a forum report found breaks across a copy; llama.cpp's own
# cross-host binary reuse elsewhere in this fleet is a different codebase and was not assumed safe
# here without checking.
#
# `--flash-attn`: real measured benefit on this exact chip class, same as llama.cpp's own flags
# elsewhere in this fleet. No OpenAI-compatible endpoint exists in whisper.cpp itself (checked
# directly against examples/server/server.cpp -- no `/v1/audio/transcriptions` route) -- this is
# the project's own real HTTP API: `/health`, `/inference` (multipart upload), `/load`.
exec /opt/whisper.cpp/src/build/bin/whisper-server \
  --model /opt/whisper.cpp/models/ggml-large-v3-turbo.bin \
  --host 0.0.0.0 --port 8096 \
  --flash-attn
