#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-13) — S49 Phase 5: three new /sync/push write shapes closing real gaps Phase 4
# left open. updated_restaurants/updated_people let the phone edit a row that already exists on
# the server (Phase 4 only ever let it create a brand-new restaurant, never edit one, yet design
# doc §5 names restaurants/people fleet-owned "for name/location/hours fields" specifically
# because a genuine two-sided conflict can arise there, which presumes the phone can write those
# fields too) -- each item carries base_sync_version, the row's sync_version the phone had when
# its local edit started, so hermes_restaurants_common.py's new
# update_restaurant_fields_from_phone()/update_person_from_phone() apply the edit only if nothing
# else has moved the version since (§2/§8's fleet-wins-a-tie rule), silently skipping otherwise
# and letting the phone's next pull overwrite its own now-stale edit. new_people is the other half
# of the restaurant-creation gap: PeopleRepository.add() lets a phone create a brand-new household
# member entirely locally, and without this, that person could never reach any other device in
# the household -- insert_new_person_from_phone() mints a fresh server id the same way
# insert_new_restaurant_from_phone() already does. Same per-item try/except shape as every other
# write in _handle_push(), so one malformed item can't abort the rest of the batch.
#
# 1.0.0 (2026-12-13) — S49 Build order Phase 4. Found live, running this file's own new test
# suite, not reasoned about in advance: /sync/pull's first draft opened a readonly connection,
# which raises OperationalError against a brand-new fleet install with no restaurants.db yet --
# a phone's very first-ever sync attempt would see a raw 500. Fixed to readonly=False, the same
# choice /discovery already makes for the same reason (an idempotent CREATE TABLE IF NOT EXISTS
# isn't the state-mutation hermes-fleetops-ui.py's "a GET never changes state" principle exists
# to prevent; that principle protects a lower-trust unprivileged reader from reaching a write
# route by accident, a tier this service doesn't have at all).
#
# Original 1.0.0 design: a small dedicated JSON API, isolated from
# hermes-fleetops-ui.py for the exact reason RESTAURANT_PICKER_INTEGRATION_DESIGN.md §4/§8 names
# — the phone's auth model doesn't fit that page's one shared Basic Auth password. Sharing
# hermes_restaurants_common.py (not duplicating it) for the same reason that module exists at
# all: one calculation/write path, never two silently drifting ones across the admin tool and
# the phone. Four routes:
#   GET  /health       — plain liveness check, matching every other fleet service's own /health.
#   GET  /sync/pull     — hermes_restaurants_common.pull_changes(); ?since=<ISO-8601>, or omitted
#                         for a full first-sync dump.
#   POST /sync/push     — the phone-authored write shapes design doc §5/§8 describe
#                         (restaurant_scores, pick_log, dismissed_suggestions, new_restaurants,
#                         research_requests, updated_restaurants, updated_people, new_people),
#                         each applied through the matching common-module function, one item at a
#                         time so a single malformed item can't abort the rest of a sync batch.
#                         The last three are S49 Phase 5's own addition — see this file's 1.1.0
#                         changelog entry.
#   GET  /discovery     — hermes_restaurants_common.discovery_for_location(): the real Overpass
#                         fetch Phase 1/2's own docstrings named as this phase's job, cache-or-
#                         fetch so every household device shares one round trip (design doc §5).
#
# Auth model — deliberately none, not an oversight: design doc §8 resolved individual
# identification simpler than the still-open question FITNESS_TRACKER_DESIGN.md §6 leaves
# unresolved for its own not-yet-built API — the app already has named Person rows the user
# picks from locally, so person-level attribution travels inside each JSON payload
# (attendee_person_ids, requested_by_person_id, the person_id on a score), never as a
# credential. The access boundary is tailnet membership itself: only a device already on the
# tailnet can reach this loopback-bound, tailscale-serve-fronted port at all, the identical
# "attribution, never authentication" principle hermes-fleetops-ui.py's own tailnet_identity()
# already states for its Tailscale-User-Login header — reused here as an optional log line, not
# a requirement. No CSRF token either: that control defends against a hostile page replaying an
# ambient browser credential (Basic Auth, a cookie) on a signed-in victim's behalf — this is a
# bare JSON API with no ambient credential at all, reachable only by this one app's own explicit
# HTTP client, so there is no session for a third party to ride.
#
# Environment:
#   RESTAURANTS_API_BIND   default 127.0.0.1 — loopback only. TLS is terminated by `tailscale
#                           serve`, the identical pattern hermes-fleetops-ui.py already
#                           establishes (S12): if this process also listened on the tailnet
#                           directly, there would be a plaintext way in beside the encrypted one.
#                           Refuses to start on 0.0.0.0/:: for that reason, not just a convention.
#   RESTAURANTS_API_PORT   default 8106 — verified free live via `ss -ltnp` on dgx-spark
#                           2026-12-13 (taken at that time: 8101 buzz, 8102 memory, 8093 RAG
#                           portal, 8103/8104 fleetops-ui, 6167 matrix, 443/22/25/111/9100 and a
#                           handful of 10.129.10.x RDMA-fabric ports — none of them 8106).
#   RESTAURANTS_DB          passed straight through to hermes_restaurants_common.py — the same
#                           store hermes-fleetops-ui.py's /restaurants page already reads/writes.

