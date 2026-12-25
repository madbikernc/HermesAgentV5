#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-24) — reachable from OpenCode (hermes-cad-mcp.py cad_kit_create), direct operator
#   request. A kit arrives as an ordinary `cad` job whose prompt carries it; hermes-generate-cad.py
#   hands it to run(job=True), which also writes the job's one artifact: every copy placed, as an
#   STL named <folder>-assembled-view-do-not-print_<size>mm.stl, with assembly.png beside it as the
#   job's preview. Its name starts with the folder's because the broker keeps its own copy of the
#   artifact, so the name is all cad_result has. A kit from a job may only use ready-made STLs inside
#   CAD_OUTPUT_DIR (the 3D-Prints share), given relative to it, so a request cannot have this host
#   copy any other file it can read to NAS2; and its size is bounded (MAX_PARTS and the rest).
#   KIT_SECONDS (1000) stops new rounds and reviews in time to finish inside the worker's 1500 s
#   JOB_TIMEOUT: a killed job is rerun from scratch. Malformed values are a bad kit, not a crash.
#   Every recipe part is checked for sitting on z = 0: the first live kit through OpenCode had a post
#   written as cube(..., center = true), right in size, z -15..15, and "keep it clear" got it notched
#   instead of moved, so it never fit. Overlap feedback now also says to move a misplaced part.
# 1.0.0 (2026-12-24) — kit mode for the CAD path (HermesAgentV7 IMPLEMENTATION_PLAN.md §3d), direct
#   operator request. Two trophy kits built by hand on 2026-12-24 showed the split that works: the
#   fleet builds one simple part reliably from an explicit recipe, and does not work out how parts
#   mate. The checks that caught every real misfit were run by hand on the assembled parts; the
#   per-part mesh check passed a base whose cuts were added as solids (29 mm tall, not 28) and a
#   plaque whose text sat buried in the plate (45 mm wide on a 40 mm plate). This script runs those
#   checks itself and sends a misfitting part back with what is wrong, in that part's own coordinates.
#
# hermes-generate-cad-kit — designs a kit of parts that fit together, on HomeD13 (it needs the same
# OpenSCAD and sandbox as hermes-generate-cad.py, whose loop it reuses for every part).
#
# The kit is a JSON file (infra/hermes-cad/README.md §9 has a worked example):
#   {"name": "...",
#    "parts": [{"id": "base", "recipe": "<a request, as for one part>", "size": [x, y, z],
#               "place": [{"translate": [..], "rotate": [..]} | {"matrix": 4x4}, ...]},
#              {"id": "clef", "stl": "clef.stl", "place": [...]}, ...],
#    "joints": [{"a": "base", "b": "clef", "push": [0, 0, -0.2], "why": "..."}]}
#   - A part is a `recipe` (Polymath designs it) or a ready-made `stl` (path relative to the kit
#     file; checked, never changed). `size` is optional: the part's own bounding box, checked to
#     SIZE_TOLERANCE. `place` lists one placement per copy, from the part's own frame into the
#     assembly's (translate after rotate, as OpenSCAD writes translate(t) rotate(r)); default one copy
#     where it was built. A joint names a copy as "id#2" (default copy 1).
#   - Every two placed copies whose boxes meet must not overlap (more than OVERLAP_MM3). Each joint
#     must touch: copy b, moved by `push` (assembly frame), must overlap copy a by at least
#     `min_mm3` (default CONTACT_MM3) while unmoved it does not.
#   - On a failure the part to change is the joint's `fix`, else the one that is a recipe, else the
#     later of the two in "parts": list a kit in order of trust, the reference parts first.
#   - Up to KIT_ROUNDS rounds. Each failing part is redesigned from its recipe plus its previous file
#     and the problems found, so the fix can be an edit.
#   - A recipe part that fits is shown to Observer, as a single part is (four-view preview, its
#     recipe): the fit checks cannot see inside a part, and a redesigned plaque with its two lines of
#     text stacked on each other passed all of them (2026-12-24). A FAIL goes back like any other
#     problem while rounds remain. It stays advisory, since Observer's accuracy on CAD previews is
#     unmeasured: one still standing marks the folder _review-fail and never fails the kit (exit 0).
#     _unreviewed means a recipe part got no verdict. CAD_REVIEW=0 skips it.
#
# Output: one folder in CAD_OUTPUT_DIR, <name>_<time>[_misfit|_review-fail|_unreviewed]/, with every part's STL (one file per
# part, whatever its copies), and Source/ beside them: each part's .scad, assembly.scad (the parts
# placed, for viewing), assembly.png and kit-report.json.
#
# Config: as hermes-generate-cad.py, plus KIT_ROUNDS (default 3) and KIT_SECONDS (default 1000).
# Usage: hermes-generate-cad-kit.py --kit kit.json
# Exit: 0 every check passed, 5 a part could not be designed or the kit still misfits after
#       KIT_ROUNDS (the folder is still written, marked _misfit), 2 bad kit file or config,
#       7 model unreachable, 8 NAS2 copy failed, 1 anything else.

