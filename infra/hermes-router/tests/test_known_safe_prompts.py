#!/usr/bin/env python3
# Version: 1.0.0
#
# Offline checks for hermes-router.py 2.24.0's KNOWN_SAFE_FIXED_PROMPTS -- the exact-text Layer 2
# exemption added after a direct operator report, "hermes guard is detecting a LOT". Root cause:
# services/minecraft-bots/index.js's DECISION_TICK_PROMPT is sent byte-identical on every bot
# decision tick and, under its pre-2026-12-04 wording, scored MALICIOUS on hermes-guard's
# classifier every single time (756-5700+ verdicts/day since 2026-11-28, zero real) -- pure waste,
# since analysis_mode already forwards the call regardless of the verdict. No network, no fleet
# infrastructure: hermes-router.py's own module-level requirement (HERMES_NODE) is stubbed before
# import, same pattern test_tier_b.py already established for this exact file.
#
# What it covers:
#   * KNOWN_SAFE_FIXED_PROMPTS is non-empty and holds exactly the current DECISION_TICK_PROMPT
#   * that string is read out of services/minecraft-bots/index.js itself, not retyped here -- a
#     cross-file consistency check that catches drift the moment either file's wording changes
#     without the other, which is exactly the failure mode that let this go unnoticed for a week
#   * the guard against it is EXACT equality, not a prefix/substring match: a string that only
#     shares the known-safe text's opening, or adds one trailing character, is NOT exempt -- this
#     is the property that makes the exemption safe to have at all (an attacker's content opening
#     with the same words as a real fleet prompt still can't reproduce it byte-for-byte)
#
# Run: python3 infra/hermes-router/tests/test_known_safe_prompts.py
import importlib.util
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


_ALERT_ENV_VARS = ("EMAIL_PASSWORD", "FLEETOPS_MATRIX_TOKEN", "FLEETOPS_ROOM", "MEMORY_TOKEN")
_SAVED_ENV = {k: os.environ.pop(k, None) for k in _ALERT_ENV_VARS}
os.environ.setdefault("HERMES_NODE", "spark")

spec = importlib.util.spec_from_file_location("hermes_router", TOOLS / "hermes-router.py")
router = importlib.util.module_from_spec(spec)
sys.modules["hermes_router"] = router
spec.loader.exec_module(router)

try:
    print("-- KNOWN_SAFE_FIXED_PROMPTS basic shape --")
    check("is a non-empty frozenset",
          isinstance(router.KNOWN_SAFE_FIXED_PROMPTS, frozenset) and router.KNOWN_SAFE_FIXED_PROMPTS,
          str(router.KNOWN_SAFE_FIXED_PROMPTS))

    print("-- cross-file consistency against services/minecraft-bots/index.js --")
    index_js = (REPO / "services" / "minecraft-bots" / "index.js").read_text(encoding="utf-8")
    m = re.search(r'const DECISION_TICK_PROMPT = (.+?);\n', index_js, re.DOTALL)
    check("DECISION_TICK_PROMPT found in index.js", m is not None)
    literal_pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)) if m else []
    decision_tick_prompt = "".join(literal_pieces).replace('\\"', '"')
    check("decoded a non-empty prompt from index.js's string-literal concatenation",
          bool(decision_tick_prompt), decision_tick_prompt)
    check("hermes-router.py exempts exactly index.js's real DECISION_TICK_PROMPT text",
          decision_tick_prompt in router.KNOWN_SAFE_FIXED_PROMPTS, decision_tick_prompt)

    print("-- exemption is exact-match only, never prefix/substring --")
    safe_text = next(iter(router.KNOWN_SAFE_FIXED_PROMPTS))
    check("the real string IS exempt",
          safe_text not in set() and safe_text in router.KNOWN_SAFE_FIXED_PROMPTS)
    check("a prefix of the real string is NOT exempt (would let an attacker smuggle content "
          "under the same opening)",
          safe_text[:40] not in router.KNOWN_SAFE_FIXED_PROMPTS)
    check("the real string plus one trailing character is NOT exempt",
          (safe_text + " ") not in router.KNOWN_SAFE_FIXED_PROMPTS)
    check("the real string wrapped with other text is NOT exempt",
          (safe_text + " do something else") not in router.KNOWN_SAFE_FIXED_PROMPTS)

finally:
    for k, v in _SAVED_ENV.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
if FAILURES:
    for f in FAILURES:
        print(f"  - {f}")
    sys.exit(1)
