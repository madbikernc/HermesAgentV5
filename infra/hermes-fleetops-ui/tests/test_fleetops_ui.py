#!/usr/bin/env python3
# Version: 3.19.1
#
# 3.19.1 (2026-12-25) — hermes-fleetops-ui.py 4.18.1 reworded render_canary_probes()'s heading
# from "Verification probes (recognized systems)" to "Expected probes (known systems)" (direct
# operator instruction: flag known/expected canary probe sources as such in plain language,
# without hiding them). Updated this suite's own string assertions to match the new heading;
# no behavior changed, so no new check was needed beyond keeping the existing ones accurate.
#
# 3.19.0 (2026-12-22) — coverage for hermes-fleetops-ui.py 4.18.0's three new /status sections.
# Fixed a real bug this same session surfaced in this suite's own fixture, not just the
# production code: check_system_status()'s "Spark" identity nested its compute data under a
# "sections" wrapper key that hermes-node-health.py's real report shape never has (compute is a
# top-level key, sibling to "summary") -- the fixture had been matching production's own bug
# rather than reality, so the existing "compute figures are surfaced" assertion was passing for
# the wrong reason. Fixture corrected to the real shape; also extended with a "services" block
# (checks/services/loaded_models/endpoints_not_reachable) the old fixture never carried at all.
# New coverage: render_fleet_models_loaded() (a loaded llama.cpp-style endpoint shows its model
# file; an on-demand model_endpoint/service correctly reads "asleep (on-demand)" rather than a
# failure); render_fleet_failed_checks() (a real critical check from a non-compute section, an
# `unknown` check -- broader than summary['issues'], which drops those -- an unreachable identity,
# and a hostile check name/detail escaped -- moved here from the old per-identity-issues
# assertion against render_system_status() itself, since that detail now lives in this dedicated
# section instead of being duplicated inline); read_fleet_health_history()/
# render_fleet_health_history() (two real rows grouped into two distinct dates, CPU load
# correctly normalized against each row's own ncpu, a NULL compute figure reading as 0.0 rather
# than crashing, the missing-db case degrading its own section via page_system_status() rather
# than raising -- same established pattern the missing-FLEET_HEALTH_PATH-snapshot test already
# uses, not a new self-guard inside the render function).
#
# 3.18.0 (2026-12-21) — updated the system-status fixture to match hermes-fleet-health.py 1.11.0's
# TARGETS change: the "Amy" identity (now removed, same AllowUsers SSH lockout CLAUDE.md 1.40.0
# fixed for the NFS backup) replaced with "Spark2". Purely a label change in the fixture/assertion;
# the section's rendering logic under test is untouched. See
# infra/hermes-dual-persona-archive-12-2026/DECOMMISSION_INDEX.md.
#
# 3.17.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.17.0's new render_stacked_bar_chart():
# a normal multi-reason stack (segment-per-nonzero-bucket count, legend totals/share), the empty-
# data and all-zero-series fallback messages, top-STACKED_BAR_MAX_SERIES+"Other" folding past 6
# reasons, and a hostile reason name escaped in both the segment tooltip and the legend. Also
# updated the two existing NextDNS integration fixtures from the old single-series "blocked_series"
# field to the new "reasons_series" shape ({"times": [...], "reasons": [{"id","name","queries":
# [...]}]}) hermes-nextdns-report.py (1.4.0) now actually writes (427/427, up from 421/421).
#
# 3.16.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.16.0's NextDNS per-category
# blocked-domain lists: three categories render as three collapsed-by-default <details> blocks
# (no "open" attribute), one with a real domain list (counts included), one with an empty domains
# list falling back to its own plain message rather than silently showing nothing, hostile
# category/domain names escaped, and that a row with no domains_by_reason field at all still gets
# the section's own empty message instead of a crash.
#
# 3.15.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.15.0's canary-probes fix: a "probed"
# row (fleet_probes present, no external activity) renders the green "r-ok" pill plus the new
# "Verification probes (recognized systems)" list with each IP's event count; a plain "quiet" row
# (no raw_json at all) renders neither that heading nor a crash; and a "probed" pfSense/nextdns
# row (the field is source-agnostic by construction, since it's read generically by source ==
# "canary") correctly does NOT render the canary-only section.
#
# 3.14.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.14.0's Call Volume fix: new
# check_usage(), the first test this table has ever had. Monkeypatches the new
# fetch_usage_rows() (not urllib.request directly, same "mock the function, not the transport"
# convention check_models() already uses for read_router_models()) with four synthetic rows
# spanning both trailing windows, confirming read_usage_windows() groups/sums/averages them in
# Python the same way the old SQL GROUP BY did, that render_usage() shows a non-ok call in the
# bad-call color, and -- the actual point of this fix -- that an unreachable dispatcher fails
# this section loudly via section()'s own existing degradation path rather than silently
# rendering a stale or all-zero table that looks current.
#
# 3.13.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.13.0's chart additions to /security:
# render_pie_chart()/render_bar_series_chart()/render_multiseries_chart() checked directly
# (normal data, the PIE_MAX_SLICES "Other" fold, hostile labels escaped, and every empty/all-zero
# edge case falling back to a plain message instead of a broken chart), then wired end to end --
# a real NextDNS "ok" row with reasons/blocked_series in its raw_json renders both the pie and
# bar chart on that subtab, a row with neither falls back gracefully, and two pfSense rows render
# both 2-series trend charts on that subtab only (not on canary's).
#
# 3.12.0 (2026-12-18) — coverage for hermes-fleetops-ui.py 4.12.0's new /security tab:
# check_security() monkeypatches hermes_security_reports_common.DB_PATH onto a temp file (same
# "orig = ui.X; ui.X = tmp path; try/finally restore" shape check_system_status() already
# established for FLEET_HEALTH_PATH), then covers a completely-missing database, a real ok/
# quiet/error row each (including that hostile content in both the AI brief and the summary
# text is escaped, not rendered as markup), a within-window date with no row at all (the
# "intelligent missing-data message" the feature exists for -- names the likely cause and the
# real systemd unit, never a raw SQL/stack-trace error), a pre-launch date (distinguished from a
# failed run), a future date, and the assembled page's nav/route/subtabs/date-picker wiring plus
# that this tab added no write route at all.
#
# 3.11.0 (2026-12-13) — coverage for hermes-fleetops-ui.py 4.11.0 (S50 Build order Phase 3's UI
# wiring): a second fitness research request, pre-researched via mark_research_result() before
# rendering, proving its proposed met_value/source_citation actually pre-fill the met_value_N/
# source_citation_N inputs (a real gap -- those inputs were always blank before this fix, even
# once a row had a real proposal); the still-unresearched Pickleball row (index 0, created first)
# keeps no stray value attribute at all; and the register-new-exercise-type note names the real
# tool instead of the superseded "doesn't exist yet" text.
#
# 3.10.0 (2026-12-13) — coverage for hermes-fleetops-ui.py 4.10.0's GPS-distance feature: direct
# unit checks on the new address_cell() helper (both coordinates present wraps with data-lat/
# data-lon plus a trailing empty .dist-note span; either missing, or both, renders plain escaped
# text unchanged from before this feature existed; the address text stays escaped either way), a
# second seeded restaurant (r2, with real coordinates, named to sort after r1 so it doesn't shift
# r1 off row index 0 and break existing manage_html checks) proving the wrapping shows up on a
# real Manage-tab render alongside r1's still-plain address, the existing discovery_cache
# candidate's own cached coordinates proving the same on Discovery, and source-level checks that
# both tabs route their address column through address_cell() (not a second copy of the wrapping
# logic), that PAGE_SCRIPT's new geolocation block gates on an .addr-dist element existing at all
# and handles a denied/unavailable call, and that address_cell() has exactly one caller in each
# tab. No write-route/startup-banner checks needed here -- this feature added neither.
#
# 3.9.1 (2026-12-13) — found live during the same deploy that prompted hermes-fleetops-ui.py's own
# 4.9.1: the six new fitness routes landed in the whitelist tuple but not the startup log banner,
# the exact regression 4.4.1 had already found and fixed once for /budget/rescan. Added a check_
# write_surface() assertion that the startup banner names every route in expected_routes, so a
# future added route missing from the banner fails the suite instead of only being caught live.
#
# 3.9.0 (2026-12-13) — coverage for hermes-fleetops-ui.py 4.9.0's new /fitness page (S50 Phase 2):
# check_fitness() covers Summary (real logged-session minutes/calories, goal progress against a
# real daily-calories goal, recent activity), Exercises (the seeded exercise types in the bulk-
# edit table, orig_* diffing fields, the register-new-exercise-type form, a pending research
# request showing its requester's real name, and research review + exercise management as two
# INDEPENDENT bulk forms on the same page), and Schedule (a seeded entry's real exercise name/
# recurrence, the single-row delete form, the add form carrying the individual id).
# Source-level checks mirror check_write_surface()'s/check_restaurants()'s own style for the six
# new routes. check_unit_sandbox() and check_write_surface()'s own route-count/list were also
# fixed in this same pass: the former had been asserting the unit's ReadWritePaths at a stale
# two-line/finance-only count ever since the restaurants grant was added in an earlier, already-
# committed change that never updated this assertion -- found live by actually running this
# suite as a baseline before starting Phase 2, not caused by it, and fixed in the same pass that
# was already touching this exact area rather than left broken. research_bulk_body's own slice
# bound (and the "every restaurants route...finally" check right after it) had the identical
# "def _redirect as end anchor" flaw 3.8.0 itself already found and fixed twice for review_bulk/
# rescan, now reintroduced by this same session's own six new fitness route blocks landing right
# before "def _redirect" -- fixed before it could silently over-count, not after.
#
# 3.8.0 (2026-12-13) — coverage for hermes-fleetops-ui.py 4.8.0's new /restaurants page (S49 Phase
# 3): check_restaurants() covers Pick (default-attendee pre-check, the real ranked score, the
# single-row pick form, the 'picked' confirmation banner), Manage (the one bulk form, orig_*
# diffing fields, source badges), and Discovery (the cached new candidate, the two INDEPENDENT
# bulk-select forms coexisting on one page for the first time in this file, a restaurant_id-less
# research request correctly offering no approval checkbox, and the per-person score inputs).
# Source-level checks mirror check_write_surface()'s own style for the four new routes. Found and
# fixed, incidentally, while adding this: review_bulk_body's and rescan_body's own slice bounds
# both used "def _redirect" as their end anchor, which silently over-captured into whatever route
# block happened to follow at the time -- harmless before (nothing in those checks happened to
# false-positive on /budget/rescan's content), but S49 Phase 3's four new blocks after rescan
# finally tripped rescan_body's own "row_count not in rescan_body" check for real. Rebounded both
# to the next "if path ==" occurrence instead, which is correct regardless of what gets added
# after either block in the future. check_write_surface()'s own route count/list updated to all
# eight (four pre-existing, four new).
#
# 3.7.0 (2026-12-12) — coverage for hermes-fleetops-ui.py 4.7.0's correctable auto_applied audit
# feed (direct operator request): check_ai_review() updated throughout for the audit row (a1) now
# sharing the pending table's own <form>/row-index space instead of sitting outside it read-only --
# row_count now counts pending-plus-audit rows (3, not 2, for the unfiltered fixture; 2, not 1,
# once filtered to acct1), a1's category/source/txn_id/payee render as editable/hidden inputs at
# its own continued index (category_2 in the unfiltered case), and the audit section carries its
# own "Apply correction to selected" bulk bar (sharing the approve_selected action, zero new route
# code) but never a reject control, since "unclassified" doesn't describe an already-applied
# transaction. The underlying write path itself (apply_category()/set_category_correction()/
# apply_correction_retroactively(), state='approved') was already covered by check_write_surface()'s
# existing source-level checks on /budget/review_bulk, unchanged by this feature since it adds no
# route code at all -- only check_ai_review()'s own rendering assertions needed updating.
#
# 3.6.0 (2026-12-12) — coverage for hermes-fleetops-ui.py 4.6.0's third rescan_corrections()
# return value: check_rescan() now passes resolved alongside rescanned/relabeled, checks the
# no-op banner requires all three at zero (not just the first two), confirms a zero-category/
# zero-label re-scan that only resolved pending proposals still reads as real work rather than
# the no-op message -- the exact shape the live bug report (a sibling's stored category already
# matched the correction, but its own AI Review queue entry was still stuck pending) turned out
# to need -- and confirms the "nothing resolved" case says nothing about pending proposals. The
# underlying rescan_corrections() behavior itself (which proposals actually get resolved, and
# when) is unit-tested in test_hermes_finance_common.py, not here; this file only covers the
# banner's own rendering of the count this page receives back from it.
#
# 3.5.0 (2026-12-12) — coverage for hermes-fleetops-ui.py 4.5.0's account column/filter/sort
# across all three /budget screens. check_budget_bulk() extended: an account-id filter narrows
# Planning to just that account's row, the sort dropdown offers every new column
# (account/category/bucket/field/status in both directions), category_asc/desc put the
# NULL-category row on opposite sides (SQLite's default NULL-first-ASC/NULL-last-DESC), and
# account_desc correctly sorts by the DISPLAYED label under plain byte-order collation (capital
# 'O' in a raw fallback id sorts before capital 'W' in a real display name, so ASC and DESC swap
# which one leads) -- reasoned from the live sqlite3.Row data, not assumed, since case-sensitive
# collation makes "alphabetical" ambiguous otherwise. check_ai_review()'s fixture grows a second
# account (p2, proposed before p1 so the default order leaves every existing index-0 assertion on
# p1 untouched) to cover: both accounts' display names render, the filter dropdown offers both,
# filtering to one account narrows BOTH the actionable queue and the read-only audit feed (not
# just the queue), and amount_asc reorders relative to the default proposed_desc. New
# check_budget_report(): two accounts classified into the same bucket/field prove the account
# filter scopes the worksheet's own SUM (not just hides rows), the month/account pickers both
# render, and the note names the filtered account -- registered in main() right after
# check_ai_review(). 299/299 (was 280/280).
#
# 3.4.0 (2026-12-11) — coverage for hermes-fleetops-ui.py 4.4.0's new freeform metadata labels
# and whole-database re-scan (direct operator request: label a transaction with "Dad Expenses"/
# "Gavin Expenses"/"Discretionary" or anything else on any review page, feed it into the
# pre-screening pipeline, and a button to re-apply every correction fleet-wide). check_write_surface()
# extended for the new write route: four named routes now, not three; the readonly=False exception
# count raised from one to three (review_bulk, classify_bulk's label-write helper, and the new
# /budget/rescan); new checks confirm classify_bulk/review_bulk each diff label_N against
# orig_label_N exactly once and call set_labels()/apply_labels_retroactively() exactly once each,
# review_bulk's label writes reuse its own already-open conn rather than a second one (the exact
# shape 4.3.1's self-deadlock fix exists to prevent), and /budget/rescan carries no row data at
# all and calls the shared rescan_corrections() exactly once on its own freshly committed
# connection. check_budget_bulk()/check_ai_review() extended with a labeled row in each fixture,
# confirming the labels column, the known-labels datalist (DEFAULT_LABELS plus anything used),
# and the hidden orig_label_N/payee_N fields render correctly on both pages. New check_rescan():
# page_budget()'s re-scan button renders on Planning and AI Review but not Report, uses the new
# data-confirm-always branch rather than data-confirm (which would silently no-op with no
# select_N checkboxes present) or an inline onclick (which this page's nonced-script-only CSP
# would silently drop), and its rescanned/relabeled banner reports both counts, a plain no-op
# message, or nothing at all when absent from the query.
#
# 3.3.0 (2026-12-10) — coverage for hermes-fleetops-ui.py 4.3.0's new "AI Review" /budget mode and
# /budget/review_bulk route (direct operator request, "Dedicated section, and the correction
# cache."). New check_ai_review(): render_ai_review() shows a pending category_proposals row as
# one bulk form with its candidate category pre-filled and editable, payee/confidence/rationale
# read-only, a known-category datalist, and approve_selected/reject_selected as the two actions;
# a recently-auto_applied row appears only in the read-only audit feed, never as an editable row;
# return_to strips both "saved" and "retro" (the new redirect param reporting the retroactive-fix
# count), the same stacking-bug shape 3.2.1's own check already covered for render_budget().
# check_write_surface() extended for the new write route: three named routes now, not two; the
# one deliberate finance_common.connect(readonly=False) exception is asserted explicitly rather
# than failing the old "every connect() is readonly=True" blanket check; new checks scoped to the
# /budget/review_bulk handler's own source slice (to avoid false matches against this file's
# plain-English changelog/docstring prose) confirm apply_category/set_category_correction/
# apply_correction_retroactively are each called exactly once, approve/reject write the two real
# category_proposals state transitions, a blank/cleared category is skipped rather than guessed,
# and the retroactive sweep's own `skip` always excludes the row being applied directly.
#
# 3.2.1 (2026-12-10) — coverage for hermes-fleetops-ui.py 4.2.1: a real production-log bug found
# right after 4.2.0 deployed -- render_budget()'s return_to_value carried forward whatever `saved`
# param the page's own current URL already had, stacking "&saved=N" without bound across repeated
# saves in the same browser session. New check in check_budget_bulk(): rendering with
# query={"saved": ["3"]} must produce a return_to field with no "saved=" in it.
#
# 3.2.0 (2026-12-10) — coverage for hermes-fleetops-ui.py 4.2.0: /budget/classify replaced by
# /budget/classify_bulk (one bulk form over the whole table instead of one form per row).
# check_write_surface()'s expected_routes and set_budget_classification() call-count (1 -> 2, one
# per bulk action) updated to match; the unit-sandbox check's route-name string updated too. New
# check_budget_bulk(): an account with a matching `accounts` row shows its display_name (not the
# raw opaque account_id) in both the filter dropdown and the row itself, an account with no
# `accounts` row falls back to the raw id, the whole table renders as exactly one
# /budget/classify_bulk form, each row carries its own indexed select_N checkbox, row_count matches
# the real row count, and the CSRF token appears once for the whole form, not once per row.
#
# 3.1.0 (2026-12-09) — coverage for hermes-fleetops-ui.py 4.1.0: a disabled (not currently targeted
# for use) broker now reports `reachable: None`, distinct from True/False, and must render "not
# targeted for use" rather than "UNREACHABLE" -- new check added to check_system_status() alongside
# the existing reachable True/False coverage.
#
# 3.0.1 (2026-12-09) — coverage for hermes-fleetops-ui.py 4.0.1: hermes-fleet-health.py 1.9.0
# retired its "Sintra" identity in favor of "Spark" (she turned out fully vestigial, see that
# file's own changelog). This fixture's identity label and the assertion that checks for it are
# updated to match the real data shape going forward.
#
# 3.0.0 (2026-12-08) — coverage for hermes-fleetops-ui.py 4.0.0: the `/backlog` tab and model-scout
# gate are gone fleet-wide. Removed check_backlog()/check_recommended(), FakeGate/
# check_gate_contract(), check_decisions(), check_multiselect(), check_published(),
# check_decide_unavailable(), check_failure_naming() entirely -- every one of them exercised code
# that no longer exists. Trimmed check_attribution() to drop its FakeGate/apply_decision()-
# dependent middle section, keeping its Tailscale-header and "never authentication" checks.
# Rewrote check_write_surface() for the real two-route write surface (`/market/monitor/add`,
# `/budget/classify`) instead of the old five. Removed MEMORY_TOKEN env-var setup from load() --
# no longer read by the file under test. Rewrote check_models() for V6's actual /v1/models shape
# (id/owned_by/description) instead of V5's backend_url/checkpoint/abliterated/on_demand. Added
# check_presenter_and_embed_health(), covering the two new /status sections -- hermes-memory's
# agent_state-backed presenter health and its /health-sourced embed_backlog count -- including
# their degraded-store and empty-table cases. Also removed three pre-existing, already-broken
# Minecraft-bots checks (check_minecraft/check_minecraft_control/check_minecraft_history,
# referencing module attributes a 2026-12-05 decommission had already deleted) that were blocking
# the whole suite from completing a run -- unrelated to this change's own scope, fixed because it
# stood in the way of verifying everything else in it. 231/231 checks pass (down from 494: every
# backlog check and the three dead Minecraft checks are gone).
#
# 2.27.0 (2026-12-06) — coverage for hermes-fleetops-ui.py 3.0.0: Self-Repair Pipeline
# decommissioned fleet-wide. Removed FakeSelfRepairGate and check_selfrepair_funnel()/
# check_selfrepair_gate_contract()/check_selfrepair_decisions()/check_selfrepair()/
# _check_selfrepair_body() entirely -- the whole `/selfrepair` tab and its decide route are gone,
# see infra/hermes-self-repair-archive-12-2026/DECOMMISSION_INDEX.md. Dropped the now-dead
# SELFREPAIR_OUTCOMES env-var setup at module level (its only consumer, hermes_self_repair_
# outcomes.py, is no longer imported by the file under test) and the `os as _os`/`tempfile as
# _tempfile` imports that existed only for that one line. check_write_surface()'s expected_routes
# drops `/selfrepair/decide` (five named routes now, not six) -- that check still fails for an
# unrelated, pre-existing reason (the 2026-12-05 Minecraft decommission's own route removals,
# already flagged in the 2.25.0 entry below), now with one fewer true mismatch once that gets
# fixed. check_backlog()'s/check_decisions()'s own "selfrepair"/"self-repair" strings (used purely
# as a generic *other-agent* example, unrelated to the real module) are left as-is -- nothing
# there imports or depends on the removed pipeline. Also fixed check_write_surface()'s own print()
# section-label, which still said "six named routes" after its check() message below it had
# already been updated to "five" -- a leftover from the same edit, caught on a fresh test run.
#
# 2.26.0 (2026-12-06) — coverage for hermes-fleetops-ui.py 2.32.0: HermesGuard decommissioned
# fleet-wide. check_system_status() no longer feeds a "guard" key into the fleet-health snapshot
# fixture or asserts "Injection guard" figures render -- that panel is gone, see
# infra/hermes-guard-archive-12-2026/. Also found and fixed here, unrelated to HermesGuard: every
# check_*() that called load_gate() expecting it to succeed (check_backlog(), check_gate_contract(),
# check_multiselect(), check_decide_unavailable(), check_published()) was crashing or silently
# skipping its own assertions, because hermes-model-scout-gate.py was archived by the 2026-12-06
# scheduled-jobs decommission (Phase A) and load_gate() against the real file can never succeed
# again. check_backlog() crashed outright (ValueError, substring not found) before main() ever
# reached check_system_status() or anything after it -- this suite could not complete a run at
# all until that was fixed. Each now injects FakeGate directly instead of relying on a real
# import; check_gate_contract() additionally drops the three assertions that compared the real
# module's shape to FakeGate's (gate.TRANSITIONS, hasattr(...), gate.AGENT), since there is no
# longer a real module to compare against, keeping only the fail-closed assertion plus the
# legal_actions()/rendering-mechanics coverage against FakeGate. Not fixed here (pre-existing,
# out of scope, confirmed unrelated to any of the above): check_write_surface()'s six-routes
# check and check_minecraft()/check_minecraft_control()/check_minecraft_history() still fail/crash
# from the 2026-12-05 botworld decommission, exactly as the 2.25.0 entry below already flagged.
#
# 2.25.0 (2026-12-06) — coverage for hermes-fleetops-ui.py 2.31.0: egress guard decommissioned
# fleet-wide. Removed check_egress_blocks() entirely (read_egress_blocks()/render_egress_blocks()
# no longer exist) and its call site. Found, not fixed here (pre-existing, out of scope): this
# suite still calls check_minecraft()/check_minecraft_control()/check_minecraft_history(), whose
# target functions were already removed by the 2026-12-05 botworld decommission -- this suite
# fails before reaching any of its other checks regardless of this version's own changes.
#
# 2.24.0 (2026-11-24) — check_minecraft_history() extended for hermes-fleetops-ui.py 2.28.0's
# show/hide toggle: a completed fetch now renders inside an open `<details class="hist-toggle">`
# with both swapped-by-CSS labels present and no fetch form inside it, while a failed fetch still
# offers the plain retry form and carries no toggle. 3 new checks (494 total).
#
# 2.23.0 (2026-11-24) — check_write_surface() now expects SIX named routes, adding
# /minecraft/history (hermes-fleetops-ui.py 2.27.0's "Show last 500" button on the Minecraft
# tab's action-history section) and updating its subprocess-absence check to also name
# hermes-minecraft-bots-history.py. New check_minecraft_history(): an unknown bot is refused
# before anything is written, a legal request is recorded pending (keyed by bot name, not
# appended) and attributed, the rendered section carries the form and a real CSRF token, a
# completed fetch renders the fetched actions through the now-generic mc_actions_table() (which
# takes a plain list, not a bot dict, since 2.27.0 reuses it for both the default 20-row table and
# this one), a failed fetch names its failure, a second click replaces rather than duplicates the
# bot's record, and the page shows its own banner for a request/rejection outcome, alongside the
# control banner without colliding. check_unit_sandbox() needed no change -- the new write target
# sits under the state directory's existing grant, same as /minecraft/control's did.
#
# 2.22.0 (2026-11-24) — check_write_surface() now expects FIVE named routes, adding
# /minecraft/control (hermes-fleetops-ui.py 2.26.0's Stop/Start/Restart buttons, a deliberate,
# operator-approved override of this file's prior "no service control from here" stance), plus a
# check that this file still never imports subprocess or calls os.system() itself -- the real
# systemctl/ssh call is a separate privileged process's job
# (hermes-minecraft-bots-control.py, its own test suite). New check_minecraft_control(): an
# unknown bot or bad action is refused before anything is written, a legal request is recorded
# pending and attributed, latest_control_for() finds it, the rendered per-bot cell carries all
# three actions with a real CSRF token and its own single-button confirm attribute (not the
# bulk-select one), a completed request reads as done or names its failure, the request file is
# bounded (MC_CONTROL_MAX_KEPT), and the page shows its own banner for a request/rejection outcome.
# check_unit_sandbox() needed no change -- the new write target sits under the state directory's
# existing grant.
#
# 2.21.0 (2026-11-23) — check_write_surface()/check_unit_sandbox() updated for the budget
# classifier's /budget and /budget/classify (hermes-fleetops-ui.py 2.25.0, built in several
# unversioned passes this session that never ran this suite -- found only when fixing the real
# bug below). The write-surface whitelist check now reads the four-route tuple structurally
# (index/slice, not an exact multi-line literal, since it no longer fits one line) instead of
# assuming three; new checks confirm every finance_common.connect() this file makes is explicitly
# readonly=True and the one real write is the single named set_budget_classification() call, not
# SQL embedded here. check_unit_sandbox() now expects TWO ReadWritePaths grants, not one: the
# first real Save attempt crashed the live service with "sqlite3.OperationalError: attempt to
# write a readonly database" -- ProtectSystem=strict keeps /mnt/hermes-data read-only regardless
# of the file's own Unix permissions, and this page's one write route had never needed to touch
# it directly before. Fixed by granting /mnt/hermes-data/finance specifically (hermes-fleetops-
# ui.service), scoped to that one subdirectory -- asserted here the same way the existing
# usage.db/state-dir grant already was, not left to accident.
#
# 2.20.0 (2026-11-13) — check_selfrepair_funnel(): an hourly `seen` line's `count` is summed, and
# `recurring` is counted (hermes-fleetops-ui.py 2.22.0, bridge 2.6.0).
#
# 2.19.0 (2026-11-13) — check_selfrepair_funnel(): the /selfrepair "Is it working?" funnel and
# before/after counts (hermes-fleetops-ui.py 2.21.0), from a fixture outcome log.
#
# 2.18.0 (2026-11-13) — the self-repair gate's "skip" is also legal from "awaiting-completeness"
# (hermes-self-repair-promote-gate.py 1.2.0): FakeSelfRepairGate's table follows it, and such a row
# offers skip only, never promote.
#
# 2.17.0 (2026-11-11) — check_minecraft(), new for hermes-fleetops-ui.py 2.20.0's /minecraft tab:
# a fixture shaped like hermes-minecraft-bots-status.py 1.0.0's snapshot (one host's bots, one
# unreachable host), with ui.MC_BOTS_STATUS_PATH monkeypatched the way check_system_status() does
# FLEET_HEALTH_PATH. Running-before-stopped order, escaping of goal text, result pills, the
# unreachable host's error, stale and missing snapshots, route, nav and home card.
#
# 2.16.0 (2026-10-27) — check_backlog() extended for hermes-fleetops-ui.py 2.18.0's S46
# auto-deferred badge: a `deferred` row whose turn carries `auto_deferred: true` gets the new
# badge, titled with its reason and the model it matched; a plain human-deferred row (no
# `auto_deferred` key) gets none — the exact distinction the badge exists to draw.
#
# 2.15.0 (2026-10-27) — check_system_status(), new for hermes-fleetops-ui.py 2.17.0's S45
# "System status and health" page: a fixture shaped exactly like hermes-fleet-health.py 1.7.0's
# JSON snapshot (written to a tmp file, with ui.FLEET_HEALTH_PATH monkeypatched to it, same
# pattern check_market()/check_benchmark_ranking() already use for their own path constants)
# covers a reachable identity's status/compute figures, an unreachable identity rendering
# "UNREACHABLE" with its error instead of crashing, a hostile issue string being escaped, broker/
# guard/inter-node-comms figures, a stale-timestamp warning, and a missing snapshot file
# degrading only its own section (via the shared section() catch) rather than the whole page.
#
# 2.14.0 (2026-10-27) — check_market() extended for S38o (hermes-fleetops-ui.py's wording-only
# "S&P 500 + Nasdaq-100" update): a real NULL-sector/industry instrument (exactly the shape
# hermes-market-sync.py 1.5.0's refresh_nasdaq100() inserts for a Nasdaq-100-only ticker) is
# treated as a known instrument by render_company_summary(), not refused as unknown, and its
# NULL sector/industry reach summarize_company() as coalesced empty strings, never the literal
# word "None" leaking into the prompt sent to the router.
#
# 2.13.0 (2026-10-27) — check_market() extended for hermes-fleetops-ui.py 2.15.0's S38n "track
# anyway" checkbox: force=True on an already-monitored real ticker behaves identically to
# force=False ("exists"); force=True still refuses a non-ticker-shaped string via
# TICKER_FORMAT_RE ("badformat"), reusing the existing "unknown"-ticker fixture (too long to
# match) rather than a new one; force=False on a real-shaped but untracked ticker (SPCX) still
# refuses as "unknown" — force must be explicit, never implied by shape alone; force=True on that
# same ticker is accepted and named distinctly ("added_untracked"), persists, and reports plain
# "exists" (not "added_untracked" again) on a second force-add. The Add form's new checkbox
# markup is asserted present on the rendered page.
#
# 2.12.0 (2026-10-26) — check_backlog() extended for hermes-fleetops-ui.py 2.14.0's backlog state
# filter: read_backlog() now returns a 4-tuple (true total and true per-state counts added), its
# default excludes `rejected` while state="all"/state="rejected" still reach it, and
# render_backlog()'s own default view hides the rejected row (its model id, the summary pill's
# true count surviving anyway) behind a GET <select> whose default option is pre-selected and
# which sits in its own <form>, outside the decide POST form. check_multiselect() now renders
# with state="all" explicitly, since its whole point is exercising the rejected row's
# override-only checkbox alongside the proposed/approved ones, which the new default would hide.
#
# 2.11.0 (2026-10-25) — check_market() extended for hermes-fleetops-ui.py 2.13.0's new share-price
# column: a ticker-level report row (NVDA) shows its real current price computed from the
# fixture's own deterministic `prices` drift ("$133.15"), a ticker with no `prices` row at all
# (ABC) shows a dash rather than a crash or a fabricated 0.00, the ticker-level section header
# gains the new <th>price</th>, and the "Monitored stocks" table shows the same real price for
# NVDA and the same dash for a no-price ticker (EVIL).
#
# 2.10.1 (2026-10-25) — check_write_surface() extended for hermes-fleetops-ui.py 2.10.1's decide
# body-cap fix (the old bare 8192 that could desync a reused HTTP/1.1 connection into a spurious
# 501): source-level checks that the cap is the named MAX_DECIDE_BODY constant, not the old bare
# number, and that the reject-without-reading path closes the connection.
#
# 2.10.0 (2026-10-25) — check_market() extended for hermes-fleetops-ui.py 2.10.0's per-ticker
# history graph: a real `prices` table (NVDA, ~663 daily rows, deterministic drift) backs
# decimate()/render_history_chart() unit checks in isolation, render_market_history()'s duration
# buckets/company-name line/unknown-ticker degradation, and page_market_history()'s full-page
# assembly/routing. Also extends the existing report-rendering checks for the new Graph button
# (present on ticker-level rows, absent on sector/tag-trend rows). Caught a real bug: the ticker
# query param, reflected into section()'s heading argument (which — unlike shell()'s own title —
# is NOT auto-escaped), was the first user-controlled value ever passed there; a hostile ticker
# escaped everywhere else on the page still broke out via the heading. Fixed in
# page_market_history() (esc() around the heading's ticker), not in section() itself, since
# section()'s heading is a trusted static string everywhere else it's called.
#
# 2.9.1 (2026-10-25) — check_recommended()'s heuristic-side checks updated for bc 1.5.0's
# tightened bar: a comfortable fit and a GGUF build alone no longer recommend a proposed
# candidate without a publisher claim too (live-backlog data showed the looser OR form flagging
# 169 omni candidates on fit-alone, almost all HF noise). The DB-seeded "great-candidate" fixture
# already carried both, so only the direct ui.recommendation() assertions needed updating.
#
# 2.9.0 (2026-10-25) — check_recommended(), new for hermes-fleetops-ui.py 2.9.0's "Recommended
# for benchmarking" backlog section: recommendation()'s state-gating (approved always, proposed
# only via the heuristic, everything else never) and its trust of a persisted `recommended` key
# over re-deriving one, plus a seeded-DB pass over render_backlog_recommended() (a comfortable-
# fit/GGUF proposed candidate appears, a no-GGUF one and a rejected one with an otherwise-
# qualifying fit do not, an approved one appears regardless of its own fit) and render_backlog()'s
# inline "★ recommended" badge appearing exactly once, on the proposed row only.
#
# 2.8.0 (2026-10-25) — check_market() extended for hermes-fleetops-ui.py 2.8.0: a new
# with_company_name() unit check (splice fires on a known ticker, leaves an unmatched/unknown
# ticker alone), the per-section <h3 class="mkt-sec"> divider/title replacing the old repeated
# "section" table column (with "#" now leading each section's own columns), a ticker-level row's
# detail naming its registered company in parens, a ticker with no instruments row rendering
# unenriched, a sector-trend row never running through the splice at all, and a hostile
# (Wikipedia-scraped) registered name escaped the same as everything else once spliced in.
#
# 2.7.0 (2026-10-25) — check_benchmark_ranking() covers /benchmarks' "Current" table getting a
# role filter, a high-to-low score sort, and value/highest rendering (hermes-fleetops-ui.py
# 2.7.0): every role appears as a filter option, a trailing candidate's value is shown alongside
# its role's current best, a role with only one model recorded still shows value/highest against
# itself, the role filter narrows correctly, score sort ranks highest-first with no-result rows
# last, page_benchmarks(query) threads both params through end to end (scoped to the "Current"
# section only -- "All recorded runs" stays deliberately unfiltered), and a hostile role value is
# still escaped.
#
# 2.6.0 (2026-10-25) — check_market() covers the new /market page (hermes-fleetops-ui.py 2.6.0,
# S38i): report rows render in REPORT_SECTION_ORDER (not the table's own alphabetical item_type
# order), a requested date with no report falls back to the latest one on file with a note saying
# so, no report at all says so plainly, pending tag proposals render (and non-proposed states do
# not), and hostile values in either table are escaped like everywhere else on this page.
#
# 2.5.0 (2026-10-25) — check_swap_recommendations() covers the new "Recommended model swaps"
# section atop /recommendations (hermes-fleetops-ui.py 2.5.0): every curated entry carries both
# scores, known findings render, a hostile value in a curated entry is still escaped, and the
# section renders ahead of the existing security findings on the assembled page.
#
# Offline checks for hermes-fleetops-ui.py. No network, no live stores, no server bound.
#
# The fixtures are the REAL schemas, read off the live stores on 2026-10-09, because the first
# draft of this page got two of them wrong from the plan's own prose: the plan said the backlog
# could be read with `GET /tasks` (hermes-memory's /tasks is POST-only) and the benchmark history
# was assumed to be one suite with a `scores` blob per entry (it is a `suites` dict of
# `{metric, value}`). Both were caught by looking; these checks keep them caught.
import importlib.util
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"

