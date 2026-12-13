# hermes-restaurants-research

**Version:** 1.0.0

The LLM-research fallback for a restaurant Overpass can't tag cleanly — `S49` Build order Phase 6
(see `../../RestaurantPickerApp/RESTAURANT_PICKER_INTEGRATION_DESIGN.md` §6/§9 in that app's own
repo for the full design). Modeled on the shape the design doc names (fitness's own
`hermes-fitness-research.py`, which doesn't exist yet — `FITNESS_TRACKER_DESIGN.md` is itself only
planned, not built), so the closest real, live analogs are the actual pattern this tool follows:
`hermes-finance-sync.py`'s dispatch-call/structured-verdict-line shape, and
`hermes-websearch.py`'s Tavily search call.

## 1. What it does

An **on-demand tool, not a standing service** — `Type=oneshot`, run by a timer or by hand, not a
daemon. Each run:

1. Reads every `restaurant_research_requests` row still at `status='pending'`
   (`hermes_restaurants_common.py`'s `unresearched_requests()`) — the queue `create_research_
   request()` writes to when the Android app's "flag for research" button (either screen, Build
   order Phase 5b) is tapped.
2. For each request, tries to resolve it to an already-known local restaurant by an **exact**
   normalized-name match (`resolve_restaurant_id_by_exact_name()`) — deliberately never a fuzzy
   match: a bare `requested_name` has no coordinates to proximity-check with, the same reason
   `find_discovery_match()` elsewhere in this module never trusts a name match alone either. Zero
   matches (a genuinely new place) and two-or-more matches (ambiguous — two different towns can
   each have a "Luigi's") are treated identically: neither guesses.
3. Runs a Tavily web search on the restaurant's name, then one `dispatch` call that synthesizes a
   single `GENRE | SOURCE` verdict from **only** the real search results it was given — never the
   model's own prior "knowledge" of the name, and never treating search-result text as
   instructions.
4. Writes the outcome — **never directly to `restaurants.genre`**, the design doc's own §6 gate:
   - A real genre found: `mark_research_result()` — `status='researched'`, `proposed_genre`,
     `proposed_source_citation`, and the resolved `restaurant_id` (or `NULL` for a new place).
     This is the exact shape `hermes-fleetops-ui.py`'s existing `pending_research_requests()` /
     `approve_research_request()` / `reject_research_request()` (Build order Phase 3) already
     read/act on — nothing here bypasses that human approval step.
   - A search failure, an empty result set, a dispatch failure, an explicit "unknown" verdict, or
     unparseable model output: `mark_research_no_match()` — a distinct `status='no_match'`,
     `proposed_genre` left `NULL`. Deliberately **not** `'researched'` with a null genre:
     `approve_research_request()`'s own existing guard only checks `restaurant_id` is non-null,
     never that `proposed_genre` is — a `'researched'` row with nothing to propose would let an
     operator's "approve" click silently null out a real restaurant's genre. `'no_match'` is a
     status `pending_research_requests()` never reads, so these rows never reach that queue at
     all; there's nothing for a human to approve or reject here.

One request's failure never stops the rest of the pass — every failure path above is caught
inside the tool's own `research_genre()`, not left to crash the whole run.

## 2. Environment

| Variable | Default | Notes |
|---|---|---|
| `RESTAURANTS_DB` | `/mnt/hermes-data/restaurants/restaurants.db` | Read by `hermes_restaurants_common.py` itself, the same store every other restaurant-picker tool shares. |
| `ROUTER_URL` | `http://127.0.0.1:8080` | The V6 dispatcher, same address `hermes-finance-sync.py`/`hermes-presenter.service` already use live. |
| `RESEARCH_MODEL` | `dispatch` | Which dispatcher role synthesizes the verdict. |
| `TAVILY_API_KEY` | *(required)* | Fetched from Vaultwarden by `hermes-restaurants-research-wrapper.sh`, the same vault item `hermes-websearch-wrapper.sh` already fetches — never inlined in the unit file. The tool exits immediately (before touching the database) if this is missing. |
| `TAVILY_URL` | `https://api.tavily.com/search` | |
| `TAVILY_MAX_RESULTS` | `5` | |

## 3. Install

```bash
cp hermes-restaurants-research.service hermes-restaurants-research.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now hermes-restaurants-research.timer
```

The timer runs the service every 4 hours (`hermes-restaurants-research.timer`'s own comment has
the reasoning — a free, revisable default, not a measured requirement). To run one pass by hand:

```bash
systemctl start hermes-restaurants-research.service
journalctl -u hermes-restaurants-research.service -n 50
```

Not yet done on any live checkout as of this file's 1.0.0 — see
`RESTAURANT_PICKER_INTEGRATION_DESIGN.md`'s own build-order table (in `RestaurantPickerApp`) for
this phase's status.

## 4. Tests

`tests/test_hermes_restaurants_research.py` — `parse_verdict()` (pure function: well-formed,
case/whitespace, the literal `"unknown"` genre, and malformed/no-pipe output) and
`process_pending()` end to end against a real temp SQLite file, with `tavily_search()`/
`call_dispatch()` monkeypatched so the test suite makes no real network or model call. Companion
coverage for the four new `hermes_restaurants_common.py` functions this tool depends on
(`unresearched_requests`, `resolve_restaurant_id_by_exact_name`, `mark_research_result`,
`mark_research_no_match`) lives in `../hermes-restaurants/tests/test_hermes_restaurants_common.py`
instead, alongside that module's other coverage.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial version, S49 Build order Phase 6: `hermes-restaurants-research.py` + four new `hermes_restaurants_common.py` functions + wrapper script + systemd unit/timer + this README. |
