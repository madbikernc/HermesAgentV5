#!/usr/bin/env python3
# Version: 1.4.5
#
# 1.4.5 (2026-12-22) — both embed and rerank relocated again, Spark2 -> Spark0, as part of
# evacuating the last non-TP2 tenants off Spark1/Spark2 per HermesAgentV7's own tightening
# plan. Same models, same flags, new host: os.environ.setdefault() defaults for both
# HERMES_RAG_EMBED_URL and HERMES_RAG_RERANK_URL now point at http://10.129.1.14 (Spark0)
# instead of http://10.129.1.17 (Spark2). See infra/hermes-rag/README.md §3f for the full
# account. Verified end-to-end afterward with a real hermes_rag_common.embed()+search() call.
#
# 1.4.4 (2026-12-18) — the reranker half of 1.4.3's embed relocation was left undone: the
# hardcoded os.environ.setdefault() default for HERMES_RAG_RERANK_URL still pointed at
# HomeD13's now-stopped+disabled hermes-rerank-homed13.service. Repointed to
# http://10.129.1.17:8112/rerank, the reranker's own relocation to dgx-spark2 alongside the
# embedder — see infra/hermes-rag/README.md §3d for the full account.
#
# 1.4.3 (2026-12-17) — direct operator request: relocated with every other RAG-embed caller when
# hermes-embed-rag-homed13.service moved to dgx-spark2:8111 (HomeD13's 3060 was saturated by
# dispatch's vLLM; dgx-spark2 had real measured headroom where dgx-spark did not — see
# infra/hermes-rag/README.md §3c for the full account). Only this file's hardcoded
# os.environ.setdefault() default changes, from http://10.129.1.16:8094/v1/embeddings to
# http://10.129.1.17:8111/v1/embeddings — verified end-to-end afterward with a real
# hermes_rag_common.embed()+search() call from this same host. Also backported 1.4.1/1.4.2 into
# this tracked copy, which had drifted to 1.4.0 while the live file moved on without ever being
# synced back — a pre-existing gap, not something this change caused.
#
# 1.4.2 (2026-12-16) — same-day follow-up to 1.4.1, Task 3 of the MCP-evaluation follow-ups
# (~44s/query-time embed made rag_search unusable end-to-end even with the right URL). The
# fleet now runs TWO embed endpoints on HomeD13 by design: 8092 keeps the 8B-on-CPU for
# memory.service only (swapping it would force a ~9-15h inline re-embed of 2.16M turns), and
# the new hermes-embed-rag-homed13.service serves the 0.6B-on-GPU at 8094 for RAG exclusively
# (measured: single embed 0.006s, batch-32 0.22s, ~1.26GB VRAM). This server is a RAG
# consumer, so its default moves to 8094. hermes_rag_common's EMBED_DIMS migrates 4096->1024
# in the same change; _migrate_vec_chunks_dims() re-embeds the live chunks against the new
# backend. The RAG-side and memory-side vector spaces are now dimensionally incompatible BY
# DESIGN -- never point a RAG consumer at 8092 or a memory consumer at 8094. The daily
# rag-ingest timers remain disabled since the 2026-12-07 blanket stop (CLAUDE.md 1.20.0);
# not re-enabled here, out of scope.
#
# 1.4.1 (2026-12-16) — rag_search's live testing from a Matrix-side MCP client session failed
# with the embed backend unreachable: this server is invoked over plain SSH stdio with no
# environment, so hermes_rag_common.py's EMBED_URL/RERANK_URL defaults (127.0.0.1, per its
# "resident llama.cpp server on this host" contract) pointed at ports that have been dead on
# the Spark since embed/rerank moved to HomeD13 (2026-12-08). hermes-retrieve.service and every
# other rag-* consumer already carries the post-move URLs in its systemd unit; this server has
# no unit, so set the same two URLs as process defaults here — os.environ.setdefault() before
# the hermes_rag_common import, which is the only point where those module constants are bound.
# An explicit env var from the invoking client still wins, matching setdefault's contract.
#
# 1.4.0 (2026-12-06) — Direct operator request: removed HermesGuard integration fleet-wide. Both
# screening layers described below (Layer 1 pattern scan, Layer 2 Prompt Guard 2 classifier) are
# gone -- _screen()/_layer2_classify()/_guard_token_cached() and the GUARD_URL/GUARD_TIMEOUT/
# GUARD_MALICIOUS_THRESHOLD config are removed. rag_search()/_one_corpus_progress() now return
# rag.sanitize_llm_input()'s output directly, with no blocking and no "blocked"/"reason"/
# "blocked_count"/"layer2_available" fields -- that sanitizer is a separate, pre-existing utility
# in hermes_rag_common.py, not part of HermesGuard, and stays untouched. See
# infra/hermes-guard-archive-12-2026/ for where the removed code landed.
#
# 1.3.0 (2026-12-05) — botworld decommission: removed the "minecraft" corpus entry from CORPORA
# (the Firmament bot-sandbox instance and its bot fleet were stopped, archived, and the sandbox
# server itself deleted) and dropped "minecraft" from the four docstrings listing available
# corpora. Corpora now: podcasts/personal-kb/ops.
#
# 1.2.0 (2026-09-09) — direct request: the fleet-docs corpus is retired, and this
# server no longer exposes it. That corpus was sourced entirely from this repo's
# own documentation (hermes-rag-ingest-docs.py's --repo defaulted to
# ~/HermesAgentV5), so retiring it and retiring that ingester are the same
# change; the ingester and its systemd unit/timer are deleted, not just
# disabled. Tool descriptions here now name the corpora that actually exist
# (podcasts/personal-kb/ops/minecraft -- `minecraft` was already in CORPORA but
# had never been added to these strings). The 946 already-indexed fleet-docs
# chunks are purged from vectors.db separately; a corpus removed from CORPORA
# but left in the table would still be reachable by a corpus=None search.
#
# 1.1.0 (2026-09-04) — direct request: "the mcp should have a 'rag reindex
# progress' as well." rag_reindex's original shape (this same version's
# 1.0.0, never released to a client before this fix) ran the ingest script
# synchronously and blocked the whole tool call until it finished or a
# 1-hour timeout -- fine for fleet-docs/ops (seconds), a real problem for
# podcasts, which took tens of minutes for a real backfill this same
# session, well past what most MCP clients let a single tool call block
# for. Rebuilt as fire-and-forget: rag_reindex launches the ingest script
# detached (start_new_session=True, redirected to a log file, a wrapping
# shell writes the real exit code to a sidecar file once it's done) and
# returns immediately; the new rag_reindex_progress tool reads that state
# back from disk. Deliberately NOT tracked in this process's own memory --
# an MCP server here is spawned fresh per client SSH session, so an
# in-memory job dict would be invisible the moment that session ends, or
# to a second session (this project's own portability requirement: check
# progress from a different client machine than the one that started the
# reindex, and it still has to work). Job state lives under
# ~/.hermes/state/rag-reindex/{corpus}.{json,log,exit} instead, one set
# per corpus -- keyed by corpus name rather than a job-id queue, since only
# one reindex per corpus is ever meaningful to track at a time.
# rag_reindex now refuses to start a second run for a corpus already in
# progress (checked via the launched process's own PID liveness) rather
# than launching a duplicate.
#
# 1.0.0 (2026-09-04) — direct request: expose this fleet's RAG index (all
# four corpora — podcasts, fleet-docs, personal-kb, ops) as an MCP server,
# portable across at least two client machines. Portability constraint
# solved the same way every other remote operation in this project already
# does it, rather than inventing something new: SSH stdio. Any client
# machine with an SSH key already configured for this host (this project's
# existing pattern — see ~/.ssh/config entries used all session) runs this
# exact command as its MCP server process; there is no new network-facing
# port, no new bearer token to provision or rotate, no separate auth story
# to build. The client-side config is just:
#
#   {"mcpServers": {"hermes-rag": {"command": "ssh",
#     "args": ["<host-alias>", "/opt/hermes/venvs/rag/bin/python3",
#               "/home/pmoney/HermesAgentV5/tools/hermes-rag-mcp.py"]}}}
#
# Read-only search (rag_search), corpus discovery (rag_list_corpora), and a
# controlled reindex trigger (rag_reindex) — the last one runs one of the
# four existing, already-audited hermes-rag-ingest-*.py scripts as a
# subprocess (the same ones the daily timers run), never a direct write to
# the vector store. There is deliberately no tool that inserts arbitrary
# chunks.
#
# Injection screening (both layers described above in older changelog entries) was removed
# 2026-12-06, direct operator instruction -- see the 1.4.0 entry above. Every piece of text this
# server hands back to a caller still goes through rag.sanitize_llm_input() (a separate,
# pre-existing utility in hermes_rag_common.py, not part of HermesGuard), just with no
# screening/blocking on top of it any more.
"""
hermes-rag-mcp.py — MCP server exposing this fleet's RAG index over stdio.
See the version header above for the full design rationale (portability
and tool scope).

Usage (run directly, e.g. for local testing):
    /opt/hermes/venvs/rag/bin/python3 hermes-rag-mcp.py

Usage (the real path — from any client machine with SSH access to this
host already configured, as an MCP client's server command):
    ssh <host-alias> /opt/hermes/venvs/rag/bin/python3 \\
        /home/pmoney/HermesAgentV5/tools/hermes-rag-mcp.py
"""
import datetime
import json
import os
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Embed/rerank moved to HomeD13 (2026-12-08); this server runs unit-less over SSH stdio with
# no environment, so set the post-move URLs before hermes_rag_common binds them at import
# (1.4.1). setdefault: an explicit HERMES_RAG_EMBED_URL/RERANK_URL from the invoking client
# still takes precedence.
os.environ.setdefault("HERMES_RAG_EMBED_URL", "http://10.129.1.14:8111/v1/embeddings")
os.environ.setdefault("HERMES_RAG_RERANK_URL", "http://10.129.1.14:8112/rerank")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_rag_common as rag  # noqa: E402

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
VAULT_SCRIPT = REPO_DIR / "tools" / "vault-get-secret.sh"