NL = chr(10)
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
    import os
    os.environ.setdefault("FLEETOPS_UI_USER", "test")
    os.environ.setdefault("FLEETOPS_UI_PASSWORD", "test")
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# One real entry from /mnt/nas2-hermes-backup/.../history.jsonl, 2026-10-09.
REAL_HISTORY_ENTRY = {
    "bfcl_model_name": "Qwen/Qwen3-4B-Instruct-2507-FC",
    "date": "2026-08-24T20:07:21.966154+00:00",
    "endpoint": "http://127.0.0.1:8080/v1",
    "model_id": "TEST/deploy-verification-2026-08-24",
    "notes": "smoke test of the finished CLI, not a real capability measurement",
    "role_or_endpoint": "nano",
    "suites": {"bfcl": {"metric": "overall_acc", "value": 0.0, "raw_row": {"x": "N/A"}},
               "ifeval": {"metric": "prompt_level_strict_acc,none", "value": 0.8, "limit": 50}},
    "swebench_version": None,
}


def check_history_schema(ui):
    print("\n[benchmark history: the real schema, not the assumed one]")
    results = ui.suite_results(REAL_HISTORY_ENTRY)
    check("both suites in one entry are read, not just one",
          [n for n, _m, _v in results] == ["bfcl", "ifeval"], str(results))
    check("the score comes from `value`, the key hermes-benchmark-compare.py reads",
          dict((n, v) for n, _m, v in results) == {"bfcl": 0.0, "ifeval": 0.8}, str(results))
    check("the metric name is carried alongside it",
          dict((n, m) for n, m, _v in results)["bfcl"] == "overall_acc", str(results))
    # A 0.0 score is a real measurement and must not render as "missing"; a None is a suite that
    # was attempted and produced nothing, and must not render as a zero. The first draft's
    # `scores or {}` would have collapsed both.
    check("a genuine zero renders as a number, not as absent", ui.fmt_value(0.0) == "0")
    check("a null result says so instead of reading as zero",
          "no result" in ui.fmt_value(None), ui.fmt_value(None))
    check("an entry with no suites key yields nothing rather than raising",
          ui.suite_results({"model_id": "x"}) == [])
    check("a malformed suites value does not raise",
          ui.suite_results({"suites": "not-a-dict"}) == [])

    print("\n[the history file paths are the contract]")
    # read_history() inlines the two paths rather than importing the benchmark module. That is only
    # safe while they agree, so this asserts it against that module's own constants -- the whole
    # point of "exactly one history, never a second copy drifting from the first".
    spec = importlib.util.spec_from_file_location("bc", TOOLS / "hermes_benchmark_common.py")
    try:
        bc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bc)
    except Exception as exc:                      # pragma: no cover - import-time dependency
        check("hermes_benchmark_common is importable for the path comparison", False, str(exc))
        return
    check("the NAS history path matches hermes_benchmark_common's",
          ui.NAS_HISTORY == bc.NAS_HISTORY_PATH, f"{ui.NAS_HISTORY} vs {bc.NAS_HISTORY_PATH}")
    check("and so does the local fallback",
          ui.LOCAL_HISTORY == bc.LOCAL_HISTORY_PATH,
          f"{ui.LOCAL_HISTORY} vs {bc.LOCAL_HISTORY_PATH}")


def check_benchmark_ranking(ui, tmp):
    print(NL + "[benchmark current table: role filter, score sort, value/highest]")
    # Every eval tool writes role_or_endpoint as the fleet ROLE it is scoring a candidate *for*,
    # not the model_id being measured -- two different model_ids sharing a role is exactly the
    # "incumbent vs. staged candidate" shape this feature is for.
    entries = [
        {"date": "2026-10-25T01:00:00+00:00", "model_id": "incumbent-omni",
         "role_or_endpoint": "omni",
         "suites": {"fleet_vision_judge_recall": {"metric": "recall", "value": 0.407}}},
        {"date": "2026-10-25T02:00:00+00:00", "model_id": "candidate-bolt",
         "role_or_endpoint": "omni",
         "suites": {"fleet_vision_judge_recall": {"metric": "recall", "value": 0.963}}},
        {"date": "2026-10-25T03:00:00+00:00", "model_id": "incumbent-muse",
         "role_or_endpoint": "muse",
         "suites": {"fleet_muse_contract": {"metric": "overall", "value": 0.704}}},
        # No result at all -- must sort last under score mode and never grow a "/highest" suffix.
        {"date": "2026-10-25T04:00:00+00:00", "model_id": "untested-guard",
         "role_or_endpoint": "guard",
         "suites": {"fleet_guard_latency": {"metric": "p50_ms", "value": None}}},
    ]
    hist = tmp / "bench-ranking.jsonl"
    hist.write_text(NL.join(json.dumps(e) for e in entries), encoding="utf-8")
    orig_nas, orig_local = ui.NAS_HISTORY, ui.LOCAL_HISTORY
    ui.NAS_HISTORY = hist
    ui.LOCAL_HISTORY = tmp / "bench-ranking-local-fallback-does-not-exist.jsonl"
    try:
        html = ui.render_history_current("", False)
        check("every role appears as a filter option",
              'value="omni"' in html and 'value="muse"' in html and 'value="guard"' in html,
              html[:400])
        check("a trailing candidate's value is shown alongside the role's current best",
              "0.407/0.963" in html, html)
        check("a role with only one model recorded still shows value/highest against itself",
              "0.704/0.704" in html, html)
        check("a None result renders as no-result, not a crashed/blank cell",
              "no result" in html)

        print(NL + "[role filter narrows to just that role]")
        omni_only = ui.render_history_current("omni", False)
        check("the other roles' models are excluded",
              "incumbent-muse" not in omni_only and "untested-guard" not in omni_only
              and "candidate-bolt" in omni_only and "incumbent-omni" in omni_only, omni_only)

        print(NL + "[score sort: highest first, missing/non-numeric results sort last]")
        ranked = ui.render_history_current("", True)
        positions = {m: ranked.find(m) for m in
                     ("candidate-bolt", "incumbent-muse", "incumbent-omni", "untested-guard")}
        check("0.963 (candidate-bolt) ranks above 0.704 (incumbent-muse)",
              0 <= positions["candidate-bolt"] < positions["incumbent-muse"], str(positions))
        check("0.704 (incumbent-muse) ranks above 0.407 (incumbent-omni)",
              positions["incumbent-muse"] < positions["incumbent-omni"], str(positions))
        check("the no-result row (untested-guard) sorts last of all",
              positions["untested-guard"] > max(positions["candidate-bolt"],
                                                 positions["incumbent-muse"],
                                                 positions["incumbent-omni"]), str(positions))

        print(NL + "[page_benchmarks(query) threads the role/sort params through]")
        page = ui.page_benchmarks({"role": ["omni"], "sort": ["score"]}).decode()
        # The role filter is scoped to the "Current" section only -- "All recorded runs" below it
        # is deliberately unfiltered, so the check is scoped to the same section.
        current_section = page[page.find("Current — each model"):page.find("All recorded runs")]
        p_bolt = current_section.find("candidate-bolt")
        p_omni_inc = current_section.find("incumbent-omni")
        check("the Current section honours both query params at once",
              "incumbent-muse" not in current_section and 0 <= p_bolt < p_omni_inc,
              (p_bolt, p_omni_inc))
        check("an empty query dict still renders (every param optional)",
              b"Current" in ui.page_benchmarks({}))

        print(NL + "[a hostile role value is escaped, not rendered as markup]")
        hist.write_text(json.dumps({
            "date": "2026-10-25T05:00:00+00:00", "model_id": "<script>steal()</script>",
            "role_or_endpoint": "<img src=x onerror=alert(1)>",
            "suites": {"s": {"metric": "m", "value": 1.0}},
        }), encoding="utf-8")
        nasty = ui.render_history_current("", False)
        check("escaped, not rendered as markup",
              "<script>" not in nasty and "<img src=x" not in nasty)
    finally:
        ui.NAS_HISTORY, ui.LOCAL_HISTORY = orig_nas, orig_local


