# Restaurant Picker Fleet Integration — Target Design

**Version:** 1.1.0

**Status:** Planned, not executed. Direct operator request, 2026-12-13: evaluate the integration story in
`../HermesAgentV6/FITNESS_TRACKER_DESIGN.md` and lay out a plan to bring `../RestaurantPickerApp/` (own
repo, own git history, `github.com/madbikernc/RestaurantPickerApp`) up to the same level.

**Purpose:** fold the existing, fully-built `RestaurantPickerApp` into the Hermes fleet the way the
Fitness Tracker design folds a brand-new app in — a FleetopsUI admin page, and a fleet-hosted backend
reachable over Tailscale so household data syncs across devices — **without** reversing the app's own
stated core design principle: the local database is the source of truth for identity/preference, and the
app must keep working with zero connectivity. That constraint has no analog in the fitness design, which
assumed an always-connected client; reconciling it is the one piece of real new design work this plan
does that the fitness doc didn't have to.

**Status legend**, same convention as `FINANCE_TRACKER_DESIGN.md`/`FITNESS_TRACKER_DESIGN.md`:
`[DECIDED]` operator chose · `[PROPOSED]` recommendation, not ratified · `[UNKNOWN]` needs operator input ·
`[RISK]` flagged concern.

---

## 1. The fitness tracker's integration pattern, restated

What "fleet integration" actually consists of, read directly out of `FITNESS_TRACKER_DESIGN.md`:

1. A dedicated fleet-hosted store (`/mnt/hermes-data/fitness/fitness.db`), isolated per feature — not
   bolted onto an existing database.
2. A dedicated `hermes_<feature>_common.py` module owning schema + business logic, no rendering — shared
   by every surface that touches the data, so there is exactly one calculation path (there, the MET
   formula), never two implementations quietly drifting apart.
3. An admin surface folded into the **existing** `hermes-fleetops-ui.py` — its `ROUTES` dict, shared Basic
   Auth + CSP/CSRF machinery, and bulk-row-POST convention, reused as-is. No new admin framework.
4. A **separate** small JSON API for the phone (`hermes-fitness-api.py`), deliberately not added to
   `hermes-fleetops-ui.py` itself, because the phone's auth model (per-individual identification) doesn't
   fit that page's one shared admin password. Isolates the different auth surface instead of mixing it in.
5. Exposure over the fleet's existing Tailscale tailnet via `tailscale serve` — the same TLS-termination
   pattern already live for `hermes-fleetops-ui`, no new VPN/cert machinery.
6. A gated propose-then-approve pipeline for any LLM- or web-sourced value that affects live numbers,
   explicitly modeled on HermesGuard's confirm-cascade and the Finance Tracker's AI Review flow — never
   auto-committed into data a goal or a ranking depends on.
7. Explicit per-decision tags (`[DECIDED]`/`[PROPOSED]`/`[UNKNOWN]`/`[RISK]`) instead of silently assumed
   defaults.
8. A real multi-individual data model, with a page-wide selector that scopes the UI — decoupled from auth
   (one shared admin password; the selector is a view filter, not an access boundary).
9. An explicit build-vs-buy call on the client itself (PWA vs. native), argued from real cost/maintenance
   tradeoffs rather than defaulted.
10. Open questions named for the operator (§7 of that doc) instead of guessed past silently, and a phased
    build order ending in a `Status`/`Date` table.

**Two things worth flagging about that doc itself, found while reading it closely, neither changing the
pattern above but both worth your attention:**
- It cites "HermesGuard's confirm-cascade" as existing prior art, but HermesGuard (both layers) was fully
  decommissioned fleet-wide six days earlier (`CLAUDE.md` 1.6.0/1.7.0, 2026-12-06). The *pattern* is still
  valid to borrow; the literal service it names is gone, so a future reader could wrongly infer a live
  dependency.
