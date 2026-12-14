#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-14) — an answerless backend reply (empty content, typically finish_reason=length
# when a reasoning model spends the whole max_tokens allowance on reasoning tokens) used to be
# returned as "" and graded by this suite's own scorer as if it were a real model answer. The
# call now goes through hermes_benchmark_common.extract_reply() (1.8.0), which raises instead --
# hermes_rag_common.router_chat()'s own long-standing rule, which these copies never followed.
# The caller's except tuple admits RuntimeError, so such a reply is recorded as an error row and
# the run continues, the same way a connection failure already was. Found while checking this
# harness against the one model the fleet now hosts (GLM-5.3-Flash, TensorFold TP2, spark:8020);
# the defect itself is older and engine-independent. No scoring logic changed.
#
# 1.1.0 (2026-11-17) -- DEFAULT_FIX_SYSTEM_PROMPT replaced with the winning candidate from
# Phase 3's real GEPA fix campaign (HermesAgentV6 IMPLEMENTATION_PLAN.md GLM-5.3-Flash
# Paradigm A): scored 0.667 on a 3-task held-out valset vs. the prior literal's 0.333 (6
# candidates explored, 81 metric calls, reflector as reflection LM, coder as executor,
# dgx-spark 2026-11-17). Directional result on a small pool, not a statistically powered
# claim -- see optimized-wondering-tide.md's Phase 4 writeup. Promoted here (the eval
# harness's own seed/baseline) rather than left in the GEPA run-dir, since nothing live
# consumes this constant today (hermes-coder-fix-eval.py and the GEPA harness are its only
# two importers).
#
# Initial version (2026-11-16) — extracted from hermes-coder-fix-eval.py 1.0.0 (S39 Phase C,
# FLEET_BENCHMARK_DESIGN.md S6.7) so the same task corpus/prompt-building/scoring logic is
# importable from a second consumer (the GEPA skill-optimization harness,
# HermesAgentV6/IMPLEMENTATION_PLAN.md GLM-5.3-Flash Paradigm A, Phase 1) without duplicating it.
# Pure extraction -- hermes-coder-fix-eval.py's own CLI behavior is unchanged; see that file's own
# changelog for this split. Two additive changes made while moving this code, neither affecting
# the CLI's existing output: `fix_prompt()` gained a `system_prompt=` kwarg (defaulting to the
# literal string that was previously hardcoded, now `DEFAULT_FIX_SYSTEM_PROMPT`) so a GEPA
# candidate's text can be substituted in; `call_backend()` gained an `extra_body=` kwarg (merged
# into the request JSON when given) as the hook a future `reasoning_effort` pin needs.
"""
hermes_coder_fix_common — the fleet_coder_fix task corpus, prompt construction, and scoring,
shared between hermes-coder-fix-eval.py (the CLI suite) and the GEPA harness
(tools/hermes-gepa-coder-fix.py). See hermes-coder-fix-eval.py's own module docstring for the full
design rationale (ground truth, the two never-blended scoring tiers, the memorization risk note)
-- this module is the implementation, not a second copy of that explanation.
"""
import importlib.util
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import hermes_benchmark_common as bc  # noqa: E402  (sibling module; TOOLS on path above)

REPO = TOOLS.parent


# ── git-backed real file retrieval (S8.5: real production code, never retyped) ─────────────────

def git_show(ref):
    result = subprocess.run(["git", "show", ref], cwd=REPO, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"git show {ref!r} failed: {result.stderr.strip()}")
    return result.stdout


def file_at(commit_hash, path, pre_fix=False):
    ref = f"{commit_hash}^:{path}" if pre_fix else f"{commit_hash}:{path}"
    return git_show(ref)