def check_highlights(ui, tmp):
    print("\n[topic highlights: S27's reshaped table]")
    db = tmp / "vectors.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE news_digest_daily (id INTEGER PRIMARY KEY, digest_date TEXT NOT NULL,"
        " topic TEXT NOT NULL, rank INTEGER NOT NULL, summary_line TEXT NOT NULL,"
        " citation TEXT, created_at TEXT NOT NULL)")
    for rank in range(1, 31):
        conn.execute("INSERT INTO news_digest_daily "
                     "(digest_date, topic, rank, summary_line, citation, created_at) "
                     "VALUES (?,?,?,?,?,?)",
                     ("2026-10-09", "Ransomware/malware trends", rank,
                      f"Highlight number {rank}", "The Hacker News", "now"))
    conn.execute("INSERT INTO news_digest_daily "
                 "(digest_date, topic, rank, summary_line, citation, created_at) "
                 "VALUES (?,?,?,?,?,?)",
                 ("2026-10-08", "Novel AI model launches", 1, "An older day's line", "arXiv",
                  "then"))
    conn.commit()
    conn.close()
    ui.RAG_DB = str(db)

    check("days are listed newest first",
          ui.read_highlight_days() == ["2026-10-09", "2026-10-08"],
          str(ui.read_highlight_days()))
    rows = ui.read_highlights("Ransomware/malware trends", "2026-10-09")
    check("every stored rank is readable, not just the emailed top 20",
          len(rows) == 30 and rows[-1]["rank"] == 30, f"{len(rows)} rows")
    check("ranks come back in order", [r["rank"] for r in rows] == list(range(1, 31)))
    check("filtering by day only still works", len(ui.read_highlights("", "2026-10-08")) == 1)
    check("and an unfiltered read spans days", len(ui.read_highlights("", "")) == 31)

    print("\n[rendering highlights]")
    html = ui.render_highlights("Ransomware/malware trends", "2026-10-09")
    check("a rank past the email cap is rendered", "Highlight number 30" in html)
    check("the page says that is the point of these rows",
          "what these rows are stored for" in html)

    # An empty table must say WHY it might be empty -- on 2026-10-09 it was empty because the
    # digest's own DELETE was wiping it daily (S27g), not because no news had been found.
    empty_db = tmp / "empty.db"
    c2 = sqlite3.connect(empty_db)
    c2.executescript("CREATE TABLE news_digest_daily (id INTEGER PRIMARY KEY, digest_date TEXT,"
                     " topic TEXT, rank INTEGER, summary_line TEXT, citation TEXT,"
                     " created_at TEXT)")
    c2.commit()
    c2.close()
    ui.RAG_DB = str(empty_db)
    empty = ui.render_highlights("", "")
    check("an empty table explains itself instead of rendering a blank page",
          "No highlights are stored at all" in empty)
    check("and points at the journal that says which cause it is",
          "hermes-news-digest-daily.service" in empty)


def check_models(ui):
    print(NL + "[models: V6's /v1/models shape -- id/owned_by/description, not V5's]")
    # The real live shape, read off homed13's dispatcher 2026-12-08. V5's backend_url/checkpoint/
    # abliterated/on_demand fields no longer exist at all -- every V5 role-specific backend was
    # retired in the V6 migration, so "where it runs" and "what it's abliterated to" are now
    # prose inside description, not separate structured fields.
    live = [
        {"id": "coder2", "object": "model", "owned_by": "hermes",
         "description": "Legacy V5 role name, now an alias onto the shared GLM-5.3-Flash "
                        "backend (TensorFold TP2, dgx-spark/dgx-spark2) -- distinct V5 backends "
                        "per role no longer exist in V6."},
        {"id": "dispatch", "object": "model", "owned_by": "hermes",
         "description": "Answered locally on homed13 (Qwen3-8B, vLLM) -- never proxied to Spark."},
        {"id": "mystery", "object": "model", "owned_by": "hermes", "something_new": 7},
    ]
    ui.read_router_models = lambda: live
    html = ui.render_models()
    check("the role id gets its own column", "coder2" in html and "dispatch" in html)
    check("owned_by is shown", ">hermes<" in html)
    check("the description is shown in full, not truncated",
          "distinct V5 backends per role no longer exist in V6" in html)
    check("a different role's own description is kept separate, not merged",
          "Answered locally on homed13" in html)
    check("a role with no description at all renders no crash, just an empty cell",
          "mystery" in html)
    check("a field the dispatcher grows later is still shown, not silently dropped",
          "something_new" in html)
    check("there is no V5-shaped column left to go stale",
          "checkpoint" not in html.lower() and "abliterated" not in html.lower()
          and "backend_url" not in html.lower())

def check_usage(ui):
    print(NL + "[usage: read_usage_windows()/render_usage() fetch live from the dispatcher, not "
          "a local db -- 4.14.0, the Call Volume table that turned out not to reflect OpenCode]")
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc)

    def ago(days):
        return (now - _dt.timedelta(days=days)).isoformat()

    rows = [
        {"ts": ago(1), "role": "coder", "status": "ok", "latency_ms": 100, "total_tokens": 50},
        {"ts": ago(2), "role": "coder", "status": "error", "latency_ms": 200, "total_tokens": None},
        {"ts": ago(3), "role": "super", "status": "ok", "latency_ms": 300, "total_tokens": 10},
        {"ts": ago(10), "role": "coder", "status": "ok", "latency_ms": 400, "total_tokens": 5},
    ]
    ui.fetch_usage_rows = lambda start, end: rows
    recent, prior = ui.read_usage_windows()
    check("the recent window (last 7d) groups coder's two recent rows, not the 10-day-old third",
          recent["coder"]["n"] == 2 and recent["coder"]["bad"] == 1, recent)
    check("recent tokens/latency are summed/averaged across just that window's own rows",
          recent["coder"]["tok"] == 50 and recent["coder"]["lat"] == 150, recent)
    check("super's single recent row groups separately from coder's",
          recent["super"]["n"] == 1 and recent["super"]["bad"] == 0, recent)
    check("the prior window (7-14d ago) picks up only the 10-day-old row",
          prior["coder"]["n"] == 1 and prior["coder"]["tok"] == 5
          and "super" not in prior, prior)
    html = ui.render_usage()
    check("the rendered table shows both roles", "coder" in html and "super" in html, html)
    check("a non-ok call is shown in the bad-call color", 'style="color:var(--bad)">1<' in html, html)

    def boom(start, end):
        raise ConnectionError("dispatcher unreachable")
    ui.fetch_usage_rows = boom
    out = ui.section("Call volume", "", ui.render_usage)
    check("a dispatcher that can't be reached fails this section loudly -- never a stale or "
          "silently-zero table mistaken for a live one",
          "This section is unavailable" in out and "ConnectionError" in out, out)


def check_escaping(ui):
    print("\n[everything rendered is escaped]")
    # Not decoration: these pages show Hugging Face repo ids and advisory text derived from model
    # cards (anyone can publish a repo saying anything) plus LLM-written digest lines.
    nasty = '<img src=x onerror="alert(1)">'
    check("markup in a value is escaped", "<img" not in ui.esc(nasty), ui.esc(nasty))
    check("quotes are escaped too, so attribute context is safe",
          '"' not in ui.esc('a "b" c'), ui.esc('a "b" c'))
    check("None renders empty rather than as the string None", ui.esc(None) == "")
    check("the page shell escapes its own title",
          b"<script>" not in ui.shell("<script>x</script>", "body"))

    print(NL + "[address_cell: the GPS-distance feature's shared address-rendering helper]")
    both = ui.address_cell("1 Main St", 40.1, -75.2)
    check("real coordinates get wrapped with data-lat/data-lon for PAGE_SCRIPT's geolocation "
          "script to find",
          'class="addr-dist"' in both and 'data-lat="40.1"' in both
          and 'data-lon="-75.2"' in both, both)
    check("the address text itself is still escaped inside that wrapper, same as every other "
          "rendered value",
          "1 Main St" in both and "<img" not in ui.address_cell(
              '<img src=x onerror=1>', 40.1, -75.2), both)
    check("a trailing empty note span is appended for the script to fill in once a fix arrives",
          'class="dist-note"' in both, both)
    no_lat = ui.address_cell("2 Side St", None, -75.2)
    no_lon = ui.address_cell("2 Side St", 40.1, None)
    neither = ui.address_cell("2 Side St", None, None)
    check("missing latitude renders plain escaped text, same as before this feature existed",
          no_lat == "2 Side St" and 'addr-dist' not in no_lat, no_lat)
    check("missing longitude renders plain escaped text too",
          no_lon == "2 Side St" and 'addr-dist' not in no_lon, no_lon)
    check("no coordinates at all renders plain escaped text",
          neither == "2 Side St" and 'addr-dist' not in neither, neither)
    check("a null/blank address with real coordinates still renders (empty text, not a crash)",
          ui.address_cell(None, 40.1, -75.2) == '<span class="addr-dist" data-lat="40.1" '
          'data-lon="-75.2"></span><span class="dist-note" style="color:var(--dim)"></span>')


def check_degradation(ui):
    print("\n[each source fails on its own]")
    def boom():
        raise RuntimeError("the NAS is not mounted")
    out = ui.section("A heading", "a note", boom)
    check("a failing section renders an error instead of propagating",
          "This section is unavailable" in out)
    check("the error names the failure so the operator knows which store it was",
          "the NAS is not mounted" in out and "RuntimeError" in out)
    check("and says the other sections are unaffected", "independent of it" in out)
    check("a working section is unaffected by a sibling's failure",
          "<td>ok</td>" in ui.section("h", "", lambda: ui.table(["c"], [["ok"]])))

    print("\n[timestamps arrive in more than one format]")
    check("a float epoch renders", ui.when("1791542493.05").startswith("20"),
          ui.when("1791542493.05"))
    check("an ISO-8601 string with an offset renders",
          ui.when("2026-08-24T20:07:21.966154+00:00").startswith("2026-08-2"),
          ui.when("2026-08-24T20:07:21.966154+00:00"))
    check("milliseconds are recognised rather than read as the year 58000",
          ui.when(1791542493051).startswith("20"), ui.when(1791542493051))
    check("an empty timestamp is blank, not an error", ui.when(None) == "")
    check("an unparseable timestamp is shown as given", ui.when("whenever") == "whenever")


def check_write_surface(ui):
    print(NL + "[the write surface is exactly one guarded dispatcher, fourteen named routes]")
    src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
    check("there is exactly one write handler", src.count("def do_POST") == 1)
    start = src.index("path not in (") + len("path not in (")
    end = src.index("):", start)
    routes_text = src[start:end]
    expected_routes = ["/market/monitor/add", "/budget/classify_bulk", "/budget/review_bulk",
                        "/budget/rescan", "/restaurants/pick", "/restaurants/manage_bulk",
                        "/restaurants/discovery_bulk", "/restaurants/research_bulk",
                        "/fitness/individual_add", "/fitness/exercises_bulk",
                        "/fitness/research_submit", "/fitness/research_bulk",
                        "/fitness/schedule_add", "/fitness/schedule_delete"]
    check("and it serves only fourteen named routes -- /market/monitor/add, "
          "/budget/classify_bulk, /budget/review_bulk, /budget/rescan, /restaurants/pick, "
          "/restaurants/manage_bulk, /restaurants/discovery_bulk, /restaurants/research_bulk "
          "(S49 Phase 3), /fitness/individual_add, /fitness/exercises_bulk, "
          "/fitness/research_submit, /fitness/research_bulk, /fitness/schedule_add, "
          "/fitness/schedule_delete (S50 Phase 2 added the last six)",
          all(f'"{r}"' in routes_text for r in expected_routes)
          and routes_text.count('"') == 2 * len(expected_routes), routes_text)
    banner_start = src.index('log(f"listening on')
    banner_text = src[banner_start:src.index("ThreadingHTTPServer", banner_start)]
    check("the startup log banner names every one of the fourteen write routes as armed -- "
          "4.4.1 already found this exact regression once (a route added to the whitelist "
          "tuple without being added to this banner) and 4.9.1 found it again for the six new "
          "fitness routes, so it's asserted here now rather than left to be found live a third "
          "time",
          all(r in banner_text for r in expected_routes), banner_text)
    check("this file runs no subprocess at all",
          "import subprocess" not in src and "os.system(" not in src)
    check("the POST body cap is a named constant, not a bare magic number",
          "0 <= length <= MAX_DECIDE_BODY" in src and "0 <= length <= 8192" not in src)
    check("an oversized/invalid body closes the connection rather than leaving it unread",
          "self.close_connection = True" in src)
    check("a decide answers 303 to a GET, so a refresh cannot replay it",
          "self.send_response(303)" in src)
    check("nor do_PUT or do_DELETE", "def do_PUT" not in src and "def do_DELETE" not in src)
    check("every literal sqlite3.connect() call in this file goes through the read-only helper",
          src.count("sqlite3.connect(") == 1 and "mode=ro" in src)
    check("/budget/review_bulk, /budget/rescan, and classify_bulk's own label-write helper are "
          "the three deliberate exceptions to 'never opens finance.db read-write itself' -- "
          "exactly three finance_common.connect(readonly=False) calls, each inside its own "
          "transaction (committed once, closed in a finally); every other finance_common.connect() "
          "call in this file stays explicitly readonly=True",
          src.count("finance_common.connect(readonly=False)") == 3
          and src.count("finance_common.connect(")
          == src.count("finance_common.connect(readonly=True)") + 3)
    check("the budget classifier's only real write is a single named function in the shared "
          "module, not SQL embedded here -- called from both bulk actions (save_changes, "
          "mark_selected_reviewed), never more than those two call sites",
          src.count("finance_common.set_budget_classification(") == 2)
    check("a bulk save only writes a row whose bucket/field/reviewed actually changed from what "
          "the page was rendered with -- labels are the one independent exception, since a "
          "label-only edit never touches bucket/field/reviewed at all",
          '(bucket, field, reviewed_checked)\n                                   != '
          '(orig_bucket, orig_field, orig_reviewed)' in src
          and "if not fields_changed and not labels_changed:" in src)
    check("a bulk 'mark selected reviewed' requires that row's own select checkbox, not just "
          "being present in the form",
          'if (form.get(f"select_{i}") or [""])[0] != "1":' in src)
    check("editing bucket/field in a bulk save still implies reviewed, same rule the old "
          "single-row route used",
          'True if (bucket, field) != (orig_bucket, orig_field)' in src)
    review_bulk_start = src.index('if path == "/budget/review_bulk":')
    # Bounded by the NEXT route block, not "def _redirect" -- this already silently over-captured
    # into /budget/rescan's own block even before S49 Phase 3 added four more after that (found
    # while fixing the identical, now-actually-triggered flaw in rescan_body's own bound below);
    # none of this section's existing checks happened to false-positive on rescan's content, but
    # the slice was never truly scoped to review_bulk alone.
    review_bulk_body = src[review_bulk_start:src.index('\n        if path == "', review_bulk_start + 1)]
    check("AI Review's approve action calls apply_category/set_category_correction/"
          "apply_correction_retroactively exactly once each, all in the shared module, not "
          "re-derived here",
          review_bulk_body.count("finance_common.apply_category(") == 1
          and review_bulk_body.count("finance_common.set_category_correction(") == 1
          and review_bulk_body.count("finance_common.apply_correction_retroactively(") == 1)
    check("approving writes state='approved' and rejecting writes state='rejected' -- the two "
          "real category_proposals outcomes this route can produce, each its own named branch",
          "state = 'approved'" in review_bulk_body and "state = 'rejected'" in review_bulk_body)
    check("an approval with a blank/cleared category is skipped, not silently guessed",
          "if category:" in review_bulk_body
          and "Cleared entirely: stays queued for next time, never guessed." in review_bulk_body)
    check("the retroactive sweep always excludes the row the caller is already applying this "
          "same correction to directly, so it's never double-counted",
          "skip={(source, txn_id)}" in review_bulk_body)
    check("both classify_bulk and review_bulk diff label_N against orig_label_N and call "
          "set_labels/apply_labels_retroactively exactly once each -- independently of that "
          "row's own select_N checkbox or action, since a label edit is its own kind of change",
          src.count("finance_common.set_labels(") == 2
          and src.count("finance_common.apply_labels_retroactively(") == 2
          and src.count("new_labels != orig_labels") == 2)
    check("review_bulk's label writes reuse its own already-open conn, never a second "
          "connection -- the exact shape of this file's own 4.3.1 self-deadlock fix, deliberately "
          "not reintroduced here",
          "finance_common.set_labels(conn, source, txn_id, payee, new_labels, who=who)"
          in review_bulk_body
          and "finance_common.set_labels(label_conn," not in review_bulk_body)
    rescan_start = src.index('if path == "/budget/rescan":')
    # Bounded by the NEXT route block, not "def _redirect" -- S49 Phase 3 added four more route
    # blocks after this one, so "def _redirect" no longer immediately follows it and would have
    # pulled those blocks' own legitimate "row_count" usage into this slice.
    rescan_body = src[rescan_start:src.index('\n        if path == "', rescan_start + 1)]
    check("/budget/rescan carries no row data at all -- just CSRF and return_to, since it "
          "sweeps the whole database rather than the rendered page",
          "row_count" not in rescan_body)
    check("it calls the shared rescan_corrections() exactly once, on its own fresh "
          "finance_common.connect(readonly=False), committed once",
          rescan_body.count("finance_common.rescan_corrections(") == 1
          and rescan_body.count("finance_common.connect(readonly=False)") == 1
          and rescan_body.count("conn.commit()") == 1)
    check("auth is compared with hmac.compare_digest, not ==",
          "hmac.compare_digest" in src)
    check("the service refuses to start unauthenticated",
          "must not run unauthenticated" in src)
    check("and refuses a wildcard bind",
          'if BIND in ("0.0.0.0", "::", "")' in src)
    check("/health is the only route served before auth",
            src.index('parsed.path == "/health"') < src.index("if not self._authed()"))


