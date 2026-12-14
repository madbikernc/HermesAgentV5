#!/usr/bin/env python3
# Version: 1.0.0
#
# hermes-fitness-api — S50 Build order Phase 4
# (FITNESS_TRACKER_DESIGN.md §6/§6a/§8). A small dedicated JSON API, isolated from
# hermes-fleetops-ui.py for the exact reason §6 names — the phone's auth model doesn't fit that
# page's one shared Basic Auth password. Sharing hermes_fitness_common.py (not duplicating it)
# for the same reason that module exists at all: one calculation/write path, never two silently
# drifting ones across the admin tool and the phone. Modeled directly on its already-built
# sibling, hermes-restaurants-api.py, down to the route shapes and the auth-model reasoning.
#
# Three routes:
#   GET  /health      — plain liveness check, matching every other fleet service's own /health.
#   GET  /sync/pull    — hermes_fitness_common.pull_changes(); ?since=<ISO-8601>, or omitted for
#                        a full first-sync dump.
#   POST /sync/push    — the phone-authored write shapes §6/§6a describe (new_individuals,
#                        updated_individuals, bodyweight_entries, activity_log, goals,
#                        research_requests), each applied through the matching common-module
#                        function, one item at a time so a single malformed item can't abort the
#                        rest of a sync batch.
#
# Auth model — deliberately none, not an oversight, same reasoning
# hermes-restaurants-api.py's own header comment already states for the identical design: §7's
# individual-identification mechanism is still an open operator decision, but whichever way it
# resolves, individual-level attribution travels inside each JSON payload (individual_id on
# every item), never as a credential — the access boundary is tailnet membership itself. No CSRF
# token either, same reasoning: a bare JSON API with no ambient browser credential has no session
# for a third party to ride.
#
# Environment:
#   FITNESS_API_BIND   default 127.0.0.1 — loopback only. TLS is terminated by `tailscale serve`,
#                       the identical pattern hermes-fleetops-ui.py/hermes-restaurants-api.py
#                       already establish. Refuses to start on 0.0.0.0/:: for that reason, not
#                       just a convention.
#   FITNESS_API_PORT   default 8108 — verify free live via `ss -ltnp` on dgx-spark before
#                       deploying, same check every prior fleet service's own port picked this
#                       way (8106/8107 are already hermes-restaurants-api.py's).
#   FITNESS_DB          passed straight through to hermes_fitness_common.py — the same store
#                       hermes-fleetops-ui.py's /fitness page already reads/writes.

import datetime
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hermes_fitness_common as fitness_common  # noqa: E402

BIND = os.environ.get("FITNESS_API_BIND", "127.0.0.1")
PORT = int(os.environ.get("FITNESS_API_PORT", "8108"))
MAX_BODY = 1024 * 1024  # 1 MiB — generous headroom over a real household sync push batch


