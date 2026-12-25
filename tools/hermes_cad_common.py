#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-24) — `!cadkit` in chat (Fleet Tools): is_kit_request(), kit_job_prompt(), and
#   is_cad_request() accepts it, so hermes-dispatch.py routes it to media without the classifier.
# 1.1.0 (2026-12-24) — KIT_PREFIX and describe_kit(): a kit job (hermes-generate-cad-kit.py, sent by
#   hermes-cad-mcp.py's cad_kit_create) returns its assembled view, inside the kit's own folder.
# 1.0.0 (2026-12-22, HermesAgentV7 IMPLEMENTATION_PLAN.md §3d) — initial version.
#
# What the CAD path's separate processes must agree on, in one place:
#   - which chat messages are CAD requests (hermes-dispatch.py routes on it, hermes-media.py acts
#     on it; two copies of this regex would eventually disagree and strand a request)
#   - where a human finds the STL, and what the worker's filename says about it (hermes-media.py and
#     hermes-cad-mcp.py both have to report it)
# Deterministic on purpose, no model call: "design me a bracket" reads as a coding question to a
# topic classifier, and a Fleet Tools request must not depend on that guess.

import re

# `!cad <part>` / `cad: <part>` — the explicit trigger. Always a CAD request.
PREFIX_RE = re.compile(r"^\s*(?:!cad\b[:,]?|cad\s*:)\s*", re.IGNORECASE)
SCAD_RE = re.compile(r"\b(?:open)?scad\b", re.IGNORECASE)
PRINT_RE = re.compile(
    r"\bstls?\b|\b3-?d[\s-]*print(?!ers?\b)|\bprintable\b|\b3-?d\s+(?:model|mesh|object|part)s?\b"
    r"|\bcad\s+(?:model|part|file|design)s?\b", re.IGNORECASE)
MAKE_RE = re.compile(r"\b(?:make|design|create|model|build|generate|print)\b", re.IGNORECASE)
# Things made of dimensions. Organic subjects (a dragon, a figurine) are deliberately absent:
# OpenSCAD is the wrong tool for them, and they fall through to whatever handled them before.
PART_RE = re.compile(
    r"\b(?:adapt[eo]r|bezel|brace|bracket|bushing|cap|case|clamp|clip|coupler|cover|dowel|"
    r"enclosure|faceplate|fixture|flange|foot|gasket|gear|grommet|handle|hinge|holder|hook|"
    r"housing|jig|knob|lid|mount|organi[sz]er|panel|peg|plate|plug|pulley|rack|sleeve|"
    r"shim|spacer|stand|standoff|template|tray|wall\s*plate|washer|wedge)(?:s|es)?\b", re.IGNORECASE)
DIMENSION_RE = re.compile(
    r"\d\s*(?:mm|cm|millimet(?:er|re)s?|centimet(?:er|re)s?|in|inch(?:es)?)\b|\d\s*\"", re.IGNORECASE)
# "a photo of a 3D printed bracket" wants a picture; "how do I 3D print a bracket?" wants an answer.
PICTURE_RE = re.compile(
    r"\b(?:photo|photograph|picture|image|render|rendering|drawing|painting|illustration|sketch|"
    r"video)s?\s+(?:of|showing)\b", re.IGNORECASE)
QUESTION_RE = re.compile(
    r"^\s*(?:how|what|what's|why|which|when|where|who|is|are|does|do|did|should)\b", re.IGNORECASE)

# The operator's STL folder: the top-level `Hermes` share, beside Images/PodCasts/RAGDocs.
# STLs sit directly in it; the .scad, preview and report for each go in SUPPORT_SUBDIR.
OUTPUT_FOLDER = "3D-Prints"
SUPPORT_SUBDIR = "Source"
OUTPUT_LABEL = "\\\\10.129.1.167\\Hermes\\" + OUTPUT_FOLDER


