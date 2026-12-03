#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-03) — coverage for 1.6.0's is_trusted_citation(): the trusted-podcast auto-decide
# logic is exercised directly (no DB/network needed, same reason it was split out of cmd_scan() in
# the first place) rather than only through a doc comment, so a future edit can't silently narrow or
# widen TRUSTED_PODCAST_SHOWS matching without a test noticing.
#
# 1.0.0 — Offline checks for hermes-rag-source-discovery.py 1.5.0. No network, no model, no service --
# rag.router_chat is stubbed throughout, same "stub everything" rule hermes-guard's own test file
# already follows. First coverage this file has ever had.
#
# The two checks that matter most are the prompt-wording ones: they exist so a future edit can't
# silently reword away the self-reference/fleet-infrastructure exclusions 1.5.0 added -- the exact
# way a prompt could regress without any test noticing otherwise. The rest lock in
# extract_candidates()'s existing parsing/validation behavior, which had zero coverage before this.
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    disc = load("source_discovery_under_test", "hermes-rag-source-discovery.py")
    batch = [(1, "podcasts", "Security Now! Show Notes #900 — **Some Episode**", "some chunk text")]

    print("\n[1.5.0: the two noise exclusions are actually in the prompt the LLM sees]")
    captured = {}

    def capture_chat(messages, **kw):
        captured["system"] = messages[0]["content"]
        return "[]"
    disc.rag.router_chat = capture_chat
    disc.extract_candidates(batch)
    system_prompt = captured["system"]
    check("excludes a passage's own subject (self-referential announcements)",
          "OWN subject" in system_prompt or "own subject" in system_prompt.lower(), system_prompt)
    check("excludes this fleet's own infrastructure (hostnames/services/etc.)",
          "fleet's own infrastructure" in system_prompt, system_prompt)
    check("still asks for JSON-array-only output (unchanged contract)",
          "JSON array" in system_prompt, system_prompt)

    print("\n[existing parsing/validation behavior, unchanged by 1.5.0, now covered for the first time]")

    def reply(text):
        disc.rag.router_chat = lambda messages, **kw: text

    reply(json.dumps([
        {"title": "A Real Paper", "type": "paper", "mention_text": "cites A Real Paper", "passage_index": 0},
    ]))
    out = disc.extract_candidates(batch)
    check("a well-formed item is kept", out == [
        {"title": "A Real Paper", "type": "paper", "mention_text": "cites A Real Paper", "passage_index": 0},
    ], out)

    reply(json.dumps([
        {"title": "Bad Type", "type": "not-a-real-type", "mention_text": "x", "passage_index": 0},
        {"title": "Bad Index", "type": "book", "mention_text": "x", "passage_index": 99},
        {"title": "", "type": "book", "mention_text": "x", "passage_index": 0},
        {"type": "book", "mention_text": "x", "passage_index": 0},
    ]))
    check("an invalid type/out-of-range index/empty or missing title are all dropped",
          disc.extract_candidates(batch) == [])

    reply("not json at all, no array here")
    check("a response with no JSON array returns [] rather than raising",
          disc.extract_candidates(batch) == [])

    reply("[this is not valid json]")
    check("a malformed JSON array returns [] rather than raising",
          disc.extract_candidates(batch) == [])

    def boom(messages, **kw):
        raise OSError("connection refused")
    disc.rag.router_chat = boom
    check("an unreachable router returns None (distinct from [] -- chunks stay unscanned, not "
          "silently marked empty)", disc.extract_candidates(batch) is None)

    print("\n[1.6.0: trusted-podcast citations are recognized for auto-decide]")
    check("Security Now! citation in the podcasts corpus is trusted",
          disc.is_trusted_citation("podcasts", "Security Now! #900 — Some Episode (2026-12-01)"))
    check("Intelligent Machines citation in the podcasts corpus is trusted",
          disc.is_trusted_citation("podcasts", "Intelligent Machines #42 — Some Episode"))
    check("an untrusted show (TBRH) in the podcasts corpus is not trusted",
          not disc.is_trusted_citation("podcasts", "Tech Brew Ride Home (2026-12-01)"))
    check("a trusted show's name is not enough outside the podcasts corpus",
          not disc.is_trusted_citation("feeds", "Security Now! #900 — Some Episode"))
    check("a citation merely mentioning a trusted show's name mid-string does not match "
          "(startswith, not a substring search)",
          not disc.is_trusted_citation("podcasts", "A recap of Security Now! #900"))

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