import argparse
import importlib.util
import itertools
import json
import math
import re
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

TOOLS = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("hermes_generate_cad", TOOLS / "hermes-generate-cad.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

KIT_ROUNDS = int(gen.os.environ.get("KIT_ROUNDS", "3"))
# No new round, redesign or review starts after this. Through the broker a job is killed at the
# worker's JOB_TIMEOUT (1500 s) and then rerun from scratch, so a kit stops in time to deliver what
# it has, marked, instead.
KIT_SECONDS = int(gen.os.environ.get("KIT_SECONDS", "1000"))
# A kit that arrives over the network (cad_kit_create) is bounded.
MAX_PARTS, MAX_COPIES, MAX_JOINTS, MAX_RECIPE = 20, 60, 100, 8000
SIZE_TOLERANCE = 0.3   # mm, per axis
OVERLAP_MM3 = 0.05     # more than this is a clash; exact face contact computes to ~0
CONTACT_MM3 = 0.5
GAP_STEPS = (0.5, 1, 2, 5, 10)   # how far a joint that does not touch is moved, to report its gap
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
log = gen.log


class KitError(Exception):
    """The kit file itself is wrong: nothing to retry."""


# ---- geometry -----------------------------------------------------------------------------------

def load_stl(path):
    data = Path(path).read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:300]:
        pts = [list(map(float, ln.split()[1:4])) for ln in data.decode(errors="replace").splitlines()
               if ln.strip().startswith("vertex")]
        return np.array(pts, float).reshape(-1, 3, 3)
    n = struct.unpack("<I", data[80:84])[0]
    rec = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))
    return rec["v"].reshape(-1, 3, 3).astype(float)


def volume(path):
    if not Path(path).is_file() or Path(path).stat().st_size < 84:
        return 0.0
    t = load_stl(path)
    return float(abs(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)) if len(t) else 0.0


def bbox(path):
    v = load_stl(path).reshape(-1, 3)
    return v.min(0), v.max(0)


def rotation(r):
    """OpenSCAD's rotate([x, y, z]): about X, then Y, then Z."""
    ax, ay, az = (math.radians(a) for a in r)
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rz @ ry @ rx


def placement(p):
    if "matrix" in p:
        m = np.array(p["matrix"], float)
        if m.shape != (4, 4):
            raise KitError(f"a placement matrix must be 4x4, got {m.shape}")
        return m
    m = np.eye(4)
    m[:3, :3] = rotation(p.get("rotate", [0, 0, 0]))
    m[:3, 3] = p.get("translate", [0, 0, 0])
    return m