- It lives in `HermesAgentV6`, whose own `IMPLEMENTATION_PLAN.md` states (§0) that this fleet started
  "fresh... no `router.py`/Buzz/fleetops-ui assumptions, no existing role roster" — yet the fitness design
  depends entirely on `hermes-fleetops-ui.py`'s `ROUTES` dict, Basic Auth, and the `tailscale serve`
  pattern, all of which I confirmed live and current in `HermesAgentV5`, not V6. That looks like a
  repo-placement mismatch — the same flavor of mix-up as `RestaurantPickerApp/AGENTS.md` turning out to be
  `HermesAgentV6`'s own instructions file, pasted into the wrong repo. Worth a direct check with you (§10)
  rather than silently copying the same placement here.

This doc is placed in `HermesAgentV5` instead, matching where the software it actually depends on
(`hermes-fleetops-ui.py`, Tailscale config, the `hermes_finance_common.py` pattern) really lives.

---

## 2. What doesn't transfer: offline-first

The fitness app's Android requirement list (§1 of that doc) opens with "Connects over Tailscale" — it has
no offline mode at all, by design. `RestaurantPickerApp`'s README states the opposite as its **core
design principle**: "the local database is the source of truth for identity and preference... everything
else... works offline against cached data." Giving it fitness's level of fleet integration without
quietly reversing that principle means solving a sync problem the fitness design never had to.

**`[DECIDED]`**, direct operator instruction, 2026-12-13: the phone keeps a full **offline cache**, not a
thin client — Room stays the thing every screen reads from, and it works exactly as it does today with
zero connectivity. That cache **synchronizes against the fleet's copy whenever Tailscale is up**, not on
a fixed schedule and not only on demand — the sync worker (§8) treats "the tailnet is reachable" as its
own trigger, the same way this fleet's `tailscale serve` pattern already assumes a device is either on
the tailnet or it isn't. Tonight's ranking stays computable with zero connectivity from whatever is in the
local cache at the time, exactly as today.

**`[DECIDED]`**, same instruction — the conflict rule, split by *what kind of data it is*, not by which
side edited more recently:
- **Restaurant database fields — names, locations, hours of operation — the fleet's copy wins a tie.**
  This is `restaurants.name`, `.latitude`/`.longitude`/`.address`, and
  `.hoursRaw`/`.hoursLastFetched`/`.hoursSource`. This data is meant to read the same everywhere and gets
  centrally enriched (Overpass, operator correction) — a stale phone shouldn't be able to re-assert an old
  address over a fleet-side fix.
- **User preferences and user scoring — the phone's local copy wins a tie.** This is `restaurant_scores`
  (the 1–10 per-person score) and any field representing *this person's own stated taste* rather than a
  fact about the restaurant. A person's own just-entered opinion on their own device shouldn't be
  silently clobbered by a fleet copy that is, from that device's point of view, always one round trip
  behind.

`genre`/`genreSource` and the new `people` table aren't covered by either literal category the
instruction named — see §5 for how they're provisionally assigned, flagged for confirmation rather than
guessed past silently.

---

## 3. Current state of `RestaurantPickerApp` (baseline, read directly from its source)

- Three Room entities: `people` (`id`, `name`, `isDefaultAttendee`), `restaurants` (`id`, `name`, `genre`,
  `genreSource`, lat/lng, `osmType`/`osmId`, `address`, `hoursRaw`/`hoursLastFetched`/`hoursSource`,
  `userAdded`), `restaurant_scores` (`restaurantId`+`personId` composite key, `score` 1–10).
- `genre` is deliberately an unstructured normalized string, not an enum/taxonomy (`normalizeGenre()`) —
  a stated design choice, not an oversight.
- Discovery results and dismissed suggestions live in a JSON file on-device (`discovery/DiscoveryStore.kt`),
  not Room, cached 36h per area+genre.
- No pick-history/activity log exists anywhere — "tonight's pick" is computed fresh each time
  (`ranking/TonightRanker.kt`) and never persisted.
- No backend, no auth, no multi-device story: one local database per installed app. A second phone
  installing the app today starts from the bundled seed with no knowledge of the first phone's scores or
  additions.
- `WorkManager` is already named in the README's own tech-stack table as intended for "Background work,"
  unused by any of the six build-order steps shipped so far — a sync worker fits a slot already planned
  for, not a new dependency.

---

## 4. Target architecture