import datetime
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hermes_restaurants_common as restaurants_common  # noqa: E402

BIND = os.environ.get("RESTAURANTS_API_BIND", "127.0.0.1")
PORT = int(os.environ.get("RESTAURANTS_API_PORT", "8106"))
MAX_BODY = 1024 * 1024  # 1 MiB — generous headroom over a real household sync push batch


def log(msg):
    print(f"[hermes-restaurants-api] {msg}", flush=True)


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    server_version = "hermes-restaurants-api/1.1.0"

    def log_message(self, fmt, *args):
        log(f"{self.address_string()} {fmt % args}")

    def _send(self, code, obj):
        blob = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("invalid Content-Length header")
        if length < 0 or length > MAX_BODY:
            raise ValueError(f"invalid or too-large body ({length} bytes)")
        return self.rfile.read(length)

    def _json_body(self):
        return json.loads(self._body() or b"{}")

    def _who(self):
        """Tailscale-User-Login, if present — attribution for the log line only, same caveat
        hermes-fleetops-ui.py's own tailnet_identity() states: never authentication."""
        return self.headers.get("Tailscale-User-Login", "") or self.headers.get("X-Device-Id", "unidentified")

    # ---- dispatch -------------------------------------------------------

    def do_GET(self):
        self._dispatch(self._route_GET)

    def do_POST(self):
        self._dispatch(self._route_POST)

    def _dispatch(self, route):
        """An uncaught exception mid-request otherwise leaves the socket open with zero bytes
        written — the caller sees a dead connection, not an error, same reasoning
        hermes-memory.py's own _dispatch() already states for the identical shape."""
        try:
            route()
        except ValueError as exc:
            try:
                self._send(400, {"error": str(exc)})
            except Exception:
                pass
        except Exception as exc:
            log(f"unhandled error in {self.command} {self.path}: {exc}")
            try:
                self._send(500, {"error": f"internal error: {exc}"})
            except Exception:
                pass

    # ---- routes -----------------------------------------------------------

    def _route_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/health":
            self._send(200, {"ok": True, "version": self.server_version})
            return

        if parsed.path == "/sync/pull":
            since = (qs.get("since") or [""])[0]
            # readonly=False, deliberately, even for a GET -- not the same tradeoff
            # hermes-fleetops-ui.py's "a GET never changes state" protects, since that principle
            # exists to keep an admin page's unprivileged readers from reaching a write route by
            # accident; this service has no such tier to protect (every caller is the same phone
            # app behind the same tailnet boundary, matching /discovery's identical choice just
            # below). connect()'s only side effect on a fresh store is an idempotent CREATE TABLE
            # IF NOT EXISTS, and without it the very first phone's very first sync attempt
            # against a brand-new fleet install would 500 with a raw OperationalError instead of
            # a clean, honest "nothing to sync yet" — found live running this file's own test.
            conn = restaurants_common.connect(readonly=False)
            try:
                self._send(200, restaurants_common.pull_changes(conn, since))
            finally:
                conn.close()
            return

        if parsed.path == "/discovery":
            try:
                lat = float((qs.get("lat") or [""])[0])
                lon = float((qs.get("lon") or [""])[0])
            except ValueError:
                raise ValueError("lat/lon query parameters are required and must be numbers")
            genre = (qs.get("genre") or ["any"])[0]
            conn = restaurants_common.connect(readonly=False)  # may populate discovery_cache
            try:
                candidates = restaurants_common.discovery_for_location(conn, lat, lon, genre)
            finally:
                conn.close()
            self._send(200, {"candidates": candidates})
            return

        self._send(404, {"error": "no such route"})

    def _route_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/sync/push":
            self._send(404, {"error": "no such route"})
            return

        body = self._json_body()
        if not isinstance(body, dict):
            raise ValueError("request body must be a JSON object")

        conn = restaurants_common.connect(readonly=False)
        try:
            result = self._handle_push(conn, body)
        finally:
            conn.close()
        who = self._who()
        log(f"/sync/push by {who}: "
            f"{result['restaurant_scores']['applied']} score(s), "
            f"{result['pick_log']['applied']} pick(s), "
            f"{result['dismissed_suggestions']['applied']} dismissal(s), "
            f"{result['new_restaurants']['applied']} new restaurant(s), "
            f"{result['research_requests']['applied']} research request(s), "
            f"{result['updated_restaurants']['applied']} restaurant edit(s), "
            f"{result['updated_people']['applied']} person edit(s), "
            f"{result['new_people']['applied']} new person/people")
        self._send(200, result)

    def _handle_push(self, conn, body):
        result = {}

        applied = skipped = 0
        for item in (body.get("restaurant_scores") or []):
            try:
                ok = restaurants_common.upsert_score(
                    conn, item["restaurant_id"], item["person_id"], item["score"],
                    updated_at=item.get("updated_at"),
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["restaurant_scores"] = {"applied": applied, "skipped": skipped}

        applied = skipped = 0
        for item in (body.get("pick_log") or []):
            try:
                ok = restaurants_common.merge_pick_log_entry(
                    conn, item["picked_restaurant_id"], item.get("attendee_person_ids") or [],
                    item.get("genre_filter"), item["picked_at"], item.get("logged_via", "android"),
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["pick_log"] = {"applied": applied, "skipped": skipped}

        applied = skipped = 0
        for item in (body.get("dismissed_suggestions") or []):
            try:
                restaurants_common.dismiss_suggestion(conn, item["osm_type"], item["osm_id"])
                applied += 1
            except (KeyError, TypeError):
                skipped += 1
        result["dismissed_suggestions"] = {"applied": applied, "skipped": skipped}

        mapped, skipped = [], 0
        for item in (body.get("new_restaurants") or []):
            try:
                server_id = restaurants_common.insert_new_restaurant_from_phone(conn, item)
                mapped.append({"client_id": item.get("client_id"), "server_id": server_id})
            except (KeyError, TypeError):
                skipped += 1
        result["new_restaurants"] = {"applied": len(mapped), "skipped": skipped, "ids": mapped}

        mapped, skipped = [], 0
        for item in (body.get("new_people") or []):
            try:
                server_id = restaurants_common.insert_new_person_from_phone(
                    conn, item["name"], item.get("is_default_attendee", True),
                )
                mapped.append({"client_id": item.get("client_id"), "server_id": server_id})
            except (KeyError, TypeError):
                skipped += 1
        result["new_people"] = {"applied": len(mapped), "skipped": skipped, "ids": mapped}

        req_ids, skipped = [], 0
        for item in (body.get("research_requests") or []):
            try:
                req_ids.append(restaurants_common.create_research_request(
                    conn, item["requested_name"], item.get("requested_by_person_id"),
                ))
            except (KeyError, TypeError):
                skipped += 1
        result["research_requests"] = {"applied": len(req_ids), "skipped": skipped, "ids": req_ids}

        applied = skipped = 0
        for item in (body.get("updated_restaurants") or []):
            try:
                ok = restaurants_common.update_restaurant_fields_from_phone(
                    conn, item["restaurant_id"], item["name"], item["genre"],
                    item.get("hours_raw"), item["base_sync_version"],
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["updated_restaurants"] = {"applied": applied, "skipped": skipped}

        applied = skipped = 0
        for item in (body.get("updated_people") or []):
            try:
                ok = restaurants_common.update_person_from_phone(
                    conn, item["person_id"], item["name"], item["is_default_attendee"],
                    item["base_sync_version"],
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["updated_people"] = {"applied": applied, "skipped": skipped}

        result["server_time"] = _now_iso()
        return result


def main():
    if BIND in ("0.0.0.0", "::", ""):
        # Real security posture, not a default to shrug at — same S12 reasoning
        # hermes-fleetops-ui.py's own main() already states for the identical check.
        sys.exit(f"refusing to bind {BIND!r} — RESTAURANTS_API_BIND must be a specific loopback "
                 f"or tailnet address")
    log(f"listening on {BIND}:{PORT} (routes: GET /health, GET /sync/pull, POST /sync/push "
        f"[armed -- restaurants.db], GET /discovery [armed -- restaurants.db, real Overpass "
        f"network calls on a cache miss])")
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