def log(msg):
    print(f"[hermes-fitness-api] {msg}", flush=True)


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    server_version = "hermes-fitness-api/1.0.0"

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
        hermes-fleetops-ui.py's/hermes-restaurants-api.py's own helper already states: never
        authentication."""
        return self.headers.get("Tailscale-User-Login", "") or self.headers.get("X-Device-Id", "unidentified")

    # ---- dispatch -------------------------------------------------------

    def do_GET(self):
        self._dispatch(self._route_GET)

    def do_POST(self):
        self._dispatch(self._route_POST)

    def _dispatch(self, route):
        """An uncaught exception mid-request otherwise leaves the socket open with zero bytes
        written — the caller sees a dead connection, not an error, same reasoning
        hermes-restaurants-api.py's own _dispatch() already states for the identical shape."""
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
            # app behind the same tailnet boundary). connect()'s only side effect on a fresh
            # store is an idempotent CREATE TABLE IF NOT EXISTS, and without it the very first
            # phone's very first sync attempt against a brand-new fleet install would 500 with a
            # raw OperationalError instead of a clean, honest "nothing to sync yet" -- the exact
            # first-run gap hermes-restaurants-api.py's own 1.0.0 changelog found live, avoided
            # here from the start rather than re-discovered.
            conn = fitness_common.connect(readonly=False)
            try:
                self._send(200, fitness_common.pull_changes(conn, since))
            finally:
                conn.close()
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

        conn = fitness_common.connect(readonly=False)
        try:
            result = self._handle_push(conn, body)
        finally:
            conn.close()
        who = self._who()
        log(f"/sync/push by {who}: "
            f"{result['new_individuals']['applied']} new individual(s), "
            f"{result['updated_individuals']['applied']} individual edit(s), "
            f"{result['bodyweight_entries']['applied']} bodyweight entry/entries, "
            f"{result['activity_log']['applied']} activity log entry/entries, "
            f"{result['goals']['applied']} goal(s), "
            f"{result['research_requests']['applied']} research request(s)")
        self._send(200, result)

    def _handle_push(self, conn, body):
        result = {}

        mapped, skipped = [], 0
        for item in (body.get("new_individuals") or []):
            try:
                server_id = fitness_common.insert_new_individual_from_phone(
                    conn, item["display_name"], item.get("bodyweight_kg"),
                    item.get("unit_prefs", "metric"),
                )
                mapped.append({"client_id": item.get("client_id"), "server_id": server_id})
            except (KeyError, TypeError):
                skipped += 1
        result["new_individuals"] = {"applied": len(mapped), "skipped": skipped, "ids": mapped}

        applied = skipped = 0
        for item in (body.get("updated_individuals") or []):
            try:
                ok = fitness_common.update_individual_profile_from_phone(
                    conn, item["individual_id"], item["display_name"], item["unit_prefs"],
                    item["base_sync_version"],
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["updated_individuals"] = {"applied": applied, "skipped": skipped}

        applied = skipped = 0
        for item in (body.get("bodyweight_entries") or []):
            try:
                ok = fitness_common.merge_bodyweight_entry(
                    conn, item["individual_id"], item["recorded_at"], item["bodyweight_kg"],
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["bodyweight_entries"] = {"applied": applied, "skipped": skipped}

        applied = skipped = 0
        for item in (body.get("activity_log") or []):
            try:
                ok = fitness_common.log_activity_from_phone(
                    conn, item["individual_id"], item["exercise_type_id"], item["started_at"],
                    item["duration_minutes"], item.get("distance"), item.get("reps"),
                    item.get("watts"), item.get("logged_via", "android"), item["client_uuid"],
                )
            except (KeyError, TypeError):
                ok = False
            applied, skipped = applied + (1 if ok else 0), skipped + (0 if ok else 1)
        result["activity_log"] = {"applied": applied, "skipped": skipped}

        ids, skipped = [], 0
        for item in (body.get("goals") or []):
            try:
                ids.append(fitness_common.set_goal_from_phone(
                    conn, item["individual_id"], item["period"], item["metric"],
                    item["target_value"], item.get("for_date"), item.get("updated_at"),
                ))
            except (KeyError, TypeError):
                skipped += 1
        result["goals"] = {"applied": len(ids), "skipped": skipped, "ids": ids}

        req_ids, skipped = [], 0
        for item in (body.get("research_requests") or []):
            try:
                req_ids.append(fitness_common.create_research_request(
                    conn, item["requested_name"], item.get("requested_by_individual_id"),
                ))
            except (KeyError, TypeError):
                skipped += 1
        result["research_requests"] = {"applied": len(req_ids), "skipped": skipped, "ids": req_ids}

        result["server_time"] = _now_iso()
        return result


def main():
    if BIND in ("0.0.0.0", "::", ""):
        # Real security posture, not a default to shrug at -- same S12 reasoning
        # hermes-fleetops-ui.py's/hermes-restaurants-api.py's own main() already states for the
        # identical check.
        sys.exit(f"refusing to bind {BIND!r} — FITNESS_API_BIND must be a specific loopback "
                 f"or tailnet address")
    log(f"listening on {BIND}:{PORT} (routes: GET /health, GET /sync/pull, POST /sync/push "
        f"[armed -- fitness.db])")
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