- New store: `/mnt/hermes-data/restaurants/restaurants.db` + `hermes_restaurants_common.py` — schema and
  business logic only (ranking formula, dedup, MET-style "one calculation path" discipline), no rendering,
  same separation `hermes_finance_common.py`/`hermes_fitness_common.py` already establish.
- FleetopsUI `/restaurants` page, added to the existing `ROUTES` dict in `hermes-fleetops-ui.py`, reusing
  its Basic Auth + CSP/CSRF + bulk-row-POST machinery as-is.
- `hermes-restaurants-api.py`, a small dedicated JSON API behind its own `tailscale serve` endpoint,
  sharing `hermes_restaurants_common.py` — isolated from the admin tool for the same reason fitness's API
  is: the phone doesn't use the shared Basic Auth password.
- Sync model (`[DECIDED]`, §2): Room is a full offline cache, not a thin client; a `WorkManager` job
  reconciles against `hermes-restaurants-api.py` whenever Tailscale connectivity comes up, applying §2's
  per-category conflict rule (fleet wins on restaurant facts, phone wins on this person's own
  preferences/scores) field by field, never a single whole-record winner.

---

## 5. Data model

Mostly a direct, 1:1 fleet-hosted mirror of what already exists on-device, plus the pieces needed to give
FleetopsUI something to show that doesn't exist in any form today:

- **`people`** — fleet-hosted copy of the existing table. No bodyweight-style per-person physical field
  belongs here; don't import fitness's schema wholesale where it doesn't fit. **Conflict owner:
  `[UNKNOWN]`** — a household member's own name/default-attendee flag is neither "restaurant database"
  nor "scoring" in the instruction's literal sense; `[PROPOSED]` fleet wins, grouping it with identity/
  metadata rather than personal taste, pending confirmation (§10).
- **`restaurants`** — fleet-hosted copy of the existing columns, plus a sync version/timestamp for
  conflict detection (§8). **Conflict owner: fleet `[DECIDED]`** for name/location/hours fields.
  `genre`/`genreSource` weren't literally named either way; `[PROPOSED]` grouped with the rest of this
  table (fleet wins), since it's restaurant metadata rather than personal taste — flagged for confirmation
  (§10), since a user-corrected genre arguably has more of a "this person's judgment" flavor than an
  address does.
- **`restaurant_scores`** — fleet-hosted copy, 1:1. **Conflict owner: phone `[DECIDED]`** — this is the
  literal "user preferences and user scoring" the instruction names.
- **`pick_log`** *(new)* — id, picked_restaurant_id, attendee_person_ids (JSON list), genre_filter,
  picked_at, logged_via (android / fleetops). Doesn't exist anywhere today; without it, FleetopsUI's
  "activity summary" section (mirroring fitness §5.1) has nothing to summarize. Append-only by
  construction — a new pick is a new row, never an edit — so the fleet/phone tie rule doesn't apply;
  rows merge by union, deduplicated on `(picked_restaurant_id, picked_at)`.
- **`discovery_cache` / `dismissed_suggestions`** *(new, fleet-hosted)* — today's on-device JSON file
  (`DiscoveryStore.kt`), centralized so every household device shares one Overpass round trip and one
  dismiss list instead of each phone re-querying and re-deciding independently. **Conflict owner: fleet
  `[PROPOSED]`** — grouped with restaurant/discovery facts, not personal taste; practically, "once
  dismissed, stays dismissed" (most-restrictive-wins) regardless of which side is nominally canonical.
- No `exercise_research_requests`-style table is proposed — see §6 for why that gate doesn't map over
  cleanly.

---

## 6. Does this need a gated AI-research pipeline, fitness-tracker-style?

Fitness's confirm-gate exists because MET values are judgment-call estimates with real downstream
consequence (goals, cross-person comparability), sourced partly from an LLM web-search fallback.
Restaurant Picker's external data is structurally different:

- Overpass/OSM data (name, genre tag, hours, coordinates) is a raw structured fact from one citable
  source, already consumed with a human in the loop — the user taps "Add," sees prefilled fields, and
  every field's source (`osm` vs. `user`) is already tracked and shown. No LLM involved, no estimate.
  **`[PROPOSED]`:** no new approval gate needed for this path — it already satisfies the principle the
  fitness gate exists to protect.