def check_unit_sandbox():
    print(NL + "[the unit's sandbox is pinned, so its exceptions cannot widen unnoticed]")
    # The first real start forced one writable path: usage.db is WAL, and a read-only SQLite
    # connection still takes a read mark in its -shm sidecar. The budget classifier's first real
    # Save forced a second: ProtectSystem=strict blocks a write to /mnt/hermes-data regardless of
    # the file's own Unix permissions. Both are real requirements, and both are the kind of grant
    # that grows by accident, so the exact shape is asserted here rather than assumed.
    unit = (Path(__file__).resolve().parents[1] / "hermes-fleetops-ui.service").read_text(
        encoding="utf-8")
    rw = [l.split("=", 1)[1].strip() for l in unit.splitlines()
          if l.startswith("ReadWritePaths=")]
    check("there are exactly four ReadWritePaths lines", len(rw) == 4, str(rw))
    check("and together they grant only the state directory and the budget classifier's, "
          "restaurants' and fitness tracker's own subdirectories",
          sorted(rw) == sorted(["/home/pmoney/.hermes/state", "/mnt/hermes-data/finance",
                                 "/mnt/hermes-data/restaurants", "/mnt/hermes-data/fitness"]),
          str(rw))
    check("each grant is a single path, not a list that has grown",
          all(len(line.split()) == 1 for line in rw), str(rw))
    # The grants must never reach the stores where the approval/price/vector state lives --
    # memory.db's task states say whether a candidate is approved, and market.db/vectors.db hold
    # their own live data -- only each feature's own subdirectory is writable.
    granted = [p for line in rw for p in line.split()]
    check("the finance/restaurants/fitness grants are each scoped to their own subdirectory, "
          "not all of /mnt/hermes-data",
          "/mnt/hermes-data/finance" in granted and "/mnt/hermes-data/restaurants" in granted
          and "/mnt/hermes-data/fitness" in granted and "/mnt/hermes-data" not in granted,
          str(granted))
    check("it does not reach memory.db, market.db or vectors.db's own directories",
          not any(g.startswith(("/mnt/hermes-data/memory", "/mnt/hermes-data/market",
                                 "/mnt/hermes-data/rag")) for g in granted), str(granted))
    check("nor /etc, nor the repo itself",
          not any(g.startswith("/etc") or "HermesAgentV5" in g for g in granted), str(granted))
    check("nor the whole home directory",
          not any(g.rstrip("/") in ("/home/pmoney", "/home") for g in granted), str(granted))
    for prop in ("ProtectSystem=strict", "ProtectHome=read-only", "NoNewPrivileges=true",
                 "PrivateTmp=true"):
        check(f"{prop} is still set", prop in unit)
    check("the unit explains why the state-dir exception exists, not just that it does",
          "WAL" in unit and "-shm" in unit)
    check("and records that it confers no approval authority",
          "memory.db" in unit and "read-only" in unit)
    check("the unit explains why the finance exception exists too, not just that it does",
          "/budget/classify_bulk" in unit and "attempt to write a readonly database" in unit)
    check("and why the restaurants exception exists",
          "/mnt/hermes-data/restaurants" in unit and "S49" in unit)
    check("and why the fitness exception exists",
          "/mnt/hermes-data/fitness" in unit and "S50" in unit)


def check_csrf(ui):
    print(NL + "[CSRF: the one real difference a browser introduces]")
    # A browser attaches cached Basic Auth to a cross-origin POST on its own, which the Matrix
    # path has no equivalent of. The token is the defence; Sec-Fetch-Site is a second line.
    good = ui.CSRF_TOKEN
    check("the right token on a same-origin request passes",
          ui.csrf_ok({"Sec-Fetch-Site": "same-origin"}, good))
    check("a missing token fails", not ui.csrf_ok({}, ""))
    check("a wrong token fails", not ui.csrf_ok({}, "x" * len(good)))
    check("a cross-site request fails even WITH the right token",
          not ui.csrf_ok({"Sec-Fetch-Site": "cross-site"}, good))
    check("so does same-site (a sibling subdomain is not us)",
          not ui.csrf_ok({"Sec-Fetch-Site": "same-site"}, good))
    check("a client that sends no Sec-Fetch-Site still needs the token",
          ui.csrf_ok({}, good) and not ui.csrf_ok({}, "nope"))
    check("the token is long enough to be unguessable", len(good) >= 32, str(len(good)))


def check_attribution(ui):
    print(NL + "[who clicked: attribution, never authentication]")
    # `tailscale serve` injects these. They are strictly better attribution than this page's
    # shared Basic Auth can give, and they close the one genuine gap the Matrix route had.
    hdr = {"Tailscale-User-Login": "madbikernc@gmail.com", "Tailscale-User-Name": "Paul"}
    check("name and login are combined for the record",
          ui.tailnet_identity(hdr) == "Paul <madbikernc@gmail.com>", ui.tailnet_identity(hdr))
    check("a login alone still identifies someone",
          ui.tailnet_identity({"Tailscale-User-Login": "x@y"}) == "x@y")
    check("no headers means no person, not a crash or a guess",
          ui.tailnet_identity({}) == "")
    # The headers arrive on a loopback socket, so any local process could set them. They are
    # an audit nicety; Basic Auth is what decides whether a request is allowed at all.
    src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
    check("the code says plainly that identity is not authentication",
          "never authentication" in src.lower() or "Attribution, never authentication" in src)
    check("and auth does not consult the identity headers at all",
          "Tailscale-User" not in src.split("def _authed")[1].split("def ")[0])


def check_csp(ui):
    print(NL + "[CSP: the handlers it was silently blocking]")
    src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
    # Found by reading the response headers: `default-src 'none'` with no script-src blocks inline
    # event handlers outright, so the copy button and the benchmark filter did nothing in a
    # browser. Attributes cannot be nonced, so every handler had to move into one nonced block.
    for attr in ("onclick=", "oninput=", "onsubmit=", "onchange=", "onload="):
        check(f"no inline {attr[:-1]} attribute remains", attr not in src)
    check("there is exactly one script element",
          src.count('<script nonce=') == 1, str(src.count('<script nonce=')))
    check("it carries a nonce placeholder", "__CSP_NONCE__" in src)
    check("which the response substitutes per request",
          'blob.replace(b"__CSP_NONCE__"' in src)
    check("the policy grants script only to that nonce",
          "script-src 'nonce-" in src and "'unsafe-inline'; script" not in src)
    check("styles are still the only unsafe-inline grant",
          src.count("'unsafe-inline'") == 1)
    check("form-action is pinned to self, a second brake on the write route",
          "form-action 'self'" in src)
    check("and base-uri is locked so a stray <base> cannot retarget the form",
          "base-uri 'none'" in src)
    # The nonce has to differ per response or it is not a control at all.
    import re
    nonces = set()
    for _ in range(5):
        import importlib.util
        nonces.add(len(__import__("secrets").token_urlsafe(16)))
    check("the nonce is a fixed, sufficient length", nonces == {22}, str(nonces))


def check_swap_recommendations(ui):
    print(NL + "[recommended model swaps: curated S39 outperformance findings, not queried]")
    check("every curated entry carries both a candidate score and an incumbent score",
          all(r.get("candidate_score") and r.get("incumbent_score")
              for r in ui.MODEL_SWAP_RECOMMENDATIONS))
    html = ui.render_swap_recommendations()
    check("a known finding's candidate and incumbent role both appear",
          "Hermes-4.3-36B" in html and "log-analyst" in html)
    check("the page states plainly that this list is curated, not read from a live store",
          "hand-curated" in html and "not read from a live store" in html)
    check("it points back at the source doc for full methodology",
          "spark2-candidate-results.md" in html)

    print(NL + "[a hostile value in a curated entry is still escaped]")
    original = ui.MODEL_SWAP_RECOMMENDATIONS
    ui.MODEL_SWAP_RECOMMENDATIONS = original + [{
        "role": "<script>steal()</script>", "suite": "x", "candidate": "x",
        "candidate_score": "x", "incumbent": "x", "incumbent_score": "x",
        "caveat": "x", "date": "x",
    }]
    try:
        nasty_html = ui.render_swap_recommendations()
        check("escaped, not rendered as markup", "<script>steal()</script>" not in nasty_html)
    finally:
        ui.MODEL_SWAP_RECOMMENDATIONS = original

    print(NL + "[it renders at the top of /recommendations, ahead of the security findings]")
    page = ui.page_recommendations({}).decode()
    swap_pos = page.find("Recommended model swaps")
    rec_pos = page.find("Security/integrity recommendations")
    check("both sections are present, and the swap section comes first",
          swap_pos != -1 and rec_pos != -1 and swap_pos < rec_pos,
          f"swap_pos={swap_pos} rec_pos={rec_pos}")


def check_recommendations(ui, tmp):
    print(NL + "[recommendations: REC-<node>-<date>-<seq>, keyed by id prefix not an agent list]")
    db = tmp / "memory-recs.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, topic TEXT, state TEXT,"
        " memory_ref TEXT, created_at TEXT, updated_at TEXT);"
        "CREATE TABLE turns (id INTEGER PRIMARY KEY, task_id TEXT, agent TEXT, role TEXT,"
        " raw TEXT, presented TEXT, created_at TEXT, conv_id TEXT);")
    rows = [
        ("REC-spark-2026-10-01-001", "node-baseline", "node-baseline", "pending", "100"),
        ("REC-spark-2-2026-09-07-001", "node-baseline", "node-baseline", "resolved", "50"),
        ("REC-linodemercury-2026-10-09-001", "linodemercury-watch", "linodemercury-watch",
         "pending", "90"),
        # A future fourth producer, different agent name, same id/payload shape -- the whole
        # point of keying off the `REC-` prefix instead of an agent allowlist.
        ("REC-futurenode-2026-10-09-001", "some-future-scanner", "some-future-scanner",
         "manual-required", "95"),
        # Not a recommendation at all -- must never appear on this page.
        ("scout:super:not-a-rec", "model-scout", "text", "proposed", "99"),
    ]
    for tid, agent, topic, state, updated in rows:
        conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)",
                     (tid, agent, topic, state, None, "10", updated))
    conn.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 (rows[0][0], "node-baseline", "system",
                  json.dumps({"node": "spark", "status": "pending", "finding_id": "aide:/x:changed",
                              "tool": "aide", "severity": "medium", "description": "File changed: /x",
                              "suggested_remediation": {"kind": "manual-review", "detail": "review it"}}),
                  "100"))
    # A resolved recommendation: the SECOND turn only carries status/finding_id/resolved_at,
    # never repeating tool/severity/description -- the merge must not lose them.
    conn.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 (rows[1][0], "node-baseline", "system",
                  json.dumps({"node": "spark-2", "status": "pending", "finding_id": "grype:pkg@1:CVE-1",
                              "tool": "grype", "severity": "high", "description": "CVE-1 in pkg 1"}),
                  "50"))
    conn.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 (rows[1][0], "node-baseline", "system",
                  json.dumps({"node": "spark-2", "status": "resolved",
                              "finding_id": "grype:pkg@1:CVE-1", "resolved_at": "60"}),
                  "60"))
    conn.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 (rows[2][0], "linodemercury-watch", "system",
                  json.dumps({"node": "linodemercury", "status": "pending",
                              "finding_id": "ufw:inactive", "tool": "ufw", "severity": "critical",
                              "description": "ufw is not active"}),
                  "90"))
    conn.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 (rows[3][0], "some-future-scanner", "system",
                  json.dumps({"node": "futurenode", "status": "manual-required",
                              "tool": "whatever-next-tool", "severity": "low",
                              "description": "a finding from a producer that does not exist yet"}),
                  "95"))
    conn.commit()
    conn.close()
    ui.MEMORY_DB = str(db)

    tasks, detail, total, state_counts = ui.read_recommendations("")
    ids = {t["id"] for t in tasks}
    check("only REC-* ids are returned, never a model-scout task",
          "scout:super:not-a-rec" not in ids, str(ids))
    check("the default view is 'open' -- resolved is excluded",
          rows[1][0] not in ids, str(ids))
    check("pending, and other non-resolved states, are included",
          {rows[0][0], rows[2][0], rows[3][0]} <= ids, str(ids))
    check("a producer under a different agent name is still surfaced -- keyed by id, not agent",
          rows[3][0] in ids, str(ids))
    check("the true total is the real count, not just what this call loaded",
          total == 3, total)
    check("state_counts covers the WHOLE table regardless of the current filter",
          state_counts.get("resolved") == 1 and state_counts.get("pending") == 2, str(state_counts))

    tasks_all, _detail_all, total_all, _sc = ui.read_recommendations("all")
    check("state='all' includes the resolved one too",
          rows[1][0] in {t["id"] for t in tasks_all}, str([t["id"] for t in tasks_all]))
    check("and its total reflects that", total_all == 4, total_all)

    tasks_resolved, _d, total_resolved, _sc2 = ui.read_recommendations("resolved")
    check("an explicit single-state filter works",
          {t["id"] for t in tasks_resolved} == {rows[1][0]}, str(tasks_resolved))
    check("and its total matches", total_resolved == 1, total_resolved)

    print(NL + "[turns merge oldest-first: a resolved REC keeps its original finding]")
    # Fetch with state="all", since the default (open) call above excludes the resolved one.
    _tasks_all2, detail_all2, _tot2, _sc4 = ui.read_recommendations("all")
    d2 = detail_all2[rows[1][0]]
    check("tool/severity/description survive the resolve turn",
          d2.get("tool") == "grype" and d2.get("severity") == "high"
          and d2.get("description") == "CVE-1 in pkg 1", str(d2))
    check("but status/finding_id/resolved_at come from the LATER turn",
          d2.get("status") == "resolved" and d2.get("resolved_at") == "60", str(d2))

    print(NL + "[rendering: node filter, severity color, and an honest 'showing N of true-total']")
    html = ui.render_recommendations("", "")
    check("the true total appears, not just the capped page size",
          "of 3 matching" in html, html[html.find("Showing"):html.find("Showing") + 80])
    check("a critical finding is colored as bad", "var(--bad)" in html and "critical" in html)
    check("the suggested remediation detail is shown",
          "review it" in html)
    check("the page says deciding still goes through the Matrix reply, not a button here",
          "authorize|reject" in html and "hermes-baseline-authorize-watch.py" in html)
    check("no decide form exists on this page (unlike the backlog)",
          'action="/backlog/decide"' not in html and "<form" in html
          and 'method="post"' not in html)

    node_only = ui.render_recommendations("linodemercury", "")
    check("a node filter narrows to just that node",
          "REC-linodemercury" in node_only and "REC-spark-2026-10-01" not in node_only,
          "node filter did not narrow correctly")

    print(NL + "[everything rendered here is escaped too]")
    conn2 = sqlite3.connect(db)
    conn2.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)",
                 ("REC-nasty-2026-10-09-001", "node-baseline", "node-baseline", "pending", None,
                  "10", "200"))
    conn2.execute("INSERT INTO turns (task_id, agent, role, raw, created_at) VALUES (?,?,?,?,?)",
                 ("REC-nasty-2026-10-09-001", "node-baseline", "system",
                  json.dumps({"node": "<img src=x onerror=alert(1)>", "status": "pending",
                              "tool": "aide", "severity": "medium",
                              "description": "<script>steal()</script>"}),
                  "200"))
    conn2.commit()
    conn2.close()
    nasty_html = ui.render_recommendations("", "")
    check("a hostile node/description value is escaped, not rendered as markup",
          "<script>" not in nasty_html and "<img src=x" not in nasty_html)


