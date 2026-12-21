#!/usr/bin/env bash
# Version: 1.1.0
#
# 1.1.0 (2026-12-15) -- same-day fix, found under real concurrent load within hours of 1.0.0's
# own rollout: --ctx-size 2048 with the implicit default --parallel 1 gave this server exactly
# one request slot. hermes-retrieve.service, hermes-feed-reader.service, the RAG MCP server
# and the one-time vec_chunks re-embed migration are four independent callers of embed() that
# can legitimately land on this port close together; with only one slot, a second concurrent
# request has nowhere to go -- confirmed live via this service's own log: "context size has
# been exceeded" / "failed to find a memory slot" under concurrent load, and a real
# hermes-feed-reader crash (RuntimeError: embedding backend ... unreachable: urlopen timed out)
# hitting this port mid-migration. Every chunk this backend ever embeds is already bounded by
# an ingest-side MAX_CHUNK_CHARS of 1800-2000 (hermes-feed-reader.py, hermes-rag-ingest-*.py,
# hermes-rag-discovery-acquire.py) -- comfortably under 1024 tokens even for token-dense text,
# nowhere near the vLLM dispatcher's unrelated 8192/16384 chat-context scale, so this is not
# "copy the dispatcher's number." Fix: --parallel 4 (one slot per named caller category above)
# with --ctx-size 4096 (1024 tokens/slot), a 2x total-context increase, not 8x. Measured live
# on this same GPU alongside dispatch's vLLM (9.8GB resident, 0.85 util cap -> 1,844MiB
# structural ceiling for everything else on this 12GB card): see this file's own README entry
# for the before/after VRAM numbers and the 4-way concurrent-request verification. ubatch-size
# unchanged -- it governs physical micro-batch chunking during prompt processing, not slot
# count or per-slot context, and 512 already exceeds any single real chunk's token length.
#
# 1.0.0 (2026-12-15) — direct operator instruction, from the MCP-evaluation follow-up
# (Task 3: ~44s/query-time embed on the 8B CPU backend made rag_search time out end-to-end).
# RAG gets its own GPU-backed embedding endpoint: Qwen3-Embedding-0.6B-Q8_0, fully offloaded
# (--n-gpu-layers 99) on a dedicated port so the fleet's two embed consumers finally have
# independent backends:
#
#   port 8092 (start-embed-homed13.sh) = 8B Q8_0 on CPU  -> memory.service ONLY from now on
#   port 8094 (this script)            = 0.6B Q8_0 on GPU -> RAG query-time embedding
#                                         (hermes-retrieve, hermes-feed-reader, the RAG MCP
#                                         server, every rag-* ingest script)
#
# Why not swap 8092 itself to the 0.6B: memory.service's vec_turns is 4096-dim over 2.16M
# turns (36.6GB memory.db), and its inline _migrate_vec_turns_dims() would block
# memory.service's first connect for ~9-15h re-embedding them serially. The 8B stays exactly
# where it is for memory; memory's vector space stays self-consistent with zero migration.
#
# Why the 0.6B is safe for RAG: measured live 2026-12-16 on this GPU alongside dispatch's
# vLLM (Qwen3-8B-AWQ, 9.8GB resident): single embed 0.006-0.009s, batch-32 0.22s, ~1.26GB
# VRAM total, 811MB still free. vec_chunks migrates 4096 -> 1024 via
# hermes_rag_common.py's _migrate_vec_chunks_dims(), re-embedding 90,275 chunks in ~10min
# batched (the migration itself embeds serially; a batched reindex pass follows it).
# Quality note: this fleet ran the 0.6B for query-time embedding until 2026-09-04; the 8B
# swap then was about ingestion quality, and retrieval on 0.6B was considered fine then.
#
# MUST-STAY-CONSISTENT note (relaxed from the old single-endpoint rule): every RAG-side
# consumer (any process writing vec_chunks or querying it via hermes_rag_common) now points
# at THIS endpoint, and no memory-side process may point here — the two vector spaces are
# dimensionally incompatible by design now. The old "both instances must track one model
# choice" rule from start-embed-homed13.sh's 2026-09-04 entry applies WITHIN each space
# (RAG: all RAG consumers on 8094/0.6B; memory: all memory consumers on 8092/8B), never
# across them.
#
# LD_LIBRARY_PATH: same story as start-embed-homed13.sh — this build links libcublas.so.12
# even when unused, and no native package provides it; ComfyUI's venv copy resolves it.
export LD_LIBRARY_PATH="/opt/comfyui/venv/lib/python3.13/site-packages/nvidia/cublas/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec /opt/llama.cpp/build/bin/llama-server \
  --model /opt/llama.cpp/models/Qwen3-Embedding-0.6B-Q8_0.gguf \
  --embedding --pooling last \
  --host 0.0.0.0 --port 8094 \
  --n-gpu-layers 99 \
  --ctx-size 4096 --parallel 4 --ubatch-size 512