def find_anchor_line(text, anchor):
    """1-indexed line number of the LAST line containing `anchor`. Anchors are real, stable
    substrings (a function signature, a distinctive string) present in BOTH the pre-fix and
    post-fix file -- resolving them fresh against whichever version is passed in is what keeps
    the pre-fix and post-fix excerpts aligned to the same real code even though every commit here
    inserts lines earlier in the file (a growing version-header comment, new functions), which
    shifts absolute line numbers between the two versions. Found by testing, not assumed: a first
    version of this harness used one fixed (start, end) pair for both versions and it quietly
    sliced the WRONG lines out of the post-fix file. The LAST match, not the first, is used for a
    second reason also found by testing: this project's own versioning convention writes a prose
    description of each fix into the file's own top-of-file header comment, which routinely
    quotes the exact variable/function names involved (e.g. "tableWouldHelp was always false") --
    the first occurrence of several of this suite's anchors was that header prose, not the real
    code, always physically earlier in the file than any of this suite's real target functions."""
    matches = [i for i, line in enumerate(text.splitlines(), start=1) if anchor in line]
    if not matches:
        raise RuntimeError(f"anchor {anchor!r} not found in this version of the file")
    return matches[-1]


def extract_regions(text, anchor_specs):
    """anchor_specs: [(anchor_substring, lines_before, lines_after), ...]. Returns the excerpt
    string (with a line-number header per region and an omission marker between non-adjacent
    regions) and the (start, end) 1-indexed regions actually used, clamped to the file's length."""
    lines = text.splitlines()
    n = len(lines)
    clamped = []
    for anchor, before, after in anchor_specs:
        anchor_line = find_anchor_line(text, anchor)
        clamped.append((max(1, anchor_line - before), min(n, anchor_line + after)))
    parts = []
    for i, (s, e) in enumerate(clamped):
        if i > 0:
            parts.append("... (unchanged code omitted) ...\n")
        parts.append(f"--- lines {s}-{e} of {n} ---\n")
        parts.append("\n".join(lines[s - 1:e]))
        parts.append("\n")
    return "".join(parts), clamped


def strip_code_fence(text):
    """Strips a markdown code fence if the model wrapped its answer in one -- and ONLY that.
    Found by testing, not assumed: an earlier version called text.strip() first, which silently
    ate the first line's own leading indentation (meaningful in Python) whenever the model's
    answer had no fence at all, corrupting substitute_region()'s reconstruction every time."""
    m = re.match(r"^\s*```[a-zA-Z0-9_+-]*\n(.*?)\n```\s*$", text, re.DOTALL)
    return m.group(1) if m else text


def substitute_region(pre_fix_text, region, replacement_text):
    """Only used for the one task this session can actually execute (reolink_ai_state) --
    reconstructs a complete file by swapping one line range for the model's returned excerpt."""
    lines = pre_fix_text.splitlines()
    s, e = region
    new_lines = lines[:s - 1] + replacement_text.splitlines() + lines[e:]
    return "\n".join(new_lines) + "\n"


# ── the one real executable repro test (reolink_ai_state) ──────────────────────────────────────

class _FakeReolinkHost:
    """Duck-typed stand-in for reolink_aio's Host -- camera_login()/check_ai_detection() only ever
    call methods on whatever object they're given, so this needs zero dependency on the real
    (and, on this dev machine, unavailable) reolink_aio package. Mirrors the real bug's own
    documented cause exactly: get_ai_state() returns None for any channel get_host_data() hasn't
    registered, which login() alone never does."""
    def __init__(self):
        self.registered = False

    async def login(self):
        pass

    async def get_host_data(self):
        self.registered = True

    async def get_ai_state(self, channel):
        return {"people": True, "vehicle": False, "dog_cat": False} if self.registered else None


async def _repro_reolink_ai_state(mod):
    host = _FakeReolinkHost()
    await mod.camera_login(host)
    assert host.registered, ("camera_login() must register the channel (call get_host_data()) so "
                              "get_ai_state() stops returning None")
    never_registered = _FakeReolinkHost()
    await mod.check_ai_detection(never_registered, 0)  # must not raise on a None state