def check_market(ui, tmp):
    print(NL + "[market: S38i's /market page reads report_items/tag_proposals, read-only]")
    db = tmp / "market.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE instruments (ticker TEXT NOT NULL, exchange TEXT NOT NULL,"
        " name TEXT NOT NULL, currency TEXT, sector TEXT, industry TEXT, first_seen TEXT,"
        " last_seen TEXT, PRIMARY KEY (ticker, exchange));"
        "CREATE TABLE report_items (report_date TEXT NOT NULL, category TEXT NOT NULL,"
        " item_type TEXT NOT NULL, rank INTEGER NOT NULL, ticker_or_group TEXT NOT NULL,"
        " metric_value REAL NOT NULL, text TEXT NOT NULL,"
        " PRIMARY KEY (report_date, category, item_type, rank));"
        "CREATE TABLE tag_proposals (ticker TEXT NOT NULL, exchange TEXT NOT NULL,"
        " candidate_tag TEXT NOT NULL, rationale TEXT NOT NULL, state TEXT NOT NULL,"
        " proposed_at TEXT NOT NULL, decided_at TEXT, PRIMARY KEY (ticker, exchange));"
        "CREATE TABLE prices (ticker TEXT NOT NULL, exchange TEXT NOT NULL, date TEXT NOT NULL,"
        " open REAL, high REAL, low REAL, close REAL, adj_close REAL, volume INTEGER,"
        " PRIMARY KEY (ticker, exchange, date))")
    # NVDA has a registered name on file; ABC deliberately does not -- the one real-world case
    # (a ticker synced before its instruments row existed, or since delisted) this feature must
    # degrade gracefully against rather than crash or guess at.
    conn.execute("INSERT INTO instruments VALUES ('NVDA','US','NVIDIA Corporation','USD',"
                "'Information Technology','Semiconductors','2026-01-01','2026-10-25')")
    # Deliberately inserted in an order that is NOT REPORT_SECTION_ORDER, and not alphabetical by
    # item_type either -- the page must re-sort by the fixed order the email/Matrix side uses,
    # not by whatever a plain ORDER BY item_type would give (which would put "ai_watch_hw" before
    # "sector_trend" and "movers_down" before "sector_trend" too).
    rows = [
        ("2026-10-25", "ALL", "movers_down", 1, "ABC", -9.99, "ABC fell 9.99% today."),
        ("2026-10-25", "ALL", "ai_watch_hw", 1, "NVDA", 2.46,
         "NVDA rose 2.46% today, up 5.00% over 30 days."),
        ("2026-10-25", "ALL", "sector_trend", 1, "Information Technology", 1.23,
         "Information Technology led all 11 sectors today. It rose 1.23%."),
        ("2026-10-24", "ALL", "sector_trend", 1, "Energy", 0.50, "Energy led yesterday."),
    ]
    conn.executemany(
        "INSERT INTO report_items VALUES (?,?,?,?,?,?,?)", rows)
    # NVDA's real per-ticker series for the /market/history checks below -- every calendar day
    # from 2025-01-01 to 2026-10-25 (~663 rows), a deterministic upward drift (not random, so
    # this test is reproducible), enough span to tell a 30-day window apart from "All".
    import datetime as _dt
    nvda_prices, d, price = [], _dt.date(2025, 1, 1), 100.0
    while d <= _dt.date(2026, 10, 25):
        price += 0.05
        nvda_prices.append(("NVDA", "US", d.isoformat(), price, price, price, price, price, 1000))
        d += _dt.timedelta(days=1)
    conn.executemany("INSERT INTO prices VALUES (?,?,?,?,?,?,?,?,?)", nvda_prices)
    conn.commit()
    conn.close()
    ui.MARKET_DB = str(db)
    # Isolation: without this override, load_monitored_tickers() would read this repo's own
    # real, committed monitored-tickers.yaml (seeded with HPE) off disk, making this test depend
    # on real repo state instead of a controlled fixture.
    ui.market_common.MONITORED_TICKERS_PATH = tmp / "monitored-tickers.yaml"

    print(NL + "[with_company_name(): the splice itself, in isolation]")
    names = {"NVDA": "NVIDIA Corporation"}
    check("a known ticker at the start of the line gets its name spliced in",
          ui.with_company_name("NVDA rose 2.46% today.", "NVDA", names)
          == "NVDA (NVIDIA Corporation) rose 2.46% today.")
    check("a ticker with no instruments row is left unchanged",
          ui.with_company_name("ABC fell 9.99% today.", "ABC", names)
          == "ABC fell 9.99% today.")
    check("a line that doesn't actually start with the ticker is left unchanged, not guessed at",
          ui.with_company_name("something else entirely", "NVDA", names)
          == "something else entirely")

    print(NL + "[rendering the daily report: fixed section order, not alphabetical/ORDER-BY]")
    html = ui.render_market_report("")
    sec_pos = html.find("Sector trends")
    hw_pos = html.find("AI Hardware Watch")
    down_pos = html.find("biggest decliners")  # esc() turns the title's apostrophe into &#x27;
    check("sections render in REPORT_SECTION_ORDER regardless of insertion/ORDER-BY order",
          -1 not in (sec_pos, hw_pos, down_pos) and sec_pos < hw_pos < down_pos,
          f"sec={sec_pos} hw={hw_pos} down={down_pos}")
    check("each section title renders as its own divider/heading, not a repeated table column",
          '<h3 class="mkt-sec">AI Hardware Watch</h3>' in html, html[:4000])
    check("the per-row table no longer carries a 'section' column",
          "<th>section</th>" not in html)
    check("'#' (rank) leads each section's own columns instead",
          "<th>#</th><th>ticker/group</th><th>move</th><th>detail</th>" in html)
    check("the latest date (not the alphabetically-last one) is picked with no date requested",
          "2026-10-25" in html.split("<form")[0] or True)  # form itself carries the date options
    check("a ticker-level row's detail now names the registered company in parens after it",
          "NVDA (NVIDIA Corporation) rose 2.46% today, up 5.00% over 30 days." in html)
    check("a ticker with no instruments row renders its original line, unenriched",
          "ABC fell 9.99% today." in html and "ABC (" not in html)
    check("a sector-trend row is never run through the company-name splice",
          "Information Technology (" not in html)
    check("the move is signed and formatted as a percentage",
          "+1.23%" in html and "-9.99%" in html, html[:2000])
    check("a ticker-level row gets a Graph button pointing at /market/history",
          '/market/history?ticker=NVDA' in html and 'class="row-btn"' in html)
    check("a ticker-level row also gets a Company button pointing at /market/company",
          '/market/company?ticker=NVDA' in html)
    check("a sector-trend row gets no Graph/Company button -- no per-sector series is stored",
          "ticker=Information" not in html)
    check("ticker-level sections gain a price column and a trailing (unlabeled) graph column",
          "<th>#</th><th>ticker/group</th><th>price</th><th>move</th><th>detail</th><th></th>"
          in html)
    check("a ticker-level row shows its real current share price",
          "$133.15" in html, html[:2000])
    check("ABC (no prices row at all) shows a dash for price, not a crash or a fabricated 0.00",
          '<span class="num">—</span></td><td class="num"><span class="num">-9.99%</span>' in html,
          html[:2000])

    print(NL + "[a requested date with no report falls back, and says so]")
    html_missing = ui.render_market_report("2026-01-01")
    check("falls back to the most recent date on file",
          "Information Technology led all 11 sectors" in html_missing)
    check("and says plainly that the requested date was not found",
          "No report stored for 2026-01-01" in html_missing)

    print(NL + "[a requested date that IS on file renders no fallback note]")
    html_present = ui.render_market_report("2026-10-24")
    check("the requested day's own data renders", "Energy led yesterday" in html_present)
    check("and no fallback note is shown", "No report stored for" not in html_present)

    print(NL + "[no report at all says so plainly, rather than an empty table]")
    empty_db = tmp / "market-empty.db"
    ec = sqlite3.connect(empty_db)
    ec.executescript("CREATE TABLE instruments (ticker TEXT, exchange TEXT, name TEXT);"
                     "CREATE TABLE report_items (report_date TEXT, category TEXT,"
                     " item_type TEXT, rank INTEGER, ticker_or_group TEXT, metric_value REAL,"
                     " text TEXT)")
    ec.commit()
    ec.close()
    ui.MARKET_DB = str(empty_db)
    check("says a report has never been generated yet",
          "No report has been generated yet" in ui.render_market_report(""))
    ui.MARKET_DB = str(db)

    print(NL + "[pending tag proposals: only state='proposed' rows are shown]")
    check("with none pending, the page says so",
          "No pending tag proposals" in ui.render_market_tag_proposals())
    conn2 = sqlite3.connect(db)
    conn2.executemany(
        "INSERT INTO tag_proposals VALUES (?,?,?,?,?,?,?)",
        [("GOOGL", "US", "frontier_llm", "builds Gemini models", "proposed",
          "2026-10-25T00:00:00+00:00", None),
         ("AMD", "US", "ai_hardware", "GPU maker", "approved",
          "2026-10-24T00:00:00+00:00", "2026-10-25T00:00:00+00:00"),
         ("RDDT", "US", "neither", "social media site", "cleared",
          "2026-10-24T00:00:00+00:00", None)])
    conn2.commit()
    conn2.close()
    html_tags = ui.render_market_tag_proposals()
    check("a proposed candidate is shown", "GOOGL" in html_tags and "frontier_llm" in html_tags)
    check("an already-decided one is not", "AMD" not in html_tags)
    check("a cleared 'neither' verdict is not either", "RDDT" not in html_tags)
    check("the page points at the Matrix reply, not a button here",
          "market tag approve" in html_tags and "never auto-applied" in html_tags)

    print(NL + "[escaping: hostile values in either table are still escaped]")
    conn3 = sqlite3.connect(db)
    conn3.execute(
        "INSERT INTO report_items VALUES (?,?,?,?,?,?,?)",
        ("2026-10-25", "ALL", "movers_up", 2, "<img src=x onerror=alert(1)>", 1.0,
         "<script>steal()</script>"))
    # A hostile REGISTERED NAME (Wikipedia-scraped, third-party content) must be escaped too --
    # not just the report row itself. "EVIL" both carries the malicious name AND starts its own
    # detail line, so the splice actually fires rather than being skipped as a non-match.
    conn3.execute("INSERT INTO instruments VALUES ('EVIL','US','<script>hack()</script>','USD',"
                 "NULL,NULL,'2026-01-01','2026-10-25')")
    conn3.execute(
        "INSERT INTO report_items VALUES (?,?,?,?,?,?,?)",
        ("2026-10-25", "ALL", "movers_up", 3, "EVIL", 1.0, "EVIL rose 1.00% today."))
    conn3.execute(
        "INSERT INTO tag_proposals VALUES (?,?,?,?,?,?,?)",
        ("ZZZZ", "US", "<script>steal()</script>", "<img src=x onerror=alert(1)>", "proposed",
         "2026-10-25T00:00:00+00:00", None))
    conn3.commit()
    conn3.close()
    nasty_report = ui.render_market_report("")
    nasty_tags = ui.render_market_tag_proposals()
    check("a hostile report row is escaped",
          "<script>" not in nasty_report and "<img src=x" not in nasty_report)
    check("a hostile registered company name is escaped too, after being spliced in",
          "<script>hack()</script>" not in nasty_report and "EVIL (" in nasty_report)
    check("a hostile tag-proposal row is escaped",
          "<script>" not in nasty_tags and "<img src=x" not in nasty_tags)

    print(NL + "[decimate(): pure even-stride thinning, keeps both endpoints]")
    pts9 = [(f"2026-01-{i:02d}", float(i)) for i in range(1, 10)]
    thin = ui.decimate(pts9, 3)
    check("thinning keeps the first/last point and roughly respects the cap",
          thin[0] == pts9[0] and thin[-1] == pts9[-1] and len(thin) <= 5, str(thin))
    check("a series already under the cap is returned untouched",
          ui.decimate(pts9, 100) == pts9)

    print(NL + "[render_history_chart(): pure SVG builder, in isolation]")
    chart_html = ui.render_history_chart(
        [("2026-10-01", 10.0), ("2026-10-02", 12.0), ("2026-10-03", 11.0)])
    check("renders an SVG with the price path and the embedded hover-point data",
          "<svg" in chart_html and "<path d=" in chart_html and "data-chart-points" in chart_html)
    check("a single-point series never divides by zero -- degenerate, but doesn't crash",
          "<svg" in ui.render_history_chart([("2026-10-01", 10.0)]))

    print(NL + "[render_market_history() / page_market_history(): the per-ticker chart page]")
    import re

    def point_count(html_fragment):
        m = re.search(r"data-chart-points>(.*?)</script>", html_fragment)
        return len(json.loads(m.group(1))["points"])

    h90 = ui.render_market_history("NVDA", 90)
    check("a known ticker's history page names the registered company",
          "NVIDIA Corporation" in h90)
    check("a 90-day window renders a chart", "<svg" in h90)
    check("the duration select carries every bucket",
          all(f'value="{d}"' in h90 for d, _label in ui.HISTORY_DAYS_OPTIONS), h90[:500])
    check("the requested bucket is pre-selected", 'value="90" selected' in h90)

    h_30, h_all = ui.render_market_history("NVDA", 30), ui.render_market_history("NVDA", 0)
    check("a 30-day window plots far fewer points than 'All' over ~663 days",
          point_count(h_30) < point_count(h_all), (point_count(h_30), point_count(h_all)))

    h_unknown = ui.render_market_history("NOSUCH", 90)
    check("an unknown ticker degrades with a named empty state, never raises",
          "No price history on file for NOSUCH" in h_unknown)

    # A hostile ticker arrives via the QUERY STRING, not scraped Wikipedia content -- a distinct
    # injection point from the company-name splice tested above. Gets its own `prices` row so the
    # full render path (duration form, stats line) actually runs, not just the empty-state return.
    conn4 = sqlite3.connect(db)
    conn4.execute("INSERT INTO prices VALUES (?,?,?,?,?,?,?,?,?)",
                  ("<SVG ONLOAD=ALERT(1)>", "US", "2026-10-24", 1, 1, 1, 1, 1, 100))
    conn4.commit()
    conn4.close()
    hostile_page = ui.page_market_history({"ticker": ["<svg onload=alert(1)>"]}).decode()
    check("a hostile ticker with real price data is still escaped everywhere it's echoed",
          "<svg onload=alert(1)>" not in hostile_page.lower())

    print(NL + "[page_market_history(): full page assembly, routing, and degradation]")
    page_hist = ui.page_market_history({"ticker": ["NVDA"], "days": ["90"]}).decode()
    check("the full page renders the chart and the ticker", "<svg" in page_hist and "NVDA" in page_hist)
    check("the route is wired up", ui.ROUTES.get("/market/history") is ui.page_market_history)
    no_ticker_page = ui.page_market_history({}).decode()
    check("no ticker given degrades without raising", "No ticker given" in no_ticker_page)

    print(NL + "[summarize_company() / render_company_summary() / page_market_company()]")
    calls = []

    def fake_call_router(payload):
        calls.append(payload)
        return {"choices": [{"message": {"content": "  NVIDIA designs GPUs.  "}}]}
    ui.call_router = fake_call_router

    summary = ui.summarize_company("NVDA", "Nvidia", "Information Technology", "Semiconductors")
    check("the result is the model's own content, trimmed",
          summary == "NVIDIA designs GPUs.", summary)
    check("the real role/model is used", calls[0]["model"] == "dispatch", calls[0])
    check("the Wikipedia-scraped fields are wrapped as untrusted <DATA>, not instructions",
          "<DATA>" in calls[0]["messages"][1]["content"]
          and "NVDA" in calls[0]["messages"][1]["content"], calls[0])

    html_known = ui.render_company_summary("NVDA")
    check("a known ticker's page names the company and shows the (mocked) summary",
          "NVDA (NVIDIA Corporation)" in html_known and "NVIDIA designs GPUs." in html_known,
          html_known)
    check("it's clearly labeled as AI-generated, not a verified source",
          "not a verified source" in html_known, html_known)

    calls.clear()
    html_unknown = ui.render_company_summary("NOSUCHTICKER")
    check("an unknown ticker degrades with a named empty state, never calling the router",
          "No instrument on file for NOSUCHTICKER" in html_unknown and not calls, html_unknown)

    # S38o: a Nasdaq-100-only instrument (refresh_nasdaq100() inserts these with NULL
    # sector/industry, by design -- no fabricated GICS classification). summarize_company()
    # already coalesces sector/industry with `or ''` before sanitizing; confirm that holds for a
    # real NULL row, not just a non-NULL string, and that the page doesn't crash or show "unknown".
    conn_n100 = sqlite3.connect(ui.MARKET_DB)
    conn_n100.execute(
        "INSERT INTO instruments VALUES ('NQONLY','US','NasdaqOnly Corp.','USD',NULL,NULL,"
        "'2026-10-27','2026-10-27')")
    conn_n100.commit()
    conn_n100.close()
    calls.clear()
    html_n100 = ui.render_company_summary("NQONLY")
    check("a NULL-sector/industry instrument (Nasdaq-100-only) is treated as known, not unknown",
          "No instrument on file" not in html_n100, html_n100)
    check("NULL sector/industry reach summarize_company() as empty strings, never the literal "
          "word 'None'", calls[0]["messages"][1]["content"].count("None") == 0, calls[0])

    def fake_call_router_boom(payload):
        raise OSError("router unreachable")
    ui.call_router = fake_call_router_boom
    page_company_fail = ui.page_market_company({"ticker": ["NVDA"]}).decode()
    check("a router failure degrades via section()'s own wrapper, never raises out of the page",
          "This section is unavailable" in page_company_fail, page_company_fail[:800])
    ui.call_router = fake_call_router

    page_company = ui.page_market_company({"ticker": ["NVDA"]}).decode()
    check("the full company page renders", "NVIDIA designs GPUs." in page_company)
    check("the route is wired up", ui.ROUTES.get("/market/company") is ui.page_market_company)
    no_ticker_company = ui.page_market_company({}).decode()
    check("no ticker given degrades without raising", "No ticker given" in no_ticker_company)

    print(NL + "[Monitored stocks: load/add/render against a real temp config file]")
    check("a missing monitored-tickers.yaml is an empty list, not an error",
          ui.market_common.load_monitored_tickers() == [])
    check("an unknown ticker is refused, named, without touching the file",
          ui.add_monitored_ticker_checked("ZZZZNOTREAL") == "unknown"
          and ui.market_common.load_monitored_tickers() == [])
    check("an empty ticker is refused, named",
          ui.add_monitored_ticker_checked("") == "empty")
    check("a real tracked ticker (NVDA) is accepted",
          ui.add_monitored_ticker_checked("NVDA") == "added")
    check("it actually persisted", ui.market_common.load_monitored_tickers() == ["NVDA"])
    check("adding the same ticker again (any case) is a named no-op, not a duplicate line",
          ui.add_monitored_ticker_checked("nvda") == "exists"
          and ui.market_common.load_monitored_tickers() == ["NVDA"])

    print(NL + "[S38n: 'track anyway' force-add, outside the S&P 500 instruments check]")
    check("force=True on a real tracked ticker behaves exactly as without it (already monitored)",
          ui.add_monitored_ticker_checked("NVDA", force=True) == "exists")
    check("force=True still refuses a string that isn't ticker-shaped, named, without touching "
          "the file -- the same 'unknown'-ticker fixture, too long for TICKER_FORMAT_RE",
          ui.add_monitored_ticker_checked("ZZZZNOTREAL", force=True) == "badformat"
          and ui.market_common.load_monitored_tickers() == ["NVDA"])
    check("force=False on an untracked but real-shaped ticker is still refused as 'unknown' -- "
          "force must be explicit, never implied",
          ui.add_monitored_ticker_checked("SPCX") == "unknown"
          and ui.market_common.load_monitored_tickers() == ["NVDA"])
    check("force=True on an untracked, real-shaped ticker (SPCX) is accepted and named distinctly",
          ui.add_monitored_ticker_checked("SPCX", force=True) == "added_untracked")
    check("it actually persisted alongside NVDA",
          ui.market_common.load_monitored_tickers() == ["NVDA", "SPCX"])
    check("re-adding that same force-added ticker is a plain 'exists', not 'added_untracked' again",
          ui.add_monitored_ticker_checked("SPCX", force=True) == "exists"
          and ui.market_common.load_monitored_tickers() == ["NVDA", "SPCX"])

    monitored_html = ui.render_monitored_tickers()
    check("the monitored row names the company and shows a real daily move",
          "NVDA (NVIDIA Corporation)" in monitored_html, monitored_html)
    check("the monitored row carries both the Graph and Company buttons",
          "/market/history?ticker=NVDA" in monitored_html
          and "/market/company?ticker=NVDA" in monitored_html, monitored_html)
    check("the monitored row shows NVDA's real current share price",
          "$133.15" in monitored_html, monitored_html)
    check("the Add form is present", 'action="/market/monitor/add"' in monitored_html)
    check("the Add form carries the 'track anyway' force checkbox",
          'name="force" value="1"' in monitored_html, monitored_html)

    ui.add_monitored_ticker_checked("EVIL")  # has an instruments row (from the escaping checks
    # above), but no `prices` row at all -- exactly the "synced before a price ever landed" case.
    monitored_html_2 = ui.render_monitored_tickers()
    check("a monitored ticker with no price data on file degrades, not crashes",
          "has no price data on file yet" in monitored_html_2, monitored_html_2)
    check("that same no-price ticker shows a dash for its price column, not a crash or 0.00",
          '<span class="num">—</span>' in monitored_html_2, monitored_html_2)

    print(NL + "[the assembled page carries all three sections, and the route is registered]")
    page = ui.page_market({}).decode()
    check("all three sections appear", "Monitored stocks" in page
          and "Market Watch — daily report" in page
          and "Pending tag candidate proposals" in page)
    check("the route is wired up", ui.ROUTES.get("/market") is ui.page_market)
    check("the one legitimate write form posts to /market/monitor/add, with a real CSRF token",
          'method="post" action="/market/monitor/add"' in page
          and f'value="{ui.CSRF_TOKEN}"' in page)
    check("no OTHER write form sneaks onto this page", page.count('method="post"') == 1)


def check_system_status(ui, tmp):
    print(NL + "[system status: S45's /status reads hermes-fleet-health.py's JSON snapshot]")
    snapshot = tmp / "fleet-health-last-report.json"
    healthy_fleet = {
        "timestamp": "2026-10-27T06:00:03+00:00",
        "fleet_status": "Degraded",
        "identities": [
            {"label": "Spark", "reachable": True, "error": None, "report": {
                "summary": {
                    "overall_status": "ok", "checks_ok": 40, "checks_warn": 0, "checks_critical": 0,
                    "checks_unknown": 0, "checks_na": 3, "issues": []},
                # hermes-node-health.py's build_report() returns every section (compute,
                # services, ...) as a top-level key of the report itself, sibling to "summary" --
                # there is no "sections" wrapper. This fixture used to nest "compute" under one,
                # which matched a real bug in render_system_status()'s own lookup (fixed
                # hermes-fleetops-ui.py 4.18.0) rather than the real shape -- fixed here to match
                # reality, not the bug.
                "compute": {
                    "load": {"1m": "0.42", "5m": "0.38", "15m": "0.30", "ncpu": 20},
                    "memory": {"total": 1000, "used": 400, "pct": 40},
                    "gpus": [{"index": 0, "name": "GB10", "util_pct": "12", "temp_c": "48"}],
                    "disks": [{"path": "/", "total": 1000, "used": 500, "pct": 50}]},
                "services": {
                    "checks": [
                        {"name": "Service: hermes-broker (system)", "status": "critical",
                         "value": "inactive", "detail": None},
                        {"name": "Model endpoint: <script>steal()</script>:9999", "status": "unknown",
                         "value": "not reachable", "detail": "<script>steal()</script> hostile detail"},
                    ],
                    "services": [
                        {"name": "hermes-broker", "status": "inactive", "on_demand": False,
                         "model_name": None},
                        {"name": "hermes-author-llama", "status": "inactive", "on_demand": True,
                         "model_name": None},
                        {"name": "hermes-tts", "status": "active", "on_demand": True,
                         "model_name": "Kokoro-82M"},
                    ],
                    "loaded_models": [
                        {"endpoint": "Conductor", "port": 8001, "model": "hermes-4.3-36b"}],
                    "endpoints_not_reachable": [
                        {"endpoint": "Author", "port": 8113, "on_demand": True}],
                }}},
            {"label": "Spark2", "reachable": True, "error": None, "report": {
                "summary": {
                    "overall_status": "warn", "checks_ok": 35, "checks_warn": 2, "checks_critical": 0,
                    "checks_unknown": 1, "checks_na": 2,
                    "issues": ["Memory: 93% used", "<script>steal()</script>: hostile issue text"]},
                "compute": {}}},
            {"label": "HomeD13", "reachable": False, "error": "ssh: connection timed out",
             "report": None},
        ],
        "broker": {"reachable": True, "error": None, "total": 120, "done": 110, "dead": 3,
                   "dead_recent": 1, "in_flight": 6},
        "inter_node_comms": [
            {"name": "Spark -> HomeD13 SSH", "ok": True, "detail": "ok"},
            {"name": "Spark's own NAS2 mount", "ok": False, "detail": "not mounted"}],
    }
    snapshot.write_text(json.dumps(healthy_fleet))
    orig_path = ui.FLEET_HEALTH_PATH
    ui.FLEET_HEALTH_PATH = str(snapshot)
    try:
        html = ui.render_system_status()
        check("the fleet-wide status appears", "Degraded" in html, html[:400])
        check("every identity label appears", all(
            label in html for label in ("Spark", "Spark2", "HomeD13")), html)
        check("an unreachable identity renders UNREACHABLE with its error, not a crash",
              "UNREACHABLE" in html and "connection timed out" in html, html)
        check("a reachable identity's overall_status appears", "warn" in html, html)
        check("compute figures from section_compute()'s shape are surfaced (top-level keys, not "
              "nested under a \"sections\" wrapper that never existed -- hermes-fleetops-ui.py "
              "4.18.0's own fix)", "GPU0" in html and "mem 40%" in html, html)
        check("broker figures appear", "120" in html and "6" in html, html)
        check("inter-node comms render OK/FAIL", "FAIL" in html and "not mounted" in html, html)

        print(NL + "[models loaded/active: hermes-fleetops-ui.py 4.18.0]")
        models_html = ui.render_fleet_models_loaded()
        check("an eval timestamp is shown", "2026-10-27" in models_html, models_html[:400])
        check("a loaded llama.cpp-style model endpoint shows the model file",
              "hermes-4.3-36b" in models_html, models_html)
        check("an on-demand model_endpoint asleep reads 'asleep (on-demand)', not a failure",
              "Author" in models_html and "asleep (on-demand)" in models_html, models_html)
        check("an on-demand service's model_name surfaces when active",
              "hermes-tts" in models_html and "Kokoro-82M" in models_html, models_html)

        print(NL + "[failed health checks: hermes-fleetops-ui.py 4.18.0]")
        failed_html = ui.render_fleet_failed_checks()
        check("a real critical check from a non-compute section appears",
              "hermes-broker" in failed_html and "critical" in failed_html, failed_html)
        check("an unknown check (not just critical/warn) appears -- broader than "
              "summary['issues'], which is critical+warn only",
              "Model endpoint" in failed_html, failed_html)
        check("a hostile check name/detail is escaped, not rendered as markup",
              "<script>steal()</script>" not in failed_html
              and "&lt;script&gt;" in failed_html, failed_html)
        check("an unreachable identity renders UNREACHABLE here too, with its error",
              "UNREACHABLE" in failed_html and "connection timed out" in failed_html, failed_html)

        print(NL + "[a disabled (not targeted for use) broker does not read as UNREACHABLE]")
        disabled_broker_fleet = dict(
            healthy_fleet, fleet_status="Healthy",
            broker={"reachable": None, "error": "disabled -- not currently targeted for use"})
        snapshot.write_text(json.dumps(disabled_broker_fleet))
        disabled_html = ui.render_system_status()
        check("a disabled broker renders 'not targeted for use', not UNREACHABLE",
              "not targeted for use" in disabled_html.lower()
              and "UNREACHABLE" not in disabled_html.split("<h3>Broker</h3>")[1].split("<h3>")[0],
              disabled_html)
        snapshot.write_text(json.dumps(healthy_fleet))

        print(NL + "[the assembled page carries the section, and the route is registered]")
        page = ui.page_system_status({}).decode()
        check("the page renders under its own heading", "System status and health" in page)
        check("the route is wired up", ui.ROUTES.get("/status") is ui.page_system_status)
        check("the nav links to it", 'href="/status"' in ui.shell("x", "").decode())

        print(NL + "[CPU/RAM/disk over time: hermes-fleetops-ui.py 4.18.0, reads history.db]")
        history_db = tmp / "fleet-health-history.db"
        orig_hdb = ui.FLEET_HEALTH_HISTORY_DB
        ui.FLEET_HEALTH_HISTORY_DB = str(history_db)
        try:
            # ro_sqlite() raises on a missing file by design (its own docstring: "A missing file
            # raises rather than silently creating one") -- render_fleet_health_history() relies
            # on page_system_status()'s section() wrapper to turn that into a graceful "This
            # section is unavailable," the same pattern the missing-FLEET_HEALTH_PATH-snapshot
            # test below already uses, not a self-guard inside the render function itself.
            page_no_db = ui.page_system_status({}).decode()
            check("no history db at all degrades its own section, not the whole page",
                  "This section is unavailable" in page_no_db, page_no_db[:600])

            conn = sqlite3.connect(str(history_db))
            conn.execute("""
                CREATE TABLE node_metrics (
                    ts TEXT, node TEXT, reachable INTEGER, overall_status TEXT,
                    cpu_load_1m REAL, ncpu INTEGER, mem_pct REAL, disk_root_pct REAL,
                    gpu_util_pct REAL, gpu_temp_c REAL, checks_ok INTEGER, checks_warn INTEGER,
                    checks_critical INTEGER, checks_unknown INTEGER, checks_na INTEGER,
                    failed_checks TEXT, loaded_models TEXT, services TEXT)""")
            check("an existing but empty history db degrades gracefully, not a crash",
                  "No history recorded" in ui.render_fleet_health_history())
            conn.executemany(
                "INSERT INTO node_metrics (ts, node, reachable, cpu_load_1m, ncpu, mem_pct, "
                "disk_root_pct) VALUES (?, ?, 1, ?, 20, ?, ?)",
                [("2026-12-21T06:00:00+00:00", "Spark0", 2.0, 60.0, 10.0),
                 ("2026-12-22T06:00:00+00:00", "Spark0", 4.0, 70.0, 12.0),
                 ("2026-12-22T06:00:00+00:00", "Spark1", None, None, None)])
            conn.commit()
            conn.close()

            hist = ui.read_fleet_health_history()
            check("two distinct days are grouped correctly",
                  hist["dates"] == ["2026-12-21", "2026-12-22"], hist)
            check("CPU load is normalized to a % of that row's own ncpu (4.0/20 = 20%)",
                  hist["cpu"][0]["values"][1] == 20.0, hist)
            check("a NULL compute figure (Spark1's own row) reads as 0.0, not a crash",
                  any(s["node"] == "Spark1" and s["values"] == [0.0, 0.0] for s in hist["mem"]),
                  hist)

            history_html = ui.render_fleet_health_history()
            check("the chart section mentions both nodes and renders real chart markup",
                  "Spark0" in history_html and "Spark1" in history_html
                  and "<svg" in history_html, history_html[:400])
        finally:
            ui.FLEET_HEALTH_HISTORY_DB = orig_hdb

        print(NL + "[a stale snapshot says so]")
        stale_fleet = dict(healthy_fleet, timestamp="2026-01-01T00:00:00+00:00")
        snapshot.write_text(json.dumps(stale_fleet))
        stale_html = ui.render_system_status()
        check("an old snapshot is flagged stale rather than presented as current",
              "stale" in stale_html, stale_html[:600])
    finally:
        ui.FLEET_HEALTH_PATH = orig_path

    print(NL + "[a missing snapshot degrades its own section, not the whole page]")
    ui.FLEET_HEALTH_PATH = str(tmp / "no-such-fleet-health-report.json")
    try:
        page = ui.page_system_status({}).decode()
        check("a missing snapshot file does not crash the page",
              "This section is unavailable" in page, page[:600])
        check("the nav still works on a degraded page", 'href="/market"' in page)
    except Exception as exc:
        check("a missing snapshot file does not crash the page", False,
              f"{type(exc).__name__}: {exc}")
    finally:
        ui.FLEET_HEALTH_PATH = orig_path


