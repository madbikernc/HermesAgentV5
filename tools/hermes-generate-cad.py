#!/usr/bin/env python3
# Version: 1.3.0
#
# 1.3.0 (2026-12-24) — a kit job may name a .json kit file inside the 3D-Prints share instead of
#   carrying the JSON (`!cadkit kits/lamp.json` in Fleet Tools), and curly quotes are straightened.
# 1.2.0 (2026-12-24) — a prompt starting "KIT " carries a kit, sent by hermes-cad-mcp.py's
#   cad_kit_create, and goes to hermes-generate-cad-kit.py: OpenCode can ask for parts that fit
#   together, through the same broker job type and worker as one part. See kit_job().
# 1.1.0 (2026-12-24) — complex parts. Built from the real failures of the operator's trophy "focus"
#   piece (an open bezel frame holding a {, a pixel grid and a }, joined by thin struts), which died
#   in all four live jobs on 2026-12-24 (broker jobs 971e1f4609bc, f17bf8e36d84, b8b6806f8e78,
#   9fbb02c79859) and only completed once the operator wrote the design out cube by cube:
#   - Every OpenSCAD error that names a line now carries that line and its neighbours. "Syntax error
#     ... line 126" and "Mixing 2D and 3D objects ... line 89" were all the model got before, with no
#     way to see which line that was.
#   - A part in several pieces is described piece by piece: where each loose one is and how far it is
#     from the main body (a real one: grid struts ending 0.5 mm short of the grid). Before, only the
#     count ("22 disconnected shells").
#   - Edges shared by more than two faces (two shapes that only touch along an edge or at a corner)
#     are located the same way: up to four places, with the fix to overlap or separate them. Both
#     tries at a wireframe pencil, one of the trophy kit's parts, failed on a bare count of these.
#   - The OpenSCAD 2026.10.11 snapshot with the Manifold backend (/opt/hermes-cad) replaces Debian's
#     2021.01, whose CGAL backend failed one focus attempt outright ("The given mesh is not closed!
#     Unable to convert to CGAL_Nef_Polyhedron") and is slow on heavy boolean work.
#   - Two prompt rules for flat and lettered parts: build a flat part as one 2D drawing extruded once,
#     and make a letter or symbol (such as a brace) with text(). A third for outlines: the filled
#     shape minus offset(delta = -stroke) of it. The one wireframe pencil that rendered before this
#     rule was a solid silhouette, which no check can catch, since it is a valid solid. The flat-part
#     rule is per thickness: worded as "ONE linear_extrude()", it gave a frame whose 1.8 mm crossbars
#     came out 4 mm thick, their thickness defined in the file and never used. Text that must fit a
#     width is scaled to it with resize(): all three tries at a placard ran "Template Editor" ~57 mm
#     wide, past a 56 mm plate's edge, though the request said 50. The rule is shrink-only, with a
#     width estimate to pick the line: worded as "scale it to that width", it stretched every line,
#     the date included, to 50 mm.
#   - Fonts: the prompt names the installed ones, including Noto Music with the codepoints for
#     clefs, rests, notes, sharp and flat, and a font name that is not installed is refused with that
#     list. OpenSCAD substitutes a missing font without a warning, so nothing else catches it: a
#     plaque asked for "Liberation Sans Bold" that would have come out in another font had OpenSCAD
#     not bundled Liberation. The width estimate is now 0.7 x size per character (0.9 in capitals),
#     measured in the sandbox: "MELODY SLAYERS" at 0.62 came out 45 mm on a 40 mm plaque.
#   - CAD_MAX_ATTEMPTS 3 -> 5: with feedback a fix can act on, more tries are worth their time.
#     CAD_DESIGN_SECONDS (800) stops new attempts in time to stay inside the worker's JOB_TIMEOUT.
#   Tried first and dropped on measurement (fleet_cad_build, 2 live rounds each): the BOSL2 library in
#   the prompt (lost 2 of the base 8 that plain OpenSCAD always gets; no gain on the hard tier) and a
#   separate plan call checked against the STL (no change either way).
# 1.0.2 (2026-12-23) — CAD_MODEL's default was still "coder", the pre-rename name for this backend
#   (CLAUDE.md 1.66.0/1.66.1: dispatcher.py's GLM_ALIASES removed outright, "coder" renamed
#   "polymath" everywhere else). Never actually hit live traffic — this feature is still gated off
#   by CAD_ENABLED and the worker was never deployed (infra/hermes-cad/README.md's own "not
#   deployed" status) — but every design/fix call would have gotten a clean 400 the moment it was.
#   Found auditing MCP servers for stale role names; default corrected to "polymath", comments too.
# 1.0.1 (2026-12-22) — the preview render reliably segfaulted inside the sandbox on HomeD13 (real
#   NVIDIA GPU, glvnd finds its EGL/GBM vendor library under the read-only /usr bind but the
#   sandboxed /dev has no /dev/dri for it to probe): sandbox() now blanks
#   __EGL_VENDOR_LIBRARY_FILENAMES so Xvfb's GLX falls back to Mesa's software path instead. Found
#   running infra/hermes-cad/tests/test_cad.py live for the first time, per MACHINIST_RUNBOOK.md §4.
# 1.0.0 (2026-12-22, HermesAgentV7 IMPLEMENTATION_PLAN.md §3d) — initial version.
#
# hermes-generate-cad — HomeD13's generation script for `cad` broker jobs, run by
# hermes-render-worker.py with JOB_TYPE=cad under the same contract as hermes-generate-image.sh and
# hermes-generate-mesh.py: the artifact path is the final stdout line, a non-zero exit is a real
# failure, and no file means no success.
#
# A description becomes a dimensioned, printable STL:
#   1. `polymath` writes one self-contained OpenSCAD file
#   2. OpenSCAD renders it, sandboxed (below); any warning is a failure (--hardwarnings), because
#      OpenSCAD otherwise "succeeds" on an undefined variable and quietly drops the geometry. An error
#      that names a line goes back with that line quoted
#   3. hermes-mesh-verify.py — the same independent check every mesh STL has to pass
#   4. a failure in 2-3 goes back to `polymath` with the real error, up to CAD_MAX_ATTEMPTS; a part in
#      several pieces goes back with each loose piece's position and its gap to the main body
#   5. OpenSCAD renders a four-view preview of the *verified STL*, not of the source
#   6. `observer` compares that preview with the request — once per job, last, because waking it on
#      Spark0 can displace Author. Advisory: it never fails a job, and it is reported in the
#      filename. Its accuracy on CAD previews is unmeasured, so it does not get a veto.
#   7. the STL goes to NAS2 (CAD_OUTPUT_DIR), its .scad, preview and report to Source/ beside it.
#      Required and hash-verified, same as mesh: that folder is where a human gets the file
#
# The filename says what the file is: <what>_<X>x<Y>x<Z>mm_<time>[_review-fail|_unreviewed].stl
#
# SANDBOX. The .scad is model-written from chat text, so it is untrusted input to a C++ program,
# and OpenSCAD can read files (import/include/use/surface). It runs under bubblewrap with no
# network, no environment (this process holds BROKER_TOKEN), its own PID namespace, a read-only
# /usr and /opt/hermes-cad (OpenSCAD), nothing of /home, and one writable directory; prlimit caps memory, CPU and file size. The
# file-reading statements are also refused up front, since a part must be self-contained.
# There is no unsandboxed fallback: without bwrap this script exits 2.
#
# Config (environment):
#   ROUTER_URL          default http://10.129.1.14:8080 — Conductor's dispatcher, Spark0
#   CAD_OUTPUT_DIR      required — NAS2 Hermes/3D-Prints as mounted here
#   CAD_OUTPUT_MOUNT    if set, must be a live mount point — otherwise a dropped NFS mount would
#                       leave STLs on the local disk under a path that looks like NAS2
#   CAD_WORK_DIR        default ~/hermes-cad-out
#   CAD_MODEL           default polymath
#   CAD_MAX_ATTEMPTS    default 5 — `polymath` calls per job
#   CAD_DESIGN_SECONDS  default 800 — no new attempt starts after this; with the last attempt, the
#                       preview and the review, a job stays inside the worker's JOB_TIMEOUT (1500)
#   CAD_RENDER_TIMEOUT  default 120 (seconds, per OpenSCAD run)
#   CAD_REVIEW          default 1 — 0 skips the observer call
#   CAD_HOME            default /opt/hermes-cad — bound read-only into the sandbox
#   CAD_OPENSCAD        default $CAD_HOME/openscad-2026.10.11/usr/bin/openscad
# Usage: hermes-generate-cad.py --prompt "<part>"
# Exit: 0 STL written, 2 bad usage/config, 5 no viable part, 7 model unreachable,
#       8 NAS2 copy failed, 1 anything else.
# Requires: /opt/hermes-cad (README §1), bubblewrap, xvfb, xauth, python3-numpy (infra/hermes-cad/README.md).