CORPORA = {
    "podcasts": {
        "description": ("Security Now, Intelligent Machines, This Week in Tech, Tech Brew "
                         "Ride Home, and Dan Carlin's shows -- transcripts and story-link citations."),
        "script": "hermes-rag-ingest-podcasts.py",
    },
    "personal-kb": {
        "description": ("Personal notes/reference material under RAGDocs -- markdown, text, "
                         "PDF, DOCX, EPUB."),
        "script": "hermes-rag-ingest-kb.py",
    },
    "ops": {
        "description": "Fleet node-health / operations records.",
        "script": "hermes-rag-ingest-ops.py",
    },
}

# ---- Reindex job tracking ---------------------------------------------
# Plain per-corpus files under ~/.hermes/state/, matching this project's own
# established convention for small operational state (hermes-podcast-sync.py's
# missing-since.json, hermes_injection_guard.py's own DB under the same
# parent) rather than a new table in the shared vectors.db -- job tracking
# isn't RAG content, a distinct concern from what that database holds.
#
# One state/log/exit file set per corpus (not a job-id queue): only one
# reindex per corpus is ever meaningful to track at a time, and keeping it
# keyed by corpus name is what makes rag_reindex_progress's corpus=None
# "report on all four" shape trivial.
#
# The exit file is the definitive "finished" signal, written by a wrapping
# shell command AFTER the real ingest script exits -- not read from a
# Popen object's own .poll()/.wait(), which only works from the same
# process that spawned it. rag_reindex_progress can run in a completely
# different MCP server process (a fresh SSH session, even from a different
# client machine) than the one that started the job, so the launched
# process must be independently checkable from disk alone. start_new_session
# =True (setsid) on the launch is what makes the job survive this server
# process exiting when that SSH session ends -- without it, the child would
# get SIGHUP the moment the parent's session leader goes away.
STATE_DIR = Path.home() / ".hermes" / "state" / "rag-reindex"
REINDEX_LOG_TAIL_CHARS = 4000


