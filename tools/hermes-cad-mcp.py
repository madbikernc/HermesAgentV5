#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-24) — cad_kit_create: a kit of parts that fit together (hermes-generate-cad-kit.py),
#   direct operator request. Sent as an ordinary `cad` job whose prompt carries the kit, so the
#   broker and HomeD13's worker are unchanged; cad_result and cad_preview serve it like one part, and
#   cad_result reports the kit's folder. Checked here before it is queued, so a malformed kit fails at
#   once instead of after a trip through the queue.
# 1.0.1 (2026-12-23) — cad_preview's own docstring still named the design-writer backend "coder",
#   the pre-rename name (CLAUDE.md 1.66.0: dispatcher.py's "coder" renamed "polymath" fleet-wide).
#   This string ships straight to every MCP client as part of this server's tool definitions, so a
#   client reading it would have been told to check against a role name the dispatcher now rejects
#   outright. Corrected to "polymath". Found auditing the fleet's MCP servers for stale role names.
# 1.0.0 (2026-12-22, HermesAgentV7 IMPLEMENTATION_PLAN.md §3d) — initial version, direct operator
# request: every OpenCode harness (PMWin11, PMWin11-2, HomeNUC) can ask for a 3D-printable part.
# Same transport as hermes-rag-mcp.py and hermes-status-mcp.py: stdio over SSH to Spark1, so no new
# port, no new service, and the broker token stays on the fleet instead of on three client machines.
"""
hermes-cad-mcp.py — MCP server that submits `cad` jobs to the broker and reports on them.

Usage (any MCP client on a machine that can already SSH to Spark1):
    ssh -T dgx-spark /opt/hermes/venvs/rag/bin/python3 \\
        /home/pmoney/HermesAgentV5/tools/hermes-cad-mcp.py

A job takes minutes, so creating and collecting are separate tools. The job lives in the broker, not
here: it survives this process, and any other session on any machine can collect it by id.
Config: BROKER_URL (default http://10.129.1.15:8100); BROKER_TOKEN overrides the vault lookup.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import hermes_cad_common  # noqa: E402

from mcp.server.mcpserver import Image, MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

BROKER_URL = os.environ.get("BROKER_URL", "http://10.129.1.15:8100").rstrip("/")
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_WAIT = 240
# Failures are raised as ToolError: the SDK replaces any other exception's text with a bare "Error
# executing tool", which would leave the client with no reason to report.
_token = os.environ.get("BROKER_TOKEN", "")

mcp = MCPServer(
    name="hermes-cad",
    version="1.0.0",
    instructions=(
        "Designs functional 3D-printable parts (brackets, mounts, boxes, spacers) as STL files. "
        "Call cad_create once with a full description, then cad_result with the job_id until it is "
        "done or failed. For several parts that must fit together, use cad_kit_create instead. "
        "Not for figures or other organic shapes."
    ),
)


def token():
    """Fetched on first use, so listing tools never waits on the vault. stdin is closed off: a child
    that inherits it eats this server's own protocol stream (hermes-status-mcp.py 1.0.1)."""
    global _token
    if not _token:
        proc = subprocess.run([str(TOOLS / "vault-get-secret.sh"), "broker-token", "password"],
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        if proc.returncode or not proc.stdout.strip():
            raise ToolError(f"could not read broker-token from the vault (exit {proc.returncode})")
        _token = proc.stdout.strip()
    return _token


def broker(path, payload=None):
    req = urllib.request.Request(
        f"{BROKER_URL}{path}", data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise ToolError(f"broker answered HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise ToolError(f"broker unreachable at {BROKER_URL}: {exc.reason}") from None


def cad_job(job_id):
    if not JOB_ID_RE.match(job_id):
        raise ToolError("job_id must be the id cad_create returned")
    job = json.loads(broker(f"/jobs/{job_id}"))
    if job.get("type") != "cad":
        raise ToolError(f"job {job_id} is a {job.get('type')} job, not a CAD part")
    return job


@mcp.tool(annotations=ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False))
def cad_create(description: str) -> dict:
    """Start designing ONE 3D-printable part. Returns a job_id at once; the work takes minutes.

    `description`: what the part is, plus every dimension you know with its unit, and what it fits
    ("wall bracket, 40 x 30 x 30 mm, 4 mm thick, two holes for M4 screws in each leg"). Sizes left
    out are chosen for you and recorded as assumptions. Each call starts a new part, so do not call
    it again to check progress; call cad_result."""
    description = hermes_cad_common.strip_prefix(description)
    if not description:
        raise ToolError("description is empty")
    job = json.loads(broker("/jobs", {"type": "cad", "payload": {"prompt": description}}))
    return {"job_id": job["id"], "status": "queued", "next": "call cad_result with this job_id"}


MAX_KIT_BYTES = 100_000   # the worker passes the prompt as one argument; Linux caps one at 128 KiB


@mcp.tool(annotations=ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False))
def cad_kit_create(kit: dict) -> dict:
    """Start designing a KIT: several 3D-printable parts that must fit together. Returns a job_id at
    once; collect it with cad_result like one part. Takes several minutes per part.

    `kit` is an object:
      {"name": "lamp-kit",
       "parts": [{"id": "base", "recipe": "A 60 mm square base, 10 mm tall, with a 20 by 20 mm socket 6 mm deep in the middle of the top.", "size": [60, 60, 10]},
                 {"id": "post", "recipe": "A 19.6 by 19.6 mm square post, 80 mm tall, standing on z = 0.", "place": [{"translate": [20.2, 20.2, 4]}]}],
       "joints": [{"a": "base", "b": "post", "push": [0, 0, -0.2], "why": "it bottoms out in the socket"}]}
    - Each part: lower-case `id`; a `recipe` (a full single-part description, exact shapes and corner
      coordinates, never angles in words) or `stl`, an existing STL given relative to the 3D-Prints
      share (e.g. "old-kit_20261224-1200/clef.stl"); optional `size` [x, y, z] mm, checked.
    - `place`: one entry per copy, moving the part from where it is built into the assembled object,
      {"translate": [x, y, z], "rotate": [rx, ry, rz]} (rotate first) or {"matrix": 4x4}.
    - `joints`: copy b moved by `push` (a small nudge, about 0.2 mm, toward a) must touch copy a;
      name a copy as "post#2". Every two copies that come near each other must not overlap.
    YOU work out the mating sizes (clearances, peg and socket sizes, positions): the fleet builds each
    part and checks the fit, then sends a misfit part back, but it does not design how parts join.
    List reference parts first; when two clash, the later one is changed."""
    blob = json.dumps(kit, separators=(",", ":"))
    if len(blob) > MAX_KIT_BYTES:
        raise ToolError(f"the kit is {len(blob)} bytes; at most {MAX_KIT_BYTES}")
    if not isinstance(kit, dict) or not kit.get("name") or not isinstance(kit.get("parts"), list) or not kit["parts"]:
        raise ToolError('a kit needs "name" and a non-empty "parts" list (see this tool\'s description)')
    for part in kit["parts"]:
        stl = str(part.get("stl", "")) if isinstance(part, dict) else ""
        if stl.startswith(("/", "\\")) or ".." in stl.replace("\\", "/").split("/") or ":" in stl:
            raise ToolError(f"part {part.get('id')!r}: a ready-made stl is a path inside the 3D-Prints "
                            f"share, relative to it, like \"old-kit_20261224-1200/clef.stl\"")
    job = json.loads(broker("/jobs", {"type": "cad", "payload": {"prompt": hermes_cad_common.KIT_PREFIX + blob}}))
    return {"job_id": job["id"], "status": "queued", "parts": len(kit["parts"]),
            "next": "call cad_result with this job_id; a kit takes several minutes per part"}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False))