import argparse
import base64
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_cad_common  # noqa: E402

TOOLS = Path(__file__).resolve().parent
ROUTER_URL = os.environ.get("ROUTER_URL", "http://10.129.1.14:8080").rstrip("/")
CAD_OUTPUT_DIR = os.environ.get("CAD_OUTPUT_DIR", "")
CAD_OUTPUT_MOUNT = os.environ.get("CAD_OUTPUT_MOUNT", "")
CAD_WORK_DIR = Path(os.environ.get("CAD_WORK_DIR", str(Path.home() / "hermes-cad-out")))
CAD_MODEL = os.environ.get("CAD_MODEL", "polymath")
CAD_MAX_ATTEMPTS = int(os.environ.get("CAD_MAX_ATTEMPTS", "5"))
CAD_DESIGN_SECONDS = int(os.environ.get("CAD_DESIGN_SECONDS", "800"))
CAD_RENDER_TIMEOUT = int(os.environ.get("CAD_RENDER_TIMEOUT", "120"))
CAD_REVIEW = os.environ.get("CAD_REVIEW", "1") == "1"
CAD_HOME = os.environ.get("CAD_HOME", "/opt/hermes-cad")
OPENSCAD = os.environ.get("CAD_OPENSCAD", f"{CAD_HOME}/openscad-2026.10.11/usr/bin/openscad")
# The dispatcher allows a polymath call 8s, then retries it once at 120s; wait out both.
MODEL_TIMEOUT = 150
# Observer is on-demand: up to ~150s to wake, then the call itself.
REVIEW_TIMEOUT = 280
# Sized to finish inside that 120s budget. A part needing more than this is the wrong shape of job.
MAX_TOKENS = 4000
MEMORY_LIMIT = 8 * 1024 ** 3
FILE_LIMIT = 256 * 1024 ** 2
VERIFY = TOOLS / "hermes-mesh-verify.py"
# Offered to the model by name (infra/hermes-cad/README.md §1 installs them). OpenSCAD's own builds
# carry Liberation whatever the host has.
TEXT_FONTS = ("Liberation Sans", "Liberation Serif", "Liberation Mono", "Noto Sans", "Noto Serif",
              "DejaVu Sans", "Noto Music", "FreeSerif", "FreeSans")
