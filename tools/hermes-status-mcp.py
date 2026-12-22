#!/usr/bin/env python3
# Version: 1.0.3
#
# 1.0.3 (2026-12-22) -- the dispatch role relocated from homed13 to Spark0 (CLAUDE.md's own entry
# for this date); this file's ROUTER_URL default was the only literal left pointing at the old
# homed13 address (10.129.1.16:8080) -- fixed to 10.129.1.14:8080, comment above it corrected to
# match. The two EMBED_INFO rows below are untouched -- they're unrelated embed backends that
# genuinely still live on homed13 (8092/8094), not dispatch, and weren't part of this move.
#
# 1.0.2 (2026-12-16) — found live reviewing this file for the same-day RAG/memory embed split
# (infra/hermes-rag's 1.8.0 README entry): EMBED_INFO was a single hardcoded row, written before
# that split existed, so status_model_report() would have under-reported this fleet's embed
# topology from its very first commit -- only the 8B/CPU memory.service backend at 8092, no
# mention of the new 0.6B/GPU RAG backend at 8094. Both are now real, independent, differently-
# sized backends serving different consumers; EMBED_INFO becomes a tuple of rows.
#
# 1.0.1 (2026-12-16) — found live the same day as 1.0.0, during the first stdio test: the
# server answered nothing and exited 0. Root cause, bisected against hermes-rag-mcp.py under
# the identical harness: importing hermes-canary-report.py runs get_known_infra_ips() at
# module level (its line 73, IGNORED_SRCS), which SSHes to homed13 via subprocess with
# INHERITED stdin. The child ssh consumed/drained this server's own JSON-RPC stdin pipe, so
# mcp.run()'s first read saw EOF and the server exited silently the moment any client sent
# its initialize request. hermes-status.py never noticed because it runs as a Buzz task
# worker with no client on stdin. Fix: while importing canary-report (and fleet-health, same
# class of risk via its own run() helper), hold fd 0 open privately and point fd 0 at
# os.devnull, so any import-time subprocess sees EOF on stdin instead of the protocol pipe;
# restore fd 0 before mcp.run() starts. Import-time-only guard — the tool functions call
# these same helpers at request time, when stdio_server() has already diverted fd 0 itself.
#
# 1.0.0 (2026-12-16) — direct operator request, from the Matrix-side MCP evaluation session
# (2026-12-15/16): expose the fleet's existing status/health functions as an MCP server, so a
# Matrix chat session can ask "how's the fleet" / "generator status" / "which models are up"
# without going through the Buzz task pipeline. Same transport and invocation shape as
# tools/hermes-rag-mcp.py (SSH stdio, no new network port, no new bearer token; client-side
# config is just:
#
#   {"mcpServers": {"hermes-status": {"command": "ssh",
#     "args": ["<host-alias>", "/opt/hermes/venvs/rag/bin/python3",
#               "/home/pmoney/HermesAgentV5/tools/hermes-status-mcp.py"]}}}
#
# Build constraint from the evaluation: wrap the STABLE primitives, not the alias table.
# Concretely, four read-only tools:
#
#   status_fleet_health  — direct in-process call to hermes-fleet-health.py's build_report()/
#                          render_text() (exactly what hermes-status.py's own fleethealth source
#                          does; --format json/--no-email CLI shape verified live). NOT the
#                          dispatcher's standing 60s health monitor -- that already watches the
#                          fleet on its own schedule; this is the on-demand full report.
#   status_source        — run one named source out of hermes-status.py's STATUS_SOURCES
#                          inventory (pfsense/generac/moenflo/wyze/gameservers/vivint), reusing
#                          that file's own run_source() logic shape: the same read-only command
#                          each skill's SKILL.md documents, with the same per-source timeout.
#                          This deliberately does NOT import hermes-status.py itself: its module
#                          level imports hermes-canary-report and hermes-fleet-health and binds
#                          Buzz/memory env at import time, and dragging all of that in to reuse
#                          one function is worse than restating ~10 lines.
#   status_model_report  — the dispatcher's /v1/models (hermes-status.py's modelreport source,
#                          1.7.0 shape: per-role self-description + the fixed embed endpoint).
#   status_canary        — hermes-canary-report.py's pull_logs/group_by_src/build_summary_text/
#                          build_botnet_section, 24h fixed lookback, no LLM pass (hermes-status
#                          .py's canary source verbatim in spirit).
#
# Deliberately excluded, per the evaluation: botnet-intel lookup (needs an IP argument and is
# really a threat-intel action, not a status check), and anything alias-table-bound.
#
# All tools are read-only: annotations readOnlyHint=True on every one, same as hermes-rag-mcp
# .py's read-only tools. The only externally visible effect of any call is the load the wrapped
# command itself imposes (e.g. generac's headless-browser OAuth login).
"""
hermes-status-mcp.py — MCP server exposing this fleet's status/health checks over stdio.
See the version header above for the full design rationale (tool scope, what's excluded).

Usage (run directly, e.g. for local testing):
    /opt/hermes/venvs/rag/bin/python3 hermes-status-mcp.py

Usage (the real path — from any client machine with SSH access to this
host already configured, as an MCP client's server command):
    ssh <host-alias> /opt/hermes/venvs/rag/bin/python3 \\
        /home/pmoney/HermesAgentV5/tools/hermes-status-mcp.py
"""
import importlib.util
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_DIR / "tools"

