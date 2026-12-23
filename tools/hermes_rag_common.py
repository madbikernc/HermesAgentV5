#!/usr/bin/env python3
# Version: 1.17.0
#
# 1.17.0 (2026-12-22) — Real, live production bug found during a fleet-wide role-naming honesty
# pass, not just old-name masking: router_chat()'s own default `model="super"` would have gone
# from "quietly masked" to "a hard 400 on every call" the moment infra/hermes-dispatcher/
# dispatcher.py 2.0.0 deployed, which drops `super` outright rather than aliasing it. Two real
# callers rely on this default and never pass their own `model`: hermes-news-digest.py's two
# router_chat() calls (per-item relevance filtering, one-line headline summarization) and
# hermes-rag-source-discovery.py's explicit-resource-mention call — hermes-retrieve.py already
# passes `model="dispatch"` explicitly and was never at risk. Fixed: default changed to
# `model="polymath"`, the honest name for the same shared GLM-5.3-Flash backend `super` used to
# alias onto — a narrative-judgment/extraction task, same reasoning this function's own 2026-08-21
# ancestry (the `weaver` -> `super` rename, see rag-query/rag-source-discovery SKILL.md's own
# revision history) already used once before.
#
# 1.16.0 (2026-12-22) — both the embedder and reranker relocated again, Spark2 -> Spark0, to
# evacuate the last non-TP2 tenants off Spark1/Spark2 per HermesAgentV7's own tightening plan
# (§2.2). Same models (Qwen3-Embedding-0.6B-Q8_0, Qwen3-Reranker-0.6B-Q8_0), same flags, new
# host — Spark0 had real confirmed headroom (Conductor using 69GiB of unified memory, GPU 0%
# utilized) and the same GB10/Blackwell llama.cpp build already running Conductor. No logic in
# this file changes — every caller sets its own HERMES_RAG_EMBED_URL/HERMES_RAG_RERANK_URL, and
# RERANK_TIMEOUT/EMBED_TIMEOUT need no adjustment since Spark0 is the same hardware class as
# Spark2 (confirmed via nvidia-smi, not assumed). Comment-only. Full account:
# infra/hermes-rag/README.md §3f.
#
# 1.15.0 (2026-12-18) — found while verifying the reranker relocation (1.14.0) was actually
# reachable via Matrix: router_chat()'s ROUTER_URL read os.environ.get("HERMES_ROUTER_URL", ...),
# but ten of twelve fleet unit files (including hermes-retrieve.service, hermes-market-sync.service)
# set plain ROUTER_URL instead, and hermes-rag-source-discovery.service sets neither — all three
# callers have been silently falling through to the hardcoded "http://127.0.0.1:8080" default, the
# dead, retired V5 hermes-router.py address, since each was built. Confirmed live: every real
# hermes-retrieve.service task today (one real Matrix query, three injected test tasks) failed at
# the synthesis step with "Connection refused" against 127.0.0.1:8080 — RAG search itself always
# succeeded, only the answer-writing call was broken, deterministically, not intermittently. Traced
# past a long detour through socket/firewall/venv theories (all ruled out live) to this exact line,
# by tracing os.environ by hand at each stage until the module-level default won even with the
# right value forced into the environment. Only hermes-news-digest-{daily,weekly}.service happened
# to set HERMES_ROUTER_URL correctly and were never affected. Fixed to check both names (prefer
# HERMES_ROUTER_URL, the two working services' own convention, then plain ROUTER_URL, the dominant
# convention everywhere else in the fleet) rather than picking one and silently re-breaking the
# other side — no unit file needed to change except adding the missing override to
# hermes-rag-source-discovery.service, which had neither. Full account: CLAUDE.md.
#
# 1.14.0 (2026-12-18) — the reranker half of 1.13.1's relocation was left undone: embed-rag moved
# to dgx-spark2:8111 2026-12-17, but hermes-rerank-homed13.service stayed on HomeD13's CPU path
# (--n-gpu-layers 0, the same 2026-12-08 move 1.12.0 below describes), so reranking remained the
# entire real cost of a RAG query (~17-18s) while embedding dropped to sub-second. Relocated the
# reranker to dgx-spark2:8112 (GPU, same model, new host alongside the embedder — real headroom
# there, ~20GiB available even with TensorFold TP2 resident); old HomeD13 instance stopped+
# disabled, not deleted. RERANK_TIMEOUT restored 30 -> 15 (its pre-2026-12-08 value) now that the
# CPU-slow path is gone — real measured full search() round trip (embed+KNN+rerank) is ~0.25-0.3s,
# better than the original pre-12-08 ~0.7-0.8s figure, not just back to it. No logic in this file
# changes beyond the timeout — every caller already sets HERMES_RAG_RERANK_URL itself. Full
# account: infra/hermes-rag/README.md §3d.
#
# 1.13.1 (2026-12-17) — direct operator request: the 0.6B RAG embedder described in 1.13.0 below
# relocated from HomeD13 (10.129.1.16:8094) to dgx-spark2 (10.129.1.17:8111) — HomeD13's 3060 was
# saturated by dispatch's vLLM, dgx-spark2 had real measured headroom where dgx-spark did not. No
# logic in this file changes (every caller sets HERMES_RAG_EMBED_URL itself; this file's own
# fallback default was already noted below as "never correct post-move anyway") — comment-only,
# to stop this header naming a now-stopped address. Full account: infra/hermes-rag/README.md §3c.
#
# 1.13.0 (2026-12-16) — EMBED_DIMS 4096 -> 1024 and the embed endpoint story restructured,
# Task 3 of the MCP-evaluation follow-ups (direct operator instruction: "go, do it all", on the
# two-endpoint decision). The ~44s/query-time embed on the 8B CPU backend at 10.129.1.16:8092
# made every rag_search time out end-to-end. HomeD13 now runs TWO embed services BY DESIGN:
#
#   8092 = Qwen3-Embedding-8B-Q8_0 on CPU (start-embed-homed13.sh) -> memory.service ONLY.
#          Swapping it would trigger _migrate_vec_turns_dims() inline at memory's first
#          connect: 2.16M turns re-embedded serially, ~9-15h blocking memory.service. Untouched.
#   8094 = Qwen3-Embedding-0.6B-Q8_0 on GPU (new hermes-embed-rag-homed13.service) -> every
#          RAG consumer. Measured live 2026-12-16 alongside dispatch's vLLM (9.8GB resident):
#          single embed 0.006-0.009s, batch-32 0.22s, ~1.26GB VRAM, 811MB still free.
#
# Consequences owned by this change: (1) EMBED_DIMS 1024 because that is the 0.6B's output
# size (it was this constant's value until the 2026-09-04 8B swap); (2) the first connect()
# after this change triggers _migrate_vec_chunks_dims() to rebuild vec_chunks and re-embed
# all 90,275 chunks serially against the GPU backend (~12-20 min, one-time, self-contained
# exactly as that function's own docstring promises); (3) the RAG and memory vector spaces
# are now dimensionally incompatible BY DESIGN -- the 2026-09-04 "both instances must track
# one model choice exactly" rule applies WITHIN each space from now on, never across them.
# The per-caller env override (HERMES_RAG_EMBED_URL) is unchanged; retrieve/feed-reader
# units and the MCP server's own setdefault now point at 8094. The 127.0.0.1 default below
# stays: it was never correct post-move anyway, and the Spark's own 8B gguf remains on disk
# if a local emergency backend is ever needed.
#
# 1.12.1 (2026-12-14) -- router_chat()'s response parsing shared the exact weakness just found
# and fixed in tools/hermes_benchmark_common.py's extract_reply() (1.8.1), which was explicitly
# modeled on this function's own "raises on any failure or empty content" line -- a string-shaped
# `error` field, a non-dict `choices[0]`, or an empty `choices` list each raised a bare
# AttributeError/IndexError instead of this function's own RuntimeError. Fixed the same way: the
# parse (after the retry loop, which is unrelated and untouched) now runs inside one
# try/except (AttributeError, TypeError, IndexError, KeyError), re-raising as RuntimeError with
# the malformed body attached, while this function's own deliberate RuntimeErrors pass through
# unchanged. No caller-visible change for a well-formed response.
#
# 1.12.0 (2026-12-08) -- direct operator request: embed/rerank backends moved off the Spark to
# HomeD13 (CPU-only there) to relieve memory pressure blocking GLM-5.3-Flash. RERANK_TIMEOUT
# raised 15 -> 30s -- real CPU reranking of a live top_k*RERANK_WIDEN candidate pool against
# actual chunk-length text measured at ~17-18s on HomeD13's 8 cores (vs sub-second on the
# Spark's GPU); the old 15s ceiling fired first on every real query, so search() was silently
# falling back to unreranked KNN order on 100% of calls, not occasionally -- a real correctness
# bug this move exposed, not a tuning knob left alone. 30s has headroom over the measured
# ~18s; still fires if the HomeD13 backend is ever truly down, same fail-open contract as
# before. See infra/hermes-rag/README.md's own 2026-12-08 entry for the full move (model
# placement, HERMES_RAG_EMBED_URL/HERMES_RAG_RERANK_URL now pointing at 10.129.1.16).
#
# 1.11.0 (2026-12-04) — direct operator request: hermes-rag-discovery-acquire.py's Tavily
# resolution gained a real monthly credit budget (the operator's actual Tavily plan is
# 1,000 API credits/month) plus Brave as a second resolver once that budget is used up. Neither
# can be tracked as an in-process counter -- it has to survive across every hourly run and reset
# itself at the next calendar month with no separate cron/cleanup job. New search_api_usage
# table (provider, period) -> used, period a UTC "YYYY-MM" string so a plain string compare
# against the next month's row is enough to get a fresh start; get_search_usage()/
# increment_search_usage() are the only two operations a caller needs, both committing
# immediately like every other write helper in this file. executescript()'d from
# connect_discovery() alongside DISCOVERY_SCHEMA -- this table is currently only read/written by
# the acquire tool, but it shares that tool's one connect path the same way
# discovery_candidates does, so it belongs next to it rather than a new connect function.
#
# 1.10.0 (2026-12-03) — S48, direct operator request: discovery_candidates gains four columns
# (resolved_url, acquired_at, acquire_attempts, acquire_error) for the new
# hermes-rag-discovery-acquire.py tool, which actually fetches/chunks/embeds an archived-indexed
# candidate rather than only recording the decision. New _migrate_discovery_acquisition_columns()
# ALTERs them into the live 6,890-row table (PRAGMA table_info() + ALTER TABLE ADD COLUMN,
# idempotent), called from connect_discovery() the same way _migrate_vec_chunks_dims() is called
# from connect() -- additive/nullable only, no rename, no rebuild, so this is safe on a live
# table with no downtime. DISCOVERY_LIST_COLUMNS gains the same four names after notes; every
# real reader (cmd_list, the portal) reads list_candidates()'s dicts by key, never position, so
# this is a non-breaking addition for both.
#
# 1.9.1 (2026-11-04) — docstring-only: the module docstring still named the query-time embedder
# Qwen3-Embedding-0.6B-Q8_0. It has been Qwen3-Embedding-8B-Q8_0 since 1.7.0 (2026-09-04), which
# is what spark's hermes-embed backend loads today.
#
# 1.7.0 (2026-09-04) — EMBED_DIMS 1024 -> 4096, matching the embed swap to Qwen3-Embedding-8B
# (infra/hermes-rag/start-embed.sh). New `_migrate_vec_chunks_dims()`: `vec_chunks` is a sqlite-vec
# vec0 table with its dimension fixed at CREATE time, so changing the constant alone does nothing
# to the live table -- CREATE VIRTUAL TABLE IF NOT EXISTS no-ops against it, and the next real
# insert of a 4096-dim vector into a table still declared float[1024] fails outright. Detects the
# live table's actual dimension from sqlite_master (same idiom hermes-memory.py's own
# _migrate_turns_autoincrement() already uses for its schema-shape changes) and, on mismatch,
# rebuilds the table and re-embeds every row already in `chunks` -- self-contained, doesn't need a
# full rag_reindex of all four corpora first since chunk_text already lives in this database.
#
# 1.6.0 (2026-09-04) — moved split_sections()/chunk_file() here from
# hermes-rag-ingest-docs.py (unchanged in behavior, chunk_file() now takes
# max_chars as a parameter instead of reading that script's own module
# global): hermes-rag-ingest-kb.py needed the identical header-aware
# chunking once it started converting PDF/DOCX to real structured markdown
# via the new hermes_doc_to_markdown.py rather than flat plain text. Same
# "a hyphenated tools/ filename can't be imported" reasoning that already
# justified every other function in this file.
#
# 1.9.0 — S21 groundwork: search()'s min_chunk_id path is now an EXACT scan (vec_distance_cosine
# over the chunks above the cursor) instead of a KNN over-fetch trimmed in Python. Measured on 
# the live store 2026-10-09: 57 chunks newer than the news cursor out of 97,751 indexed, and zero
# of them in the global nearest 400 for either topic tried -- so the daily digest reported "0/6
# topics had news" while that morning's headlines sat in the index. The old path's docstring called
# it "correct regardless, only possibly fewer than top_k results"; at this scale that meant none,
# and it gets worse as history accumulates, so no value of k fixes it.
# 1.5.0 — S16b: reranking. search() over-fetches a wider KNN candidate pool (RERANK_WIDEN, default
# 4x top_k) and reranks it down to the real top_k via a cross-encoder (Qwen3-Reranker-0.6B,
# infra/hermes-rag/start-rerank.sh, port 8093 — reserved for this since target §4.1's own model
# table, unused until now). Real bug found and fixed before this shipped, not assumed away: the
# first GGUF tried (a third-party conversion) produced backwards relevance scores — confirmed
# live with a real query, then confirmed as a known llama.cpp issue (ggml-org/llama.cpp#16407,
# missing `cls.output.weight`) rather than a local misconfiguration, and a `--pooling rank
# --embedding` requirement neither `--reranking` alone nor the broken GGUF's own defaults
# surfaced. Fails open on any rerank error (backend down, timeout, malformed response) — same
# graceful-degradation shape hermes-router.py already uses for Layer 2 (guard unreachable,
# proceed on Layer 1 alone): a worse-ranked top_k beats a hard failure on every retrieval in the
# fleet.
#
# 1.4.0 — Phase 33: discovery_candidates/discovery_scanned_chunks' schema and
# the list/decide operations on them moved here from
# hermes-rag-source-discovery.py, which owned them alone until the new
# hermes-rag-discovery-portal.py (a browser review UI for the same
# candidates) needed the identical list/decide logic. Factored out rather
# than duplicated, same reasoning as every other shared helper in this file
# -- and the only way to actually share it: hermes-rag-source-discovery.py's
# own hyphenated filename can't be `import`ed, so the CLI and the portal both
# import this module instead, same as they already did for connect()/embed().
#
# 1.3.1 — real bug found live during Phase 31 verification: connect() never
# set PRAGMA busy_timeout, so a genuine concurrent writer (the podcast
# backfill, still running in the background) crashed outright with
# "database is locked" the moment a second connection (ad hoc verification
# queries during this same session) touched the file. Fixed with a 30s
# busy_timeout — every legitimate concurrent access pattern in this project
# (five daily ingestion timers, a long-running backfill, interactive
# queries) now waits its turn instead of failing.
#
# 1.3.0 — Phase 31: added search() (factored out of hermes-rag-query.py's
# own query() once hermes-news-digest.py needed the same retrieval but
# restricted to chunks newer than a cursor) and get_state()/set_state()
# (factored out of hermes-rag-source-discovery.py's own state helpers once
# the news digest needed the same key/value bookkeeping in the same
# vectors.db, per constraint "no fifth new store").
#
# 1.2.0 — Phase 30g: added prune_stale(), shared by all four ingestion
# tools. None of them previously removed chunks for a source that
# disappeared since the last run (a deleted fleet doc, a personal-KB note,
# a retired podcast file) -- they'd sit in the index forever, queryable but
# pointing at nothing real. Content-hash incremental re-embed (the other
# half of "freshness") already existed from 30a onward via each ingester's
# own ingest_state check; this closes the other half.
#
# 1.1.0 — Phase 30c: added group_blocks()/hard_split_text(), factored out of
# hermes-rag-ingest-docs.py so the new podcast ingester doesn't duplicate the
# same hard sentence/character-boundary chunk-splitting logic.
"""
hermes_rag_common.py — Shared vector-store and embedding-client helpers for
Phase 30 (RAG infrastructure, IMPLEMENTATION_PLAN.md §7). Factored out ahead
of a second script needing it (hermes-rag-ingest-docs.py and
hermes-rag-query.py both need it from the start), same reasoning
hermes_pfsense_common.py/hermes_canary_common.py were split out for their
own script pairs.

Named with underscores, breaking this project's usual hyphenated-filename
convention for tools/ scripts — deliberately: this file is `import`ed by
the other rag scripts, not invoked directly, and Python cannot import a
module whose filename contains a hyphen.

Vector store: SQLite + the sqlite-vec extension, one file
(/mnt/hermes-data/rag/vectors.db), mirroring hermes-broker's own jobs.db —
boring, durable, one inspectable file, no new service dependency. Owned by
pmoney (0755 dir, 0644 db) so both Sintra's and Amy's own Unix identities
can open it read-only for query-time retrieval; writes (ingestion) are
expected to run as pmoney, the same identity that owns every other
cross-persona data store in this fleet (broker's jobs.db, the botnet-intel
cache, the usage log).

Embedding: query-time embedding always goes through the resident
llama.cpp server on 127.0.0.1:8092 (Qwen3-Embedding-8B-Q8_0,
infra/hermes-rag/), never re-implemented per caller.
"""
import datetime
import hashlib
import json
import sys
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

