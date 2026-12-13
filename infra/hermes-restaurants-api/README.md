# hermes-restaurants-api

**Version:** 1.0.0

A small, dedicated JSON API for `RestaurantPickerApp`'s Android sync worker (`S49` Build order
Phase 4 — see `../../RestaurantPickerApp/RESTAURANT_PICKER_INTEGRATION_DESIGN.md` §4/§5/§8 in
that app's own repo for the full design). It shares `hermes_restaurants_common.py` with
`hermes-fleetops-ui.py`'s `/restaurants` admin page — one schema, one ranking formula, one
Overpass-dedup implementation, never two silently drifting ones across the admin tool and the
phone.

Isolated into its own service, rather than folded into `hermes-fleetops-ui.py` itself, for the
reason the design doc names: the phone's auth model doesn't fit that page's one shared Basic Auth
password.

## 1. Auth model — deliberately none

This is the one real architectural decision worth stating plainly, since every other service in
this fleet either requires Basic Auth (`hermes-fleetops-ui`) or a bearer token
(`hermes-memory`), and this one requires neither:

- The app already has named `Person` rows the user picks from locally ("who's eating tonight") —
  no new login/PIN screen, no per-device credential. Person-level attribution travels *inside*
  each JSON payload (`attendee_person_ids`, `requested_by_person_id`, the `person_id` on a score),
  never as a header or token.
- The access boundary is **tailnet membership itself** — only a device already on the tailnet can
  reach this loopback-bound, `tailscale serve`-fronted port at all. Same "attribution, never
  authentication" principle `hermes-fleetops-ui.py`'s own `tailnet_identity()` already states for
  its `Tailscale-User-Login` header (this service reads the same header, and an `X-Device-Id`
  fallback, only to name who did what in its own log line — never to gate anything).
- No CSRF token either: that control defends against a hostile *page* replaying an ambient
  browser credential (Basic Auth, a cookie) on a signed-in victim's behalf. This is a bare JSON
  API with no ambient credential at all, reachable only by this one app's own explicit HTTP
  client — there is no browser session for a third party to ride.

If household members ever need distinct identities stronger than "whichever `Person` row you
tapped," that's a future `[UNKNOWN]` the design doc doesn't currently raise — not solved here.

## 2. Environment

| Variable | Default | Notes |
|---|---|---|
| `RESTAURANTS_API_BIND` | `127.0.0.1` | Loopback only. Refuses to start on `0.0.0.0`/`::` — same S12 reasoning `hermes-fleetops-ui.py` already states. |
| `RESTAURANTS_API_PORT` | `8106` | Verified free live via `ss -ltnp` on `dgx-spark`, 2026-12-13 (taken at that time: 8101 buzz, 8102 memory, 8093 RAG portal, 8103/8104 fleetops-ui, 6167 matrix, 443/22/25/111/9100, a handful of `10.129.10.x` RDMA-fabric ports — none of them 8106). |
| `RESTAURANTS_DB` | `/mnt/hermes-data/restaurants/restaurants.db` | Same store `hermes-fleetops-ui.py`'s `/restaurants` page already reads/writes — passed straight through to `hermes_restaurants_common.py`. |

## 3. Routes

| Route | Method | Notes |
|---|---|---|
| `/health` | GET | Plain liveness check, no DB touched. |
| `/sync/pull` | GET | `?since=<ISO-8601>`, or omitted for a full first-sync dump. Returns `people`/`restaurants`/`restaurant_scores`/`pick_log`/`dismissed_suggestions`, each filtered to rows changed after `since`, plus `server_time` (the watermark to send back as `since` on the next pull). |
| `/sync/push` | POST | The phone-authored write shapes: `restaurant_scores` (plain upsert — the phone unconditionally owns this table's conflicts), `pick_log` (merge-by-union, deduplicated on `(picked_restaurant_id, picked_at)`), `dismissed_suggestions` (idempotent), `new_restaurants` (a restaurant created fully offline — always gets a **fresh server-minted id**, returned in the response mapped against the request's own `client_id`, since Room's `Long` ids and the fleet's `TEXT` ids don't correspond), `research_requests` (design doc §6 step 1 — flags a restaurant for the not-yet-built `hermes-restaurants-research.py`, Phase 6). Every array is optional; every item is applied independently, so one malformed row can't abort the rest of a sync batch — the response names `applied`/`skipped` per category. |
| `/discovery` | GET | `?lat=&lon=&genre=` (genre optional, default `any`). The real Overpass fetch (design doc §5: "every household device shares one round trip") — a fresh cache hit costs nothing; a miss calls Overpass live, caches it, and returns the same dismissed/deduped-against-locals list the FleetopsUI Discovery tab's own review queue reads. |

Every write (`/sync/push`'s five shapes, `/discovery`'s cache populate, `/sync/pull`'s own
idempotent schema bootstrap on a brand-new store) opens its own connection and closes it in a
`finally`, the same discipline `hermes-fleetops-ui.py`'s write routes already follow.

## 4. `tailscale serve` exposure

Same TLS-termination pattern `hermes-fleetops-ui.py` already established — reused, not
reinvented:

```bash
sudo tailscale serve --bg --https=8107 http://127.0.0.1:8106
sudo tailscale serve status          # verify; --https=8107 off  to remove
```

Port **8107** for the HTTPS front, **8106** for the plain-HTTP loopback backend — both verified
free live (§2) before being chosen, the same way 8103/8104 were for `hermes-fleetops-ui`. The
phone's sync worker (Build order Phase 5, not yet built) talks to
`https://spark.tail1a534.ts.net:8107`.

## 5. Install

```bash
cp hermes-restaurants-api.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now hermes-restaurants-api.service
```

Not yet done on any live checkout as of this file's 1.0.0 — see
`RESTAURANT_PICKER_INTEGRATION_DESIGN.md`'s own build-order table (in `RestaurantPickerApp`) for
this phase's status.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial version, S49 Build order Phase 4: `hermes-restaurants-api.py` + its systemd unit + this README. |