- `normalizeGenre()` takes OSM's free-text cuisine tag at face value, and a wrong tag already propagates
  un-reviewed into ranking/discovery filters today, pre-integration. **`[RISK]`, pre-existing, out of
  scope here** unless you want it addressed separately.
- A genuinely new capability would appear only if an LLM research fallback is added for restaurants
  Overpass can't tag cleanly (today the app just keeps the raw OSM text or leaves it blank — it doesn't
  research anything). **`[UNKNOWN]`:** is this wanted at all? If yes, it's the one piece of this plan
  that would need fitness's confirm-gate shape (propose into a review queue, never auto-write
  `restaurants.genre`), and the one piece that would trigger §9's benchmark-evaluation call.

---

## 7. FleetopsUI page (`/restaurants`)

Same five-section mapping fitness used, adapted to what this app actually has:

1. **Pick history** — once `pick_log` exists, recent picks per household/period.
2. **Restaurant + genre management** — table of `restaurants`, inline edit, same bulk-row-POST pattern
   `/budget` already established.
3. **Discovery review** — pending "something new" suggestions fleet-wide; add-with-scores or dismiss,
   same propose/review shape as AI Review, minus any LLM step per §6.
4. **Run tonight's pick from the browser** *(new capability, neither surface has it today)* — reuse
   `TonightRanker`'s formula, ported once into `hermes_restaurants_common.py`, so there is one ranking
   implementation, not two silently drifting ones across phone and fleet — same discipline the MET formula
   follows in fitness.
5. **Person selector** — reuses the existing `people` concept directly. Same caveat fitness states for its
   own selector: this page's shared Basic Auth is not per-person identity; the selector is a view filter,
   not an access boundary.

---

## 8. Android app changes

- **Transport:** Tailscale, same pattern as fitness — but unlike fitness, there's a real offline mode to
  preserve, not build from scratch. `[DECIDED]`: add sync, don't replace storage (§2/§4). The sync worker
  runs opportunistically on Tailscale connectivity changes (Android's `ConnectivityManager`/
  `NetworkCallback` against the tailnet interface, or a periodic `WorkManager` check if that proves
  unreliable in practice) — "whenever Tailscale is up," per the instruction, not a fixed timer regardless
  of reachability.
- **Individual identification:** simpler than fitness's open question — the app already has named `Person`
  rows the user picks from locally ("who's eating tonight"); no new login/PIN screen is needed. The only
  new question is whether synced writes need their own "which person made this edit" tag for conflict
  attribution. `[PROPOSED]`: reuse the attendee/person selection already made in the existing flow.
- **Conflict handling — `[DECIDED]`, direct operator instruction, 2026-12-13:** not last-write-wins by
  timestamp — **by data category.** When both sides changed the same row since the last successful sync:
  `restaurants`' name/location/hours fields take the fleet's value; `restaurant_scores` takes the phone's
  value. Mechanically this is a **field-level** merge, not row-level — a phone that both re-scored a
  restaurant *and* received a fleet-side hours correction in the same sync keeps its own score and takes
  the new hours, rather than one side winning the whole row. Each synced table needs its own
  last-synced-version/timestamp column (§5) to detect divergence at all; without it every sync looks like
  a conflict.

---

## 9. Benchmark-evaluation call (this project's own `CLAUDE.md` rule)

**Not needed** for the scope laid out above — no `hermes-router.py`/dispatcher chat-completions role is
touched anywhere in this plan; the ranking formula, Overpass calls, and sync logic are all deterministic,
no model call involved. Revisit this call only if §6's optional LLM-research fallback is ever actually
built — that would be a genuinely new capability with no existing ground truth, the same shape gaps 9 and
10 already got in `FLEET_BENCHMARK_DESIGN.md` §4.

---

## 10. Open questions for the operator

- **Is multi-device/household-wide sync an actual present need**, or does one phone already serve the
  household fine as-is? This whole plan is only worth building if the answer is "yes, more than one
  device needs to see the same data." Nothing else here should start before this is answered.
- ~~Conflict policy for simultaneous offline edits~~ — **resolved 2026-12-13** (§2/§8): fleet wins on
  restaurant facts (names, locations, hours), phone wins on user preferences/scoring.