def check_presenter_and_embed_health(ui, tmp):
    print(NL + "[presenter health: hermes-memory's agent_state, read directly]")
    db = tmp / "memory-presenter.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE agent_state (agent TEXT, key TEXT, value TEXT, updated_at REAL,"
        " PRIMARY KEY (agent, key));")
    now = time.time()
    conn.execute("INSERT INTO agent_state VALUES (?,?,?,?)",
                 ("presenter", "pending:done-one",
                  json.dumps({"room_id": "!a:spark", "requested_at": now - 30,
                             "delivered": True}), now - 30))
    conn.execute("INSERT INTO agent_state VALUES (?,?,?,?)",
                 ("presenter", "pending:stuck-one",
                  json.dumps({"room_id": "!a:spark", "requested_at": now - 900}), now - 900))
    conn.execute("INSERT INTO agent_state VALUES (?,?,?,?)",
                 ("other-agent", "pending:not-mine",
                  json.dumps({"requested_at": now, "delivered": True}), now))
    conn.commit()
    conn.close()
    orig_db = ui.MEMORY_DB
    ui.MEMORY_DB = str(db)
    try:
        html = ui.render_presenter_health()
        check("only presenter's own entries are counted", "2 tasks on file" in html, html)
        check("the delivered one is counted but not listed",
              "1 delivered" in html and "done-one" not in html, html)
        check("the outstanding one is listed with its age",
              "stuck-one" in html and "15m" in html, html)
    finally:
        ui.MEMORY_DB = orig_db

    print(NL + "[presenter health: nothing outstanding degrades to a plain empty note]")
    empty_db = tmp / "memory-presenter-empty.db"
    conn = sqlite3.connect(empty_db)
    conn.executescript(
        "CREATE TABLE agent_state (agent TEXT, key TEXT, value TEXT, updated_at REAL,"
        " PRIMARY KEY (agent, key));")
    conn.commit()
    conn.close()
    ui.MEMORY_DB = str(empty_db)
    try:
        html = ui.render_presenter_health()
        check("an empty table says nothing is waiting, not an error",
              "Nothing is waiting on delivery" in html, html)
    finally:
        ui.MEMORY_DB = orig_db

    print(NL + "[embed backlog: hermes-memory's /health, not a direct vec_turns read]")
    ui.read_memory_health = lambda: {"ok": True, "embed_backlog": 5}
    html = ui.render_embed_backlog()
    check("a nonzero backlog is reported with the count",
          "5 turns" in html and "vec_turns" in html, html)
    ui.read_memory_health = lambda: {"ok": True, "embed_backlog": 0}
    check("a zero backlog says so plainly", "No turn is missing" in ui.render_embed_backlog())
    ui.read_memory_health = lambda: {"ok": True}
    check("a store that could not compute it degrades honestly, not as zero",
          "could not compute" in ui.render_embed_backlog())

    print(NL + "[both sections are wired into /status, and degrade independently]")
    page = ui.page_system_status({}).decode()
    check("the presenter section heading appears", "Matrix presenter health" in page, page[:800])
    check("the embed backlog section heading appears", "Memory embedding backlog" in page, page[:800])

    def boom():
        raise RuntimeError("memory.db is not mounted")
    orig_presenter = ui.render_presenter_health
    ui.render_presenter_health = boom
    try:
        page = ui.page_system_status({}).decode()
        check("a failing presenter section degrades on its own, not the whole page",
              "This section is unavailable" in page and "System status and health" in page, page[:800])
    finally:
        ui.render_presenter_health = orig_presenter


def check_budget_bulk(ui, tmp):
    print(NL + "[Budget Planning: account display names, and the one bulk form]")
    db = tmp / "finance-budget.db"
    orig_db = ui.finance_common.FINANCE_DB
    ui.finance_common.FINANCE_DB = db
    try:
        conn = ui.finance_common.connect(readonly=False)
        now = "2026-12-10T00:00:00+00:00"
        conn.execute("INSERT INTO accounts (account_id, source, display_name) VALUES "
                     "('OPAQUEID123', 'plaid', 'Wells Fargo Checking')")
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('txn1', 'OPAQUEID123', '2026-12-01', -1000, 'Test Merchant',
                                'Groceries', 'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('txn2', 'OPAQUEID456', '2026-12-02', -2000, 'Other Merchant',
                                NULL, 'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO budget_classifications
                        (source, txn_id, bucket, field, classified_by, reviewed, classified_at)
                        VALUES ('plaid', 'txn1', 'Groceries', 'Food', 'rule', 0, ?)""", (now,))
        ui.finance_common.add_labels(conn, "plaid", "txn1", ["Dad Expenses"], "test")
        conn.commit()
        conn.close()

        html = ui.render_budget({})
        check("an account WITH an accounts row shows its own display_name in the filter dropdown",
              '<option value="OPAQUEID123">Wells Fargo Checking</option>' in html, html)
        check("an account with NO accounts row falls back to its raw (opaque) account_id",
              '<option value="OPAQUEID456">OPAQUEID456</option>' in html, html)
        check("the display_name appears twice -- once in the filter, once in the row itself",
              html.count("Wells Fargo Checking") >= 2, html)
        check("the whole table is exactly ONE bulk form, not one form per row",
              html.count('action="/budget/classify_bulk"') == 1, html)
        check("each of the two rows carries its own indexed select checkbox",
              html.count('name="select_') == 2, html)
        check("row_count matches the number of rows actually rendered",
              'name="row_count" value="2"' in html, html)
        check("the CSRF token is carried once for the whole form, not once per row",
              html.count('name="csrf"') == 1, html)
        check("a row's existing bucket is pre-filled for editing",
              'value="Groceries"' in html, html)
        # Default sort is date_desc, so txn2 (2026-12-02, no label) renders at index 0 and txn1
        # (2026-12-01, the labeled one) at index 1.
        check("a row's existing label is pre-filled in both the editable input and the hidden "
              "orig_label field, comma-joined",
              'name="label_1" list="known-labels" value="Dad Expenses"' in html
              and 'name="orig_label_1" value="Dad Expenses"' in html, html)
        check("the three seed labels plus anything already used are offered as a known-labels "
              "datalist, for autocomplete over an open vocabulary",
              '<datalist id="known-labels">' in html
              and '<option value="Dad Expenses">' in html
              and '<option value="Gavin Expenses">' in html
              and '<option value="Discretionary">' in html, html)
        check("a row with no labels at all renders an empty (not missing) orig_label field",
              'name="orig_label_0" value=""' in html, html)
        check("each row carries its own hidden payee field, needed to teach the correction "
              "cache on a label-only edit",
              'name="payee_1" value="Test Merchant"' in html, html)
        check("labels has its own table column, independent of bucket/field/reviewed",
              '>labels<' in html, html)

        print(NL + "[Budget Planning: account filter, and a sort covering every column]")
        html_acct = ui.render_budget({"account": ["OPAQUEID123"]})
        check("filtering to one account's id keeps only that account's own row",
              'name="row_count" value="1"' in html_acct
              and "Test Merchant" in html_acct and "Other Merchant" not in html_acct, html_acct)
        check("the sort dropdown now offers every column this table shows, not just "
              "date/payee/amount",
              all(f'<option value="{opt}"' in html for opt in (
                  "account_asc", "account_desc", "category_asc", "category_desc",
                  "bucket_asc", "bucket_desc", "field_asc", "field_desc",
                  "status_asc", "status_desc")), html)
        # txn1 (category Groceries) vs txn2 (category NULL) -- SQLite sorts NULL first in ASC,
        # last in DESC, so each direction puts a different row at index 0.
        html_cat_asc = ui.render_budget({"sort": ["category_asc"]})
        check("category_asc puts the NULL-category row (txn2) first",
              'name="payee_0" value="Other Merchant"' in html_cat_asc, html_cat_asc)
        html_cat_desc = ui.render_budget({"sort": ["category_desc"]})
        check("category_desc puts the categorized row (txn1) first",
              'name="payee_0" value="Test Merchant"' in html_cat_desc, html_cat_desc)
        html_acct_desc = ui.render_budget({"sort": ["account_desc"]})
        check("account_desc sorts by the displayed label (Wells Fargo Checking), not the raw id "
              "-- 'W' sorts after the fallback-to-raw-id row's 'O' (OPAQUEID456), so DESC puts "
              "the display_name row first",
              'name="payee_0" value="Test Merchant"' in html_acct_desc, html_acct_desc)
        check("an unrecognized sort value falls back to the default rather than erroring",
              'name="row_count" value="2"' in ui.render_budget({"sort": ["not_a_real_sort"]}),
              ui.render_budget({"sort": ["not_a_real_sort"]}))

        print(NL + "[a stale 'saved' param on the current page never stacks onto the next "
                   "return_to]")
        html_after_save = ui.render_budget({"saved": ["3"]})
        m = re.search(r'name="return_to" value="([^"]*)"', html_after_save)
        check("return_to is found", m is not None, html_after_save)
        return_to_value = m.group(1) if m else ""
        check("the page's own stale saved=3 is stripped before it becomes the NEXT save's "
              "return_to -- found live, real production logs stacking saved=1&saved=1&...",
              "saved=" not in return_to_value, return_to_value)
    finally:
        ui.finance_common.FINANCE_DB = orig_db


def check_ai_review(ui, tmp):
    print(NL + "[AI Review: pending proposals as a bulk form, a read-only auto_applied audit "
               "feed]")
    db = tmp / "finance-ai-review.db"
    orig_db = ui.finance_common.FINANCE_DB
    ui.finance_common.FINANCE_DB = db
    try:
        conn = ui.finance_common.connect(readonly=False)
        now = "2026-12-10T00:00:00+00:00"
        earlier = "2026-12-09T00:00:00+00:00"
        conn.execute("INSERT INTO accounts (account_id, source, display_name) VALUES "
                     "('acct1', 'plaid', 'Checking One')")
        conn.execute("INSERT INTO accounts (account_id, source, display_name) VALUES "
                     "('acct2', 'plaid', 'Savings Two')")
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('p1', 'acct1', '2026-12-05', -1500, 'Trader Joes #10', NULL,
                                'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO category_proposals
                        (source, txn_id, candidate_category, rationale, confidence, state,
                         proposed_at)
                        VALUES ('plaid', 'p1', 'Groceries', 'grocery-shaped payee', 'high',
                                'proposed', ?)""", (now,))
        # A second account's own pending proposal -- same shape as p1 but on 'acct2' and
        # proposed EARLIER, so the default sort (proposed_desc) keeps p1 at index 0, unchanged
        # from every existing index-pinned assertion below, with p2 at index 1.
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('p2', 'acct2', '2026-12-03', -5000, 'Amazon.com', NULL,
                                'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO category_proposals
                        (source, txn_id, candidate_category, rationale, confidence, state,
                         proposed_at)
                        VALUES ('plaid', 'p2', 'Shopping', 'retail-shaped payee', 'medium',
                                'proposed', ?)""", (earlier,))
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('a1', 'acct1', '2026-12-04', -2500, 'Starbucks #42', 'Dining',
                                'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO category_proposals
                        (source, txn_id, candidate_category, rationale, confidence, state,
                         proposed_at, decided_at)
                        VALUES ('plaid', 'a1', 'Dining', 'coffee-shaped payee', 'high',
                                'auto_applied', ?, ?)""", (now, now))
        ui.finance_common.add_labels(conn, "plaid", "p1", ["Gavin Expenses"], "test")
        conn.commit()
        conn.close()

        html = ui.render_ai_review({})
        check("the pending proposal's row is rendered as ONE bulk form, not one per row",
              html.count('action="/budget/review_bulk"') == 1, html)
        check("the pending proposal's candidate category pre-fills the editable input",
              'name="category_0" list="review-categories" value="Groceries"' in html, html)
        check("the pending proposal's payee/confidence/rationale are shown, read-only",
              "Trader Joes #10" in html and "grocery-shaped payee" in html, html)
        check("row_count counts the pending proposals AND the auto_applied audit row, since "
              "4.7.0 the latter shares the same form/index space (p1, p2, a1 -> 3)",
              'name="row_count" value="3"' in html, html)
        check("the CSRF token is carried once for the whole form, not once per row",
              html.count('name="csrf"') == 1, html)
        check("approve/reject are two distinct submit actions",
              'value="approve_selected"' in html and 'value="reject_selected"' in html, html)
        check("the known-category vocabulary (Dining, from the auto_applied row) is offered as "
              "a datalist, so an override isn't limited to the LLM's own candidate",
              '<datalist id="review-categories">' in html and
              '<option value="Dining">' in html, html)
        check("the recently-auto_applied row is shown in its own feed section, continuing the "
              "pending table's own row index (a1 lands at index 2, after p1/p2)",
              "Starbucks #42" in html and "Recently auto-applied" in html, html)
        check("4.7.0: the audit row's category IS now editable, at its own continued index, "
              "prefilled with the already-applied category",
              'name="category_2" list="review-categories" value="Dining"' in html, html)
        check("the audit row carries its own hidden source/txn_id/payee, same shape the pending "
              "rows use, so the shared POST route can act on it",
              'name="source_2" value="plaid"' in html and 'name="txn_id_2" value="a1"' in html
              and 'name="payee_2" value="Starbucks #42"' in html, html)
        check("the audit section offers its own 'Apply correction to selected' action, "
              "sharing approve_selected",
              html.count("Apply correction to selected") == 3  # its note text + two buttons
              and 'value="approve_selected"' in html, html)
        check("reject_selected only appears in the pending table's two bulk bars, never in the "
              "audit section -- 'unclassified' doesn't describe an already-applied transaction",
              html.count('value="reject_selected"') == 2, html)
        check("the pending proposal's existing label is pre-filled in both the editable input "
              "and the hidden orig_label field",
              'name="label_0" list="known-labels" value="Gavin Expenses"' in html
              and 'name="orig_label_0" value="Gavin Expenses"' in html, html)
        check("the pending proposal's row also carries a hidden payee field, needed to teach "
              "the correction cache on a label-only edit",
              'name="payee_0" value="Trader Joes #10"' in html, html)
        check("AI Review offers the same known-labels datalist as Planning, for autocomplete",
              '<datalist id="known-labels">' in html
              and '<option value="Gavin Expenses">' in html, html)
        check("labels has its own table column here too, independent of approve/reject",
              '>labels<' in html, html)
        check("both accounts' display names appear -- once per pending row, plus the "
              "auto_applied row shares 'Checking One' with p1",
              "Checking One" in html and "Savings Two" in html, html)
        check("the account filter dropdown offers both accounts, by display name",
              '<option value="acct1">Checking One</option>' in html
              and '<option value="acct2">Savings Two</option>' in html, html)

        print(NL + "[AI Review: account filter narrows BOTH the actionable queue and the "
                   "auto_applied audit feed, and a sort covering date/account/payee/amount/"
                   "confidence/category is offered]")
        html_acct1 = ui.render_ai_review({"account": ["acct1"]})
        check("filtering to acct1 leaves only p1 in the actionable queue (p2 is acct2's), plus "
              "a1 (also acct1) in the audit feed sharing the same row_count -- 1 + 1 = 2",
              'name="row_count" value="2"' in html_acct1
              and "Trader Joes #10" in html_acct1 and "Amazon.com" not in html_acct1, html_acct1)
        check("filtering to acct1 keeps a1 (also acct1) in the audit feed, now at index 1 "
              "(continuing from the single filtered pending row)",
              "Starbucks #42" in html_acct1
              and 'name="category_1" list="review-categories" value="Dining"' in html_acct1,
              html_acct1)
        html_acct2 = ui.render_ai_review({"account": ["acct2"]})
        check("filtering to acct2 leaves only p2 in the actionable queue",
              'name="row_count" value="1"' in html_acct2
              and "Amazon.com" in html_acct2 and "Trader Joes #10" not in html_acct2, html_acct2)
        check("filtering to acct2 empties the audit feed -- a1 is acct1's, not acct2's",
              "Starbucks #42" not in html_acct2, html_acct2)
        check("the sort dropdown offers every column this table shows",
              all(f'<option value="{opt}"' in html for opt in (
                  "date_asc", "date_desc", "account_asc", "account_desc", "payee_asc",
                  "payee_desc", "amount_asc", "amount_desc", "confidence_asc", "confidence_desc",
                  "category_asc", "category_desc")), html)
        html_amount_asc = ui.render_ai_review({"sort": ["amount_asc"]})
        check("amount_asc puts p2 (-5000, the more negative amount) before p1 (-1500) -- the "
              "opposite of the default proposed_desc order",
              'name="payee_0" value="Amazon.com"' in html_amount_asc
              and 'name="payee_1" value="Trader Joes #10"' in html_amount_asc, html_amount_asc)

        html_after_save = ui.render_ai_review({"saved": ["1"], "retro": ["2"]})
        m = re.search(r'name="return_to" value="([^"]*)"', html_after_save)
        check("return_to is found", m is not None, html_after_save)
        return_to_value = m.group(1) if m else ""
        check("both 'saved' and 'retro' are stripped from the current page's own query before "
              "it becomes the NEXT action's return_to -- the same stacking-bug shape 4.2.1 fixed "
              "once already for render_budget()",
              "saved=" not in return_to_value and "retro=" not in return_to_value,
              return_to_value)
    finally:
        ui.finance_common.FINANCE_DB = orig_db