def strip_prefix(text):
    return PREFIX_RE.sub("", text or "", count=1).strip()


def is_cad_request(text):
    text = text or ""
    if is_kit_request(text):
        return bool(kit_job_prompt(text))
    if PREFIX_RE.match(text):
        return bool(strip_prefix(text))
    if PICTURE_RE.search(text) or QUESTION_RE.match(text):
        return False
    if SCAD_RE.search(text) and MAKE_RE.search(text):
        return True
    part, dimension = PART_RE.search(text), DIMENSION_RE.search(text)
    if PRINT_RE.search(text):
        return bool(part or dimension)
    return bool(MAKE_RE.search(text) and part and dimension)


def failure_reason(error):
    """A dead job's error is the script's stderr; the part worth showing is its FAILED line."""
    return (error or "no detail recorded").rsplit("FAILED: ", 1)[-1].strip()


def describe(filename):
    """The operator-facing facts in a worker filename, <what>_<X>x<Y>x<Z>mm_<time>[_<flag>].stl"""
    size = re.search(r"_([\d.]+)x([\d.]+)x([\d.]+)mm_", filename)
    review, warning = "passed", None
    if "_review-fail" in filename:
        review = "failed"
        warning = ("WARNING: the automatic review thinks this does not match your request. Check the "
                   "preview before printing.")
    elif "_unreviewed" in filename:
        review = "not run"
        warning = "The automatic review did not run on this one. Check the preview before printing."
    return {"path": f"{OUTPUT_LABEL}\\{filename}", "review": review, "warning": warning,
            "size_mm": [float(v) for v in size.groups()] if size else None}


# A cad job whose prompt starts with this carries a kit (JSON) for hermes-generate-cad-kit.py, sent by
# hermes-cad-mcp.py's cad_kit_create. A kit job's artifact is its assembled view, named with KIT_VIEW.
KIT_PREFIX = "KIT "
KIT_VIEW = "-assembled-view-do-not-print_"


def describe_kit(artifact):
    """The operator-facing facts for a kit job, from its artifact's name, <folder><KIT_VIEW><size>mm.stl:
    the kit's folder, and whether every fit check and review passed."""
    view = (artifact or "").replace("\\", "/").rsplit("/", 1)[-1]
    folder = view.split(KIT_VIEW, 1)[0]
    fit, review, warning = "passed", "passed", None
    if folder.endswith("_misfit"):
        fit = "failed"
        warning = ("WARNING: some parts still do not fit after every round. Source/kit-report.json in the "
                   "folder lists each failed check; the parts are there to look at, not to print as is.")
    elif folder.endswith("_review-fail"):
        review = "failed"
        warning = ("WARNING: the parts fit, but the automatic review thinks a part does not match its "
                   "recipe. Check Source/assembly.png and each part before printing.")
    elif folder.endswith("_unreviewed"):
        review = "not run"
        warning = "The parts fit; the automatic review did not run on every part. Check them before printing."
    return {"path": f"{OUTPUT_LABEL}\\{folder}", "fit": fit, "review": review, "warning": warning,
            "assembled_view": view, "kit": True}


# `!cadkit <kit file in 3D-Prints>` or `!cadkit {kit JSON}` in chat. Phone keyboards turn quotes into
# curly ones, which JSON does not accept; a kit is never prose, so straightening them changes nothing
# a person meant.
KIT_CHAT_RE = re.compile(r"^\s*!cadkit\b[:,]?\s*", re.IGNORECASE)
STRAIGHTEN = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2018": "'", "\u2019": "'",
                            "\u00a0": " "})


def is_kit_request(text):
    return bool(KIT_CHAT_RE.match(text or ""))


def kit_job_prompt(text):
    """The cad job prompt for a `!cadkit` message, or "" if it names no kit."""
    body = KIT_CHAT_RE.sub("", text or "", count=1).strip().translate(STRAIGHTEN)
    return KIT_PREFIX + body if body else ""