BUNDLED_FONTS = {"liberation sans", "liberation serif", "liberation mono"}
FONT_RE = re.compile(r'\b\w*font\w*\s*=\s*"([^"]*)"', re.IGNORECASE)
_installed_fonts = None

SYSTEM_PROMPT = """You write OpenSCAD for functional, 3D-printable parts.

Rules:
- Units are millimetres. Convert inches (1 in = 25.4 mm).
- Use every dimension the request gives exactly. Where it leaves one out, choose a sensible value
  and mark that line with a comment starting "// ASSUMED:".
- Put every dimension in a named variable at the top of the file.
- Produce ONE connected solid. Parts must overlap where they join (by at least 0.01 mm), never just
  touch at a face, edge or point.
- Extend every cutting shape at least 1 mm past the surface it cuts, so no zero-thickness skin is
  left behind.
- Sit the part on z = 0 in the orientation it should print, with no wall thinner than 1.2 mm unless
  the request says so.
- Circle diameters are finished sizes. Use $fn = 64 for curves unless the part needs otherwise.
- A flat part (a frame, plate, stencil or badge) is easiest as ONE 2D drawing per thickness, the
  union of every shape and connector at that thickness, passed to ONE linear_extrude(). A feature of
  a different thickness (a thinner bar, a raised rim) gets its own drawing and extrude, unioned with
  the first; give each extrude the thickness the request names for it. Never put a 2D shape next to
  a 3D one: extrude it first.
- An outline, wireframe or open shape is hollow: draw the filled shape, subtract
  offset(delta = -stroke) of it, then add back any inner struts. A filled shape is not an outline.
- For a letter, number or symbol, such as a { or }, use text() rather than drawing it, with
  halign = "center", valign = "center". Raised or engraved wording also uses text(). A line of text
  is about 0.7 x size x its number of characters wide in a bold font, 0.9 in capitals. Only a line
  that would come out wider than the room it has is shrunk to fit, with resize([width, 0],
  auto = true) around its 2D text(); every other line keeps the size it was given. Never enlarge a
  line.
- Fonts (use these exact names; any other is refused): """ + ", ".join(f'"{f}"' for f in TEXT_FONTS) + """.
  Add ":style=Bold", ":style=Italic" or ":style=Bold Italic" for those; "Liberation Sans:style=Bold"
  suits raised lettering. Music symbols use font = "Noto Music": treble clef "\\U01D11E", bass clef
  "\\U01D122", quarter rest "\\U01D13D", eighth rest "\\U01D13E", quarter note "\\u2669", eighth note
  "\\u266A", beamed eighth notes "\\u266B", flat "\\u266D", sharp "\\u266F". A treble clef comes out
  about 2.4 x size tall and 0.85 x size wide; the other symbols 0.6 to 1.1 x size tall.
- The file must be self-contained: no include, use, import or surface.
- OpenSCAD 2026 with the Manifold backend. Any warning is treated as an error.

Reply with exactly one ```openscad code block and nothing else."""