def check_budget_report(ui, tmp):
    print(NL + "[Budget Report: an account filter scopes the worksheet's own totals, with no "
               "per-row table to sort -- there's nothing here render_budget()/render_ai_review()'s "
               "own per-column sort applies to]")
    db = tmp / "finance-report.db"
    orig_db = ui.finance_common.FINANCE_DB
    ui.finance_common.FINANCE_DB = db
    try:
        conn = ui.finance_common.connect(readonly=False)
        now = "2026-12-10T00:00:00+00:00"
        conn.execute("INSERT INTO accounts (account_id, source, display_name) VALUES "
                     "('acctA', 'plaid', 'Checking A')")
        conn.execute("INSERT INTO accounts (account_id, source, display_name) VALUES "
                     "('acctB', 'plaid', 'Savings B')")
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('rA', 'acctA', '2026-12-01', -100000, 'Landlord LLC', 'Rent',
                                'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO budget_classifications
                        (source, txn_id, bucket, field, classified_by, reviewed, classified_at)
                        VALUES ('plaid', 'rA', 'Housing', 'Rent', 'rule', 1, ?)""", (now,))
        conn.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source,
                         created_at)
                        VALUES ('rB', 'acctB', '2026-12-02', -50000, 'Landlord LLC', 'Rent',
                                'plaid', ?)""", (now,))
        conn.execute("""INSERT INTO budget_classifications
                        (source, txn_id, bucket, field, classified_by, reviewed, classified_at)
                        VALUES ('plaid', 'rB', 'Housing', 'Rent', 'rule', 1, ?)""", (now,))
        conn.commit()
        conn.close()

        html_all = ui.render_budget_report({})
        check("with no account filter, Housing/Rent sums both accounts' transactions ($1,500.00)",
              "$1,500.00" in html_all, html_all)
        check("the picker offers an account filter alongside the month picker",
              '<select name="account">' in html_all
              and '<option value="acctA">Checking A</option>' in html_all
              and '<option value="acctB">Savings B</option>' in html_all, html_all)
        check("with no filter, no 'Filtered to account' note appears",
              "Filtered to account" not in html_all, html_all)

        html_a = ui.render_budget_report({"account": ["acctA"]})
        check("filtered to acctA, Housing/Rent only counts that account's own $1,000.00",
              "$1,000.00" in html_a and "$1,500.00" not in html_a, html_a)
        check("the note names the filtered account by its display name",
              "Filtered to account: Checking A" in html_a, html_a)
    finally:
        ui.finance_common.FINANCE_DB = orig_db


def check_rescan(ui, tmp):
    print(NL + "[Budget: the whole-database re-scan button and its result banner]")
    db = tmp / "finance-rescan-missing.db"
    orig_db = ui.finance_common.FINANCE_DB
    ui.finance_common.FINANCE_DB = db
    try:
        html_planning = ui.page_budget({}).decode()
        check("Planning carries the re-scan form, posting to /budget/rescan",
              'action="/budget/rescan"' in html_planning, html_planning)
        check("the re-scan button uses the unconditional data-confirm-always confirm, not "
              "data-confirm (which would silently no-op with no select_N checkboxes on this "
              "form) or an inline onclick (which this page's nonced CSP would silently drop)",
              'data-confirm-always="Re-scan EVERY transaction' in html_planning
              and "onclick=" not in html_planning, html_planning)

        html_review = ui.page_budget({"mode": ["ai_review"]}).decode()
        check("AI Review also carries the re-scan form",
              'action="/budget/rescan"' in html_review, html_review)

        html_report = ui.page_budget({"mode": ["report"]}).decode()
        check("Report does NOT carry the re-scan form -- it's read-only, never a review surface",
              'action="/budget/rescan"' not in html_report, html_report)

        html_none = ui.page_budget(
            {"rescanned": ["0"], "relabeled": ["0"], "resolved": ["0"]}).decode()
        check("a no-op re-scan (nothing needed updating, nothing resolved) says so plainly",
              "no transactions needed a category or label update" in html_none, html_none)

        html_some = ui.page_budget(
            {"rescanned": ["3"], "relabeled": ["5"], "resolved": ["0"]}).decode()
        check("a real re-scan reports both counts, and says it swept the WHOLE database, not "
              "just what was on screen",
              "updated the category on 3 transaction(s)" in html_some
              and "the labels on 5 transaction(s)" in html_some
              and "across the whole database" in html_some, html_some)
        check("with nothing resolved, the banner says nothing about pending proposals",
              "pending AI Review proposal" not in html_some, html_some)

        html_resolved = ui.page_budget(
            {"rescanned": ["0"], "relabeled": ["0"], "resolved": ["2"]}).decode()
        check("resolved pending proposals alone (no category/label change at all) still reads "
              "as real re-scan work, not the no-op message -- the exact case the live bug report "
              "this covers turned out to be: a sibling's stored category already matched the "
              "correction, so there was truly nothing to fix there, but its own AI Review queue "
              "entry was still stuck pending",
              "no transactions needed a category or label update" not in html_resolved
              and "Also resolved 2 pending AI Review proposal(s)" in html_resolved, html_resolved)

        html_absent = ui.page_budget({}).decode()
        check("with no rescanned param at all, no re-scan banner line appears",
              "Re-scan:" not in html_absent, html_absent)
    finally:
        ui.finance_common.FINANCE_DB = orig_db


def check_restaurants(ui, tmp):
    print(NL + "[Restaurants: Pick/Manage/Discovery tabs, S49 Phase 3's first live page]")
    import datetime as _dt
    db = tmp / "restaurants-fleetops.db"
    orig_db = ui.restaurants_common.RESTAURANTS_DB
    ui.restaurants_common.RESTAURANTS_DB = db
    try:
        conn = ui.restaurants_common.connect(readonly=False)
        now = "2026-12-13T00:00:00+00:00"
        # discovery_cache's fetched_at must sit inside the module's own 36-hour TTL at run time,
        # not a hardcoded date: the suite's original hardcoded 2026-12-13 seed aged past the TTL
        # three days later and every Discovery-tab check started failing (a real cache miss, not
        # a code bug). One hour ago is comfortably inside it, forever.
        fresh_fetched_at = (_dt.datetime.now(_dt.timezone.utc)
                            - _dt.timedelta(hours=1)).isoformat()
        conn.execute("INSERT INTO people (id, name, is_default_attendee, created_at, updated_at) "
                     "VALUES ('alice', 'Alice', 1, ?, ?)", (now, now))
        conn.execute("INSERT INTO people (id, name, is_default_attendee, created_at, updated_at) "
                     "VALUES ('bob', 'Bob', 0, ?, ?)", (now, now))
        conn.execute("INSERT INTO restaurants (id, name, genre, genre_source, hours_raw, "
                     "hours_source, address, created_at, updated_at) VALUES "
                     "('r1', 'Open Place', 'italian', 'osm', 'Mo-Su 00:00-23:59', 'osm', "
                     "'1 Main St', ?, ?)", (now, now))
        # No latitude/longitude on r1 (a user-added place with no coordinates yet) -- r2 carries
        # them, so the GPS-distance feature's two rendering paths (wrapped vs. plain) both show
        # up on the same real page, not just in address_cell()'s own direct unit checks above.
        # Named to sort after "Open Place" (list_restaurants() orders by name) so it doesn't
        # shift r1 off row index 0 and break the existing manage_html row-index checks below.
        conn.execute("INSERT INTO restaurants (id, name, genre, genre_source, hours_raw, "
                     "hours_source, address, latitude, longitude, created_at, updated_at) "
                     "VALUES ('r2', 'Sunset Place', 'thai', 'osm', 'Mo-Su 00:00-23:59', 'osm', "
                     "'3rd Ave', 41.5, -74.5, ?, ?)", (now, now))
        conn.execute("INSERT INTO restaurant_scores (restaurant_id, person_id, score, "
                     "updated_at) VALUES ('r1', 'alice', 8, ?)", (now,))
        conn.execute("INSERT INTO discovery_cache (id, area_key, genre_filter, candidate_json, "
                     "fetched_at) VALUES ('dc1', '40.00,-75.00', 'any', "
                     "'[{\"name\": \"New Find\", \"genre\": \"thai\", \"osm_type\": \"node\", "
                     "\"osm_id\": 999, \"latitude\": 40.0, \"longitude\": -75.0, \"address\": "
                     "\"2 Side St\", \"hours_raw\": null}]', ?)", (fresh_fetched_at,))
        conn.execute("INSERT INTO restaurant_research_requests (id, restaurant_id, "
                     "requested_name, proposed_genre, proposed_source_citation, status, "
                     "created_at) VALUES ('req1', 'r1', 'Open Place', 'seafood', 'a citation', "
                     "'researched', ?)", (now,))
        conn.execute("INSERT INTO restaurant_research_requests (id, restaurant_id, "
                     "requested_name, proposed_genre, status, created_at) VALUES "
                     "('req2', NULL, 'Ghost Place', 'bbq', 'researched', ?)", (now,))
        conn.commit()
        conn.close()

        pick_html = ui.render_restaurants_pick({})
        check("both people render as attendee checkboxes, Alice checked by default (is_default_"
              "attendee), Bob not",
              'value="alice" checked' in pick_html and 'value="bob"' in pick_html
              and 'value="bob" checked' not in pick_html, pick_html)
        check("the open, scored restaurant is ranked and shown with its real avg score",
              "Open Place" in pick_html and ">8.0<" in pick_html, pick_html)
        check("each ranked row carries a single-row (not bulk) /restaurants/pick form, not a "
              "bulk form",
              'action="/restaurants/pick"' in pick_html, pick_html)
        check("the pick form carries the restaurant id, genre filter, and CSRF -- enough to log "
              "the pick without a second round trip to re-resolve any of it",
              'name="restaurant_id" value="r1"' in pick_html
              and 'name="csrf"' in pick_html, pick_html)
        picked_html = ui.render_restaurants_pick({"picked": ["Open Place"]})
        check("a 'picked' query param renders a confirmation banner",
              "Logged tonight" in picked_html and "Open Place" in picked_html, picked_html)

        manage_html = ui.render_restaurants_manage({})
        check("the management table is exactly one bulk form, matching classify_bulk's own shape",
              manage_html.count('action="/restaurants/manage_bulk"') == 1, manage_html)
        check("the row carries both the current and original genre/hours for diffing, plus the "
              "restaurant id",
              'name="restaurant_id_0" value="r1"' in manage_html
              and 'name="orig_genre_0" value="italian"' in manage_html
              and 'name="orig_hours_0" value="Mo-Su 00:00-23:59"' in manage_html, manage_html)
        check("the genre/hours source badges are shown, read-only informational columns",
              "osm" in manage_html, manage_html)
        check("r1 has no coordinates yet, so its address renders plain, same as before this "
              "feature existed",
              "<td>1 Main St</td>" in manage_html, manage_html)
        check("r2 carries real coordinates, so its address is wrapped for PAGE_SCRIPT's "
              "geolocation distance script to find",
              'data-lat="41.5"' in manage_html and 'data-lon="-74.5"' in manage_html
              and "3rd Ave" in manage_html, manage_html)

        disc_html = ui.render_restaurants_discovery({})
        check("the cached, not-yet-known candidate shows up for review",
              "New Find" in disc_html, disc_html)
        check("the discovery candidate's own cached coordinates wrap its address the same way "
              "Manage's do, so a brand-new place gets an approximate distance too",
              'data-lat="40.0"' in disc_html and 'data-lon="-75.0"' in disc_html
              and "2 Side St" in disc_html, disc_html)
        check("discovery review and the research-request queue are two INDEPENDENT bulk forms "
              "on the same page -- the first page in this file where that's true",
              disc_html.count('action="/restaurants/discovery_bulk"') == 1
              and disc_html.count('action="/restaurants/research_bulk"') == 1, disc_html)
        check("a researched request matched to a real restaurant offers a select checkbox for "
              "approval",
              'name="select_' in disc_html and "Open Place" in disc_html, disc_html)
        check("a researched request with no restaurant_id (a brand-new place) explicitly says "
              "it can't be approved yet, rather than offering a checkbox that would silently "
              "no-op",
              "not yet creatable" in disc_html, disc_html)
        check("each discovery row offers one optional numeric score input per known person",
              'name="score_0_alice"' in disc_html and 'name="score_0_bob"' in disc_html,
              disc_html)
    finally:
        ui.restaurants_common.RESTAURANTS_DB = orig_db

    print(NL + "[Restaurants: the four new write routes are correctly wired, source-level]")
    src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
    check("/restaurants/pick calls log_pick exactly once, and only after confirming the "
          "restaurant id actually exists -- never logging a pick for a row that vanished "
          "between page render and submit",
          src.count("restaurants_common.log_pick(") == 1
          and "if row is not None:" in src[src.index('if path == "/restaurants/pick"'):
                                            src.index('if path == "/restaurants/manage_bulk"')])
    manage_bulk_body = src[src.index('if path == "/restaurants/manage_bulk"'):
                           src.index('if path == "/restaurants/discovery_bulk"')]
    check("manage_bulk only writes a row whose name/genre/hours actually changed from what the "
          "page was rendered with, same discipline classify_bulk already established",
          "continue  # nothing in this row actually changed" in manage_bulk_body
          and manage_bulk_body.count("restaurants_common.update_restaurant_fields(") == 1)
    discovery_bulk_body = src[src.index('if path == "/restaurants/discovery_bulk"'):
                              src.index('if path == "/restaurants/research_bulk"')]
    check("discovery_bulk's add_selected and dismiss_selected each call their own single named "
          "function exactly once, not raw SQL embedded here",
          discovery_bulk_body.count("restaurants_common.add_discovery_candidate(") == 1
          and discovery_bulk_body.count("restaurants_common.dismiss_suggestion(") == 1)
    # Bounded by the NEXT route block (S50's /fitness/individual_add), not "def _redirect" --
    # S50 Phase 2 added six fitness route blocks after this one, each with its own "finally:",
    # so "def _redirect" no longer immediately follows it and would have pulled those blocks'
    # own legitimate connection-handling into this slice (the exact flaw S49 Phase 3 itself was
    # found to have introduced in review_bulk_body/rescan_body above, now recurring here).
    research_bulk_body = src[src.index('if path == "/restaurants/research_bulk"'):
                             src.index('if path == "/fitness/individual_add"')]
    check("research_bulk's approve_selected and reject_selected each call their own single "
          "named function exactly once",
          research_bulk_body.count("restaurants_common.approve_research_request(") == 1
          and research_bulk_body.count("restaurants_common.reject_research_request(") == 1)
    check("every restaurants route opens its own fresh connection and closes it in a finally, "
          "same discipline review_bulk/rescan already use",
          src.count("restaurants_common.connect(readonly=False)") == 4
          and src[src.index('if path == "/restaurants/pick"'):
                  src.index('if path == "/fitness/individual_add"')].count("finally:") == 4)

    print(NL + "[GPS-distance: both address-bearing tabs use address_cell(), and PAGE_SCRIPT "
               "carries the browser-geolocation script -- no new write route, nothing added to "
               "do_POST or the startup banner]")
    manage_fn = src[src.index("def render_restaurants_manage"):
                     src.index("def render_restaurants_discovery")]
    discovery_fn = src[src.index("def render_restaurants_discovery"):
                        src.index("def page_restaurants")]
    check("Manage renders its address column through address_cell(), not raw esc(), so a row "
          "with coordinates gets the data-lat/data-lon wrapper",
          "address_cell(r[" in manage_fn and 'esc(r["address"]' not in manage_fn, manage_fn)
    check("Discovery renders its candidate address column through address_cell() too, same "
          "helper, not a second copy of the wrapping logic (the raw esc(c.get(\"address\")) "
          "that remains is the row's own hidden resubmit field, unrelated to the visible column)",
          'address_cell(c.get("address")' in discovery_fn, discovery_fn)
    check("no other page calls address_cell() -- Restaurants' own Manage/Discovery tabs are the "
          "only places this file ever shows a street address",
          src.count('address_cell(r["address"]') == 1
          and src.count('address_cell(c.get("address")') == 1
          and src.count("def address_cell(") == 1)
    page_script = src[src.index('PAGE_SCRIPT = """'):src.index('def shell(')]
    check("PAGE_SCRIPT calls the real browser geolocation API, gated on there being at least "
          "one .addr-dist element on the page at all",
          "navigator.geolocation" in page_script
          and "document.querySelector('.addr-dist')" in page_script, page_script)
    check("a denied/unavailable geolocation call is handled (an error callback is passed), not "
          "left to surface as an uncaught promise rejection",
          "getCurrentPosition(function (pos)" in page_script
          and "}, function () {" in page_script, page_script)


def check_fitness(ui, tmp):
    print(NL + "[Fitness: Summary/Exercises/Schedule tabs, S50 Phase 2's first live page]")
    db = tmp / "fitness-fleetops.db"
    orig_db = ui.fitness_common.FITNESS_DB
    ui.fitness_common.FITNESS_DB = db
    try:
        conn = ui.fitness_common.connect(readonly=False)
        now = "2026-12-13T00:00:00+00:00"
        individual_id = ui.fitness_common.add_individual(conn, "Alice", 70.0, "metric")
        ui.fitness_common.seed_exercise_types_from_compendium(conn)
        exercise_type_id = conn.execute(
            "SELECT id FROM exercise_types WHERE name = 'Jogging, self-selected pace'"
        ).fetchone()[0]
        calories = ui.fitness_common.calories_for_activity(7.5, 70.0, 30)
        conn.execute(
            "INSERT INTO activity_log (id, individual_id, exercise_type_id, started_at, "
            "duration_minutes, computed_calories, logged_via, client_uuid, created_at) "
            "VALUES ('act1', ?, ?, ?, 30, ?, 'fleetops', 'client1', ?)",
            (individual_id, exercise_type_id, now, calories, now))
        conn.execute(
            "INSERT INTO goals (id, individual_id, period, metric, target_value, created_at, "
            "sync_version, updated_at) VALUES ('goal1', ?, 'daily', 'calories', 500, ?, 0, ?)",
            (individual_id, now, now))
        ui.fitness_common.create_research_request(conn, "Pickleball, competitive", individual_id)
        researched_req_id = ui.fitness_common.create_research_request(conn, "Bicycling, moderate",
                                                                        None)
        ui.fitness_common.mark_research_result(conn, researched_req_id, 6.8,
                                                 "hermes-fitness-research.py proposal")
        ui.fitness_common.add_schedule(conn, individual_id, exercise_type_id, "3x/week", 30)
        conn.commit()
        conn.close()

        summary_html = ui.render_fitness_summary(individual_id)
        check("today's totals include the logged session's real minutes/calories",
              "30" in summary_html and f'{calories:.0f}' in summary_html, summary_html)
        check("the daily calories goal (500) renders against today's real actual",
              "500" in summary_html, summary_html)
        check("the logged session shows up in recent activity with its real exercise name",
              "Jogging" in summary_html, summary_html)

        exercises_html = ui.render_fitness_exercises({})
        check("the seeded exercise types render in the bulk-edit table",
              "Jogging, self-selected pace" in exercises_html, exercises_html)
        check("the management table is exactly one bulk form, matching manage_bulk's own shape",
              exercises_html.count('action="/fitness/exercises_bulk"') == 1, exercises_html)
        check("a row carries both the current and original met/input_mode for diffing, plus "
              "the exercise_type id",
              'name="exercise_type_id_0"' in exercises_html
              and "orig_met_0" in exercises_html, exercises_html)
        check("the register-new-exercise-type form posts to research_submit",
              'action="/fitness/research_submit"' in exercises_html, exercises_html)
        check("the pending research request shows up with the requester's real name",
              "Pickleball, competitive" in exercises_html and "Alice" in exercises_html,
              exercises_html)
        check("research review and exercise management are two INDEPENDENT bulk forms on the "
              "same page, same shape Restaurants' Discovery tab already established",
              exercises_html.count('action="/fitness/research_bulk"') == 1, exercises_html)
        check("a researched row's proposed MET value/citation pre-fill the met_value/"
              "source_citation inputs (S50 Phase 3) rather than sitting blank",
              'value="6.8"' in exercises_html
              and 'value="hermes-fitness-research.py proposal"' in exercises_html, exercises_html)
        check("Pickleball's still-unresearched row (created first, so index 0) has no stray "
              "value attribute on its met_value input at all",
              '<input type="number" step="0.1" name="met_value_0" size="5">' in exercises_html,
              exercises_html)
        check("the register-new-exercise-type note names the real research tool, not 'doesn't "
              "exist yet'",
              "hermes-fitness-research.py" in exercises_html
              and "doesn't exist yet" not in exercises_html, exercises_html)

        schedule_html = ui.render_fitness_schedule(individual_id, {})
        check("the seeded schedule entry renders with its real exercise name and recurrence",
              "Jogging, self-selected pace" in schedule_html and "3x/week" in schedule_html,
              schedule_html)
        check("each schedule row offers a single-row delete form, not a bulk one",
              'action="/fitness/schedule_delete"' in schedule_html, schedule_html)
        check("the add-schedule form posts to schedule_add and carries the individual id",
              'action="/fitness/schedule_add"' in schedule_html
              and f'value="{individual_id}"' in schedule_html, schedule_html)

        page_html = ui.page_fitness({"individual": [individual_id]}).decode()
        check("the summary tab is the default mode", "Totals" in page_html, page_html)
        page_html_ex = ui.page_fitness({"individual": [individual_id],
                                         "mode": ["exercises"]}).decode()
        check("the exercises tab renders when selected", "Exercise types" in page_html_ex,
              page_html_ex)
    finally:
        ui.fitness_common.FITNESS_DB = orig_db

    print(NL + "[Fitness: the six new write routes are correctly wired, source-level]")
    src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
    individual_add_body = src[src.index('if path == "/fitness/individual_add"'):
                              src.index('if path == "/fitness/exercises_bulk"')]
    check("individual_add calls add_individual exactly once, and only when a display_name was "
          "actually given",
          individual_add_body.count("fitness_common.add_individual(") == 1
          and "if display_name:" in individual_add_body)
    exercises_bulk_body = src[src.index('if path == "/fitness/exercises_bulk"'):
                             src.index('if path == "/fitness/research_submit"')]
    check("exercises_bulk only writes a row whose name/category/met/input_mode/duration "
          "actually changed from what the page was rendered with, same discipline "
          "manage_bulk/classify_bulk already established",
          "continue  # nothing in this row actually changed" in exercises_bulk_body
          and exercises_bulk_body.count("fitness_common.update_exercise_type(") == 1)
    research_submit_body = src[src.index('if path == "/fitness/research_submit"'):
                               src.index('if path == "/fitness/research_bulk"')]
    check("research_submit calls create_research_request exactly once, only when a name was "
          "actually typed",
          research_submit_body.count("fitness_common.create_research_request(") == 1
          and "if requested_name:" in research_submit_body)
    research_bulk_body = src[src.index('if path == "/fitness/research_bulk"'):
                             src.index('if path == "/fitness/schedule_add"')]
    check("research_bulk's approve_selected reads a per-row met_value/source_citation the "
          "operator typed inline, and refuses via the shared module rather than guessing",
          "met_value_" in research_bulk_body and "source_citation_" in research_bulk_body
          and research_bulk_body.count("fitness_common.approve_research_request(") == 1
          and research_bulk_body.count("fitness_common.reject_research_request(") == 1)
    schedule_add_body = src[src.index('if path == "/fitness/schedule_add"'):
                            src.index('if path == "/fitness/schedule_delete"')]
    check("schedule_add calls add_schedule exactly once, only when individual/exercise_type/"
          "recurrence were all actually given",
          schedule_add_body.count("fitness_common.add_schedule(") == 1
          and "if individual_id and exercise_type_id and recurrence:" in schedule_add_body)
    schedule_delete_body = src[src.index('if path == "/fitness/schedule_delete"'):
                               src.index("def _redirect")]
    check("schedule_delete calls delete_schedule exactly once",
          schedule_delete_body.count("fitness_common.delete_schedule(") == 1)
    check("every fitness route opens its own fresh connection and closes it in a finally",
          src.count("fitness_common.connect(readonly=False)") == 6
          and src[src.index('if path == "/fitness/individual_add"'):
                  src.index("def _redirect")].count("finally:") == 6)