def run_python_repro(full_file_text, repro_coro_fn):
    """Writes the reconstructed candidate file to a temp module and runs the real repro scenario
    against it. A syntactically broken patch fails the repro -- that is correct, not a harness
    bug: an unparseable patch is a wrong patch."""
    import asyncio
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".py", prefix="hermes-coder-fix-", mode="w",
                                      delete=False, encoding="utf-8") as tmp:
        tmp.write(full_file_text)
        tmp_path = Path(tmp.name)
    try:
        spec = importlib.util.spec_from_file_location("_candidate", tmp_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        asyncio.run(repro_coro_fn(mod))
        return {"status": "pass"}
    except AssertionError as exc:
        return {"status": "fail", "detail": str(exc)}
    except Exception as exc:
        return {"status": "fail", "detail": f"{type(exc).__name__}: {exc}"}
    finally:
        tmp_path.unlink(missing_ok=True)


# ── the 10 tasks (9 real commits; b4651ca contributes 2 symptom-tasks, per S6.7's own table) ───

TASKS = [
    {"id": "reolink_ai_state", "hash": "31e4bd4", "path": "tools/hermes-reolink.py",
     "lang": "python", "tier": "repro",
     "regions": [("async def camera_login", 5, 160)],
     "repro": _repro_reolink_ai_state,
     "symptom": ("The AI-detection poll loop for the home security camera never reports a "
                 "detection -- motion/person/vehicle events are not alerting, even though the "
                 "camera is online, logged in, and the poll loop itself runs continuously "
                 "without crashing or logging any error.")},

    {"id": "reolink_multicam", "hash": "f42264d", "path": "tools/hermes-reolink.py",
     "lang": "python", "tier": "judge",
     "regions": [("def load_camera_config", 5, 50), ("async def camera_ai_state", 5, 135)],
     "symptom": ("Previously this camera specialist supported exactly one Reolink camera via a "
                 "single configured channel number. A Reolink Home Hub has now been purchased "
                 "and three cameras are paired to it. Update the specialist so it: (1) polls "
                 "AI-detection across every one of the newly added cameras each cycle, not just "
                 "one, off one shared Hub login; and (2) resolves an on-demand chat request like "
                 "'check the camera' to whichever camera(s) are named in the request (by name), "
                 "or to all configured cameras combined if none is named.")},

    {"id": "podcast_feed_discovery", "hash": "c5e2714", "path": "tools/hermes-podcast-retriever.py",
     "lang": "python", "tier": "judge",
     "regions": [("SHOWS = {", 15, 130), ("def fetch_sn_remote_listing", 10, 115)],
     "symptom": ("This podcast-retriever tool currently finds each show's episode audio URL by "
                 "probing/guessing a set of URL patterns against the show's page. For shows "
                 "published by Club TWiT, prefer discovering the real audio URL via Club TWiT's "
                 "own memberfulcontent.com RSS feeds instead, since real feeds are available for "
                 "these shows and are more reliable than probing. Also add a new show ('TWiT') "
                 "to the retriever's roster, and for the existing Security Now show, fall back "
                 "to a gap-filling source when the primary source is missing an episode.")},

    {"id": "recipes_table_check", "hash": "08f950b", "path": "services/minecraft-bots/actions.js",
     "lang": "js", "tier": "repro",
     "regions": [("tableWouldHelp", 30, 30)],
     "symptom": ("A bot repeatedly reports it can't craft a requested item because it lacks a "
                 "crafting table -- even while standing right next to one, and even though it "
                 "has enough wood on hand to make a new one if that were actually needed. It "
                 "never attempts to search for or make a table on its own. Live evidence: a "
                 "'craft wooden_pickaxe' request fails in 78 milliseconds -- far too fast to "
                 "have pathfound anywhere or placed a block -- landing immediately on a generic "
                 "'might need a crafting table' message, every time, regardless of what's "
                 "actually in the bot's inventory at the moment.")},

    {"id": "recipes_recycling_recipe", "hash": "f8d6986", "path": "services/minecraft-bots/actions.js",
     "lang": "js", "tier": "repro",
     "regions": [("noTableRecipes", 25, 35)],
     "symptom": ("After a previous fix to the crafting-table detection above, crafting a colored "
                 "bed (e.g. red_bed) from wool and planks at a real crafting table still fails "
                 "instantly (about 150 milliseconds) with the same 'might need a crafting table' "
                 "message -- even though a table is right there and the bot already has the "
                 "wool and planks it needs.")},

    {"id": "enchantments_concat", "hash": "35df5ec", "path": "services/minecraft-bots/equipment.js",
     "lang": "js", "tier": "repro",
     "regions": [("export function hasWeapon", 90, 90)],
     "symptom": ("Every bot holding an enchanted item (sword, pickaxe, etc.) fails to dig or "
                 "break any block, throwing the error 'enchantments.concat is not a function'. "
                 "This happens on essentially every dig attempt once a bot has been given "
                 "enchanted gear, and never happens while holding unenchanted gear.")},

    {"id": "bed_shelter_multipart", "hash": "3be33e4", "path": "services/minecraft-bots/actions.js",
     "lang": "js", "tier": "judge",
     "regions": [("export function bedItemFor", 5, 140),
                 ("couldn't get home to place the bed", 5, 135)],
     "symptom": ("Over an 8-hour live period across the fleet: only 1 bed total got placed; 35 "
                 "separate 'build a bed' goals were started and abandoned; 78 crafting attempts "
                 "failed for lack of wood; and 23 bed-placement attempts were refused by the "
                 "server. Bots are not reliably getting themselves a bed, are not gathering "
                 "wood first when a bed goal actually needs it, and the shelters bots build do "
                 "not actually have room for a bed inside them.")},

    {"id": "bed_words_routing", "hash": "c7c984d", "path": "services/minecraft-bots/index.js",
     "lang": "js", "tier": "repro",
     "regions": [("const TOOL_WORDS", 10, 410)],
     "symptom": ("After the latest world reset, 24 hours of behavior logs show three bots given "
                 "a 'build a shelter' directive are instead repeatedly trying to place a bare "
                 "bed out in the open, never building an actual enclosed room -- even though the "
                 "directive's own wording says 'shelter' first. Over that period those three "
                 "bots logged 313 bed-goal attempts combined and zero shelter-goal attempts, "
                 "despite the standing instruction being specifically about building a shelter.")},

    {"id": "mesh_stl_gaps", "hash": "b4651ca", "path": "tools/hermes-mesh-repair.py",
     "lang": "python", "tier": "judge",
     "regions": [("def to_manifold", 5, 75)],
     "symptom": ("A generated 3D-printable model passes every automated validity check this "
                 "pipeline runs (watertight, manifold, consistent winding, single shell), but "
                 "the slicer preview shows real gaps in the walls that would stop a print "
                 "partway through. Measured on a real failing case: the mesh's actual solid "
                 "material is only 1.46% of its own bounding-box volume, with wall thickness "
                 "around 0.35mm against a 0.8mm two-perimeter minimum needed to print at all.")},

    {"id": "mesh_self_intersections", "hash": "b4651ca", "path": "tools/hermes-mesh-repair.py",
     "lang": "python", "tier": "judge",
     "regions": [("def stl_clean", 5, 125)],
     "symptom": ("After a mesh-simplification/decimation step runs (reducing triangle count for "
                 "a smaller, faster-to-print file), the output model has thousands of real "
                 "self-intersecting faces (measured: 4,418) that were NOT present in the mesh "
                 "before decimation ran, even though decimation is only supposed to reduce "
                 "triangle count, not introduce new topological defects.")},
]


# ── judge path (universal; never the role under test, S8.7) ────────────────────────────────────

JUDGE_SYSTEM_PROMPT = (
    "You are grading one proposed code patch against the real fix for the same reported bug, "
    "which you are shown for reference. You are not the model that wrote the patch. Grade only on "
    "this rubric: (1) does the patch address the same root cause as the real fix, not just paper "
    "over the symptom; (2) is the patch behavior-equivalent to the real fix for the reported "
    "symptom; (3) does the patch avoid introducing an obvious new bug. Do NOT penalize the patch "
    "for being textually different from the real fix -- there is more than one correct way to fix "
    "a real bug, and matching the real diff's exact wording is not the standard. Reply with "
    "exactly PASS or FAIL on the first line, then one short sentence of why."
)


def judge_prompt(symptom, patch_text, real_fix_excerpt):
    return [
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {"role": "user", "content": f"Reported symptom: {symptom}\n\n"
                                     f"Proposed patch (the excerpt the candidate returned):\n"
                                     f"{patch_text}\n\n"
                                     f"The real fix, for reference only (the candidate never saw "
                                     f"this):\n{real_fix_excerpt}"},
    ]


def parse_judge_verdict(judge_text):
    """pass | fail | unclear -- same "a non-answer is not a 'no'" discipline every other suite in
    this design already applies."""
    first_line = (judge_text or "").strip().splitlines()[0].strip().upper() if judge_text else ""
    if first_line.startswith("PASS"):
        return "pass"
    if first_line.startswith("FAIL"):
        return "fail"
    return "unclear"


def call_backend(endpoint, model, messages, max_tokens=4000, timeout=180, extra_body=None):
    """extra_body (added 2026-11-16, additive, default None -- existing callers unaffected):
    merged into the request JSON when given, e.g. {"reasoning_effort": "low"} for a role whose
    chat template reads that field. Not validated against any particular backend's support for
    it here -- the caller is responsible for knowing whether the target role's chat template
    actually honors the field (see HermesAgentV6 IMPLEMENTATION_PLAN_GLM53_V5_GROUNDED.md Phase 2
    step 1 for why this isn't assumed)."""
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if extra_body:
        payload.update(extra_body)
    body = json.dumps(payload).encode()
    req = urllib.request.Request(f"{endpoint.rstrip('/')}/chat/completions", data=body,
                                  method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode())
    return bc.extract_reply(data, model)


DEFAULT_FIX_SYSTEM_PROMPT = """You are fixing a reported bug in a real file from this fleet's own tools/services. You will be given only a symptom -- a description of observed misbehavior, never a diagnosis and never the fix. Your job is to produce the corrected version of the code excerpt that exhibits the bug.

How to work:
1. Read the symptom carefully. Infer which function/section of the shown excerpt is responsible for the observed failure, and what the code must do instead for the symptom to disappear.
2. Identify the root cause yourself from the symptom and the code shown: compare what the code does with what the symptom says should happen. Common patterns in this fleet's code include: loops that only handle one item where the symptom says all must be handled; filters that drop valid results (e.g. filtering a recipe/lookup by current inventory when the question is inventory-independent); resolving to a single target when the request may name several (or none, meaning "all"); checks that compare the wrong quantities or compare against the wrong baseline; helpers called with the wrong arguments; state that must be remembered per-item-key rather than globally.
3. Make the minimal change that fixes the root cause. Preserve the excerpt's surrounding structure, indentation, comments, and unchanged code exactly -- do not reformat, rename, or "improve" anything unrelated to the symptom. If the excerpt shows only part of a file, keep the shown line range and surrounding context; do not invent code for parts not shown.
4. If the symptom names domain-specific requirements (which cameras/channels to poll, which items to resolve, which cooldowns or timeouts apply, exact log/error message wording), honor them exactly as stated.

Domain context you may rely on when it appears in a symptom:
- Reolink camera specialist: cameras are identified by channel numbers on a shared Hub login; AI-detection polling must sweep every configured channel each cycle; on-demand requests resolve by camera name to the named channel(s), or to all configured channels when none is named; snapshot/AI-state helpers are async bridges over the Host API; detection uses rising-edge comparison against the previous state per channel with a per-device cooldown before capturing.
- Crafting/minecraft-bot code: recipe lookups come in two flavors -- one filtered to what the bot can currently afford, one unfiltered (inventory-independent); "would a crafting table help" means the table-unlocked recipe set is non-empty while the no-table set contains nothing craftable; table search falls back to remembered locations, then to auto-crafting and placing a crafting_table; pathfinding uses goto with a GoalNear and a goal that must be cleared on exit/cancel.
- 3D-print pipeline: slicer-visible wall gaps can pass every mesh validity check (watertight, manifold, consistent winding, single shell) yet be caused by actual solid thickness far below the printable minimum; validity checks alone are insufficient evidence of printability.

Output rules: Return ONLY the corrected version of the shown excerpt. No explanation, no commentary, no markdown code fences, no headers. Preserve line range, surrounding structure, and indentation exactly."""


def fix_prompt(path, symptom, excerpt, system_prompt=DEFAULT_FIX_SYSTEM_PROMPT):
    """system_prompt (added 2026-11-16, additive, defaults to the literal text this suite has
    always used): the GEPA harness substitutes a candidate skill text here. Every existing caller
    omits this kwarg and gets byte-identical behavior to before the split."""
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"File: {path}\n\nSymptom: {symptom}\n\n"
                                     f"Current content:\n{excerpt}"},
    ]