def cad_result(job_id: str, wait_seconds: int = 120) -> dict:
    """Get a part's result, waiting up to `wait_seconds` (0-240) for it to finish.

    `status` is queued, running, done or failed. If it is queued or running, call this again. When
    done, tell the user `path` (where the STL is) and `size_mm`, and always pass on `warning` if there
    is one. A finished part is one closed, printable solid; that says nothing about fit or strength.
    For a kit (cad_kit_create), `path` is the kit's folder and `fit` says whether every fit check
    passed; pass on `warning` the same way."""
    deadline = time.monotonic() + max(0, min(wait_seconds, MAX_WAIT))
    while True:
        job = cad_job(job_id)
        if job["state"] in ("done", "dead") or time.monotonic() >= deadline:
            break
        time.sleep(min(3, max(0.1, deadline - time.monotonic())))
    if job["state"] == "dead":
        return {"job_id": job_id, "status": "failed", "error": hermes_cad_common.failure_reason(job.get("error"))}
    if job["state"] == "done":
        name = os.path.basename(job.get("artifact") or "")
        if hermes_cad_common.KIT_VIEW in name:
            return {"job_id": job_id, "status": "done",
                    "note": "A kit: one STL per part in that folder, each printed once per copy it has. "
                            "The assembled view is for looking at, not printing.",
                    **hermes_cad_common.describe_kit(job.get("artifact"))}
        return {"job_id": job_id, "status": "done", "file": name, "sha256": job.get("sha256"),
                **hermes_cad_common.describe(name)}
    result = {"job_id": job_id, "status": job["state"], "attempt": job.get("attempts"),
              "waiting_seconds": round(time.time() - job["created_at"])}
    if job["state"] == "queued" and result["waiting_seconds"] > 300:
        result["note"] = "Queued for over 5 minutes: hermes-cad-worker on HomeD13 may be busy or stopped."
    return result


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
          structured_output=False)
def cad_preview(job_id: str) -> Image:
    """The finished part's preview image (four views). Only for a model that can see images: the
    fleet's polymath role is text-only, and the user already has this picture in FleetOps and on NAS2."""
    if cad_job(job_id)["state"] != "done":
        raise ToolError("the part is not finished; call cad_result first")
    return Image(data=broker(f"/jobs/{job_id}/preview"), format="png")


if __name__ == "__main__":
    mcp.run()