def placed_box(stl, m):
    lo, hi = bbox(stl)
    corners = np.array([[x, y, z, 1] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    w = (m @ corners.T).T[:, :3]
    return w.min(0), w.max(0)


def boxes_meet(a, b, pad=0.5):
    return bool(np.all(a[0] <= b[1] + pad) and np.all(b[0] <= a[1] + pad))


def to_local(m, lo, hi):
    """An assembly-frame box, as a box in a part's own frame."""
    inv = np.linalg.inv(m)
    corners = np.array([[x, y, z, 1] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    w = (inv @ corners.T).T[:, :3]
    return w.min(0), w.max(0)


def fmt_box(lo, hi):
    return ", ".join(f"{a} {lo[i]:.1f}..{hi[i]:.1f}" for i, a in enumerate("xyz"))


def mat(m):
    return "[" + ", ".join("[" + ", ".join(f"{v:.6g}" for v in row) + "]" for row in m) + "]"


class Checker:
    """Intersections of placed parts, rendered with OpenSCAD in the same sandbox as every part."""

    def __init__(self, workdir):
        self.dir = workdir
        self.n = 0

    def overlap(self, a_file, a_m, b_file, b_m, shift=(0, 0, 0)):
        """Volume and assembly-frame box of copy a ∩ copy b (b moved by `shift`)."""
        self.n += 1
        b_m = b_m.copy()
        b_m[:3, 3] += shift
        name = f"check{self.n}"
        (self.dir / f"{name}.scad").write_text(
            f'intersection() {{ multmatrix({mat(a_m)}) import("parts/{a_file}");\n'
            f'  multmatrix({mat(b_m)}) import("parts/{b_file}"); }}\n')
        out = self.dir / f"{name}.stl"
        proc = gen.sandbox(self.dir, [gen.OPENSCAD, "--backend", "manifold", "--export-format", "binstl",
                                      "-o", out.name, f"{name}.scad"], gen.CAD_RENDER_TIMEOUT)
        if not (out.is_file() and out.stat().st_size) and "empty" not in proc.stderr.lower():
            # An empty intersection is the usual answer; anything else must not read as "no overlap".
            raise RuntimeError(f"fit check render failed: {proc.stderr[-600:]}")
        vol = volume(out)
        box = bbox(out) if vol > 0 else None
        for p in (out, self.dir / f"{name}.scad"):
            p.unlink(missing_ok=True)
        return vol, box


# ---- the kit file -------------------------------------------------------------------------------

def numbers(v, n=3):
    return isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) for x in v)


def read_kit(source, stl_root=None):
    """`source` is a kit file's path, or the kit itself. A kit's ready-made STLs are found beside its
    file; with `stl_root` (a kit sent as a job) they must be inside that folder, the 3D-Prints share,
    so a request cannot have this host copy any other file it can read."""
    if isinstance(source, dict):
        kit, base = source, Path(stl_root or ".")
    else:
        try:
            kit, base = json.loads(Path(source).read_text(encoding="utf-8")), Path(source).parent
        except (OSError, ValueError) as exc:
            raise KitError(f"cannot read {source}: {exc}")
        if stl_root:
            base = Path(stl_root)
    if not isinstance(kit, dict) or not isinstance(kit.get("parts"), list):
        raise KitError("a kit is an object with \"name\", \"parts\" and optional \"joints\"")
    if len(kit["parts"]) > MAX_PARTS or len(kit.get("joints") or []) > MAX_JOINTS:
        raise KitError(f"at most {MAX_PARTS} parts and {MAX_JOINTS} joints")
    name = str(kit.get("name", "")).strip().lower()
    if not ID_RE.match(name):
        raise KitError("the kit needs a \"name\": lower-case letters, digits, - and _")
    parts, seen = [], set()
    for p in kit.get("parts", []):
        if not isinstance(p, dict):
            raise KitError("each part is an object")
        pid = str(p.get("id", ""))
        if not ID_RE.match(pid) or pid in seen:
            raise KitError(f"part id {pid!r}: needs a unique lower-case id")
        seen.add(pid)
        if ("recipe" in p) == ("stl" in p):
            raise KitError(f"part {pid!r}: give exactly one of \"recipe\" or \"stl\"")
        if "recipe" in p and not (isinstance(p["recipe"], str) and 0 < len(p["recipe"]) <= MAX_RECIPE):
            raise KitError(f"part {pid!r}: a recipe is text of at most {MAX_RECIPE} characters")
        if "stl" in p:
            where = (base / str(p["stl"])).resolve()
            if stl_root and (Path(stl_root).resolve() not in where.parents or where.suffix.lower() != ".stl"):
                raise KitError(f"part {pid!r}: a ready-made STL must be a .stl file inside the "
                               f"3D-Prints share, given relative to it")
            if not where.is_file():
                raise KitError(f"part {pid!r}: no file {p['stl']}")
            p["stl"] = str(where)
        if "size" in p and not numbers(p["size"]):
            raise KitError(f"part {pid!r}: \"size\" is [x, y, z] in mm")
        p["matrices"] = [placement(q) for q in (p.get("place") or [{}])]
        parts.append(p)
    if not parts:
        raise KitError("the kit has no parts")
    if sum(len(p["matrices"]) for p in parts) > MAX_COPIES:
        raise KitError(f"at most {MAX_COPIES} copies in all")
    joints = []
    for j in kit.get("joints", []):
        for side in ("a", "b"):
            ref = str(j.get(side, ""))
            pid, _, copy = ref.partition("#")
            part = next((p for p in parts if p["id"] == pid), None)
            if not part or (copy and not (copy.isdigit() and 1 <= int(copy) <= len(part["matrices"]))):
                raise KitError(f"joint {side} = {ref!r}: no such part or copy")
        if not numbers(j.get("push")) or not any(j["push"]):
            raise KitError(f"joint {j['a']} / {j['b']}: \"push\" is a non-zero [x, y, z]")
        joints.append(j)
    return name, parts, joints


def copy_ref(parts, ref):
    pid, _, copy = ref.partition("#")
    part = next(p for p in parts if p["id"] == pid)
    k = int(copy or 1)
    return part, k - 1, f"{pid}#{k}" if len(part["matrices"]) > 1 else pid


# ---- the checks ---------------------------------------------------------------------------------

def gap(checker, a, ka, b, kb, unit):
    """How far copy b moves along `unit` before it first overlaps copy a, to 0.1 mm; None past the
    last step."""
    def hits(s):
        return checker.overlap(a["file"], a["matrices"][ka], b["file"], b["matrices"][kb], unit * s)[0] > OVERLAP_MM3
    lo = 0.0
    for hi in GAP_STEPS:
        if hits(hi):
            break
        lo = hi
    else:
        return None
    while hi - lo > 0.05:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if hits(mid) else (mid, hi)
    return round(hi, 1)


def check_kit(parts, joints, checker):
    """Returns {part id: [problem, ...]} for parts that must change, and a list of every result."""
    problems, results = {}, []

    def blame(a, b, fix=None):
        if fix:
            return fix
        recipes = [p for p in (a, b) if "recipe" in p]
        if len(recipes) == 1:
            return recipes[0]["id"]
        return max((a, b), key=parts.index)["id"]

    for p in parts:
        if "recipe" not in p:
            continue
        # Every part is built sitting on z = 0 (the generator's own rule) and placed from there, so a
        # part that is right in size but built in the wrong place clashes, and "keep it clear" then
        # gets it reshaped instead of moved: a post written as cube(..., center = true) came out
        # z -15..15 and was notched (2026-12-24, live).
        zmin = float(bbox(p["file_path"])[0][2])
        ok = abs(zmin) <= SIZE_TOLERANCE
        results.append({"check": "sits on z = 0", "part": p["id"], "ok": ok, "z_min": round(zmin, 2)})
        if not ok:
            problems.setdefault(p["id"], []).append(
                f"Its lowest point is z = {zmin:.2f}, but every part must be built sitting on z = 0: the kit "
                f"places it from there. Move it, do not reshape it; cube(..., center = true) centres z "
                f"too, so give centre-in-X-and-Y parts a translate instead.")

    for p in parts:
        if "size" not in p:
            continue
        lo, hi = bbox(p["file_path"])
        got = hi - lo
        ok = bool(np.all(np.abs(got - np.array(p["size"], float)) <= SIZE_TOLERANCE))
        results.append({"check": "size", "part": p["id"], "ok": ok, "got": [round(v, 2) for v in got],
                        "want": p["size"]})
        if not ok:
            off, large, small = [], False, False
            for i, axis in enumerate("xyz"):
                d = got[i] - p["size"][i]
                if abs(d) > SIZE_TOLERANCE:
                    off.append(f"{axis} is {abs(d):.2f} mm too {'large' if d > 0 else 'small'} "
                               f"({lo[i]:.2f} to {hi[i]:.2f})")
                    large = large or d > 0
                    if d < 0:
                        # Measured, not inferred: a model trusts its own "// z 2.2 to 3.0" comment.
                        small = True
                        off[-1] += (f": nothing in the part reaches past {axis} = {hi[i]:.2f}, whatever "
                                    f"the file's comments say, so whatever should reach "
                                    f"{lo[i] + p['size'][i]:.2f} is missing or buried")
            advice = []
            if large:
                advice.append("Too large: find what reaches past the part's outline on that axis and bring "
                              "it inside, even if that means changing a size the request gave (a line of "
                              "text too wide for its plate is shrunk to fit), and check every cut is "
                              "subtracted, inside a difference().")
            if small:
                advice.append("Too small: something that should reach that far falls short. A raised "
                              "feature built up from z = 0 is buried inside the part; translate it to sit "
                              "on the surface it rises from. Otherwise a size was left out or shrunk.")
            problems.setdefault(p["id"], []).append(
                f"It came out {' x '.join(f'{v:.2f}' for v in got)} mm (x by y by z, in its own frame); the "
                f"kit needs {' x '.join(str(v) for v in p['size'])} mm: {'; '.join(off)}. " + " ".join(advice))

    copies = [(p, k) for p in parts for k in range(len(p["matrices"]))]
    boxes = {(p["id"], k): placed_box(p["file_path"], p["matrices"][k]) for p, k in copies}
    for (a, ka), (b, kb) in itertools.combinations(copies, 2):
        if not boxes_meet(boxes[(a["id"], ka)], boxes[(b["id"], kb)]):
            continue
        vol, box = checker.overlap(a["file"], a["matrices"][ka], b["file"], b["matrices"][kb])
        ok = vol <= OVERLAP_MM3
        na = a["id"] + (f"#{ka + 1}" if len(a["matrices"]) > 1 else "")
        nb = b["id"] + (f"#{kb + 1}" if len(b["matrices"]) > 1 else "")
        results.append({"check": "no overlap", "a": na, "b": nb, "ok": ok, "mm3": round(vol, 3)})
        if not ok:
            fix = blame(a, b)
            mine, other, km = (a, nb, ka) if fix == a["id"] else (b, na, kb)
            lo, hi = to_local(mine["matrices"][km], *box)
            problems.setdefault(fix, []).append(
                f"In the assembled kit it overlaps '{other}' by {vol:.1f} mm3, in this part's own "
                f"coordinates within {fmt_box(lo, hi)}. Keep it clear of '{other}' there. If the whole "
                f"part is in the wrong place rather than the wrong shape, move it instead of cutting it.")

    for j in joints:
        a, ka, na = copy_ref(parts, j["a"])
        b, kb, nb = copy_ref(parts, j["b"])
        push = np.array(j["push"], float)
        need = float(j.get("min_mm3", CONTACT_MM3))
        still, _ = checker.overlap(a["file"], a["matrices"][ka], b["file"], b["matrices"][kb])
        moved, _ = checker.overlap(a["file"], a["matrices"][ka], b["file"], b["matrices"][kb], push)
        ok = moved >= need and still <= OVERLAP_MM3
        row = {"check": "joint", "a": na, "b": nb, "why": j.get("why", ""), "ok": ok,
               "mm3_when_pushed": round(moved, 3)}
        if not ok and still <= OVERLAP_MM3:
            row["gap_mm"] = gap(checker, a, ka, b, kb, push / np.linalg.norm(push))
        results.append(row)
        if ok or still > OVERLAP_MM3:   # an overlap is already reported above
            continue
        fix = blame(a, b, j.get("fix"))
        mine, other, k = (a, nb, ka) if fix == a["id"] else (b, na, kb)
        sign = 1 if mine is b else -1
        local = np.linalg.inv(mine["matrices"][k][:3, :3]) @ (sign * push / np.linalg.norm(push))
        gap_mm = row.get("gap_mm")
        how = (f"it first touches when moved about {gap_mm} mm" if gap_mm else
               f"it does not touch even when moved {GAP_STEPS[-1]} mm")
        problems.setdefault(fix, []).append(
            f"It must rest against '{other}'{' (' + j['why'] + ')' if j.get('why') else ''}, but moved "
            f"{np.linalg.norm(push):.2f} mm toward it - direction "
            f"[{', '.join(f'{v + 0:.2f}' for v in local.round(2))}] in this part's own coordinates - it does not "
            f"touch: {how}. Change the surface that faces that way so it meets '{other}'.")
    return problems, results


# ---- the run ------------------------------------------------------------------------------------

def build_part(p, workdir, feedback=None):
    """Designs a recipe part (or checks a ready-made one) into workdir/parts/<id>.stl."""
    part_dir = Path(tempfile.mkdtemp(prefix=f"{p['id']}-", dir=workdir))
    if "stl" in p:
        dest = workdir / "parts" / f"{p['id']}.stl"
        shutil.copy(p["stl"], dest)
        try:
            gen.verify(dest)
        except gen.BadPart as exc:
            raise KitError(f"ready-made part {p['id']!r} is not one printable solid: {exc}")
        p.update(file=dest.name, file_path=dest, scad=None, attempts=[])
        return
    prompt = p["recipe"]
    if feedback:
        prompt += ("\n\nAn earlier version of this part was a valid solid but did not fit the rest of its "
                   "kit:\n- " + "\n- ".join(feedback) +
                   "\nThat version is below. Change only what these problems need; keep every other "
                   "size and position.\n```openscad\n" + p["scad"] + "```")
    scad, report, attempts = gen.design(prompt, part_dir)
    dest = workdir / "parts" / f"{p['id']}.stl"
    shutil.copy(part_dir / "part.stl", dest)
    (workdir / "parts" / f"{p['id']}.scad").write_text(scad, encoding="utf-8")
    p.update(file=dest.name, file_path=dest, scad=scad, attempts=p.get("attempts", []) + attempts,
             size_got=report["stats"]["extents_unitless"], part_dir=part_dir, report=report)


def review_part(p):
    """Observer's look at a part that fits: the kit checks see size, clashes and contact, not what is
    inside a part (a redesign that stacked a plaque's two lines of text passed every one of them).
    Returns a problem to send back, or None."""
    try:
        png = gen.preview(p["part_dir"], p["report"]["stats"])
    except Exception as exc:
        p["review"] = {"outcome": None, "detail": f"no preview: {exc}"}
        return None
    outcome, reason = gen.review(png, p["recipe"], p["report"])
    p["review"] = {"outcome": outcome, "detail": reason}
    log(f"review {p['id']}: {outcome or 'none'} - {' '.join(reason.split())[:200]}")
    if outcome != "fail":
        return None
    return (f"It fits the rest of the kit, but a reviewer comparing a picture of it with the request "
            f"said: {' '.join(reason.split())[:400]} Fix what that describes if it is right; keep "
            f"every size and position that the fit depends on.")


def assembly_scad(parts, prefix=""):
    rows = [f'multmatrix({mat(m)}) import("{prefix}{p["id"]}.stl");' for p in parts for m in p["matrices"]]
    return "// Every part placed as assembled. Open in OpenSCAD to look; do not print this.\n" + "\n".join(rows) + "\n"


def assembly_png(workdir, parts):
    (workdir / "assembly-preview.scad").write_text(assembly_scad(parts, "parts/"))
    gen.sandbox(workdir, ["xvfb-run", "-a", "-s", "-screen 0 1280x1280x24", gen.OPENSCAD,
                          "--imgsize", "1200,1200", "--viewall", "--autocenter",
                          "--camera", "0,0,0,60,0,-35,500", "-o", "assembly.png",
                          "assembly-preview.scad"], gen.CAD_RENDER_TIMEOUT)
    png = workdir / "assembly.png"
    return png if png.is_file() and png.read_bytes().startswith(b"\x89PNG") else None


def run(kit_source, job=False, stl_root=None):
    """Returns (folder, every check passed, the job's artifact: the assembled view, job mode only)."""
    try:
        name, parts, joints = read_kit(kit_source, stl_root)
    except (AttributeError, TypeError, ValueError) as exc:   # a value of the wrong kind somewhere
        raise KitError(f"malformed kit: {exc}")
    for c in (gen.OPENSCAD, "bwrap", "prlimit", "xvfb-run"):
        if not shutil.which(c):
            raise gen.Failure(2, f"missing {c} (infra/hermes-cad/README.md)")
    gen.check_output_dir()
    gen.CAD_WORK_DIR.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix=time.strftime(f"{name}-%Y%m%d-%H%M%S-"), dir=gen.CAD_WORK_DIR))
    (workdir / "parts").mkdir()
    checker = Checker(workdir)
    started = time.monotonic()

    rounds, problems, results = [], {}, []
    def late():
        return time.monotonic() - started > KIT_SECONDS

    for rnd in range(1, KIT_ROUNDS + 1):
        if rnd > 1 and late():
            log(f"stopping before round {rnd}: past the {KIT_SECONDS}s kit budget")
            break
        todo = [p for p in parts if rnd == 1 or p["id"] in problems]
        for p in todo:
            log(f"round {rnd}: {'checking' if 'stl' in p else 'designing'} {p['id']}")
            build_part(p, workdir, problems.get(p["id"]) if rnd > 1 else None)
        problems, results = check_kit(parts, joints, checker)
        failed = [r for r in results if not r["ok"]]
        reviewed = []
        for p in todo:   # only parts that fit are worth a look; each look can wake Observer
            if "recipe" in p and p["id"] not in problems and not late():
                issue = review_part(p)
                reviewed.append({"part": p["id"], **p["review"]})
                if issue and rnd < KIT_ROUNDS:
                    problems[p["id"]] = [issue]
        rounds.append({"round": rnd, "built": [p["id"] for p in todo], "failed": failed,
                       "reviews": reviewed})
        log(f"round {rnd}: {len(results) - len(failed)}/{len(results)} checks passed"
            + (f"; to change: {', '.join(problems)}" if problems else ""))
        if not problems:
            break
        stuck = [pid for pid in problems if "stl" in next(p for p in parts if p["id"] == pid)]
        if stuck:
            log(f"ready-made part(s) {', '.join(stuck)} would have to change; stopping")
            break

    ok = not any(not r["ok"] for r in results)
    # Advisory, as for a single part: Observer's accuracy on CAD previews is unmeasured, so a FAIL it
    # still gives after the last round marks the folder but never fails the kit.
    review_fail = [p["id"] for p in parts if p.get("review", {}).get("outcome") == "fail"]
    unreviewed = [p["id"] for p in parts if "recipe" in p and p.get("review", {}).get("outcome") is None]
    png = None
    try:
        png = assembly_png(workdir, parts)
    except Exception as exc:
        log(f"no assembly preview: {exc}")
    report = {"kit": name, "ok": ok, "rounds": rounds, "checks": results,
              "seconds": round(time.monotonic() - started, 1),
              "parts": [{"id": p["id"], "source": "recipe" if "recipe" in p else "ready-made",
                         "copies": len(p["matrices"]), "attempts": len(p.get("attempts", [])),
                         "size_mm": [round(v, 2) for v in (bbox(p["file_path"])[1] - bbox(p["file_path"])[0])]}
                        for p in parts],
              "reviews": {p["id"]: p.get("review") for p in parts if "recipe" in p},
              "problems": problems}
    stem = f"{name}_{time.strftime('%Y%m%d-%H%M%S')}"
    tail = "_misfit" if not ok else "_review-fail" if review_fail else "_unreviewed" if unreviewed else ""
    try:
        Path(gen.CAD_OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
        for n in itertools.count(1):   # never into another kit's folder, even one from the same second
            out = Path(gen.CAD_OUTPUT_DIR) / f"{stem}{'' if n == 1 else f'-{n}'}{tail}"
            try:
                out.mkdir()
                break
            except FileExistsError:
                continue
        support = out / gen.hermes_cad_common.SUPPORT_SUBDIR
        support.mkdir()
        for p in parts:
            if p.get("scad"):
                gen.store(workdir / "parts" / f"{p['id']}.scad", support / f"{p['id']}.scad")
        (workdir / "assembly.scad").write_text(assembly_scad(parts, "../"))
        (workdir / "kit-report.json").write_text(json.dumps(report, indent=2))
        for f in ("assembly.scad", "kit-report.json"):
            gen.store(workdir / f, support / f)
        if png:
            gen.store(png, support / "assembly.png")
        for p in parts:   # the STLs last: if they are there, everything that explains them is too
            gen.store(p["file_path"], out / f"{p['id']}.stl")
    except OSError as exc:
        raise gen.Failure(8, f"NAS2 copy to {out} failed: {exc}")
    log(f"stored {out}")
    for r in results:
        if not r["ok"]:
            log(f"MISFIT: {json.dumps(r)}")
    artifact = assembled_view(workdir, parts, out, name, stem, tail, png) if job else None
    return out, ok, artifact


def assembled_view(workdir, parts, out, name, stem, tail, png):
    """A job returns one STL: every copy placed, in the kit's folder, named so nobody prints it, with
    the assembly picture beside it as the job's preview."""
    (workdir / "assembly-preview.scad").write_text(assembly_scad(parts, "parts/"))
    proc = gen.sandbox(workdir, [gen.OPENSCAD, "--backend", "manifold", "--export-format", "binstl",
                                 "-o", "assembly.stl", "assembly-preview.scad"], gen.CAD_RENDER_TIMEOUT)
    stl = workdir / "assembly.stl"
    if not stl.is_file() or stl.stat().st_size < 84:
        raise gen.Failure(1, f"assembled view did not render: {proc.stderr[-400:]}")
    lo, hi = bbox(stl)
    size = "x".join(f"{v:g}" for v in (hi - lo).round(1))
    # Starts with the folder's own name: the broker keeps its own copy of the artifact, so the name
    # is all hermes-cad-mcp.py has to tell the operator where the kit is.
    dest = out / f"{out.name}{gen.hermes_cad_common.KIT_VIEW}{size}mm.stl"
    try:
        if png:
            gen.store(png, dest.with_suffix(".png"))
        gen.store(stl, dest)
    except OSError as exc:
        raise gen.Failure(8, f"NAS2 copy of the assembled view failed: {exc}")
    return dest


def main(argv):
    ap = argparse.ArgumentParser(description="Design a kit of printable parts that fit together.")
    ap.add_argument("--kit", required=True, help="the kit file (JSON)")
    args = ap.parse_args(argv)
    try:
        out, ok, _ = run(args.kit)
    except KitError as exc:
        log(f"FAILED: bad kit file: {exc}")
        return 2
    except gen.Failure as exc:
        log(f"FAILED: {exc}")
        return exc.code
    print(out)
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
