#!/usr/bin/env python3
# Version: 1.0.2
#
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
#      OpenSCAD otherwise "succeeds" on an undefined variable and quietly drops the geometry
#   3. hermes-mesh-verify.py — the same independent check every mesh STL has to pass
#   4. a failure in 2-3 goes back to `polymath` with the real error, up to CAD_MAX_ATTEMPTS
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
# /usr, nothing of /home, and one writable directory; prlimit caps memory, CPU and file size. The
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
#   CAD_MAX_ATTEMPTS    default 3 — `polymath` calls per job
#   CAD_RENDER_TIMEOUT  default 120 (seconds, per OpenSCAD run)
#   CAD_REVIEW          default 1 — 0 skips the observer call
# Usage: hermes-generate-cad.py --prompt "<part>"
# Exit: 0 STL written, 2 bad usage/config, 5 no viable part, 7 model unreachable,
#       8 NAS2 copy failed, 1 anything else.
# Requires: openscad, bubblewrap, xvfb, xauth, python3-numpy (infra/hermes-cad/README.md).

import argparse
import base64
import hashlib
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
CAD_MAX_ATTEMPTS = int(os.environ.get("CAD_MAX_ATTEMPTS", "3"))
CAD_RENDER_TIMEOUT = int(os.environ.get("CAD_RENDER_TIMEOUT", "120"))
CAD_REVIEW = os.environ.get("CAD_REVIEW", "1") == "1"
# The dispatcher allows a polymath call 8s, then retries it once at 120s; wait out both.
MODEL_TIMEOUT = 150
# Observer is on-demand: up to ~150s to wake, then the call itself.
REVIEW_TIMEOUT = 280
# Sized to finish inside that 120s budget. A part needing more than this is the wrong shape of job.
MAX_TOKENS = 4000
MEMORY_LIMIT = 8 * 1024 ** 3
FILE_LIMIT = 256 * 1024 ** 2
VERIFY = TOOLS / "hermes-mesh-verify.py"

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
- The file must be self-contained: no include, use, import or surface, and no text() unless asked.
- Target OpenSCAD 2021.01. Any warning is treated as an error.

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


def render(scad, workdir):
    if FILE_READ_RE.search(strip_comments(scad)):
        raise BadPart("include, use, import and surface are not allowed; the file must be self-contained.")
    (workdir / "part.scad").write_text(scad, encoding="utf-8")
    stl = workdir / "part.stl"
    stl.unlink(missing_ok=True)
    try:
        proc = sandbox(workdir, ["openscad", "--hardwarnings", "--export-format", "binstl",
                                 "-o", "part.stl", "part.scad"], CAD_RENDER_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise BadPart(f"OpenSCAD did not finish within {CAD_RENDER_TIMEOUT}s. Lower $fn and avoid "
                      "minkowski() on curved shapes.")
    problems = [line for line in proc.stderr.splitlines()
                if not line.startswith("ECHO:")
                and re.search(r"error|warning|empty|not a 3D", line, re.IGNORECASE)]
    if proc.returncode or problems or not stl.is_file() or not stl.stat().st_size:
        detail = "\n".join(problems) or proc.stderr[-1500:] or f"exit code {proc.returncode}"
        raise BadPart(f"OpenSCAD rejected the file:\n{detail[:1500]}")
    return stl


def verify(stl):
    proc = subprocess.run([sys.executable, str(VERIFY), str(stl)], capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        raise Failure(1, f"STL verifier failed to run: {(proc.stderr or proc.stdout)[-600:]}")
    report = json.loads(proc.stdout)
    if not report["viable"]:
        failed = "; ".join(f"{name}: {report['checks'][name].get('detail') or 'failed'}"
                           for name in report["failed"])
        raise BadPart(f"The part rendered but is not one printable solid. Failed checks: {failed}. "
                      "Make sure all pieces overlap into a single body and cuts pass fully through.")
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
    proc = sandbox(workdir, ["xvfb-run", "-a", "-s", "-screen 0 1280x1280x24", "openscad",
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
    for attempt in range(1, CAD_MAX_ATTEMPTS + 1):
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
    raise Failure(5, f"no viable part after {CAD_MAX_ATTEMPTS} attempts; last problem: {history[-1]['error']}")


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
    missing = [c for c in ("openscad", "bwrap", "prlimit", "xvfb-run") if not shutil.which(c)]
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
    try:
        path = generate(prompt)
    except Failure as exc:
        log(f"FAILED: {exc}")
        return exc.code
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
