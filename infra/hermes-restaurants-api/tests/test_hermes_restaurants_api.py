#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-13) — coverage for hermes-restaurants-api.py 1.1.0 (S49 Phase 5): the three new
# /sync/push write shapes. updated_restaurants/updated_people, over a real HTTP round trip -- a
# batch mixing a valid version-matched edit, a stale-retry of the same now-outdated
# base_sync_version, and a malformed row, confirming only the valid one applies and the other
# two are skipped without aborting the batch; then a follow-up /sync/pull confirming both edits
# are visible and the stale retry never landed. new_people, folded into the existing all-five-
# shapes-in-one-batch push/pull round trip, confirming the same client_id -> server_id mapping
# shape new_restaurants already has.
#
# 1.0.0 (2026-12-13) — coverage for hermes-restaurants-api.py 1.0.0 (S49 Phase 4): a real
# ThreadingHTTPServer started on a loopback test port in this process, exercised with real HTTP
# requests end to end (health, a fresh/empty pull, a full sync/push covering all five phone-
# authored write shapes including a per-item malformed-row skip that doesn't abort the rest of
# the batch, an incremental pull proving the just-pushed data round-trips back, and /discovery
# with fetch_overpass_candidates() monkeypatched so no real network call happens — this file's
# own "no network" guarantee stays true even though the module under test makes one in
# production). Also two static source checks (the 0.0.0.0/:: bind refusal, and that /sync/push
# is the only POST route) for the two security invariants a live request can't easily exercise
# without actually losing isolation (binding wide open, or trusting a second write route exists).
#
# Run: python3 infra/hermes-restaurants-api/tests/test_hermes_restaurants_api.py

import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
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


PORT = 38765  # test-only port, distinct from the real deployed default (8106); chosen outside
# Windows' own excluded-port ranges (`netsh interface ipv4 show excludedportrange tcp`) after an
# earlier, higher-but-still-excluded choice (8740, inside 8734-8833) failed to bind with
# WinError 10013 on this dev box -- a Windows-specific gotcha, not anything about this service.


def http_get(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=5) as resp:
        return resp.status, json.loads(resp.read())


