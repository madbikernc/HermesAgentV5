# hermes-fitness-api

**Version:** 1.0.0

A small, dedicated JSON API for the fitness tracker's eventual Android sync worker (`S50` Build
order Phase 4 — see `../../FITNESS_TRACKER_DESIGN.md` §6/§6a/§8). It shares
`hermes_fitness_common.py` with `hermes-fleetops-ui.py`'s `/fitness` admin page — one schema, one
calorie-calculation path, never two silently drifting ones across the admin tool and the phone.
Modeled directly on its already-built sibling, `hermes-restaurants-api.py`, down to the route
shapes and the auth-model reasoning.

Isolated into its own service, rather than folded into `hermes-fleetops-ui.py` itself, for the
same reason `hermes-restaurants-api.py` is: the phone's auth model doesn't fit that page's one
shared Basic Auth password.

## 1. Auth model — deliberately none

Same reasoning as `hermes-restaurants-api.py`'s own README §1, restated here rather than just
cross-referenced since it's the one architectural decision worth a reader confirming directly:

- Individual-level attribution travels *inside* each JSON payload (`individual_id` on every
  item), never as a header or token. §7's own identification mechanism (how the phone picks
  "which household member is this") is still an open `[UNKNOWN]` — but whichever way it resolves,
  it resolves at the app layer, not this API's.
- The access boundary is **tailnet membership itself** — only a device already on the tailnet can
  reach this loopback-bound, `tailscale serve`-fronted port at all. This service reads the
  `Tailscale-User-Login` header (and an `X-Device-Id` fallback) only to name who did what in its
  own log line — never to gate anything.
- No CSRF token either: a bare JSON API with no ambient browser credential has no session for a
  third party to ride.

## 2. Environment

| Variable | Default | Notes |
|---|---|---|
| `FITNESS_API_BIND` | `127.0.0.1` | Loopback only. Refuses to start on `0.0.0.0`/`::` — same S12 reasoning `hermes-fleetops-ui.py`/`hermes-restaurants-api.py` already state. |
| `FITNESS_API_PORT` | `8108` | The next free port after `hermes-restaurants-api.py`'s own `8106`/`8107` pair, by convention — **not yet verified live via `ss -ltnp`**; do that on `dgx-spark` before this unit is ever installed, the same check every prior fleet service's own port picked this way. |
| `FITNESS_DB` | `/mnt/hermes-data/fitness/fitness.db` | Same store `hermes-fleetops-ui.py`'s `/fitness` page already reads/writes — passed straight through to `hermes_fitness_common.py`. |

## 3. Routes

| Route | Method | Notes |
|---|---|---|
| `/health` | GET | Plain liveness check, no DB touched. |
| `/sync/pull` | GET | `?since=<ISO-8601>`, or omitted for a full first-sync dump. Returns `individuals`/`exercise_types`/`schedules`/`goals`/`bodyweight_history`/`activity_log`, plus `server_time` (the watermark to send back as `since` on the next pull). `exercise_types`/`schedules` are **always returned in full**, regardless of `since` — neither table has an `updated_at` column (Phase 1's schema), and both are small/bounded, so a schema migration wasn't worth it; see `hermes_fitness_common.py`'s own 1.3.0 header note. |
| `/sync/push` | POST | The phone-authored write shapes: `new_individuals` (always mints a fresh server-side id, returned mapped against the request's own `client_id`), `updated_individuals` (§6a's version-gated recency-first/phone-fallback rule — a stale `base_sync_version` is a silent no-op), `bodyweight_entries` (§6a's "the individual's own entries win outright" rule — `INSERT OR REPLACE` on `(individual_id, recorded_at)`, no comparison), `activity_log` (merge-by-union, deduplicated on the table's own `client_uuid`), `goals` (a plain insert — see `set_goal_from_phone()`'s own docstring for why this table needs no merge logic at all), `research_requests` (flags an exercise for `hermes-fitness-research.py`). Every array is optional; every item is applied independently, so one malformed row can't abort the rest of a sync batch — the response names `applied`/`skipped` per category. |

Every write opens its own connection and closes it in a `finally`, the same discipline
`hermes-fleetops-ui.py`'s/`hermes-restaurants-api.py`'s write routes already follow.

## 4. `tailscale serve` exposure

Same TLS-termination pattern `hermes-fleetops-ui.py`/`hermes-restaurants-api.py` already
established — reused, not reinvented:

```bash
sudo tailscale serve --bg --https=8109 http://127.0.0.1:8108
sudo tailscale serve status          # verify; --https=8109 off  to remove
```

Port **8109** for the HTTPS front, **8108** for the plain-HTTP loopback backend — following
`hermes-restaurants-api.py`'s own `8106`/`8107` pairing convention. **Neither has been verified
free live yet** (§2) — check both via `ss -ltnp` on `dgx-spark` before this unit is installed. The
phone's sync worker (Build order Phase 5, not yet built) would talk to
`https://spark.tail1a534.ts.net:8109`.

## 5. Install

```bash
cp hermes-fitness-api.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now hermes-fitness-api.service
```

Not yet done on any live checkout as of this file's 1.0.0 — see `FITNESS_TRACKER_DESIGN.md`'s own
build-order table for this phase's status.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial version, S50 Build order Phase 4: `hermes-fitness-api.py` + its systemd unit + this README. |
