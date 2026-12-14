#!/usr/bin/env python3
# Version: 1.0.0
#
# 1.0.0 (2026-12-13) — coverage for hermes-fitness-research.py 1.0.0 (S50 Build order Phase 3):
# parse_verdict (well-formed "VALUE | SOURCE", case/whitespace normalization, the literal
# "unknown" value, a non-numeric left side, and a parseable-but-non-positive number, all
# pure-function, no network); then process_pending end to end against a real temp SQLite
# fitness.db, with tavily_search/call_dispatch monkeypatched so no real network or model call
# happens -- the Compendium-first shortcut (an exact existing-name match skips both entirely) plus
# the same five failure shapes hermes-restaurants-research.py's own test file already covers for
# its sibling tool (a tavily failure, empty tavily results, a dispatch failure, an "unknown"
# verdict, and a malformed verdict), plus one fitness-specific case (a non-positive MET value).
# Also main()'s own TAVILY_API_KEY-required gate.
#
# No network, no model, no service — same guarantee every other test file in this repo states.
#
# Run: python3 infra/hermes-fitness/tests/test_hermes_fitness_research.py

import importlib.util
import os
import sys
import tempfile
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
    spec.loader.exec_module(mod)
    return mod


def main():
    print("\n[parse_verdict: pure function, no network]")
    tmp_db = Path(tempfile.mkdtemp()) / "fitness.db"
    os.environ["FITNESS_DB"] = str(tmp_db)
    # hermes-fitness-research.py's own `import hermes_fitness_common as fc` is a regular import,
    # so this is the first (and only, within this process) time that module gets imported --
    # FITNESS_DB above is read fresh at that moment. mod.fc below reuses that exact instance
    # rather than loading a second, independent copy.
    mod = load("fitness_research_under_test", "hermes-fitness-research.py")
    fc = mod.fc

    check("a well-formed 'VALUE | SOURCE' line parses both fields",
          mod.parse_verdict("7.5 | pacompendium.com result 1") == (7.5, "pacompendium.com result 1"))
    check("surrounding whitespace is trimmed on both sides",
          mod.parse_verdict("  9.8   |  Some Blog Post  ") == (9.8, "Some Blog Post"))
    check("only the first line is considered, extra lines are ignored",
          mod.parse_verdict("6.0 | result 1\nextra line the model shouldn't have added")
          == (6.0, "result 1"))
    value, reason = mod.parse_verdict("unknown | nothing conclusive in the results")
    check("the literal value 'unknown' resolves to no MET value, not a real answer",
          value is None and "nothing conclusive in the results" in reason, (value, reason))
    value, reason = mod.parse_verdict("I think it's maybe 7 but I'm not sure")
    check("a line with no '|' at all fails to parse, rather than guessing a value",
          value is None and "Could not parse a verdict" in reason, (value, reason))
    value, reason = mod.parse_verdict("moderate | some source")
    check("a non-numeric left side fails to parse too, rather than guessing a value",
          value is None and "Could not parse a MET value" in reason, (value, reason))
    value, reason = mod.parse_verdict("-3.0 | some source")
    check("a parseable but non-positive MET value is refused, not accepted as-is",
          value is None and "non-positive" in reason, (value, reason))

    print("\n[process_pending: the Compendium-first shortcut plus six scenarios, "
          "network/model mocked out]")
    conn = fc.connect()
    now = "2026-12-13T00:00:00+00:00"
    conn.execute(
        "INSERT INTO exercise_types (id, name, category, met_value, input_mode, "
        "default_duration_minutes, status, source, source_citation, created_at) VALUES "
        "('et1', 'Rock Climbing', 'Climbing', 8.0, 'duration_only', 30, 'approved', "
        "'compendium', 'Some Compendium Citation', ?)", (now,))
    conn.commit()

    req_compendium_match = fc.create_research_request(conn, "Rock Climbing", None)
    req_happy_new = fc.create_research_request(conn, "Brand New Activity", None)
    req_tavily_fails = fc.create_research_request(conn, "Doomed Activity", None)
    req_empty_results = fc.create_research_request(conn, "Ghost Town Workout", None)
    req_dispatch_fails = fc.create_research_request(conn, "Ok Search Bad Model", None)
    req_unknown_verdict = fc.create_research_request(conn, "Mystery Exercise", None)
    req_malformed_verdict = fc.create_research_request(conn, "Garbled Reply Activity", None)
    req_nonpositive_verdict = fc.create_research_request(conn, "Negative MET Activity", None)

    tavily_calls = []
    dispatch_calls = []

    def fake_tavily_search(query):
        tavily_calls.append(query)
        if "Doomed Activity" in query:
            raise Exception("network down")
        if "Ghost Town Workout" in query:
            return []
        return [{"title": "A Result", "url": "https://example.com", "content": "some content"}]

    def fake_call_dispatch(payload):
        dispatch_calls.append(payload)
        name = payload["messages"][1]["content"]
        if "Ok Search Bad Model" in name:
            raise Exception("dispatch 500")
        if "Mystery Exercise" in name:
            content = "unknown | nothing conclusive in the results"
        elif "Garbled Reply Activity" in name:
            content = "strenuous | some source"
        elif "Negative MET Activity" in name:
            content = "-2.0 | some blog"
        elif "Brand New Activity" in name:
            content = "6.3 | some blog"
        else:
            content = "5.0 | fallback"
        return {"choices": [{"message": {"content": content}}]}

    mod.tavily_search = fake_tavily_search
    mod.call_dispatch = fake_call_dispatch

    stats = mod.process_pending(conn)
    check("2 of the 8 pending requests resolve to a real MET value (the Compendium match plus "
          "one real websearch success), 6 give up (tavily failure, empty results, a dispatch "
          "failure, an 'unknown' verdict, a malformed verdict, and a non-positive value)",
          stats == {"researched": 2, "no_match": 6}, stats)

    def row(request_id):
        return conn.execute(
            "SELECT proposed_met_value, proposed_source_citation, status FROM "
            "exercise_research_requests WHERE id=?", (request_id,)
        ).fetchone()

    compendium_row = row(req_compendium_match)
    check("an exact existing-name match proposes that row's own met_value, citation noting the "
          "match, status='researched'",
          compendium_row[0] == 8.0 and compendium_row[2] == "researched"
          and "Rock Climbing" in compendium_row[1] and "Some Compendium Citation" in compendium_row[1],
          compendium_row)
    check("the Compendium-match shortcut never calls tavily_search or call_dispatch at all",
          not any("Rock Climbing" in q for q in tavily_calls)
          and not any("Rock Climbing" in p["messages"][1]["content"] for p in dispatch_calls),
          (tavily_calls, dispatch_calls))

    check("a genuinely new name with a real websearch success gets a MET value too",
          row(req_happy_new) == (6.3, "some blog", "researched"), row(req_happy_new))

    tavily_row = row(req_tavily_fails)
    check("a tavily_search exception lands as status='no_match' with proposed_met_value left "
          "NULL, and the real exception text is kept as the citation/reason",
          tavily_row[0] is None and tavily_row[2] == "no_match"
          and "Web search failed" in tavily_row[1] and "network down" in tavily_row[1], tavily_row)

    empty_row = row(req_empty_results)
    check("empty tavily results also land as 'no_match' with a distinct, honest reason",
          empty_row[0] is None and empty_row[2] == "no_match"
          and "No web search results found" in empty_row[1], empty_row)

    dispatch_row = row(req_dispatch_fails)
    check("a call_dispatch exception lands as 'no_match' too, with its own real exception text",
          dispatch_row[0] is None and dispatch_row[2] == "no_match"
          and "MET synthesis failed" in dispatch_row[1] and "dispatch 500" in dispatch_row[1],
          dispatch_row)

    unknown_row = row(req_unknown_verdict)
    check("the model's own explicit 'unknown' verdict lands as 'no_match', never as a fabricated "
          "MET value",
          unknown_row[0] is None and unknown_row[2] == "no_match", unknown_row)

    malformed_row = row(req_malformed_verdict)
    check("a well-formed pipe with a non-numeric left side also lands as 'no_match', not a "
          "crash and not a half-parsed guess",
          malformed_row[0] is None and malformed_row[2] == "no_match"
          and "Could not parse a MET value" in malformed_row[1], malformed_row)

    nonpositive_row = row(req_nonpositive_verdict)
    check("a parseable but non-positive model verdict also lands as 'no_match', never a "
          "zero-or-negative MET value reaching the operator's queue",
          nonpositive_row[0] is None and nonpositive_row[2] == "no_match"
          and "non-positive" in nonpositive_row[1], nonpositive_row)

    check("a search failure never even calls the model -- no wasted dispatch call for a request "
          "that already has nothing to synthesize from",
          not any("Doomed Activity" in p["messages"][1]["content"] for p in dispatch_calls),
          dispatch_calls)
    check("empty results never call the model either, for the same reason",
          not any("Ghost Town Workout" in p["messages"][1]["content"] for p in dispatch_calls),
          dispatch_calls)
    check("every one of the 7 non-Compendium-matched requests triggered exactly one "
          "tavily_search call",
          len(tavily_calls) == 7, tavily_calls)

    check("every request that reached this pass is gone from unresearched_requests' own queue",
          fc.unresearched_requests(conn) == [], fc.unresearched_requests(conn))
    check("a second pass over the same (now-empty) queue is a true no-op",
          mod.process_pending(conn) == {"researched": 0, "no_match": 0})

    conn.close()

    print("\n[main(): the TAVILY_API_KEY-required gate]")
    check("TAVILY_API_KEY was never set in this test process, so the module read it as empty",
          mod.TAVILY_API_KEY == "", mod.TAVILY_API_KEY)
    try:
        mod.main()
        check("main() exits before touching anything when TAVILY_API_KEY is missing", False,
              "main() returned instead of exiting")
    except SystemExit as exc:
        check("main() exits before touching anything when TAVILY_API_KEY is missing",
              str(exc) == "TAVILY_API_KEY is required", exc)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
