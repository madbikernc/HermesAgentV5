#!/usr/bin/env python3
# Version: 1.0.0
#
# 1.0.0 (2026-12-13) — coverage for hermes-fitness-api.py 1.0.0 (S50 Build order Phase 4): a real
# ThreadingHTTPServer started on a loopback test port in this process, exercised with real HTTP
# requests end to end (health, a fresh/empty pull, a new_individuals push with a per-item
# malformed-row skip that doesn't abort the rest of the batch, a second push covering
# updated_individuals/bodyweight_entries/activity_log/goals/research_requests -- each exercising
# its own refusal path too (a stale base_sync_version, an unknown exercise_type_id) -- a
# re-pushed activity_log client_uuid deduplicated rather than double-counted, and an incremental
# /sync/pull?since= proving both the just-pushed rows and exercise_types/schedules' own
# documented always-return-everything exception). Also three static source checks (the
# 0.0.0.0/:: bind refusal, that /sync/push is the only POST route, and a malformed/non-dict POST
# body returning 400 rather than a 500) for the invariants a live request can't easily exercise
# without actually losing isolation. Modeled directly on test_hermes_restaurants_api.py.
#
# Run: python3 infra/hermes-fitness-api/tests/test_hermes_fitness_api.py

import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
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


PORT = 38766  # test-only port, distinct from both the real deployed default (8108) and
# hermes-restaurants-api.py's own test port (38765) -- chosen outside Windows' excluded-port
# ranges the same way that sibling test file's own PORT comment already documents.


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
    tmp_db = Path(tempfile.mkdtemp()) / "fitness.db"
    os.environ["FITNESS_DB"] = str(tmp_db)
    os.environ["FITNESS_API_BIND"] = "127.0.0.1"
    os.environ["FITNESS_API_PORT"] = str(PORT)

    api = load("fitness_api_under_test", "hermes-fitness-api.py")
    # api.py's own module-level `import hermes_fitness_common` (triggered by exec_module above,
    # after its sys.path.insert) is what registers the real module under its plain name in
    # sys.modules -- importing it again here, the normal way, gets the SAME module object api's
    # route handlers actually call, so seeding/querying here is visible to them too.
    sys.path.insert(0, str(TOOLS))
    import hermes_fitness_common as fitness_common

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
              status == 200 and body["individuals"] == [] and body["exercise_types"] == []
              and body["schedules"] == [] and body["goals"] == []
              and body["bodyweight_history"] == [] and body["activity_log"] == [], body)
        check("server_time is stamped", "server_time" in body, body)
        first_pull_time = body["server_time"]

        print("\n[seeding the exercise-type Compendium directly, as the admin side already can]")
        conn = fitness_common.connect()
        fitness_common.seed_exercise_types_from_compendium(conn)
        exercise_id = conn.execute(
            "SELECT id FROM exercise_types WHERE name LIKE 'Squats%'").fetchone()[0]
        conn.close()

        print("\n[POST /sync/push: new_individuals, with a malformed row skipped]")
        status, body = http_post("/sync/push", {
            "new_individuals": [
                {"client_id": "local-i1", "display_name": "Phone Alice", "bodyweight_kg": 65.0,
                 "unit_prefs": "metric"},
                {"client_id": "local-bad"},  # missing display_name -- malformed, must be skipped
            ],
            "research_requests": [
                {"requested_name": "Mystery Activity"},
            ],
        })
        check("push responds 200", status == 200, body)
        check("the valid individual applied, the malformed one skipped (not a batch-wide failure)",
              body["new_individuals"]["applied"] == 1 and body["new_individuals"]["skipped"] == 1,
              body["new_individuals"])
        check("the new individual's client_id maps to a fresh server_id",
              body["new_individuals"]["ids"][0]["client_id"] == "local-i1"
              and body["new_individuals"]["ids"][0]["server_id"] != "local-i1",
              body["new_individuals"])
        check("the research request applied", body["research_requests"]["applied"] == 1,
              body["research_requests"])
        alice_id = body["new_individuals"]["ids"][0]["server_id"]

        print("\n[POST /sync/push: updated_individuals/bodyweight_entries/activity_log/goals, "
              "each exercising its own refusal path too]")
        status, body = http_post("/sync/push", {
            "updated_individuals": [
                {"individual_id": alice_id, "display_name": "Phone Alice Renamed",
                 "unit_prefs": "imperial", "base_sync_version": 0},
                {"individual_id": alice_id, "display_name": "Should Not Land",
                 "unit_prefs": "metric", "base_sync_version": 0},  # same now-stale base, retried
                {"individual_id": alice_id},  # missing required fields -- malformed, skipped
            ],
            "bodyweight_entries": [
                {"individual_id": alice_id, "recorded_at": "2026-12-13T08:00:00+00:00",
                 "bodyweight_kg": 64.0},
            ],
            "activity_log": [
                {"individual_id": alice_id, "exercise_type_id": exercise_id,
                 "started_at": "2026-12-13T09:00:00+00:00", "duration_minutes": 30,
                 "logged_via": "android", "client_uuid": "cu-1"},
                {"individual_id": alice_id, "exercise_type_id": "no-such-exercise",
                 "started_at": "2026-12-13T09:00:00+00:00", "duration_minutes": 10,
                 "logged_via": "android", "client_uuid": "cu-bad"},  # unknown exercise, refused
            ],
            "goals": [
                {"individual_id": alice_id, "period": "daily", "metric": "calories",
                 "target_value": 500},
            ],
        })
        check("push responds 200", status == 200, body)
        check("the first profile edit applied, the stale-retry and the malformed row both skipped",
              body["updated_individuals"] == {"applied": 1, "skipped": 2}, body["updated_individuals"])
        check("the bodyweight entry applied", body["bodyweight_entries"] == {"applied": 1, "skipped": 0},
              body["bodyweight_entries"])
        check("the valid activity applied, the unknown-exercise one refused and skipped",
              body["activity_log"] == {"applied": 1, "skipped": 1}, body["activity_log"])
        check("the goal applied, with its new id returned",
              body["goals"]["applied"] == 1 and len(body["goals"]["ids"]) == 1, body["goals"])

        print("\n[re-pushing the same activity_log client_uuid: must dedup, not double-count]")
        status, body = http_post("/sync/push", {
            "activity_log": [
                {"individual_id": alice_id, "exercise_type_id": exercise_id,
                 "started_at": "2026-12-13T09:00:00+00:00", "duration_minutes": 30,
                 "logged_via": "android", "client_uuid": "cu-1"},
            ],
        })
        check("a repeat client_uuid push is treated as applied (idempotent), not a batch failure",
              body["activity_log"] == {"applied": 1, "skipped": 0}, body["activity_log"])

        print("\n[GET /sync/pull again: everything just pushed round-trips back]")
        status, body = http_get("/sync/pull")
        check("the renamed/imperial individual is visible",
              any(i["id"] == alice_id and i["display_name"] == "Phone Alice Renamed"
                  and i["unit_prefs"] == "imperial" for i in body["individuals"]),
              body["individuals"])
        check("the individuals.bodyweight_kg cache followed the pushed bodyweight entry",
              any(i["id"] == alice_id and i["bodyweight_kg"] == 64.0 for i in body["individuals"]),
              body["individuals"])
        check("the bodyweight history entry is visible",
              any(h["individual_id"] == alice_id and h["bodyweight_kg"] == 64.0
                  for h in body["bodyweight_history"]),
              body["bodyweight_history"])
        check("the valid activity_log row is visible exactly once despite the later replay",
              len([a for a in body["activity_log"] if a["client_uuid"] == "cu-1"]) == 1,
              body["activity_log"])
        check("the refused unknown-exercise activity never landed",
              all(a["client_uuid"] != "cu-bad" for a in body["activity_log"]), body["activity_log"])
        check("the goal is visible", any(g["individual_id"] == alice_id and g["target_value"] == 500
                                          for g in body["goals"]), body["goals"])
        check("exercise_types comes back in full (the seeded Compendium)",
              len(body["exercise_types"]) == len(fitness_common.COMPENDIUM_SEED), body["exercise_types"])

        print("\n[GET /sync/pull?since=<the very first pull's server_time>: an incremental sync]")
        status, body = http_get(f"/sync/pull?since={urllib.parse.quote(first_pull_time)}")
        check("the individual pushed after the first pull is picked up incrementally",
              any(i["id"] == alice_id for i in body["individuals"]), body["individuals"])
        check("exercise_types/schedules still come back in full, not filtered by since",
              len(body["exercise_types"]) == len(fitness_common.COMPENDIUM_SEED), body["exercise_types"])

        print("\n[POST /sync/push with a malformed (non-object) body]")
        data = json.dumps(["not", "an", "object"]).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/sync/push", data=data,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            check("a non-object JSON body is refused with 400, not a 500", False, "no error raised")
        except urllib.error.HTTPError as exc:
            check("a non-object JSON body is refused with 400, not a 500", exc.code == 400, exc.code)

        print("\n[GET /no-such-route]")
        status, body = http_get_error("/no-such-route")
        check("404 for an unknown path", status == 404, (status, body))
    finally:
        server.shutdown()
        thread.join(timeout=5)

    print("\n[static source checks for the invariants a live request can't safely exercise]")
    src = (TOOLS / "hermes-fitness-api.py").read_text(encoding="utf-8")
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
