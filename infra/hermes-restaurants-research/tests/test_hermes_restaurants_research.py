#!/usr/bin/env python3
# Version: 1.0.0
#
# 1.0.0 (2026-12-13) — coverage for hermes-restaurants-research.py 1.0.0 (S49 Build order Phase
# 6): parse_verdict (well-formed "genre | source", case/whitespace normalization, the literal
# "unknown" genre, and malformed/no-pipe model output, all pure-function, no network); then
# process_pending end to end against a real temp SQLite restaurants.db, with tavily_search/
# call_dispatch monkeypatched so no real network or model call happens -- six scenarios in one
# pass (an exact-name match resolving restaurant_id vs. a genuinely new name leaving it None, a
# tavily failure, empty tavily results, a dispatch failure, and a parse failure), confirming each
# lands the right status/proposed_genre/proposed_source_citation and that a search failure or
# empty-results case never even calls dispatch. Also main()'s own TAVILY_API_KEY-required gate.
#
# No network, no model, no service — same guarantee every other test file in this repo states.
#
# Run: python3 infra/hermes-restaurants-research/tests/test_hermes_restaurants_research.py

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
    tmp_db = Path(tempfile.mkdtemp()) / "restaurants.db"
    os.environ["RESTAURANTS_DB"] = str(tmp_db)
    # hermes-restaurants-research.py's own `import hermes_restaurants_common as rc` is a regular
    # import, so this is the first (and only, within this process) time that module gets
    # imported -- RESTAURANTS_DB above is read fresh at that moment. mod.rc below reuses that
    # exact instance rather than loading a second, independent copy.
    mod = load("restaurants_research_under_test", "hermes-restaurants-research.py")
    rc = mod.rc

    check("a well-formed 'genre | source' line parses both fields",
          mod.parse_verdict("italian | Luigi's official site") == ("italian", "Luigi's official site"))
    check("genre is lowercased, source is not, and surrounding whitespace is trimmed on both",
          mod.parse_verdict("  Thai   |  Some Blog Post  ") == ("thai", "Some Blog Post"))
    check("only the first line is considered, extra lines are ignored",
          mod.parse_verdict("bbq | result 1\nextra line the model shouldn't have added")
          == ("bbq", "result 1"))
    genre, reason = mod.parse_verdict("unknown | nothing conclusive in the results")
    check("the literal genre 'unknown' resolves to no genre, not a real answer",
          genre is None and "nothing conclusive in the results" in reason, (genre, reason))
    genre, reason = mod.parse_verdict("I think it's maybe italian but I'm not sure")
    check("a line with no '|' at all fails to parse, rather than guessing a genre",
          genre is None and "Could not parse a verdict" in reason, (genre, reason))

    print("\n[process_pending: six scenarios in one pass, network/model mocked out]")
    conn = rc.connect()
    conn.execute("INSERT INTO restaurants (id,name,created_at,updated_at) VALUES "
                 "('rA1',\"Luigi's Pizza\",'2026-12-13T00:00:00+00:00','2026-12-13T00:00:00+00:00')")
    conn.commit()

    req_happy_known = rc.create_research_request(conn, "Luigi's Pizza", "personA")
    req_happy_new = rc.create_research_request(conn, "Brand New Place", None)
    req_tavily_fails = rc.create_research_request(conn, "Doomed Place", None)
    req_empty_results = rc.create_research_request(conn, "Ghost Town Diner", None)
    req_dispatch_fails = rc.create_research_request(conn, "Ok Search Bad Model", None)
    req_unknown_verdict = rc.create_research_request(conn, "Mystery Spot", None)
    req_malformed_verdict = rc.create_research_request(conn, "Garbled Reply Place", None)

    tavily_calls = []
    dispatch_calls = []

    def fake_tavily_search(query):
        tavily_calls.append(query)
        if "Doomed Place" in query:
            raise Exception("network down")
        if "Ghost Town Diner" in query:
            return []
        return [{"title": "A Result", "url": "https://example.com", "content": "some content"}]

    def fake_call_dispatch(payload):
        dispatch_calls.append(payload)
        name = payload["messages"][1]["content"]
        if "Ok Search Bad Model" in name:
            raise Exception("dispatch 500")
        if "Mystery Spot" in name:
            content = "unknown | nothing conclusive in the results"
        elif "Garbled Reply Place" in name:
            content = "I think it's maybe italian but I'm not sure"
        elif "Luigi's Pizza" in name:
            content = "italian | Luigi's official site"
        elif "Brand New Place" in name:
            content = "mexican | some blog"
        else:
            content = "american | fallback"
        return {"choices": [{"message": {"content": content}}]}

    mod.tavily_search = fake_tavily_search
    mod.call_dispatch = fake_call_dispatch

    stats = mod.process_pending(conn)
    check("2 of the 7 pending requests resolve to a real genre, 5 give up (tavily failure, "
          "empty results, a dispatch failure, an 'unknown' verdict, and a malformed verdict)",
          stats == {"researched": 2, "no_match": 5}, stats)

    def row(request_id):
        return conn.execute(
            "SELECT restaurant_id, proposed_genre, proposed_source_citation, status "
            "FROM restaurant_research_requests WHERE id=?", (request_id,)
        ).fetchone()

    check("an exact normalized-name match resolves restaurant_id to the real local row",
          row(req_happy_known) == ("rA1", "italian", "Luigi's official site", "researched"),
          row(req_happy_known))
    check("a genuinely new name (no local row) still gets a genre, but restaurant_id stays None "
          "-- a brand-new place, not an error",
          row(req_happy_new) == (None, "mexican", "some blog", "researched"), row(req_happy_new))

    tavily_row = row(req_tavily_fails)
    check("a tavily_search exception lands as status='no_match' with proposed_genre left NULL, "
          "and the real exception text is kept as the citation/reason",
          tavily_row[1] is None and tavily_row[3] == "no_match"
          and "Web search failed" in tavily_row[2] and "network down" in tavily_row[2], tavily_row)

    empty_row = row(req_empty_results)
    check("empty tavily results also land as 'no_match' with a distinct, honest reason",
          empty_row[1] is None and empty_row[3] == "no_match"
          and "No web search results found" in empty_row[2], empty_row)

    dispatch_row = row(req_dispatch_fails)
    check("a call_dispatch exception lands as 'no_match' too, with its own real exception text",
          dispatch_row[1] is None and dispatch_row[3] == "no_match"
          and "Genre synthesis failed" in dispatch_row[2] and "dispatch 500" in dispatch_row[2],
          dispatch_row)

    unknown_row = row(req_unknown_verdict)
    check("the model's own explicit 'unknown' verdict lands as 'no_match', never as a fabricated "
          "genre",
          unknown_row[1] is None and unknown_row[3] == "no_match", unknown_row)

    malformed_row = row(req_malformed_verdict)
    check("a malformed (no '|') model reply also lands as 'no_match', not a crash and not a "
          "half-parsed guess",
          malformed_row[1] is None and malformed_row[3] == "no_match"
          and "Could not parse a verdict" in malformed_row[2], malformed_row)

    check("a search failure never even calls the model -- no wasted dispatch call for a request "
          "that already has nothing to synthesize from",
          not any("Doomed Place" in p["messages"][1]["content"] for p in dispatch_calls),
          dispatch_calls)
    check("empty results never call the model either, for the same reason",
          not any("Ghost Town Diner" in p["messages"][1]["content"] for p in dispatch_calls),
          dispatch_calls)
    check("every one of the 7 requests triggered exactly one tavily_search call",
          len(tavily_calls) == 7, tavily_calls)

    check("every request that reached this pass is gone from unresearched_requests' own queue",
          rc.unresearched_requests(conn) == [], rc.unresearched_requests(conn))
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