def http_get_error(path):
    try:
        return http_get(path)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def http_post(path, body):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}", data=data,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def main():
    tmp_db = Path(tempfile.mkdtemp()) / "restaurants.db"
    os.environ["RESTAURANTS_DB"] = str(tmp_db)
    os.environ["RESTAURANTS_API_BIND"] = "127.0.0.1"
    os.environ["RESTAURANTS_API_PORT"] = str(PORT)

    api = load("restaurants_api_under_test", "hermes-restaurants-api.py")
    # api.py's own module-level `import hermes_restaurants_common` (triggered by exec_module
    # above, after its sys.path.insert) is what registers the real module under its plain name
    # in sys.modules -- importing it again here, the normal way, gets the SAME module object
    # api's route handlers actually call, so a monkeypatch here is visible to them too.
    sys.path.insert(0, str(TOOLS))
    import hermes_restaurants_common as restaurants_common

    server = api.ThreadingHTTPServer((api.BIND, api.PORT), api.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.2)

    try:
        print("\n[GET /health]")
        status, body = http_get("/health")
        check("responds 200 with ok=True", status == 200 and body.get("ok") is True, body)

        print("\n[GET /sync/pull on a fresh, empty store]")
        status, body = http_get("/sync/pull")
        check("200 with every category present and empty",
              status == 200 and body["people"] == [] and body["restaurants"] == []
              and body["restaurant_scores"] == [] and body["pick_log"] == []
              and body["dismissed_suggestions"] == [], body)
        check("server_time is stamped", "server_time" in body, body)

        print("\n[seeding a person + restaurant directly, as the admin side already can]")
        conn = restaurants_common.connect()
        conn.execute("INSERT INTO people (id,name,created_at,updated_at) "
                      "VALUES ('p1','Alice','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
        conn.execute("INSERT INTO restaurants (id,name,created_at,updated_at) "
                      "VALUES ('r1','Seeded Place','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')")
        conn.commit()
        conn.close()

        print("\n[POST /sync/push: six phone-authored write shapes in one batch]")
        status, body = http_post("/sync/push", {
            "restaurant_scores": [
                {"restaurant_id": "r1", "person_id": "p1", "score": 8},
                {"restaurant_id": "r1"},  # missing person_id/score -- malformed, must be skipped
            ],
            "pick_log": [
                {"picked_restaurant_id": "r1", "attendee_person_ids": ["p1"],
                 "genre_filter": None, "picked_at": "2026-12-13T19:00:00+00:00", "logged_via": "android"},
            ],
            "dismissed_suggestions": [{"osm_type": "node", "osm_id": 42}],
            "new_restaurants": [{"client_id": "local-9", "name": "New From Phone", "genre": "mexican"}],
            "research_requests": [{"requested_name": "Mystery Diner", "requested_by_person_id": "p1"}],
            "new_people": [{"client_id": "local-p2", "name": "New Person From Phone"}],
        })
        check("push responds 200", status == 200, body)
        check("the valid score applied, the malformed one skipped (not a batch-wide failure)",
              body["restaurant_scores"] == {"applied": 1, "skipped": 1}, body["restaurant_scores"])
        check("the pick_log entry applied", body["pick_log"]["applied"] == 1, body["pick_log"])
        check("the dismissal applied", body["dismissed_suggestions"]["applied"] == 1,
              body["dismissed_suggestions"])
        check("the new restaurant applied and mapped client_id -> a fresh server_id",
              body["new_restaurants"]["applied"] == 1
              and body["new_restaurants"]["ids"][0]["client_id"] == "local-9"
              and body["new_restaurants"]["ids"][0]["server_id"] != "local-9",
              body["new_restaurants"])
        check("the research request applied", body["research_requests"]["applied"] == 1,
              body["research_requests"])
        check("the new person applied and mapped client_id -> a fresh server_id",
              body["new_people"]["applied"] == 1
              and body["new_people"]["ids"][0]["client_id"] == "local-p2"
              and body["new_people"]["ids"][0]["server_id"] != "local-p2",
              body["new_people"])
        new_server_id = body["new_restaurants"]["ids"][0]["server_id"]
        new_person_server_id = body["new_people"]["ids"][0]["server_id"]

        print("\n[re-pushing the same pick_log entry: must dedup, not double-count]")
        status, body = http_post("/sync/push", {
            "pick_log": [
                {"picked_restaurant_id": "r1", "attendee_person_ids": ["p1"],
                 "genre_filter": None, "picked_at": "2026-12-13T19:00:00+00:00", "logged_via": "android"},
            ],
        })
        check("the exact same (restaurant, picked_at) pair is now skipped, not duplicated",
              body["pick_log"] == {"applied": 0, "skipped": 1}, body["pick_log"])

        print("\n[GET /sync/pull again: everything just pushed round-trips back]")
        status, body = http_get("/sync/pull")
        check("the score is visible", any(s["person_id"] == "p1" and s["score"] == 8
                                           for s in body["restaurant_scores"]), body["restaurant_scores"])
        check("the pick_log entry is visible, exactly once",
              len(body["pick_log"]) == 1 and body["pick_log"][0]["picked_restaurant_id"] == "r1",
              body["pick_log"])
        check("the dismissal is visible, exactly once",
              len(body["dismissed_suggestions"]) == 1
              and body["dismissed_suggestions"][0]["osm_type"] == "node"
              and body["dismissed_suggestions"][0]["osm_id"] == 42,
              body["dismissed_suggestions"])
        check("the phone-added restaurant is visible under its server-minted id",
              any(r["id"] == new_server_id and r["name"] == "New From Phone" for r in body["restaurants"]),
              body["restaurants"])
        check("the phone-added person is visible under its server-minted id",
              any(p["id"] == new_person_server_id and p["name"] == "New Person From Phone"
                  for p in body["people"]),
              body["people"])

        print("\n[POST /sync/push: updated_restaurants/updated_people, S49 Phase 5's version-gated edit shapes]")
        version_conn = restaurants_common.connect()
        r1_version = version_conn.execute("SELECT sync_version FROM restaurants WHERE id='r1'").fetchone()[0]
        p1_version = version_conn.execute("SELECT sync_version FROM people WHERE id='p1'").fetchone()[0]
        version_conn.close()
        status, body = http_post("/sync/push", {
            "updated_restaurants": [
                {"restaurant_id": "r1", "name": "Seeded Place Renamed", "genre": "diner",
                 "hours_raw": None, "base_sync_version": r1_version},
                {"restaurant_id": "r1", "name": "Should Not Land", "genre": "diner",
                 "base_sync_version": r1_version},  # same (now-stale) base pushed twice in one batch
                {"restaurant_id": "r1"},  # missing required fields -- malformed, must be skipped
            ],
            "updated_people": [
                {"person_id": "p1", "name": "Alice Renamed", "is_default_attendee": False,
                 "base_sync_version": p1_version},
            ],
        })
        check("push responds 200", status == 200, body)
        check("the first restaurant edit applied, the stale-retry and the malformed row both skipped",
              body["updated_restaurants"] == {"applied": 1, "skipped": 2}, body["updated_restaurants"])
        check("the person edit applied", body["updated_people"] == {"applied": 1, "skipped": 0},
              body["updated_people"])

        status, body = http_get("/sync/pull")
        check("the renamed restaurant is visible, and the stale second edit never landed",
              any(r["id"] == "r1" and r["name"] == "Seeded Place Renamed" for r in body["restaurants"]),
              body["restaurants"])
        check("the renamed person is visible, with the flag flipped",
              any(p["id"] == "p1" and p["name"] == "Alice Renamed" and p["is_default_attendee"] is False
                  for p in body["people"]),
              body["people"])

        print("\n[GET /discovery: real Overpass fetch monkeypatched out]")
        fetch_calls = []

        def fake_fetch(genres, latitude, longitude):
            fetch_calls.append((tuple(genres), latitude, longitude))
            return [{"name": "Found Via Overpass", "osm_type": "node", "osm_id": 777,
                      "latitude": latitude, "longitude": longitude}]

        restaurants_common.fetch_overpass_candidates = fake_fetch
        status, body = http_get("/discovery?lat=40.5&lon=-75.5&genre=any")
        check("200 with the (mocked) discovered candidate", status == 200
              and len(body["candidates"]) == 1 and body["candidates"][0]["name"] == "Found Via Overpass",
              body)
        check("no real network call was made -- the mock is what actually ran",
              len(fetch_calls) == 1 and fetch_calls[0][1] == 40.5, fetch_calls)

        print("\n[GET /discovery with a missing coordinate]")
        status, body = http_get_error("/discovery?lat=40.5")
        check("400, not a 500 or a silent failure", status == 400, (status, body))

        print("\n[GET /no-such-route]")
        status, body = http_get_error("/no-such-route")
        check("404 for an unknown path", status == 404, (status, body))
    finally:
        server.shutdown()
        thread.join(timeout=5)

    print("\n[static source checks for the two invariants a live request can't safely exercise]")
    src = (TOOLS / "hermes-restaurants-api.py").read_text(encoding="utf-8")
    check("refuses to bind 0.0.0.0/:: rather than trusting the firewall alone",
          'BIND in ("0.0.0.0", "::", "")' in src and "refusing to bind" in src)
    check("/sync/push is the only POST route this service serves",
          src.count('parsed.path != "/sync/push"') == 1)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