def _reindex_paths(corpus: str) -> dict[str, Path]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return {
        "state": STATE_DIR / f"{corpus}.json",
        "log": STATE_DIR / f"{corpus}.log",
        "exit": STATE_DIR / f"{corpus}.exit",
    }


def _read_reindex_state(corpus: str) -> dict | None:
    path = _reindex_paths(corpus)["state"]
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Exists, just not signalable -- shouldn't happen for our own child,
        # but "exists" is the honest answer if it ever does.
        return True


# ---- MCP server -------------------------------------------------------

mcp = MCPServer(
    name="hermes-rag",
    version="1.1.0",
    instructions=(
        "Search and reindex this fleet's RAG corpora (podcasts, personal-kb, ops). "
        "Search is read-only. Reindex re-runs the existing, already-scheduled ingest pipeline "
        "for one corpus in the background and returns immediately -- it does not accept "
        "arbitrary writes to the index, and does not block waiting for the run to finish; call "
        "rag_reindex_progress to check on it."
    ),
)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def rag_search(query: str, corpus: str | None = None, top_k: int = 5) -> dict:
    """Search the RAG index (cosine similarity + cross-encoder rerank). `corpus`: one of
    podcasts/personal-kb/ops, or omit to search across all of them. `top_k`: 1-20,
    default 5."""
    if corpus is not None and corpus not in CORPORA:
        raise ValueError(f"unknown corpus {corpus!r} -- valid: {', '.join(CORPORA)}")
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")

    candidates = rag.search(query, corpus=corpus, top_k=top_k)

    results = [
        {
            "corpus": c["corpus"],
            "citation": rag.sanitize_llm_input(c["citation"]),
            "text": rag.sanitize_llm_input(c["text"]),
        }
        for c in candidates
    ]

    return {
        "query": query,
        "results": results,
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def rag_list_corpora() -> dict:
    """List the RAG corpora available to rag_search/rag_reindex, with a one-line description
    of what each one covers."""
    return {name: info["description"] for name, info in CORPORA.items()}


@mcp.tool(annotations=ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False,
))
def rag_reindex(corpus: str, dry_run: bool = False) -> dict:
    """Start a catch-up reindex for one corpus in the background by running its existing ingest
    script -- the same script its own daily timer already runs, never a direct write to the
    vector store. `corpus`: one of podcasts/personal-kb/ops. `dry_run`: report what
    would change without embedding anything.

    Returns immediately -- this does NOT wait for the run to finish. Podcasts especially can take
    tens of minutes for a large catch-up, well past what most MCP clients allow a single tool call
    to block for. Call rag_reindex_progress with the same corpus to check on it. Refuses to start
    a second run for a corpus that already has one in progress (returns status="already_running"
    instead) -- check progress rather than retrying. The launched process is fully detached (a new
    session, not a child of this server process), so it keeps running to completion even if this
    MCP session ends; a later call to rag_reindex_progress, from this session or a different one on
    a different client machine, can still see how it finished. destructive_hint is set because a
    reindex can prune chunks for a source file deleted since the last run, not because it can lose
    a document that's still there."""
    if corpus not in CORPORA:
        raise ValueError(f"unknown corpus {corpus!r} -- valid: {', '.join(CORPORA)}")

    paths = _reindex_paths(corpus)
    existing = _read_reindex_state(corpus)
    if existing and not paths["exit"].exists() and _pid_alive(existing.get("pid", -1)):
        return {
            "corpus": corpus,
            "status": "already_running",
            "started_at": existing.get("started_at"),
            "message": "a reindex for this corpus is already running -- call rag_reindex_progress "
                       "instead of starting another",
        }

    # A fresh run: clear the previous run's exit/log so progress-checking
    # can't mistake a stale prior completion for this new run's result.
    paths["exit"].unlink(missing_ok=True)
    paths["log"].unlink(missing_ok=True)

    script = REPO_DIR / "tools" / CORPORA[corpus]["script"]
    inner_args = [sys.executable, str(script)]
    if dry_run:
        inner_args.append("--dry-run")
    # Sequential in one shell: run the ingester, redirect its combined
    # output to the log file, THEN write its real exit code -- the exit
    # file only appears once the ingester has actually finished, which is
    # exactly the signal rag_reindex_progress relies on.
    inner_cmd = (
        f"{shlex.join(inner_args)} > {shlex.quote(str(paths['log']))} 2>&1; "
        f"echo $? > {shlex.quote(str(paths['exit']))}"
    )
    proc = subprocess.Popen(
        ["/bin/bash", "-c", inner_cmd],
        start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    paths["state"].write_text(json.dumps({
        "corpus": corpus, "dry_run": dry_run, "pid": proc.pid, "started_at": started_at,
    }))

    return {"corpus": corpus, "status": "started", "started_at": started_at, "pid": proc.pid}


def _one_corpus_progress(corpus: str) -> dict:
    paths = _reindex_paths(corpus)
    state = _read_reindex_state(corpus)
    if state is None:
        return {"corpus": corpus, "status": "never_run"}

    result = {
        "corpus": corpus,
        "dry_run": state.get("dry_run", False),
        "started_at": state.get("started_at"),
    }

    if paths["exit"].exists():
        try:
            exit_code = int(paths["exit"].read_text().strip())
        except (ValueError, OSError):
            exit_code = None
        result["status"] = "done" if exit_code == 0 else "failed"
        result["exit_code"] = exit_code
    elif _pid_alive(state.get("pid", -1)):
        result["status"] = "running"
    else:
        # The process is gone but never wrote a normal exit -- killed
        # outright (OOM, a manual kill, a host reboot mid-run), not a
        # state this tool can distinguish further from disk alone.
        result["status"] = "unknown"

    if paths["log"].exists():
        try:
            log_text = paths["log"].read_text(encoding="utf-8", errors="replace")
        except OSError:
            log_text = ""
        if log_text:
            tail = log_text[-REINDEX_LOG_TAIL_CHARS:]
            result["output_tail"] = rag.sanitize_llm_input(tail)

    return result


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def rag_reindex_progress(corpus: str | None = None) -> dict:
    """Check on a reindex started by rag_reindex. `corpus`: one of podcasts/personal-kb/
    ops, or omit to report on all of them at once. `status` is one of: never_run (no
    reindex has ever been started for this corpus through this tool), running, done, failed (the
    script ran and exited non-zero), or unknown (the process is gone but never wrote a normal
    exit code -- killed outright, e.g. an OOM or a host reboot mid-run). Includes up to the last
    ~4000 characters of the run's captured output when available."""
    if corpus is not None:
        if corpus not in CORPORA:
            raise ValueError(f"unknown corpus {corpus!r} -- valid: {', '.join(CORPORA)}")
        return _one_corpus_progress(corpus)
    return {name: _one_corpus_progress(name) for name in CORPORA}


if __name__ == "__main__":
    mcp.run()