DB_PATH = Path(os.environ.get("HERMES_RAG_DB", "/mnt/hermes-data/rag/vectors.db"))
EMBED_URL = os.environ.get("HERMES_RAG_EMBED_URL", "http://127.0.0.1:8092/v1/embeddings")
# 1024 as of 2026-12-16 (0.6B-on-GPU RAG endpoint, relocated 2026-12-17 to
# dgx-spark2:8111 -- see this file's 1.13.1 entry; was 1024 until the 2026-09-04 8B swap
# made it 4096, now back -- see this file's 1.13.0 entry for the full two-endpoint story).
# _migrate_vec_chunks_dims() below handles the live-table consequence of this changing.
EMBED_DIMS = 1024
EMBED_TIMEOUT = 30
RERANK_URL = os.environ.get("HERMES_RAG_RERANK_URL", "http://127.0.0.1:8093/rerank")
RERANK_TIMEOUT = 15
RERANK_WIDEN = 4  # candidate pool fetched before reranking = top_k * RERANK_WIDEN

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    corpus TEXT NOT NULL,
    source_path TEXT NOT NULL,
    section TEXT,
    chunk_index INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    citation TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    UNIQUE(corpus, source_path, chunk_index)
);

CREATE TABLE IF NOT EXISTS ingest_state (
    corpus TEXT NOT NULL,
    source_path TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    last_ingested TEXT NOT NULL,
    PRIMARY KEY (corpus, source_path)
);
"""

VEC_TABLE_SQL = "CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(chunk_id INTEGER PRIMARY KEY, embedding float[{dims}])"

_VEC_DIMS_RE = re.compile(r"embedding float\[(\d+)\]")


def _migrate_vec_chunks_dims(conn):
    """`vec_chunks` is a sqlite-vec vec0 table with a dimension fixed at CREATE time -- changing
    EMBED_DIMS (2026-09-04, 1024 -> 4096 for the Qwen3-Embedding-8B swap) does nothing to an
    already-existing table, since VEC_TABLE_SQL uses CREATE VIRTUAL TABLE IF NOT EXISTS. Left
    alone, the very next insert of a real 4096-dim vector into a table still declared float[1024]
    fails outright -- not a quality regression, a hard error on every ingester. Detected the same
    way hermes-memory.py's _migrate_turns_autoincrement() detects its own schema-shape change:
    read the live table's actual CREATE statement out of sqlite_master rather than trusting
    EMBED_DIMS matches reality.

    Re-embeds every row already in `chunks` (chunk_text, never deleted by normal ingestion) rather
    than requiring a full rag_reindex of all four corpora first -- source documents aren't needed
    for this, only what's already in this database. Safe to run unattended: idempotent (a
    same-dimension table is a no-op check, not a rebuild), and this file's own `embed()` already
    raises loudly on a backend failure rather than writing a wrong vector."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='vec_chunks'"
    ).fetchone()
    if row is None:
        return  # fresh DB -- VEC_TABLE_SQL below creates it at the right dimension directly
    match = _VEC_DIMS_RE.search(row[0])
    live_dims = int(match.group(1)) if match else None
    if live_dims == EMBED_DIMS:
        return  # already migrated, or never needed to be
    print(f"[hermes_rag_common] vec_chunks is {live_dims}-dim, EMBED_DIMS is {EMBED_DIMS} -- "
          f"rebuilding and re-embedding every chunk", file=sys.stderr, flush=True)
    chunks = conn.execute("SELECT id, chunk_text FROM chunks").fetchall()
    conn.execute("DROP TABLE vec_chunks")
    conn.execute(VEC_TABLE_SQL.format(dims=EMBED_DIMS))
    for i, (chunk_id, chunk_text) in enumerate(chunks):
        vec = embed(chunk_text)
        conn.execute(
            "INSERT INTO vec_chunks (chunk_id, embedding) VALUES (?, ?)",
            (chunk_id, json.dumps(vec)),
        )
        if (i + 1) % 200 == 0:
            conn.commit()
            print(f"[hermes_rag_common] re-embedded {i + 1}/{len(chunks)} chunks",
                  file=sys.stderr, flush=True)
    conn.commit()
    print(f"[hermes_rag_common] vec_chunks migration done: {len(chunks)} chunks re-embedded at "
          f"{EMBED_DIMS} dims", file=sys.stderr, flush=True)