# dispatcher runs on Spark0 (relocated from homed13, 2026-12-22); hermes-status.py itself still
# defaults ROUTER_URL to loopback because it runs on the Spark with an env override -- here we
# have no env, so name the live endpoint the way hermes-retrieve.service's unit does.
ROUTER_URL = os.environ.get("ROUTER_URL", "http://10.129.1.14:8080").rstrip("/")
SPARK_IP = os.environ.get("SPARK_LAN_IP", "10.129.1.15")

# Fixed embed rows, same shape hermes-status.py's own EMBED_INFO carries (its 1.3.0/1.4.0
# changelog: embed is a standalone service, never a routed role) -- as of 2026-12-16 this is
# TWO independent backends, not one: memory.service's 8B/CPU at 8092 (unchanged since the
# 2026-12-08 move to HomeD13) and RAG's own 0.6B/GPU split at 8094 (infra/hermes-rag README
# 1.8.0). hermes-status.py itself still only carries the single pre-split row -- a known,
# flagged, not-fixed-here gap (out of scope: a separate, already-committed, currently-running
# file this change doesn't otherwise touch).
EMBED_INFO = (
    ("Qwen3-Embedding-8B-Q8_0", "10.129.1.16:8092", "http://10.129.1.16:8092/v1/embeddings", "memory.service only"),
    ("Qwen3-Embedding-0.6B-Q8_0", "10.129.1.16:8094", "http://10.129.1.16:8094/v1/embeddings", "RAG query-time only"),
)


def _import_hyphenated(filename: str, modname: str):
    """Import a tools/ script whose filename contains a hyphen (not importable by name).
    Same need hermes-status.py has for hermes-fleet-health/hermes-canary-report; importlib.
    util is used directly here rather than importing hermes-status.py for the reasons in the
    version header."""
    path = TOOLS_DIR / filename
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_fleet_health = None
_canary_report = None


def _import_tools_with_guarded_stdin() -> None:
    """Import hermes-fleet-health.py and hermes-canary-report.py with fd 0 pointed at
    devnull (1.0.1). Both run subprocesses at import time (canary-report's module-level
    get_known_infra_ips() SSHes to homed13; fleet-health's helpers may do the same from
    other import paths), and a child with inherited stdin consumes this server's own
    JSON-RPC pipe — the silent-exit-at-first-request failure bisected on 2026-12-16.
    The real fd is restored before mcp.run() reads anything."""
    global _fleet_health, _canary_report
    devnull_fd = os.open(os.devnull, os.O_RDONLY)
    saved_fd0 = os.dup(0)
    os.dup2(devnull_fd, 0)
    try:
        _fleet_health = _import_hyphenated("hermes-fleet-health.py", "hermes_fleet_health_mod")
        _canary_report = _import_hyphenated("hermes-canary-report.py", "hermes_canary_report_mod")
    finally:
        os.dup2(saved_fd0, 0)
        os.close(saved_fd0)
        os.close(devnull_fd)


_import_tools_with_guarded_stdin()

# ---- MCP server -------------------------------------------------------

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