- **`people` and `genre`/`genreSource`'s conflict ownership** (§5) weren't covered by either category the
  resolved policy names literally. Provisionally grouped with "fleet wins" — confirm or correct before
  build-order step 1 implements it.
- **Is the §6 LLM-research fallback** for Overpass misses wanted, or is "leave it blank/manual" fine
  indefinitely?
- **Should "run tonight's pick from the browser" (§7.4) exist at all**, or is that surface meant to stay
  strictly phone-only by design?
- **Where should this document actually live** — kept here in `HermesAgentV5` (chosen for matching its
  real code dependencies) or moved into `RestaurantPickerApp`'s own repo? And separately: **is
  `FITNESS_TRACKER_DESIGN.md`'s placement in `HermesAgentV6` intentional**, given it depends entirely on
  V5-era `hermes-fleetops-ui.py`/Tailscale machinery that V6's own `IMPLEMENTATION_PLAN.md` says it starts
  fresh without (§1)?

---

## 11. Build order

1. Schema + `hermes_restaurants_common.py`, with the ranking (`TonightRanker`) and dedup
   (`DiscoveryDedup`) logic ported once as the shared implementation — business logic only, no rendering.
2. `pick_log` + fleet-hosted `discovery_cache`/`dismissed_suggestions` — closes the "no fleet-wide
   history" gap before the page that needs it exists.
3. FleetopsUI `/restaurants` page — management, discovery review, person selector, pick history once
   step 2 lands.
4. `hermes-restaurants-api.py` + `tailscale serve` exposure.
5. Android sync worker — push/pull against the API, conflict policy per §8's answer, offline mode
   unchanged and still fully functional with zero connectivity.
6. Stretch, scope pending §10: LLM-research fallback with its own confirm-gate (§6); browser-triggered
   pick (§7.4).

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1. Schema + `hermes_restaurants_common.py` | not started | 2026-12-13 | Needs a sync-version/timestamp column per synced table (§8); `people`/`genre` conflict ownership pending confirmation (§10) |
| 2. `pick_log` + fleet-hosted discovery/dismiss tables | not started | 2026-12-13 | |
| 3. FleetopsUI `/restaurants` page | not started | 2026-12-13 | Gated on step 2 for the history section |
| 4. `hermes-restaurants-api.py` + Tailscale exposure | not started | 2026-12-13 | |
| 5. Android sync worker | not started | 2026-12-13 | Conflict policy now decided (§2/§8); still blocked on §10's multi-device-need answer |
| 6. LLM-research fallback / browser-triggered pick | not started | 2026-12-13 | Stretch; scope pending §10 |

---

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial design. Direct operator request: evaluate `HermesAgentV6/FITNESS_TRACKER_DESIGN.md`'s integration pattern and lay out an equivalent plan for `RestaurantPickerApp`. Identified the one principle that doesn't transfer (offline-first, §2) and proposed a hybrid sync model to preserve it; confirmed the app's current schema directly against its Room entity source rather than from the README alone; proposed no new AI-research gate for the existing Overpass path (§6) since it's already structurally different from fitness's MET-estimate problem; flagged two accuracy/placement issues found in the fitness doc itself (stale HermesGuard reference, V6/V5 dependency mismatch) without altering it. No benchmark-evaluation gap opened — no model-role capability in scope. |
| 1.1.0 | 2026-12-13 | Direct operator instruction resolving two of §10's open questions. Sync model decided: a full offline cache (Room, unchanged from today) that reconciles against the fleet whenever Tailscale connectivity is up, not on a fixed schedule (§2/§4/§8). Conflict policy decided by data category, not by timestamp: the fleet's copy wins a tie on restaurant database fields (names, locations, hours of operation); the phone's local copy wins a tie on user preferences and user scoring. Specified mechanically as a field-level merge, not row-level (§8), requiring a sync-version/timestamp column per synced table (§5/§11). `people` and `genre`/`genreSource` weren't covered by either literal category named — provisionally grouped with "fleet wins" and flagged for confirmation rather than guessed past silently (§5/§10). Minor bump — decisions added and detailed, nothing prior reversed. |