def connect(readonly=False):
    """Open the vector store with the sqlite-vec extension loaded. Raises if
    sqlite_vec isn't importable — callers must run under a venv that has it
    (/opt/hermes/venvs/rag/bin/python3), same convention as hermes-wyze.py's
    wyze-sdk venv."""
    import sqlite_vec  # deferred import: gives a clear error if run under the wrong interpreter

    if readonly:
        uri = f"file:{DB_PATH}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=30)
    else:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(DB_PATH), timeout=30)
    # busy_timeout is the real fix here (sqlite3.connect's own `timeout` only
    # governs Python's own retry loop before it raises, which WAL mode can
    # still race past) -- found live: the podcast backfill (a long-running
    # writer) crashed with "database is locked" the moment a second process
    # (ad hoc verification queries, run concurrently during this same build
    # session) touched the file at the same time. 30s gives any legitimate
    # concurrent writer (the five ingestion timers, the backfill, an
    # interactive query) room to wait its turn instead of failing outright.
    conn.execute("PRAGMA busy_timeout=30000")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    if not readonly:
        conn.executescript(SCHEMA)
        _migrate_vec_chunks_dims(conn)
        conn.execute(VEC_TABLE_SQL.format(dims=EMBED_DIMS))
        conn.commit()
    return conn


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def embed(text: str) -> list:
    """Call the resident query-time embedding backend. Raises on any failure
    rather than returning a zero vector — a silently-wrong embedding is worse
    than a loud failure, same principle as every credential-fetch tool in
    this project refusing to degrade to a guessed value."""
    payload = json.dumps({"input": text}).encode("utf-8")
    req = urllib.request.Request(
        EMBED_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=EMBED_TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(f"embedding backend at {EMBED_URL} unreachable: {e}") from e
    vec = body["data"][0]["embedding"]
    if len(vec) != EMBED_DIMS:
        raise RuntimeError(f"embedding backend returned {len(vec)} dims, expected {EMBED_DIMS}")
    return vec


def pack_vec(vec: list) -> bytes:
    import sqlite_vec

    return sqlite_vec.serialize_float32(vec)


def rerank(query: str, candidates: list) -> list:
    """Reorders `candidates` (each a dict with a "text" key, from search()'s own row shape) by a
    real cross-encoder relevance score against `query`. Returns the same dicts, most-relevant
    first, each with a new "rerank_score" key. Raises on failure — callers decide whether to fail
    open, same as embed()'s own contract; search() below fails open, a caller with a harder
    requirement doesn't have to."""
    payload = json.dumps({
        "query": query, "documents": [c["text"] for c in candidates],
    }).encode("utf-8")
    req = urllib.request.Request(
        RERANK_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=RERANK_TIMEOUT) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    scored = []
    for r in body["results"]:
        c = dict(candidates[r["index"]])
        c["rerank_score"] = r["relevance_score"]
        scored.append(c)
    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    return scored


def search(text: str, corpus: str = None, top_k: int = 5, min_chunk_id: int = None, use_rerank: bool = True):
    """Cosine-similarity search over the vector store — the one retrieval
    implementation both hermes-rag-query.py and hermes-news-digest.py use,
    factored out once the news digest needed the same search restricted to
    only chunks newer than a cursor (`min_chunk_id`) rather than the whole
    index. sqlite-vec's KNN can't pre-filter by an arbitrary SQL condition,
    so there are two paths:

    - `min_chunk_id` set: an **exact scan** over the chunks above the cursor, scored with
      `vec_distance_cosine`. The earlier over-fetch-and-trim was measured blind on 2026-10-09 —
      see the comment at that branch — and is not a tuning choice to revisit.
    - otherwise: KNN, with `corpus` still trimmed in Python behind a wider `k`, which holds
      because a corpus is a large fraction of the index rather than one day of it.

    Either way a caller never sees a chunk older than `min_chunk_id` or from the wrong corpus."""
    vec = embed(text)
    conn = connect(readonly=True)
    packed = pack_vec(vec)

    widen = 1
    if corpus:
        widen *= 4
    if use_rerank:
        widen *= RERANK_WIDEN  # a wider candidate pool for the reranker to actually choose among —
                                # reranking a pool the same size as top_k can only ever reorder,
                                # never surface a real KNN-runner-up the initial pass ranked just
                                # outside top_k

    if min_chunk_id is not None:
        # Exact scan over the new-chunk window, NOT a KNN-then-trim.
        #
        # This path used to over-fetch the global nearest `top_k * widen` and drop everything at or
        # below the cursor in Python, which the docstring above called "correct regardless, only
        # possibly fewer than top_k results." At this corpus's real scale that is wrong in practice,
        # measured on 2026-10-09: with 57 chunks newer than the cursor out of 97,751 indexed,
        # **zero** of them appeared in the global nearest 400 for either of two digest topics — so
        # the 07:10 daily digest reported "0/6 topics had news" while that morning's actual
        # headlines ("GoBalance Flaw Lets Attackers...", "Three Teams Demonstrate Remote...") sat
        # in the index, found instantly by the query below. The failure scales with the corpus: the
        # bigger the index gets, the less likely one day's ingest is to rank in the global top-k,
        # so a "since last run" digest goes quietly blind as it accumulates history.
        #
        # The window is one ingest cycle — tens to hundreds of rows against 97k — so scoring all of
        # it exactly is both strictly correct and cheaper than the over-fetch it replaces.
        sql = (
            "SELECT c.id, c.citation, c.corpus, c.source_path, c.chunk_text, "
            "       vec_distance_cosine(v.embedding, ?) AS distance "
            "FROM chunks c JOIN vec_chunks v ON v.chunk_id = c.id "
            "WHERE c.id > ?"
        )
        params = [packed, min_chunk_id]
        if corpus:
            sql += " AND c.corpus = ?"
            params.append(corpus)
        sql += " ORDER BY distance LIMIT ?"
        params.append(top_k * widen)
        rows = conn.execute(sql, params).fetchall()
    else:
        sql = (
            "SELECT c.id, c.citation, c.corpus, c.source_path, c.chunk_text, v.distance "
            "FROM vec_chunks v JOIN chunks c ON c.id = v.chunk_id "
            "WHERE v.embedding MATCH ? AND k = ? ORDER BY v.distance"
        )
        rows = conn.execute(sql, [packed, top_k * widen]).fetchall()
        if corpus:
            # Still a post-filter, and the same failure mode in principle — but a corpus is a large
            # fraction of the index rather than one day of it, so the over-fetch actually covers it.
            # Worth revisiting if a corpus ever becomes a small minority of total chunks.
            rows = [r for r in rows if r[2] == corpus]

    candidates = [
        {"chunk_id": r[0], "citation": r[1], "corpus": r[2], "source_path": r[3], "text": r[4], "distance": r[5]}
        for r in rows
    ]

    if use_rerank and len(candidates) > 1:
        try:
            candidates = rerank(text, candidates)
        except Exception as exc:
            # Fails open, same shape as hermes-router.py's own Layer 2 degradation: a worse-ranked
            # top_k (plain KNN order) beats a hard failure on every retrieval in the fleet.
            print(f"WARNING: rerank failed, falling back to KNN order: {exc}", file=sys.stderr)

    return candidates[:top_k]


ROUTER_URL = os.environ.get("HERMES_ROUTER_URL") or os.environ.get("ROUTER_URL") or "http://127.0.0.1:8080"


def router_chat(messages, model: str = "polymath", timeout: int = 120, retries: int = 3) -> str:
    """A narrative-judgment call to the router (IMPLEMENTATION_PLAN.md §4d,
    Stage 4) — factored out of hermes-rag-source-discovery.py once
    hermes-news-digest.py needed the identical call. Raises on any failure
    or empty content rather than returning a placeholder, same principle as
    embed().

    S32 item (d): retries only on a transient/network failure (connection
    refused, timeout, 5xx -- the shape a 41-hour broker outage or a short
    blip both take). A clean response carrying `error.message` or empty
    content is NOT retried -- the router answered and something is
    semantically wrong, repeating the call would not fix that. Backoff
    doubles from 5s, same shape as hermes-model-scan.py's _hf_get()."""
    body = json.dumps({"model": model, "messages": messages, "stream": False}).encode()
    # S27f: this call's payload is retrieved RAG content being summarized -- data by construction,
    # not a request. Declaring analysis mode makes the router scan and log Layer 2 without
    # blocking, which is hermes-logs.py's documented asymmetric-screening doctrine applied to the
    # same shape of work. Before S22d gave Layer 2 a screener that works, that doctrine held here
    # only by accident; the first real run after it blocked all six digest topics at score 1.000.
    req = urllib.request.Request(
        f"{ROUTER_URL}/v1/chat/completions", data=body,
        headers={"Content-Type": "application/json", "X-Hermes-Screening": "analysis"},
        method="POST",
    )
    delay = 5.0
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = json.loads(resp.read().decode())
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt > retries:
                raise
            print(f"WARNING: router_chat attempt {attempt}/{retries + 1} failed "
                  f"({exc}), retrying in {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    try:
        err = (result.get("error") or {}).get("message")
        if err:
            raise RuntimeError(f"router error: {err}")
        choices = result.get("choices") or []
        if not choices:
            raise RuntimeError(f"router returned no choices: {result}")
        content = ((choices[0].get("message") or {}).get("content") or "")
        if not content:
            raise RuntimeError(f"router returned no content: {result}")
        return content
    except RuntimeError:
        raise
    except (AttributeError, TypeError, IndexError, KeyError) as exc:
        raise RuntimeError(
            f"router returned a malformed response ({exc.__class__.__name__}: {exc}): "
            f"{result}") from exc


def sanitize_llm_input(s: str, max_len: int = 4000) -> str:
    """Strip control characters and bound length before third-party content
    reaches an LLM prompt — same discipline hermes-canary-report.py's
    _sanitize_intel_text() established, generalized here since a second RAG
    tool (hermes-news-digest.py) needs the same guard."""
    s = "".join(ch if ch.isprintable() or ch == "\n" else " " for ch in s)
    return s[:max_len]


def get_state(conn, key: str, default=None):
    """Generic key/value bookkeeping in the same vectors.db — Phase 30h
    introduced this table for its own scan cursor; Phase 31's news digest
    reuses it (different key prefix) rather than adding a fifth store."""
    conn.executescript(
        "CREATE TABLE IF NOT EXISTS discovery_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    row = conn.execute("SELECT value FROM discovery_state WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_state(conn, key: str, value):
    conn.executescript(
        "CREATE TABLE IF NOT EXISTS discovery_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO discovery_state (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
    conn.commit()


def prune_stale(conn, corpus: str, current_source_paths) -> list:
    """Delete chunks/vec_chunks/ingest_state rows for any source_path under
    `corpus` no longer present in current_source_paths — the file (or, for
    the ops corpus, the node) was removed since the last run. Returns the
    list of pruned source_paths so the caller can report it; commits only if
    something was actually pruned."""
    current = set(current_source_paths)
    known = {
        row[0]
        for row in conn.execute("SELECT DISTINCT source_path FROM ingest_state WHERE corpus=?", (corpus,))
    }
    stale = sorted(known - current)
    for sp in stale:
        conn.execute(
            "DELETE FROM vec_chunks WHERE chunk_id IN "
            "(SELECT id FROM chunks WHERE corpus=? AND source_path=?)",
            (corpus, sp),
        )
        conn.execute("DELETE FROM chunks WHERE corpus=? AND source_path=?", (corpus, sp))
        conn.execute("DELETE FROM ingest_state WHERE corpus=? AND source_path=?", (corpus, sp))
    if stale:
        conn.commit()
    return stale


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def hard_split_text(text: str, max_chars: int):
    """Fallback for a single block of text that alone exceeds max_chars —
    split on sentence boundaries first, then on a hard character boundary as
    a last resort, so no chunk can ever exceed the embedding backend's
    context window regardless of the source's own formatting. Shared between
    hermes-rag-ingest-docs.py (a table row written as one giant line) and
    hermes-rag-ingest-podcasts.py (a single long monologue turn)."""
    sentences = SENTENCE_RE.split(text)
    chunk = ""
    for s in sentences:
        candidate = f"{chunk} {s}".strip() if chunk else s
        if len(candidate) > max_chars and chunk:
            yield chunk
            chunk = s
        else:
            chunk = candidate
    if chunk:
        if len(chunk) > max_chars:
            for i in range(0, len(chunk), max_chars):
                yield chunk[i : i + max_chars]
        else:
            yield chunk


def group_blocks(blocks, max_chars: int, sep: str = "\n\n"):
    """Group a sequence of text blocks (paragraphs, speaker turns, ...) into
    chunks up to max_chars, joined by sep. A single block already over
    max_chars is hard-split on its own rather than silently exceeding the
    cap."""
    chunk = ""
    for b in blocks:
        if not b.strip():
            continue
        if len(b) > max_chars:
            if chunk:
                yield chunk
                chunk = ""
            yield from hard_split_text(b, max_chars)
            continue
        candidate = f"{chunk}{sep}{b}".strip() if chunk else b
        if len(candidate) > max_chars and chunk:
            yield chunk
            chunk = b
        else:
            chunk = candidate
    if chunk:
        yield chunk


HEADER_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)


def split_sections(text: str):
    """Yield (header_path, body) for each markdown header block. header_path
    is the nearest header text (not a full breadcrumb) — enough for a real
    citation without over-engineering a heading-stack tracker this corpus
    doesn't need. Originally hermes-rag-ingest-docs.py's own (Phase 30b);
    moved here 2026-09-04 once hermes-rag-ingest-kb.py needed the identical
    logic for markdown converted from PDF/DOCX (hermes_doc_to_markdown.py) —
    same "a hyphenated tools/ filename can't be imported" reasoning as every
    other function in this file."""
    matches = list(HEADER_RE.finditer(text))
    if not matches:
        yield ("(no heading)", text.strip())
        return
    if matches[0].start() > 0:
        preamble = text[: matches[0].start()].strip()
        if preamble:
            yield ("(preamble)", preamble)
    for i, m in enumerate(matches):
        header = m.group(2).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            yield (header, body)


def chunk_file(text: str, max_chars: int):
    """Header-aware chunking for markdown text: each section stays one chunk
    unless it exceeds max_chars, in which case group_blocks()'s own
    paragraph/sentence/hard-boundary fallback splits it further (a table row
    or long-form entry written as one giant line with no blank-line breaks —
    real in both the fleet-docs corpus this was built for and PDF/DOCX
    conversions with dense paragraphs)."""
    for header, body in split_sections(text):
        if len(body) <= max_chars:
            yield (header, body)
        else:
            for sub in group_blocks(body.split("\n\n"), max_chars):
                yield (header, sub)


# ---- source-discovery candidates (Phase 30h; shared with the portal since
# Phase 33) -------------------------------------------------------------

DISCOVERY_SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_candidates (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    type TEXT NOT NULL,
    mention_text TEXT,
    source_corpus TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    chunk_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    decided_at TEXT,
    notes TEXT,
    resolved_url TEXT,
    acquired_at TEXT,
    acquire_attempts INTEGER NOT NULL DEFAULT 0,
    acquire_error TEXT
);
CREATE TABLE IF NOT EXISTS discovery_scanned_chunks (
    chunk_id INTEGER PRIMARY KEY
);
"""

VALID_DISCOVERY_DECISIONS = {"archived", "archived-indexed", "declined"}

DISCOVERY_LIST_COLUMNS = [
    "id", "title", "type", "mention_text", "source_corpus", "source_citation",
    "status", "created_at", "decided_at", "notes",
    "resolved_url", "acquired_at", "acquire_attempts", "acquire_error",
]

# The four acquisition columns above (1.10.0, S48) -- added after real rows already existed in
# discovery_candidates, so a fresh CREATE TABLE's own column list isn't enough: an already-live
# table needs each one ALTER'd in. Mirrors _migrate_vec_chunks_dims()'s own "check the live
# schema before acting, migrate only what's actually missing" principle, not its shape (that
# function rebuilds a vec0 table and re-embeds every row for a dimension change; a plain
# additive column needs none of that -- PRAGMA table_info() + ALTER TABLE ADD COLUMN is the
# correct, simpler SQLite idiom for this case).
_DISCOVERY_ACQUISITION_COLUMNS = [
    ("resolved_url", "TEXT"),
    ("acquired_at", "TEXT"),
    ("acquire_attempts", "INTEGER NOT NULL DEFAULT 0"),
    ("acquire_error", "TEXT"),
]


def _migrate_discovery_acquisition_columns(conn):
    """Idempotent: a table that already has all four columns (a fresh DB, created straight from
    DISCOVERY_SCHEMA above, or a table this has already run against) is a no-op. Safe to call on
    every connect_discovery(), same as _migrate_vec_chunks_dims() is called on every connect()."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(discovery_candidates)")}
    for name, coltype in _DISCOVERY_ACQUISITION_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE discovery_candidates ADD COLUMN {name} {coltype}")
    conn.commit()


def connect_discovery():
    """Open the vector store with the discovery_candidates/discovery_scanned_chunks
    tables also guaranteed present -- the one connect path every discovery
    caller (the CLI's scan/list/decide, the portal, and hermes-rag-discovery-acquire.py)
    uses, so schema setup never drifts between them."""
    conn = connect(readonly=False)
    conn.executescript(DISCOVERY_SCHEMA)
    _migrate_discovery_acquisition_columns(conn)
    conn.executescript(SEARCH_USAGE_SCHEMA)
    conn.commit()
    return conn


# ---- search-API usage tracking (1.11.0) -- a persisted, monthly-keyed credit counter for
# whichever external search API a caller resolves URLs through (currently Tavily/Brave in
# hermes-rag-discovery-acquire.py). Must survive across every hourly run with no separate
# cron/cleanup job, hence a DB row keyed by a UTC "YYYY-MM" period string rather than an
# in-process counter -- the next calendar month's row simply doesn't exist yet, so usage starts
# at 0 for it automatically. ---------------------------------------------------------------

SEARCH_USAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_api_usage (
    provider TEXT NOT NULL,
    period TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (provider, period)
);
"""


def get_search_usage(conn, provider: str, period: str) -> int:
    row = conn.execute(
        "SELECT used FROM search_api_usage WHERE provider=? AND period=?",
        (provider, period),
    ).fetchone()
    return row[0] if row else 0


def increment_search_usage(conn, provider: str, period: str, n: int = 1) -> None:
    conn.execute(
        "INSERT INTO search_api_usage (provider, period, used) VALUES (?, ?, ?) "
        "ON CONFLICT(provider, period) DO UPDATE SET used = used + excluded.used",
        (provider, period, n),
    )
    conn.commit()


def list_candidates(conn, status: str = None) -> list:
    """Returns discovery_candidates rows as dicts, optionally filtered by
    status, oldest-id first. Shared by the CLI's `list` subcommand and the
    portal's /api/candidates route."""
    q = f"SELECT {', '.join(DISCOVERY_LIST_COLUMNS)} FROM discovery_candidates"
    params = ()
    if status:
        q += " WHERE status=?"
        params = (status,)
    q += " ORDER BY id"
    return [dict(zip(DISCOVERY_LIST_COLUMNS, row)) for row in conn.execute(q, params).fetchall()]


def decide_candidate(conn, cid: int, decision: str, notes: str = None) -> str:
    """Apply a Boss decision to one discovery candidate. Returns the prior
    status on success. Raises ValueError for an invalid decision or an
    unknown id -- callers (the CLI's `decide` subcommand, the portal's
    /api/decide route) translate that into their own error surface (a
    stderr message + exit code, or a 400 JSON response) rather than this
    shared function assuming either."""
    if decision not in VALID_DISCOVERY_DECISIONS:
        raise ValueError(f"decision must be one of {sorted(VALID_DISCOVERY_DECISIONS)}")
    row = conn.execute("SELECT status FROM discovery_candidates WHERE id=?", (cid,)).fetchone()
    if not row:
        raise ValueError(f"no candidate with id {cid}")
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn.execute(
        "UPDATE discovery_candidates SET status=?, decided_at=?, notes=? WHERE id=?",
        (decision, now, notes, cid),
    )
    conn.commit()
    return row[0]