REVIEW_PROMPT = """You check a CAD part against the request it was made for. The image shows ONE part \
four times: the top row from above (two opposite corners), the bottom row from below (the other two \
corners). It is a plain preview: ignore colour, shading and background.

Judge only what is visible: is this the kind of part asked for, and are the requested features \
(holes, slots, ribs, walls, openings) present, in the right number and in sensible places? Do not \
judge exact sizes; those are measured separately. Answer with a single leading word, PASS or FAIL, \
then one short sentence giving the reason."""

FILE_READ_RE = re.compile(r"\b(?:include|use)\s*<|\b(?:import|surface)\s*\(")
STOPWORDS = {"a", "an", "and", "be", "can", "could", "create", "design", "file", "for", "generate",
             "i", "in", "is", "it", "make", "me", "model", "my", "need", "of", "on", "part", "please",
             "print", "printable", "printed", "stl", "that", "the", "to", "want", "with", "you", "3d",
             "openscad", "cad", "some", "build", "mm", "cm", "inch", "inches"}


class Failure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class BadPart(Exception):
    """The model's part is wrong in a way worth telling the model about."""


def log(msg):
    print(f"[generate-cad] {msg}", file=sys.stderr, flush=True)


def chat(model, messages, max_tokens, timeout):
    req = urllib.request.Request(
        f"{ROUTER_URL}/v1/chat/completions", method="POST",
        data=json.dumps({"model": model, "messages": messages, "max_tokens": max_tokens,
                         "temperature": 0.2}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        choice = json.loads(resp.read())["choices"][0]
    return (choice["message"].get("content") or ""), choice.get("finish_reason")


# ---- OpenSCAD ---------------------------------------------------------------------------------

def sandbox(workdir, argv, timeout):
    """Runs argv with `workdir` as the only writable path. See SANDBOX in the header."""
    cmd = ["prlimit", f"--as={MEMORY_LIMIT}", f"--fsize={FILE_LIMIT}", f"--cpu={timeout}",
           "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
           "--clearenv", "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", "/tmp",
           # The sandboxed /dev has no /dev/dri: on a host with an NVIDIA GPU, glvnd still finds its
           # EGL/GBM vendor library under the read-only /usr bind and segfaults probing a render node
           # that isn't there, taking Xvfb (and the preview render) down with it. Blanking the vendor
           # list forces Mesa's own software GLX path, which needs no device at all.
           "--setenv", "__EGL_VENDOR_LIBRARY_FILENAMES", "",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--ro-bind-try", "/etc/fonts", "/etc/fonts",
           "--ro-bind-try", "/etc/alternatives", "/etc/alternatives",
           "--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache",
           "--ro-bind-try", CAD_HOME, CAD_HOME,
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--bind", str(workdir), "/work", "--chdir", "/work", *argv]
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def strip_comments(scad):
    return re.sub(r"//[^\n]*|/\*.*?\*/", " ", scad, flags=re.DOTALL)


def extract_scad(reply):
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.DOTALL)
    blocks = re.findall(r"```[A-Za-z]*[ \t]*\r?\n(.*?)```", reply, flags=re.DOTALL)
    if not blocks:
        raise BadPart("The reply had no complete ```openscad code block.")
    return max(blocks, key=len).strip() + "\n"


def installed_fonts():
    """Font families fontconfig knows, lower-cased; empty (no check) if fc-list is unavailable."""
    global _installed_fonts
    if _installed_fonts is None:
        try:
            out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True,
                                 timeout=30).stdout
            _installed_fonts = {f.strip().lower() for line in out.splitlines()
                                for f in line.split(",") if f.strip()} | BUNDLED_FONTS
        except (OSError, subprocess.TimeoutExpired):
            _installed_fonts = set()
    return _installed_fonts


def unknown_fonts(scad):
    # OpenSCAD silently substitutes a font it cannot find, with no warning to catch.
    have = installed_fonts()
    if not have:
        return []
    names = {m.split(":")[0].strip() for m in FONT_RE.findall(strip_comments(scad))}
    return sorted(n for n in names if n and n.lower() not in have)


def render(scad, workdir):
    if FILE_READ_RE.search(strip_comments(scad)):
        raise BadPart("include, use, import and surface are not allowed; the file must be self-contained.")
    missing = unknown_fonts(scad)
    if missing:
        offer = [f for f in TEXT_FONTS if f.lower() in installed_fonts()]
        raise BadPart(f"Font {', '.join(repr(n) for n in missing)} is not installed here, so OpenSCAD "
                      f"would quietly use a different one. Use one of: {', '.join(offer)}.")
    (workdir / "part.scad").write_text(scad, encoding="utf-8")
    stl = workdir / "part.stl"
    stl.unlink(missing_ok=True)
    try:
        proc = sandbox(workdir, [OPENSCAD, "--hardwarnings", "--backend", "manifold",
                                 "--export-format", "binstl", "-o", "part.stl", "part.scad"],
                       CAD_RENDER_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise BadPart(f"OpenSCAD did not finish within {CAD_RENDER_TIMEOUT}s. Lower $fn and avoid "
                      "minkowski() on curved shapes.")
    # Word boundaries: the Manifold backend's summary prints "Status: NoError" on success.
    problems = [line for line in proc.stderr.splitlines()
                if not line.startswith("ECHO:")
                and re.search(r"\b(?:error|warning)\b|empty|not a 3D", line, re.IGNORECASE)]
    if proc.returncode or problems or not stl.is_file() or not stl.stat().st_size:
        detail = "\n".join(problems) or proc.stderr[-1500:] or f"exit code {proc.returncode}"
        raise BadPart(f"OpenSCAD rejected the file:\n{detail[:1500]}{quote_lines(scad, detail)}")
    return stl


def quote_lines(scad, messages):
    """The lines an OpenSCAD message names, with two either side: the model never sees numbers."""
    lines = scad.splitlines()
    named = sorted({int(n) for n in re.findall(r"\bline (\d+)", messages)} & set(range(1, len(lines) + 1)))
    if not named:
        return ""
    shown = sorted({i for n in named[:4] for i in range(max(1, n - 2), min(len(lines), n + 2) + 1)})
    out, last = ["", "", "Those lines of your file:"], None
    for i in shown:
        if last is not None and i != last + 1:
            out.append("   ...")
        out.append(f"{'>' if i in named else ' '}{i:4}| {lines[i - 1][:160]}")
        last = i
    return "\n".join(out)


def load_verifier():
    spec = importlib.util.spec_from_file_location("_mesh_verify", VERIFY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def describe_pieces(stl, limit=6):
    """Where each piece of a part in several pieces is, and how far each loose one is from the main
    body, so the fix can close a 0.5 mm gap instead of guessing which of 22 shells is loose."""
    import numpy as np
    tris, _, _ = load_verifier().parse_stl(stl.read_bytes())
    verts, inverse = np.unique(tris.reshape(-1, 3) + 0.0, axis=0, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    # Pieces: faces joined through shared vertices (scipy is not a dependency here).
    label = np.arange(len(verts))
    for _ in range(len(verts)):
        a, b, c = label[faces[:, 0]], label[faces[:, 1]], label[faces[:, 2]]
        low = np.minimum(np.minimum(a, b), c)
        changed = False
        for col in range(3):
            target = faces[:, col]
            before = label[target].copy()
            np.minimum.at(label, target, low)
            changed |= bool((label[target] != before).any())
        label = label[label]
        if not changed:
            break
    face_piece = label[faces[:, 0]]
    pieces = []
    for root in np.unique(face_piece):
        f = tris[face_piece == root]
        volume = float(np.einsum("ij,ij->i", f[:, 0], np.cross(f[:, 1], f[:, 2])).sum() / 6)
        pts = np.unique(f.reshape(-1, 3), axis=0)
        pieces.append({"volume": volume, "pts": pts, "lo": pts.min(0), "hi": pts.max(0)})
    pieces.sort(key=lambda p: -abs(p["volume"]))
    main, rest = pieces[0], pieces[1:]

    def box(p):
        return ", ".join(f"{a} {lo:.1f}..{hi:.1f}" for a, lo, hi in zip("xyz", p["lo"], p["hi"]))

    out = [f"It is in {len(pieces)} separate pieces. The main body spans {box(main)} mm."]
    for n, p in enumerate(rest[:limit], 2):
        if p["volume"] < 0:
            out.append(f"Piece {n}, {box(p)} mm, is a sealed hollow inside the part; remove it or open it.")
            continue
        # Exact nearest vertex pair, in blocks small enough to stay a few tens of MB.
        best, where, m = None, None, main["pts"]
        m2 = (m * m).sum(1)
        for chunk in np.array_split(p["pts"], max(1, len(p["pts"]) // 200)):
            d2 = (chunk * chunk).sum(1)[:, None] + m2[None, :] - 2 * chunk @ m.T
            i = np.unravel_index(d2.argmin(), d2.shape)
            if best is None or d2[i] < best:
                best, where = float(d2[i]), chunk[i[0]]
        best = max(best, 0.0) ** 0.5
        out.append(f"Piece {n} spans {box(p)} mm, {abs(p['volume']):.0f} mm3, and comes within "
                   f"{best:.2f} mm of the main body near ({where[0]:.1f}, {where[1]:.1f}, {where[2]:.1f}).")
    if len(rest) > limit:
        out.append(f"...and {len(rest) - limit} more loose pieces.")
    out.append("Make every piece overlap the main body by at least 0.5 mm.")
    return " ".join(out)


def describe_touching(stl, limit=4):
    """Where the edges shared by more than two faces are. Those come from two shapes that meet
    exactly along an edge or at a corner without overlapping; a bare count of them gave the fix
    nothing to aim at, and both tries at a wireframe pencil failed on it (2026-12-24)."""
    import numpy as np
    tris, _, _ = load_verifier().parse_stl(stl.read_bytes())
    verts, inverse = np.unique(tris.reshape(-1, 3) + 0.0, axis=0, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    edges, counts = np.unique(edges, axis=0, return_counts=True)
    bad = edges[counts > 2]
    if not len(bad):
        return ""
    spots = []
    for mid in np.round((verts[bad[:, 0]] + verts[bad[:, 1]]) / 2, 1):
        if all(np.abs(mid - s).max() > 2 for s in spots):
            spots.append(mid)
    where = "; ".join(f"near ({x:.1f}, {y:.1f}, {z:.1f})" for x, y, z in spots[:limit])
    more = f" and {len(spots) - limit} more places" if len(spots) > limit else ""
    return (f"Two shapes only touch, along an edge or at a corner, without overlapping: {where}{more}. "
            "Make them overlap by at least 0.5 mm there, or move them apart.")


def verify(stl):
    proc = subprocess.run([sys.executable, str(VERIFY), str(stl)], capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        raise Failure(1, f"STL verifier failed to run: {(proc.stderr or proc.stdout)[-600:]}")
    report = json.loads(proc.stdout)
    if not report["viable"]:
        failed = "; ".join(f"{name}: {report['checks'][name].get('detail') or 'failed'}"
                           for name in report["failed"])
        pieces = ""
        if "single_shell" in report["failed"]:
            try:
                pieces = " " + describe_pieces(stl)
            except Exception as exc:   # a description is a help, not a requirement
                log(f"could not describe the pieces: {exc}")
        if {"manifold_edges", "consistent_winding"} & set(report["failed"]):
            try:
                pieces += " " + describe_touching(stl)
            except Exception as exc:
                log(f"could not locate the touching shapes: {exc}")
        raise BadPart(f"The part rendered but is not one printable solid. Failed checks: {failed}."
                      f"{pieces or ' Make sure all pieces overlap into a single body and cuts pass fully through.'}")
    return report


def preview(workdir, stats):
    """One image, four views of the verified STL: tetrahedral corners, so that every face of the
    part is visible in at least one of them. (A single default view hid a test bracket's rib.)"""
    lo, hi = stats["bbox_min"], stats["bbox_max"]
    centre = [-(a + b) / 2 for a, b in zip(lo, hi)]
    pitch = 1.08 * sum((b - a) ** 2 for a, b in zip(lo, hi)) ** 0.5
    views = ((55, 25, -1, 1), (55, 205, 1, 1), (125, 115, -1, -1), (125, 295, 1, -1))
    scene = "".join(
        f"translate([{sx * pitch / 2}, {sy * pitch / 2}, 0]) rotate([{-tilt}, 0, 0]) "
        f"rotate([0, 0, {-turn}]) translate({centre}) import(\"part.stl\");\n"
        for tilt, turn, sx, sy in views)
    (workdir / "preview.scad").write_text(scene)
    png = workdir / "part.png"
    # Camera looks straight down; each copy is turned instead. Distance is only used for scale in
    # an orthographic view (22.5 degree field of view: 2 * d * tan(11.25) = visible height).
    distance = 2 * pitch / 0.3978
    proc = sandbox(workdir, ["xvfb-run", "-a", "-s", "-screen 0 1280x1280x24", OPENSCAD,
                             "--projection", "o", "--imgsize", "1200,1200",
                             "--camera", f"0,0,0,0,0,0,{distance:.3f}",
                             "-o", "part.png", "preview.scad"], CAD_RENDER_TIMEOUT)
    if proc.returncode or not png.is_file() or not png.read_bytes().startswith(b"\x89PNG"):
        raise RuntimeError(f"preview render failed: {proc.stderr[-600:]}")
    return png


# ---- the job ----------------------------------------------------------------------------------

def design(prompt, workdir):
    """The write -> render -> verify -> fix loop. Returns (scad, verify report, attempt log)."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Design this part:\n\n{prompt}"}]
    history = []
    started = time.monotonic()
    for attempt in range(1, CAD_MAX_ATTEMPTS + 1):
        if history and time.monotonic() - started > CAD_DESIGN_SECONDS:
            log(f"stopping after {len(history)} attempts: past the {CAD_DESIGN_SECONDS}s design budget")
            break
        try:
            reply, finish = chat(CAD_MODEL, messages, MAX_TOKENS, MODEL_TIMEOUT)
        except (urllib.error.URLError, OSError, KeyError, IndexError, ValueError) as exc:
            raise Failure(7, f"{CAD_MODEL!r} call to {ROUTER_URL} failed: {exc}")
        try:
            if finish == "length":
                raise BadPart("The reply was cut off for length. Write a shorter file, using modules "
                              "and loops instead of repetition.")
            scad = extract_scad(reply)
            report = verify(render(scad, workdir))
        except BadPart as exc:
            # Short: the broker keeps only the first 900 characters of a failed job's stderr, and the
            # final FAILED line has to be among them.
            log(f"attempt {attempt}/{CAD_MAX_ATTEMPTS}: {' '.join(str(exc).split())[:110]}")
            history.append({"attempt": attempt, "error": str(exc)})
            # Only the latest draft and its error: older ones cost context and invite reverting.
            messages = messages[:2] + [
                {"role": "assistant", "content": reply[-12000:] or "(empty reply)"},
                {"role": "user", "content": f"{exc}\n\nFix this and reply with the whole corrected file."}]
            continue
        history.append({"attempt": attempt, "error": None})
        log(f"attempt {attempt}/{CAD_MAX_ATTEMPTS}: viable, {extents(report)} mm")
        return scad, report, history
    raise Failure(5, f"no viable part after {len(history)} attempts; last problem: {history[-1]['error']}")


def review(png, prompt, report):
    """Returns ("pass"|"fail", reason), or (None, why not). Never raises: see step 6 above."""
    if not CAD_REVIEW:
        return None, "review disabled"
    image = base64.b64encode(png.read_bytes()).decode("ascii")
    try:
        verdict, _ = chat("observer", [
            {"role": "system", "content": REVIEW_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": f"Request: {prompt}\nMeasured size: {extents(report)} mm"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}}]},
        ], 150, REVIEW_TIMEOUT)
    except Exception as exc:
        return None, f"observer call failed: {exc}"
    verdict = verdict.strip()
    word = re.match(r"\W*(PASS|FAIL)\b", verdict, re.IGNORECASE)
    return (word.group(1).lower(), verdict) if word else (None, f"unreadable verdict: {verdict[:200]!r}")


def extents(report):
    return "x".join(f"{round(e, 1):g}" for e in report["stats"]["extents_unitless"])


def part_name(prompt, report, outcome):
    words = [w for w in re.findall(r"[a-z][a-z0-9]*", prompt.lower()) if w not in STOPWORDS][:4]
    suffix = {"pass": "", "fail": "_review-fail"}.get(outcome, "_unreviewed")
    return (f"{'-'.join(words)[:48] or 'part'}_{extents(report)}mm_"
            f"{time.strftime('%Y%m%d-%H%M%S')}{suffix}")


def check_output_dir():
    if not CAD_OUTPUT_DIR:
        raise Failure(2, "CAD_OUTPUT_DIR is required — it is where the operator picks up the STL")
    if CAD_OUTPUT_MOUNT:
        try:
            os.listdir(CAD_OUTPUT_MOUNT)  # triggers the automount
        except OSError as exc:
            raise Failure(8, f"NAS2 mount {CAD_OUTPUT_MOUNT} is unavailable: {exc}")
        if not os.path.ismount(CAD_OUTPUT_MOUNT):
            raise Failure(8, f"{CAD_OUTPUT_MOUNT} is not mounted; refusing to write STLs to local disk")


def store(src, dest):
    """Copy under a temp name, read back, compare, rename into place."""
    data = src.read_bytes()
    tmp = dest.with_name(f".{dest.name}.partial")
    tmp.write_bytes(data)
    if hashlib.sha256(tmp.read_bytes()).digest() != hashlib.sha256(data).digest():
        tmp.unlink()
        raise OSError(f"{tmp} read back different from what was written")
    os.replace(tmp, dest)


def archive(files, name):
    out = Path(CAD_OUTPUT_DIR)
    support = out / hermes_cad_common.SUPPORT_SUBDIR
    try:
        support.mkdir(parents=True, exist_ok=True)
        # The STL last: if it is there, everything that explains it is too.
        for path in sorted(files, key=lambda p: p.suffix == ".stl"):
            store(path, (out if path.suffix == ".stl" else support) / f"{name}{path.suffix}")
    except OSError as exc:
        raise Failure(8, f"NAS2 copy to {out} failed: {exc}")
    log(f"stored {out / name}.stl")


def generate(prompt):
    missing = [c for c in (OPENSCAD, "bwrap", "prlimit", "xvfb-run") if not shutil.which(c)]
    if missing:
        raise Failure(2, f"missing {', '.join(missing)} (infra/hermes-cad/README.md)")
    check_output_dir()
    CAD_WORK_DIR.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=CAD_WORK_DIR))

    started = time.monotonic()
    scad, report, attempts = design(prompt, workdir)
    designed = time.monotonic()
    png, outcome, reason = None, None, ""
    try:
        png = preview(workdir, report["stats"])
    except Exception as exc:
        # The part itself is verified; a missing picture must not cost the operator the STL.
        reason = f"no preview: {exc}"
    if png:
        outcome, reason = review(png, prompt, report)
    log(f"review: {outcome or 'none'} — {reason[:300]}")

    name = part_name(prompt, report, outcome)
    (workdir / "part.json").write_text(json.dumps({
        "request": prompt, "size_mm": report["stats"]["extents_unitless"],
        "assumptions": [a.strip() for a in re.findall(r"//\s*ASSUMED:\s*(.*)", scad)],
        "review": {"outcome": outcome, "detail": reason}, "attempts": attempts,
        "seconds": {"design": round(designed - started, 1),
                    "preview_and_review": round(time.monotonic() - designed, 1)},
        "verify": report}, indent=2))
    files = []
    for ext in (".scad", ".png", ".json", ".stl"):
        if (workdir / f"part{ext}").is_file():
            files.append((workdir / f"part{ext}").rename(workdir / f"{name}{ext}"))
    archive(files, name)
    # The worker looks for <artifact>.png beside the artifact and sends it as the job's preview.
    return workdir / f"{name}.stl"


def kit_job(text):
    """A cad job that carries a kit (hermes-cad-mcp.py's cad_kit_create): hermes-generate-cad-kit.py
    designs and checks it, and the job's artifact is its assembled view. A kit that still misfits is
    a delivered result, marked in its folder's name: a non-zero exit would have the broker run the
    whole kit again, up to its attempt limit."""
    text = text.strip().translate(hermes_cad_common.STRAIGHTEN)
    if not text.startswith("{"):
        # A kit file already in the 3D-Prints share, named relative to it (`!cadkit kits/lamp.json`).
        root = Path(CAD_OUTPUT_DIR).resolve()
        where = (root / text).resolve()
        if root not in where.parents or where.suffix.lower() != ".json" or not where.is_file():
            log(f"FAILED: bad kit: {text[:120]!r} is neither kit JSON nor a .json kit file inside "
                f"the 3D-Prints share, named relative to it")
            return 2
        text = where.read_text(encoding="utf-8", errors="replace").translate(hermes_cad_common.STRAIGHTEN)
    try:
        kit = json.loads(text)
    except ValueError as exc:
        log(f"FAILED: the kit is not valid JSON: {exc}")
        return 2
    spec = importlib.util.spec_from_file_location("hermes_generate_cad_kit", TOOLS / "hermes-generate-cad-kit.py")
    kit_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit_mod)
    try:
        _, _, artifact = kit_mod.run(kit, job=True, stl_root=CAD_OUTPUT_DIR)
    except kit_mod.KitError as exc:
        log(f"FAILED: bad kit: {exc}")
        return 2
    except Failure as exc:
        log(f"FAILED: {exc}")
        return exc.code
    print(artifact)
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description="Design a printable part with OpenSCAD.")
    ap.add_argument("--prompt", required=True)
    try:
        args, unknown = ap.parse_known_args(argv)
    except SystemExit:
        return 2
    if unknown:
        log(f"ignoring flags this script does not use: {unknown}")
    prompt = hermes_cad_common.strip_prefix(args.prompt)
    if not prompt:
        log("FAILED: the request describes no part")
        return 2
    if prompt.startswith(hermes_cad_common.KIT_PREFIX):
        return kit_job(prompt[len(hermes_cad_common.KIT_PREFIX):])
    try:
        path = generate(prompt)
    except Failure as exc:
        log(f"FAILED: {exc}")
        return exc.code
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