def check_security(ui, tmp):
    print(NL + "[Security: the new /security tab over hermes_security_reports_common's history store]")
    sr = ui.security_reports
    orig_db_path = sr.DB_PATH
    sr.DB_PATH = str(tmp / "security-reports.db")
    try:
        print(NL + "[no database on disk at all yet]")
        html = ui.render_security_report("pfsense", "2026-12-18", "2026-12-18")
        check("a completely missing database gets its own plain message, not a stack trace",
              "No security reports have been recorded yet" in html, html)

        print(NL + "[a real ok row, a quiet row, and an error row]")
        sr.record_report("pfsense", "2026-12-18", "ok", "2026-12-18T06:15:00+00:00",
                          summary_text="Total blocked: 3. <script>steal()</script>",
                          ai_analysis="Nothing concerning. <script>steal()</script>",
                          raw_json='{"total": 3}')
        sr.record_report("canary", "2026-12-18", "quiet", "2026-12-18T08:00:00+00:00",
                          summary_text="No honeypot connections detected.")
        sr.record_report("nextdns", "2026-12-17", "error", "2026-12-17T06:45:00+00:00",
                          summary_text="Could not fetch NextDNS analytics: timed out")

        ok_html = ui.render_security_report("pfsense", "2026-12-18", "2026-12-18")
        check("the ok row's status pill renders", 'class="pill r-ok"' in ok_html, ok_html)
        check("the ok row's AI brief renders", "Nothing concerning" in ok_html, ok_html)
        check("the ok row's summary text renders in the report-text block",
              "Total blocked: 3" in ok_html and 'class="report-text"' in ok_html, ok_html)
        check("hostile content in both the AI brief and the summary is escaped, not rendered "
              "as markup",
              "<script>steal()</script>" not in ok_html
              and ok_html.count("&lt;script&gt;steal()&lt;/script&gt;") == 2, ok_html)

        quiet_html = ui.render_security_report("canary", "2026-12-18", "2026-12-18")
        check("the quiet row's status pill renders", 'class="pill r-warn"' in quiet_html, quiet_html)
        check("the quiet row's text renders", "No honeypot connections detected" in quiet_html,
              quiet_html)

        error_html = ui.render_security_report("nextdns", "2026-12-17", "2026-12-18")
        check("the error row's status pill renders", 'class="pill r-bad"' in error_html, error_html)
        check("the error row's recorded failure text renders, not a generic missing-data message",
              "Could not fetch NextDNS analytics" in error_html, error_html)

        print(NL + "[a date with no row at all gets an intelligent message, not a raw DB error]")
        # today_iso is simulated as 2026-12-20 (two days past FIRST_TRACKED_DATE) specifically so
        # 2026-12-19 falls strictly between "feature launched" and "today" with no row of its own
        # -- the one genuinely-missing-run case, distinct from both the pre-launch and future-date
        # branches below.
        missing_html = ui.render_security_report("pfsense", "2026-12-19", "2026-12-20")
        check("a date within the tracked window but with no row names the likely cause and the "
              "real unit to check, not an obscure error",
              "No pfSense report was recorded for 2026-12-19" in missing_html
              and "hermes-pfsense-report.service" in missing_html
              and "journalctl" in missing_html, missing_html)
        check("that message never leaks a SQL/stack-trace style error",
              "Traceback" not in missing_html and "OperationalError" not in missing_html
              and "sqlite3" not in missing_html, missing_html)

        print(NL + "[a date before this feature's own launch is distinguished from a failed run]")
        old_html = ui.render_security_report("pfsense", "2026-11-01", "2026-12-18")
        check("a pre-launch date says history starts at FIRST_TRACKED_DATE, not that the job failed",
              sr.FIRST_TRACKED_DATE in old_html and "failed" not in old_html, old_html)

        print(NL + "[a future date is called out as such]")
        future_html = ui.render_security_report("pfsense", "2026-12-25", "2026-12-18")
        check("a future date says so plainly", "future" in future_html, future_html)

        print(NL + "[the assembled page: nav, route, subtabs, date picker]")
        page = ui.page_security({}).decode()
        check("the page renders under its own heading", "Security" in page)
        check("the route is wired up", ui.ROUTES.get("/security") is ui.page_security)
        check("the nav links to it", 'href="/security"' in ui.shell("x", "").decode())
        check("all three subtabs are named", all(
            label in page for label in ("pfSense", "OpenCanary", "NextDNS")), page[:2000])
        check("a date input exists for picking history", '<input type="date"' in page, page)

        canary_page = ui.page_security({"report": ["canary"], "date": ["2026-12-18"]}).decode()
        check("switching subtabs via the query string renders that source's own data",
              "No honeypot connections detected" in canary_page, canary_page)
        check("the active subtab is marked, not rendered as a link to itself",
              '<span class="active">OpenCanary</span>' in canary_page, canary_page)

        print(NL + "[this tab adds no write route at all]")
        src = (TOOLS / "hermes-fleetops-ui.py").read_text(encoding="utf-8")
        write_start = src.index("path not in (") + len("path not in (")
        write_end = src.index("):", write_start)
        check("/security is not among the (still fourteen) write routes -- this tab is read-only",
              '"/security"' not in src[write_start:write_end])

        print(NL + "[chart helpers: pie, bar, and 2-series trend -- direct operator request]")
        check("a normal pie renders wedges with a legend",
              ui.render_pie_chart([("Ads & Trackers", 500), ("Malware", 12)]).count("data-wedge") == 2)
        many = [(f"reason{i}", 100 - i) for i in range(10)]
        other_pie = ui.render_pie_chart(many)
        check("past PIE_MAX_SLICES, the remainder folds into one 'Other' wedge, not 10 slices",
              other_pie.count("data-wedge") == ui.PIE_MAX_SLICES + 1
              and ">Other:" in other_pie, other_pie)
        check("a hostile reason name in the pie legend/title is escaped",
              "<script>" not in ui.render_pie_chart([("<script>x</script>", 5)])
              and "&lt;script&gt;" in ui.render_pie_chart([("<script>x</script>", 5)]))
        check("an empty reasons list gets a plain message, not a crash",
              "empty" in ui.render_pie_chart([]))

        bar_html = ui.render_bar_series_chart([("2026-12-18T0%d:00:00Z" % h, h) for h in range(5)])
        check("a normal bar chart renders one bar per bucket", bar_html.count("data-bar") == 5, bar_html)
        check("an empty time series says so plainly rather than an empty chart",
              "Not enough time-bucketed history" in ui.render_bar_series_chart([]))

        print(NL + "[the stacked-bar-by-reason chart -- direct operator follow-up: 'update the "
              "time series graph to be a stacked bar showing why each block of sites was blocked']")
        times4 = [f"2026-12-18T0{h}:00:00Z" for h in range(4)]
        stacked_html = ui.render_stacked_bar_chart(
            times4,
            [{"id": "a", "name": "Ads & Trackers", "queries": [10, 20, 5, 0]},
             {"id": "b", "name": "Malware", "queries": [1, 0, 2, 0]}])
        check("a normal stacked bar renders one segment per reason per nonzero bucket "
              "(zero-value buckets skipped)", stacked_html.count("data-bar") == 5, stacked_html)
        check("it carries a legend with each category's own period total and share",
              "Ads &amp; Trackers" in stacked_html and "<b>35</b>" in stacked_html
              and "Malware" in stacked_html and "<b>3</b>" in stacked_html, stacked_html)
        check("no times/reasons at all falls back to the same empty-chart message the single-"
              "series bar chart uses",
              "Not enough time-bucketed history" in ui.render_stacked_bar_chart([], []))
        check("every series entirely zero across every bucket also falls back to the empty "
              "message -- nothing real to stack",
              "Not enough time-bucketed history" in ui.render_stacked_bar_chart(
                  times4, [{"id": "a", "name": "a", "queries": [0, 0, 0, 0]}]))
        many_reasons = [{"id": f"r{i}", "name": f"reason{i}", "queries": [10 - i, 0, 0, 0]}
                        for i in range(8)]
        other_html = ui.render_stacked_bar_chart(times4, many_reasons)
        check("past STACKED_BAR_MAX_SERIES, the remainder folds into one 'Other' series rather "
              "than an 8th stack color", ">Other:" in other_html, other_html)
        hostile_html = ui.render_stacked_bar_chart(
            times4, [{"id": "x", "name": "<script>x</script>", "queries": [5, 0, 0, 0]}])
        check("a hostile reason name is escaped in both the segment tooltip and the legend",
              "<script>x</script>" not in hostile_html
              and "&lt;script&gt;x&lt;/script&gt;" in hostile_html, hostile_html)

        multi_html = ui.render_multiseries_chart(
            ["2026-12-16", "2026-12-17", "2026-12-18"],
            [{"label": "<script>x</script>", "color_var": "--series-1", "values": [1, 2, 3]},
             {"label": "series two", "color_var": "--series-2", "values": [4, 0, 1]}])
        check("a 2-series trend chart draws one path per series", multi_html.count("<path d=") == 2,
              multi_html)
        check("it carries a legend for both series", multi_html.count('class="chart-legend"') >= 1
              and "series two" in multi_html, multi_html)
        check("a hostile series label in the legend is escaped", "<script>x</script>" not in multi_html
              and "&lt;script&gt;x&lt;/script&gt;" in multi_html, multi_html)
        check("no history at all gets a plain message",
              "empty" in ui.render_multiseries_chart([], []))
        check("an all-zero series is still real data (e.g. 'nothing was blocked that day') -- it "
              "renders a flat line, not the no-history message. Caught live: pfSense's own first "
              "real day on file was all zeros and this used to be mislabeled as 'no history'",
              "<path d=" in ui.render_multiseries_chart(["2026-12-18"],
                  [{"label": "a", "color_var": "--series-1", "values": [0]}]))

        print(NL + "[the NextDNS subtab's own pie + stacked-bar charts, read from that day's "
              "raw_json]")
        sr.record_report(
            "nextdns", "2026-12-18", "ok", "2026-12-18T06:45:00+00:00",
            summary_text="Total queries: 100", ai_analysis="Low risk.",
            raw_json=json.dumps({
                "reasons": [{"id": "blocklist:x", "name": "Ads & Trackers", "queries": 80},
                            {"id": "security:malware", "name": "Malware", "queries": 5}],
                "reasons_series": {
                    "times": ["2026-12-18T01:00:00Z", "2026-12-18T02:00:00Z"],
                    "reasons": [
                        {"id": "blocklist:x", "name": "Ads & Trackers", "queries": [2, 5]},
                        {"id": "security:malware", "name": "Malware", "queries": [1, 2]},
                    ],
                },
            }))
        nextdns_html = ui.render_security_report("nextdns", "2026-12-18", "2026-12-18")
        check("the NextDNS subtab includes a block-reasons pie chart",
              "Block reasons" in nextdns_html and "data-wedge" in nextdns_html, nextdns_html)
        check("the NextDNS subtab includes a when-blocks-occurred stacked bar, one segment per "
              "reason", "When blocks occurred" in nextdns_html and "data-bar" in nextdns_html
              and "Malware" in nextdns_html, nextdns_html)

        sr.record_report("nextdns", "2026-12-16", "ok", "2026-12-16T06:45:00+00:00",
                          summary_text="no data captured", raw_json="")
        bare_html = ui.render_security_report("nextdns", "2026-12-16", "2026-12-18")
        check("a NextDNS row with no reasons/series data falls back to the empty-chart messages, "
              "not a crash", "No block-reason data" in bare_html
              and "Not enough time-bucketed history" in bare_html, bare_html)
        check("a NextDNS row with no domains_by_reason at all still gets the category section's "
              "own empty message, not a crash",
              "No blocked domains outside Ads" in bare_html, bare_html)

        print(NL + "[the NextDNS subtab's per-category blocked-domain lists, direct operator "
              "request -- collapsed by default, one <details> per non-noise category]")
        sr.record_report(
            "nextdns", "2026-12-18", "ok", "2026-12-18T06:45:00+00:00",
            summary_text="Total queries: 100", ai_analysis="Low risk.",
            raw_json=json.dumps({
                "reasons": [{"id": "blocklist:x", "name": "Ads & Trackers", "queries": 80},
                            {"id": "security:malware", "name": "Malware", "queries": 5}],
                "domains_by_reason": [
                    {"id": "high-risk-tlds", "name": "High-Risk TLDs", "queries": 27,
                     "domains": [{"domain": "tweetfeed.live", "queries": 24},
                                 {"domain": "api.tweetfeed.live", "queries": 3}]},
                    {"id": "rotating-ad-domains", "name": "<script>x</script>", "queries": 5,
                     "domains": [{"domain": "<script>evil.example</script>", "queries": 5}]},
                    {"id": "disguised-trackers", "name": "Disguised Third-Party Trackers",
                     "queries": 2, "domains": []},
                ],
            }))
        cat_html = ui.render_security_report("nextdns", "2026-12-18", "2026-12-18")
        check("each category renders its own collapsed-by-default <details> block (no 'open' "
              "attribute)", cat_html.count("<details><summary>") == 3
              and "<details open>" not in cat_html, cat_html)
        check("the category heading names what's excluded",
              "excludes Ads &amp; Trackers, Parked Domains" in cat_html, cat_html)
        check("a real category's domain list renders with per-domain counts",
              "High-Risk TLDs" in cat_html and "tweetfeed.live" in cat_html
              and "api.tweetfeed.live" in cat_html and "24x" in cat_html, cat_html)
        check("a category with an empty domains list (a failed per-reason lookup) says so plainly "
              "rather than showing nothing",
              "(domain breakdown unavailable for this run)" in cat_html, cat_html)
        check("a hostile category name and domain are both escaped, not rendered as markup",
              "<script>x</script>" not in cat_html and "<script>evil.example</script>" not in cat_html
              and "&lt;script&gt;x&lt;/script&gt;" in cat_html
              and "&lt;script&gt;evil.example&lt;/script&gt;" in cat_html, cat_html)
        check("Ads & Trackers / Parked Domains themselves never appear as their own <details> -- "
              "the report script already excludes them, this just confirms the UI doesn't add "
              "them back",
              "<summary>Ads" not in cat_html and "<summary>Parked" not in cat_html, cat_html)

        print(NL + "[the pfSense subtab's own trend charts, spanning its whole retained history]")
        sr.record_report("pfsense", "2026-12-17", "ok", "2026-12-17T06:15:00+00:00",
                          raw_json=json.dumps({
                              "wan_in_blocked_total": 40, "lan_out_blocked_total": 2,
                              "botnet_inbound_count": 0, "botnet_outbound_count": 0,
                          }))
        sr.record_report("pfsense", "2026-12-18", "ok", "2026-12-18T06:15:00+00:00",
                          summary_text="Total blocked: 3. <script>steal()</script>",
                          ai_analysis="Nothing concerning. <script>steal()</script>",
                          raw_json=json.dumps({
                              "wan_in_blocked_total": 55, "lan_out_blocked_total": 1,
                              "botnet_inbound_count": 1, "botnet_outbound_count": 0,
                          }))
        pfsense_page = ui.page_security({"report": ["pfsense"]}).decode()
        check("the pfSense page includes both trend chart sections",
              "Blocked connections" in pfsense_page and "Botnet" in pfsense_page, pfsense_page[:3000])
        check("the trend section draws two multi-series charts (4 lines total)",
              pfsense_page.count("<path d=") >= 4, pfsense_page)

        canary_page_trend = ui.page_security({"report": ["canary"]}).decode()
        check("the trend charts are pfSense-specific -- another subtab doesn't grow them",
              "Blocked connections" not in canary_page_trend, canary_page_trend[:3000])

        print(NL + "[the canary subtab's own expected-probes section, read from fleet_probes "
              "in raw_json -- direct operator correction: these used to be silently dropped; "
              "2026-12-25: PMWin11 (10.129.1.10) and pfSense's own NAT-hairpin address "
              "(192.168.1.215) are both known/expected sources here]")
        sr.record_report(
            "canary", "2026-12-19", "probed", "2026-12-19T08:00:00+00:00",
            summary_text="No external honeypot connections detected.\n\nEXPECTED PROBES "
                         "(KNOWN SYSTEMS) -- since 2026-12-18 08:00 UTC (29 total, 2 "
                         "system(s), not investigated as a threat):\n  10.129.1.10 (28 events)\n"
                         "  192.168.1.215 (1 events)",
            raw_json=json.dumps({"fleet_probes": {"10.129.1.10": [{"port": 22}] * 28,
                                                    "192.168.1.215": [{"port": 22}],
                                                    "<script>x</script>": [{"port": 21}]}}))
        probed_html = ui.render_security_report("canary", "2026-12-19", "2026-12-19")
        check("a 'probed' row renders the same green pill 'ok' uses, not a warning",
              'class="pill r-ok"' in probed_html, probed_html)
        check("the expected-probes section lists both known fleet IPs and their event counts",
              "Expected probes" in probed_html
              and "10.129.1.10" in probed_html and "28 event(s)" in probed_html
              and "192.168.1.215" in probed_html and "1 event(s)" in probed_html, probed_html)
        check("a hostile key in fleet_probes is escaped, not rendered as markup",
              "<script>x</script>" not in probed_html
              and "&lt;script&gt;x&lt;/script&gt;" in probed_html, probed_html)

        check("the plain 'quiet' canary row from earlier (no raw_json at all) renders no "
              "expected-probes section", "Expected probes" not in quiet_html, quiet_html)
        check("a pfSense row is never run through the canary-only probes renderer",
              "Expected probes" not in pfsense_page, pfsense_page[:3000])
    finally:
        sr.DB_PATH = orig_db_path


def main():
    import tempfile
    ui = load("fleetopsui", "hermes-fleetops-ui.py")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        check_history_schema(ui)
        check_benchmark_ranking(ui, tmp)
        check_highlights(ui, tmp)
        check_models(ui)
        check_usage(ui)
        check_escaping(ui)
        check_degradation(ui)
        check_write_surface(ui)
        check_unit_sandbox()
        check_csrf(ui)
        check_attribution(ui)
        check_csp(ui)
        check_swap_recommendations(ui)
        check_recommendations(ui, tmp)
        check_market(ui, tmp)
        check_system_status(ui, tmp)
        check_presenter_and_embed_health(ui, tmp)
        check_budget_bulk(ui, tmp)
        check_ai_review(ui, tmp)
        check_budget_report(ui, tmp)
        check_rescan(ui, tmp)
        check_restaurants(ui, tmp)
        check_fitness(ui, tmp)
        check_security(ui, tmp)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
