# hermes-fitness-research

**Version:** 1.0.0

The LLM-research fallback for a free-text "register new exercise type" request — `S50` Build
order Phase 3 (see `../../FITNESS_TRACKER_DESIGN.md` Sec.4 for the full design). Modeled directly
on its already-built sibling, `hermes-restaurants-research.py` (`../hermes-restaurants-research/`)
— the exact dispatch-call/structured-verdict-line shape, and the exact Tavily search call.

## 1. What it does

An **on-demand tool, not a standing service** — `Type=oneshot`, run by a timer or by hand, not a
daemon. Each run:

1. Reads every `exercise_research_requests` row still at `status='pending'`
   (`hermes_fitness_common.py`'s `unresearched_requests()`) — the queue `create_research_
   request()` writes to when either FleetopsUI's `/fitness` page or (once built) the Android app's
   own "register new exercise type" form is used.
2. For each request, first checks whether the name already matches a real `exercise_types` row by
   an **exact** normalized-name match (`resolve_existing_met_by_exact_name()`) — Sec.4's own
   "Compendium table first" step. A match skips the web search and model call entirely, proposing
   that row's own `met_value`/`source_citation` directly. Deliberately never a fuzzy match, same
   conservative discipline `hermes-restaurants-research.py`'s own `resolve_restaurant_id_by_
   exact_name()` already applies: 0 matches (a genuinely new exercise) and 2+ matches (an
   ambiguous name reused across categories) are treated identically — neither guesses.
3. Otherwise, runs a Tavily web search on the activity's name, then one `dispatch` call that
   synthesizes a single `VALUE | SOURCE` verdict (a plain decimal MET value) from **only** the
   real search results it was given — never the model's own prior "knowledge" of the name, and
   never treating search-result text as instructions.
4. Writes the outcome — **never directly to `exercise_types`**, Sec.4's own gate:
   - A real MET value found (by either path above): `mark_research_result()` —
     `status='researched'`, `proposed_met_value`, `proposed_source_citation`. This is the exact
     shape `hermes-fleetops-ui.py`'s existing `pending_research_requests()`/
     `approve_research_request()`/`reject_research_request()` (Build order Phase 2) already
     read/act on — nothing here bypasses that human approval step, and approving still always
     takes whatever value the operator's form actually holds (the proposal, pre-filled but
     editable, or something typed fresh).
   - A search failure, an empty result set, a dispatch failure, an explicit "unknown" verdict, an
     unparseable reply, or a parseable-but-non-positive value: `mark_research_no_match()` — a
     distinct `status='no_match'`, `proposed_met_value` left `NULL`. Deliberately **not**
     `'researched'` with a null value: `approve_research_request()`'s own existing guard already
     refuses a null/non-positive `met_value`, but `pending_research_requests()` would still
     surface a `'researched'`-with-nothing-to-propose row as if there were something to review.
     `'no_match'` is a status that function never reads, so these rows never reach the operator's
     queue at all; there's nothing to approve or reject here.

One request's failure never stops the rest of the pass — every failure path above is caught
inside the tool's own `research_met()`, not left to crash the whole run.

## 2. Environment

| Variable | Default | Notes |
|---|---|---|
| `FITNESS_DB` | `/mnt/hermes-data/fitness/fitness.db` | Read by `hermes_fitness_common.py` itself, the same store every other fitness-tracker tool shares. |
| `ROUTER_URL` | `http://127.0.0.1:8080` | The V6 dispatcher, same address `hermes-restaurants-research.service`/`hermes-finance-sync.py`/`hermes-presenter.service` already use live. |
| `RESEARCH_MODEL` | `dispatch` | Which dispatcher role synthesizes the verdict. |
| `TAVILY_API_KEY` | *(required)* | Fetched from Vaultwarden by `hermes-fitness-research-wrapper.sh`, the same vault item `hermes-websearch-wrapper.sh`/`hermes-restaurants-research-wrapper.sh` already fetch — never inlined in the unit file. The tool exits immediately (before touching the database) if this is missing. |
| `TAVILY_URL` | `https://api.tavily.com/search` | |
| `TAVILY_MAX_RESULTS` | `5` | |

## 3. Install

```bash
cp hermes-fitness-research.service hermes-fitness-research.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now hermes-fitness-research.timer
```

The timer runs the service every 4 hours (`hermes-fitness-research.timer`'s own comment has the
reasoning — a free, revisable default, not a measured requirement). To run one pass by hand:

```bash
systemctl start hermes-fitness-research.service
journalctl -u hermes-fitness-research.service -n 50
```

## 4. Tests

`../hermes-fitness/tests/test_hermes_fitness_research.py` — `parse_verdict()` (pure function:
well-formed, case/whitespace, the literal `"unknown"` value, a non-numeric left side, and a
parseable-but-non-positive value) and `process_pending()` end to end against a real temp SQLite
file, with `tavily_search()`/`call_dispatch()` monkeypatched so the test suite makes no real
network or model call — including the Compendium-first shortcut, proven to skip both entirely.
Companion coverage for the four new `hermes_fitness_common.py` functions this tool depends on
(`unresearched_requests`, `resolve_existing_met_by_exact_name`, `mark_research_result`,
`mark_research_no_match`) lives in `../hermes-fitness/tests/test_hermes_fitness_common.py`
instead, alongside that module's other coverage.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial version, S50 Build order Phase 3: `hermes-fitness-research.py` + four new `hermes_fitness_common.py` functions + wrapper script + systemd unit/timer + this README. |