mcp = MCPServer(
    name="hermes-status",
    version="1.0.2",
    instructions=(
        "On-demand status and health checks for this fleet. All tools are read-only. "
        "status_fleet_health is the full fleet report (all identities). status_source runs one "
        "named external-system check: pfsense/generac/moenflo/wyze/gameservers/vivint -- some "
        "of these do real cloud-API OAuth logins and can take 1-2 minutes; prefer the tool "
        "matching the system you actually mean. status_model_report is the live per-role model "
        "list from the dispatcher. status_canary is honeypot connections over the last 24h."
    ),
)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def status_fleet_health() -> dict:
    """Full fleet health report: every identity (Spark, Amy, HomeD13) with identity, services,
    compute, network, storage, security, tasks and observability sections, plus broker and
    inter-node comms. This is the same report hermes-fleet-health.py emails/sends -- the
    on-demand version, not the dispatcher's standing monitor. May take ~30-60s: it SSHes to
    each identity to gather live state."""
    fleet = _fleet_health.build_report()
    return {"fleet_status": fleet.get("fleet_status"), "report_text": _fleet_health.render_text(fleet)}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def status_source(source: str) -> dict:
    """Run one named external-system status check. `source`: one of pfsense/generac/moenflo/
    wyze/gameservers/vivint. These run the exact read-only command each system's own SKILL.md
    documents. Timeouts are per-source (30-240s) because several do real cloud OAuth logins;
    a slow result is normal, an error result includes the tool's own stderr."""
    SOURCES = {
        "pfsense": ([sys.executable, str(TOOLS_DIR / "hermes-pfsense.py"), "--leases"], 30),
        "generac": (["/opt/hermes/venvs/generac/bin/python3", str(TOOLS_DIR / "hermes-generac.py"), "--detail"], 90),
        "moenflo": (["/opt/hermes/venvs/moen-flo/bin/python3", str(TOOLS_DIR / "hermes-moen-flo.py"), "--detail"], 90),
        "wyze": (["/opt/hermes/venvs/wyze/bin/python3", str(TOOLS_DIR / "hermes-wyze.py"), "list"], 240),
        "gameservers": ([sys.executable, str(TOOLS_DIR / "hermes-game-server-monitor.py"), "--dry-run"], 60),
        "vivint": ([sys.executable, str(TOOLS_DIR / "hermes-vivint.py"), "status"], 150),
    }
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r} -- valid: {', '.join(sorted(SOURCES))}")
    cmd, timeout = SOURCES[source]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"source": source, "ok": False, "error": f"timed out after {timeout}s"}
    except Exception as exc:
        return {"source": source, "ok": False, "error": f"failed to start: {exc}"}
    output = result.stdout.strip()
    if result.returncode != 0 and not output:
        return {"source": source, "ok": False, "error": result.stderr.strip() or f"exit {result.returncode}"}
    return {"source": source, "ok": True, "output": output or "(empty output)"}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def status_model_report() -> dict:
    """Live per-role model report from the dispatcher's /v1/models (each role's own
    self-description), plus the fixed embed endpoint row. Read-only, one HTTP GET."""
    try:
        with urllib.request.urlopen(f"{ROUTER_URL}/v1/models", timeout=10) as resp:
            import json
            resp_data = json.loads(resp.read())
    except Exception as exc:
        return {"ok": False, "error": f"could not reach the dispatcher at {ROUTER_URL}: {exc}"}
    entries = sorted(resp_data.get("data", []), key=lambda e: e.get("id", ""))
    lines = ["Model report (live via the dispatcher; embed rows are fixed, non-routed endpoints):"]
    for entry in entries:
        lines.append(f"  {entry.get('id', '?'):<12} {entry.get('description', '(no description)')}")
    for model, _addr, url, note in EMBED_INFO:
        lines.append(f"  {'embed':<12} {model} -- {url} ({note})")
    return {"ok": True, "report_text": "\n".join(lines)}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def status_canary() -> dict:
    """Honeypot (canary) connection summary for the last 24 hours: per-source grouping, the
    human summary, and the botnet-intel cross-check section. Deterministic output, no LLM
    pass. 'No honeypot connections' is the normal healthy result."""
    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    try:
        events = _canary_report.pull_logs(since)
    except Exception as exc:
        return {"ok": False, "error": f"could not reach the canary sensor: {exc}"}
    if not events:
        return {"ok": True, "summary": f"No honeypot connections detected in the last 24h (since {since.strftime('%Y-%m-%d %H:%M')} UTC)."}
    by_src = _canary_report.group_by_src(events)
    summary = _canary_report.build_summary_text(by_src, since)
    botnet_text, _ = _canary_report.build_botnet_section(by_src)
    return {"ok": True, "summary": summary + ("\n\n" + botnet_text if botnet_text else "")}


if __name__ == "__main__":
    mcp.run()
