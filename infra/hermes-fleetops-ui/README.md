# hermes-fleetops-ui — recreate checklist

**Version:** 3.14.0

S21. One browser page for the human-facing surfaces this fleet already has: what each role name
resolves to under V6 (plus usage volume), benchmark results, the news digest's stored highlights,
curated benchmark-driven model-swap recommendations, Market Watch, security/integrity
recommendations written by the fleet's scanners, system status and health (plus two reliability
reports, below), and (direct operator request) a Budget tab classifying transactions against
Fidelity's own Budget Worksheet taxonomy, with Planning (fix a category), AI Review (resolve
S47d's LLM-proposed categories against a correction cache), and Report (the worksheet's own
layout, one month at a time) modes — all three filter by account, and the two with a per-row
table (Planning, AI Review) sort on every column shown. Runs on **Watch (spark)** only, over
**HTTPS**, Basic Auth required.

**<https://spark.tail1a534.ts.net:8103/>**

## Scope — read this before adding to it

Read-only reports, plus a small number of deliberately narrow write routes: the market
watchlist's add form, and the Budget tab's bulk category/label fix and whole-database re-scan.
Each is its own route in the one `do_POST` handler; the first writes to a flat local YAML file,
the rest write directly to `finance.db` through `hermes_finance_common.py`'s own shared helpers
(`set_budget_classification()`, `set_labels()`/`apply_labels_retroactively()`,
`rescan_corrections()`).

**Services are not started, stopped or restarted from here.** That stays an SSH + `systemctl`
operator action, like every other privileged action in this fleet (`tools/hermes-confirm-gate.sh`
exists for that reason). A direct operator request (2026-11-24) overrode that once, for the
Minecraft bots page specifically — removed 2026-12-05 along with the whole page as part of the
Minecraft botworld decommission. No route here does any of that today.

### Decommissioned: the model-benchmark backlog and its decide buttons

Through 2.24.0, this page's single largest feature was `/backlog` — a full read/write UI over
`hermes-model-scout`'s proposed-candidate queue, including a decide-button system (CSRF-protected,
Tailscale-attributed, importing `hermes-model-scout-gate.py`'s own transition table rather than
reimplementing it) that let an operator approve/defer/reject/un-reject a candidate from a browser
instead of a Matrix reply. All of it — the tab, its two home-card/nav entries, `SCOUT_AGENT`,
`GATE`/`load_gate()`, `ACTION_LABELS`/`RESULTS`/`results_query()`/`results_banner()`,
`apply_decision()`/`apply_decisions()`, `split_task_id()`, `published()`/`size_note()`/
`recommendation()`, `render_backlog_recommended()`/`render_backlog()`/`bulk_bar()`/
`page_backlog()` — is gone as of hermes-fleetops-ui.py 4.0.0, found and removed while auditing
this page for capabilities tied to decommissioned fleet components: `hermes-model-scout` and its
gate were archived fleet-wide back at `CLAUDE.md` 1.5.0 (2026-12-06), and the `/backlog/decide`
route had been silently, permanently disabled (`could not import the scout gate: FileNotFoundError`)
ever since, reviewing a pipeline that could never produce another candidate.

The decide-button design itself — CSRF via a per-process token plus `Sec-Fetch-Site`,
Tailscale-login attribution never used for authentication, failing closed if a gate import fails,
one form around a multi-select table since HTML forms cannot nest — is preserved in git history
(this file at 2.24.0) if a future write route over a different gated store wants the same pattern.
It is not restated here since there is no live subject left for it to describe.

RAG candidates still have their own UI (`hermes-rag-discovery-portal.py`) and are only linked from
here, never proxied.

## 1. TLS, port and bind

```
browser --TLS 8103--> tailscaled --plain--> 127.0.0.1:8104 (this service)
```

**TLS is terminated by `tailscale serve`**, with a real Let's Encrypt certificate for
`spark.tail1a534.ts.net` (verified chain, HTTP/2, `notAfter` renewed by tailscaled itself). That is
why there are no certificate files, no key permissions and no renewal timer here: the fleet already
fronts the Matrix homeserver this way, and reusing the mechanism beats a second, hand-rolled one.

```bash
sudo tailscale serve --bg --https=8103 http://127.0.0.1:8104
sudo tailscale serve status          # verify; --https=8103 off  to remove
```

**Port 443 was asked for and is not available.** tailscaled already serves `/` on 443 to the Matrix
homeserver on `localhost:6167`; taking that would break Matrix clients and federation, so it was
left alone. If the port in the URL is ever worth removing, the way to do it is a *path* on 443
(`tailscale serve --set-path /fleetops …`), which needs this service to learn a base-path prefix
because serve strips it — about ten lines, not done.

**Port 8103** was verified live with `ss -ltnp` before being chosen, which mattered: the plan had
pencilled in **8101 as "the obvious next value", and 8101 is `hermes-buzz`**. Taken on spark as of
2026-10-09 — 8080 router, 8092/8093 llama-server (loopback), 8093 RAG portal (tailnet), 8095/8097
llama-server, 8096 guard, 8100 broker, 8101 buzz, 8102 memory, 8105 minecraft-rag, 443 tailscaled.

**The service itself binds `127.0.0.1:8104` and must stay there.** If it also listened on the
tailnet there would be a plaintext way in beside the encrypted one, and Basic Auth would cross the
wire in the clear for anyone who used it. It **refuses to start on `0.0.0.0` or `::`** rather than
trusting the firewall alone — S12 established that this fleet's bind addresses are the boundary.
Verified after deploy: `http://100.96.59.79:8104/health` does not connect.

## 2. Vaultwarden item — its own, not the RAG portal's

One item per service is the convention here (`memory-token`, `buzz-token`, `email-sintra`). A
shared Basic Auth realm across two independently-reasoned-about services would mean one leaked
credential opens both. **Operator step — needs an unlocked `bw` session:**

```bash
S="$(bw unlock --raw)"
ORG="$(bw list organizations --session "$S" | jq -r '.[0].id')"
COLL="$(bw list collections --session "$S" | jq -r '.[0].id')"
PW="$(openssl rand -base64 24)"
jq -n --arg org "$ORG" --arg coll "$COLL" --arg pw "$PW" \
  '{organizationId:$org, collectionIds:[$coll], folderId:null, type:1, name:"fleetops-ui",
    favorite:false, login:{username:"fleetops", password:$pw}}' \
  | bw encode | bw create item --session "$S"
```

Verify before starting the service, since the wrapper fails closed and `set -euo pipefail` will
stop it with a vault error rather than a useful one:

```bash
./tools/vault-get-secret.sh fleetops-ui username   # -> fleetops
./tools/vault-get-secret.sh fleetops-ui password   # -> the generated password
```

## 3. Install

```bash
sudo cp infra/hermes-fleetops-ui/hermes-fleetops-ui.service /etc/systemd/system/
sudo ufw allow from 100.64.0.0/10 to any port 8103 comment 'hermes-fleetops-ui (tailnet)'
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-fleetops-ui
curl -s -u fleetops:"$PW" http://100.96.59.79:8103/ | head -5
```

The unit runs `ProtectSystem=strict`, `ProtectHome=read-only`, `PrivateTmp=true` and
`NoNewPrivileges=true`, with **two** writable paths: `ReadWritePaths=/home/pmoney/.hermes/state`
and `ReadWritePaths=/mnt/hermes-data/finance`.

That exception is not optional, and it was found by starting the service rather than by reasoning:
`usage.db` is in **WAL** mode, and a read-only SQLite connection to a WAL database still has to
take a read mark in the `-shm` sidecar, which needs write access to the directory. With the whole
tree read-only, `/models` rendered `OperationalError: unable to open database file` in its usage
section. Narrower grants were tried and genuinely do not work: systemd **rejects a single file** in
`ReadWritePaths` (exit 226/NAMESPACE), and bind-mounting the sidecars individually is impossible
because SQLite **unlinks `-shm` when the last writer closes** — the path to bind was absent
mid-test, which is exactly the flakiness that would have shipped.

Worth being precise about what the grant does and does not confer, since this page's whole premise
is that it cannot influence an approval. `/mnt/hermes-data` (`memory.db`, `vectors.db`, the RAG
store), the repo and `/etc` all stay read-only — verified by test, not assumed. **The model-scout
approval decisions this UI surfaces live in `memory.db`'s task states under `/mnt`**, so they stay
unwritable. What is in the granted directory is `model-scout-gate/state.json` (26 bytes, "a
last-seen cursor only" per the gate's own docs), the Layer-1 guard's scan log, and per-tool state
JSONs — all already writable by every other `pmoney`-owned service here, none of which is
sandboxed at all.

**Superseded, not just stale: as of 4.14.0 this page no longer reads `usage.db` at all** (see §4's
Call Volume entry below) — the "follow-up" that used to sit here, giving it its own directory and
binding only that, is moot now that there's no local read left to relocate. The `ReadWritePaths`
grant on `~/.hermes/state` itself is unaffected: `/market/monitor/add`'s own
`monitored-tickers.yaml` write still needs it, independent of usage.db ever being here.

**The second grant, found the same way — by starting the service, not by reasoning about it first.**
The Budget tab's `/budget/classify_bulk` route (direct operator request) is the first feature on this
page whose own job is to let the operator correct a stored record, not just report on one, and
`finance.db` is where that correction has to land. The first real Save attempt failed with
`sqlite3.OperationalError: attempt to write a readonly database` even though the file's own Unix
permissions already allowed `pmoney` to write it — `ProtectSystem=strict` overrides that regardless
of file mode, for every path not named in `ReadWritePaths`. Fixed by granting
`/mnt/hermes-data/finance` specifically, not all of `/mnt/hermes-data`: `memory.db`, `market.db`
and `vectors.db`/the RAG store all stay exactly as unwritable as before — every other read on this
page, including the rest of the Budget tab's own reads, still goes through the same `mode=ro` URI
`connect()` pattern as always.

## 4. What each page reads, and how it fails

Four unrelated sources back these pages, so **each section renders its own error naming its own
source** rather than one generic "report unavailable". `hermes-usage-report.py`'s 1.0.1 fix — a
missing-table crash on first run — is the concrete precedent.

| Page | Source | Note |
|---|---|---|
| `/models` | `GET {ROUTER_URL}/v1/models`, live per page load | V6's dispatcher, not V5's retired router — see below |
| `/models` (Call volume) | `GET {ROUTER_URL}/usage/rows`, live per page load, grouped here | the dispatcher's own usage log, not a local `usage.db` — see below |
| `/benchmarks` | the NAS `history.jsonl` + local fallback | same two paths the benchmark tooling writes |
| `/highlights` | `news_digest_daily` in `vectors.db` | every stored rank, not just the emailed top 20 |
| `/recommendations` | `tasks`/`turns` in `memory.db`, `id LIKE 'REC-%'` | read-only; keyed by id prefix, not an agent list — see below |
| `/recommendations` (top section) | `MODEL_SWAP_RECOMMENDATIONS`, a curated constant in the module itself | **not** read from a live store — see below |
| `/status` | `FLEET_HEALTH_PATH` (default `~/.hermes/state/fleet-health/last-report.json`), a plain JSON file | `hermes-fleet-health.py` 1.7.0 writes it every run (daily, 06:00); never fresher than that |
| `/status` (presenter health) | `agent_state` in `memory.db` read-only, `key LIKE 'pending:%'` | `hermes-presenter.py`'s own outstanding-delivery entries — see below |
| `/status` (embed backlog) | `GET {MEMORY_URL}/health`'s `embed_backlog` field | not a direct read — see below |
| `/budget` | `transactions`/`budget_classifications` in `finance.db` | live Plaid + Privacy.com sync for four institutions, plus CSV-only import; see the sync-status note on the page itself |
| `/budget` (AI Review mode) | `category_proposals`/`category_corrections` in `finance.db` | S47d's LLM categorization queue, plus the correction cache approving a row writes to — see below |
| `/budget` (both modes, labels column) | `transaction_labels`/`label_corrections` in `finance.db` | freeform metadata tags (e.g. "Dad Expenses"), independent of category/bucket/field — see below |
| `/security` | `reports` in `security-reports.db` (`HERMES_SECURITY_REPORTS_DB`, default `~/.hermes/state/security-reports.db`) | one row per (source, calendar date); 30 days kept — see below |

**`/models` reads live from the V6 dispatcher, named `ROUTER_URL` for a convention it has
outgrown.** `read_router_models()` was built against V5's `hermes-router.py`, which answered one
structured record per role (`backend_url`, `checkpoint`, `abliterated`, `on_demand`) because every
role had its own backend. V6 collapsed almost every role onto one shared backend per host, and its
`/v1/models` answers with `id`/`owned_by`/`description` instead — `description` is a plain
sentence saying what the role actually resolves to today (`"Legacy V5 role name, now an alias onto
the shared GLM-5.3-Flash backend... distinct V5 backends per role no longer exist in V6."`). Found
live while auditing this page (4.0.0): `ROUTER_URL`'s own default (`http://127.0.0.1:8080`, the
retired V5 router's address) was never overridden on this service's unit, so both this page and
Market Watch's company-summary calls had been silently failing — fixed with the same
`Environment=ROUTER_URL=...` override `hermes-presenter.service`/`hermes-status.service` already
carry, and `render_models()` rewritten for the real shape rather than parsing fields V6 no longer
sends. (The dispatcher itself moved from HomeD13 to Spark0 on 2026-12-22 — every such override now
points at `10.129.1.14:8080`, not the `10.129.1.16:8080` this was originally written against; see
`CLAUDE.md`'s entry for that date.)

**Call volume had the same dead-router problem, found later and separately (4.14.0): a direct
operator question — "does the Call Volume table reflect calls from systems like OpenCode?" — and
the honest answer was no.** `read_usage_windows()` read `usage_log` in a local `usage.db`, written
only by `hermes-router.py`, fully retired — confirmed live, frozen at `2026-12-15T21:06:38Z` across
every role, three days stale and not labeled as such. Every real V6 caller (OpenCode, PiG,
`hermes-presenter`, `hermes-status`) goes through the dispatcher on `homed13` instead, and nothing
had ever taught *it* to log a request. Fixed at the source: `dispatcher.py` 1.1.0 now calls
`hermes_usage_log.log_request()` (the same shared, already-present module `hermes-router.py` and
`hermes-usage-report.py` used) after every attempt, success or exhausted-retry failure, into its own
fresh local `usage_log` on homed13 — a new file, never merged with dgx-spark's dead one — and
exposes it over a new `GET /usage/rows?start=&end=` (the exact `fetch_range()` shape that module
already returns). The writer and this page's own reader are two different hosts with no file
between them, so a shared SQLite read was never an option — the same "small HTTP read, not a shared
file" shape `hermes-memory.py`'s own `/health` already uses for its cross-host `embed_backlog`.
`read_usage_windows()` now fetches raw rows from that endpoint via a new `fetch_usage_rows()` and
groups them in Python the way the old query's `GROUP BY` did; `USAGE_DB`/`HERMES_USAGE_DB` are
gone, not relocated. The practical effect: a reachable dispatcher means current numbers, full stop;
an unreachable one means `section()`'s existing "This section is unavailable" failure, same as every
other source on this page — never a number that looks live but isn't, which is what the bug report
actually was. `hermes-usage-report.py`'s weekly digest turned out to have the identical bug (not
currently user-visible — that timer is already disabled fleet-wide) and was fixed the same way; see
`infra/hermes-usage-report/README.md`.

**Presenter health and the embed backlog report, new in 4.0.0, found the same audit.**
`hermes-presenter.py`'s own `check_outstanding()` never records which terminal branch (done/
no-match/error/blocked/timeout) a delivered task took — only whether delivery is still pending —
so that is all this section can show: how many `pending:<task_id>` entries are on file, how many
are delivered, and for anything still outstanding, how long it has been waiting. The embed-backlog
count needed a different approach: `vec_turns` is a sqlite-vec **virtual table**, and this file's
plain stdlib `sqlite3` connection cannot see it — the same reason `read_backlog()` never could,
back when there was a `/backlog` page to read it for. Rather than add the `sqlite_vec` dependency
here, `hermes-memory.py` 1.8.0 added the one count that matters (`turns` rows older than 60s with
no matching `vec_turns` row — a failed background embed, silent since 1.7.0 moved embedding off
the request path) to its own `/health` response, which every caller already polls unauthenticated.

**AI Review's approve action, classify_bulk's own label-write helper, and the new `/budget/rescan`
route are now three write routes in this file that open their own read-write `finance.db`
connection, rather than delegating every write to a single named function in the shared module.**
Approving a row needs three things to commit together — `apply_category()`, a
`category_proposals.state` transition, and `set_category_correction()`/
`apply_correction_retroactively()` — so `/budget/review_bulk` opens
`finance_common.connect(readonly=False)` itself and calls all three inside one transaction, the
first of three deliberate exceptions `check_write_surface()` asserts by name rather than letting
slide under its older "every connect() here is readonly=True" blanket check. Rejecting only flips
the proposal's own state; it never touches `transactions.category` or the correction cache — the
operator disagreed with *that* candidate, not necessarily with "unclassified." The other two
exceptions are new in 4.4.0 (see "Freeform labels" below): `/budget/classify_bulk`'s label-only
edits open a short-lived connection of their own (that route holds no outer connection open across
its loop at all), and `/budget/rescan` opens one connection for its single whole-database sweep.
`/budget/review_bulk`'s OWN label writes deliberately do **not** open a fourth connection — they
reuse the same `conn` its category-approval logic already holds open, the exact shape this file's
own 4.3.1 self-deadlock fix (see Changelog) exists to protect: a second connection taking a write
lock while the first already holds one, on the same thread, is a guaranteed deadlock, not a race.

**Freeform labels (4.4.0, direct operator request): multi-valued, open-vocabulary metadata tags
on any transaction, independent of category/bucket/field, fed into the same pre-screening pipeline
category corrections already use.** A transaction can carry any number of labels at once (not a
single value); the vocabulary is open free-text with autocomplete (`known_labels()`: the three
`DEFAULT_LABELS` seeds — "Dad Expenses", "Gavin Expenses", "Discretionary" — union everything ever
used), not a fixed closed list. `add_labels()` (additive only, no teaching) backs ingest-time
pickup, `apply_labels_retroactively()`, and `rescan_corrections()`; `set_labels()` (full replace,
and teaches `label_corrections`) backs a human editing one row's complete label set directly on
either Planning or AI Review — both pages render a `label_N` input plus a shared `known-labels`
`<datalist>` and a hidden `orig_label_N`/`payee_N` pair per row, so the write route can tell a real
edit from an unchanged row and knows which payee to teach. A new write route, `/budget/rescan`
(this file's fourth), takes no row data at all — just CSRF and `return_to` — and calls the new
`finance_common.rescan_corrections()`, which walks every transaction in the database once and
re-applies the current category/label correction caches, **overwriting a row already marked
reviewed with a different value** if the cache now disagrees with it (the operator's own explicit
choice: broad and occasionally destructive-to-a-prior-manual-call, not conservative). Its button
lives on Planning and AI Review, not Report (read-only, never a review surface), and fires a new
unconditional `data-confirm-always` confirmation — not the existing `data-confirm` handler, which
is wired to the bulk-select checkbox count and would silently no-op a button with no `select_N`
checkboxes on its page at all, and not an inline `onclick` attribute either, which this page's
nonced-script-only CSP (§5) would silently drop.

**Account filter and a full-column sort, now on all three `/budget` screens (4.5.0, direct
operator request).** Planning already had an account column/filter (3.1.0); its sort grows from
date/payee/amount to 8 columns — the eighth, "status", is a `CASE` expression rather than a bare
column, since `reviewed`/`bucket` together (not either alone) decide the three-way
reviewed/unreviewed/needs-review pill. AI Review had neither an account filter nor any sort at all
before this — fixed at `proposed_at DESC` since 3.2.0's own build — and gains both; its filter
narrows the read-only `auto_applied` audit feed right along with the actionable queue, sharing one
picker rather than two. Report has no per-row table to put a column or a sort on (it stays, per
its own docstring, "a worksheet-shaped view... not a sortable list"), so it gets only the account
filter, which scopes every sum on the page — and the month picker's own option list — to one
account, named in a new "Filtered to account: X" note since there's no row left to show it on.
New shared `account_options_html()`/`account_label()` helpers replace Planning's own inline
account-dropdown query, carrying its "`account_id` alone is the filter key, `display_name` is only
the label" reasoning to all three screens at once instead of re-deriving it twice more.

**`/budget/rescan` now also resolves a stuck pending AI Review proposal (4.6.0, a real bug found
live).** Direct operator report: approving one transaction's category and re-scanning left a
sibling from the same payee "not re-categorized, and remain un-reviewed." Root cause, found
against the real `dgx-spark` `finance.db`: `rescan_corrections()` only ever compared the taught
correction against `transactions.category` — if that already matched (common; S47d can propose,
even auto-apply, the same payee's category more than once before a human reviews any of them),
nothing happened, even though the sibling's own `category_proposals` row was still sitting
`'proposed'` in the queue, since nothing before this ever reconciled that table against the
correction cache a re-scan re-applies. `rescan_corrections()` now also promotes a matching payee's
own pending proposal to `'approved'`, returned as a new third value, `proposals_resolved`
(`hermes_finance_common.py` 1.8.0) — a resolved proposal counts as "touched" the same as a real
category or label change, so it also gets the bucket/field pass and lands `reviewed=1`, rather
than leaving the queue entry resolved on an otherwise-still-unclassified row. The re-scan banner
names the count when it's nonzero, so a pass that only cleared stuck queue entries reads as real
work rather than the "no transactions needed … update" message.

**AI Review's "Recently auto-applied" feed is no longer read-only (4.7.0, direct operator
request: "add the ability for me to correct the classification").** Its rows now render inside
the SAME `<form>`/row-index space as the pending-proposals table above it — continuing that
table's own index (so one shared `row_count` covers both, with no name collision) rather than
restarting at 0 — each with an editable category input and a checkbox, plus a new "Apply
correction to selected" bar. That button reuses the existing `approve_selected` action with **zero
route-code changes**: `/budget/review_bulk`'s own `category_proposals` UPDATE has no `WHERE` on
the row's starting state, so `'auto_applied' -> 'approved'` runs through the identical
`apply_category()`/`set_category_correction()`/`apply_correction_retroactively()` path
`'proposed' -> 'approved'` already did for a pending row. A corrected row drops off the feed on
the next render — it no longer matches the feed's own `state = 'auto_applied'` filter, reading as
human-reviewed from then on. Deliberately no reject control here (rejecting a pending row leaves a
transaction "unclassified," which doesn't describe an already-applied one) and no label editing
(out of scope — the request named the classification specifically); Planning remains the place for
anything broader than a category fix.

**Benchmark entries hold several suites, not one.** A history row is
`{model_id, date, role_or_endpoint, suites: {<name>: {metric, value}}, notes}` — the `value` key is
the score, which is what `hermes-benchmark-compare.py` reads off the same file. A `0.0` is a real
measurement and renders as a number; a `null` is a suite that was attempted and produced nothing
and says so. Both cases are pinned by the offline test, because the first draft assumed one suite
and a `scores` blob per row and would have collapsed them.

**The "Current" table's role filter and `value/highest` column both key off `role_or_endpoint`,
not `model_id`.** Every eval tool writes that field as the fleet ROLE it is scoring a candidate
*for* — `hermes-vision-judge-eval.py` always writes `"omni"`, whether the real `omni` incumbent or
a staged replacement candidate is actually behind the endpoint being measured. Grouping by
`(role, suite, metric)` across every model's latest result is therefore exactly "every result
anyone has recorded for this role's suite": the role filter narrows to one such group, and a row's
`/highest` is the best value in that same group, even when that happens to be the row's own value.

**The model-swap section at the top of `/recommendations` is curated, not queried.** Every other
section on these pages reads a store the fleet already writes to; there is no live store yet for
"a staged candidate beat the real incumbent on a benchmark suite", so `MODEL_SWAP_RECOMMENDATIONS`
is a hand-maintained list in `hermes-fleetops-ui.py` itself, sourced from the S39 spark2
candidate-benchmark run's own outperformance findings
(`infra/model-benchmark/spark2-candidate-results.md`). The page says so plainly, in the same
sentence that tells the reader to re-verify against that doc and the live role before acting —
this fleet's role assignments are confirmed to drift from their own service descriptions. Update
the list in the same change that records a new outperformance finding in that doc.

**`/status` reads a file, not a live probe, because this service's sandbox rules that out.** The
unit is `ProtectSystem=strict` with no subprocess or SSH use anywhere in this file (enforced by
`check_write_surface`/`check_unit_sandbox`), so it cannot itself reach Spark's/Amy's/HomeD13's
compute health. `hermes-fleet-health.py` already assembles exactly that (CPU/memory/GPU/disk per
identity, plus broker/injection-guard/inter-node-comms) once daily at 06:00 and used to only email
it; 1.7.0 also persists the same JSON to `FLEET_HEALTH_PATH`, a subpath of the `ReadWritePaths`
grant this unit already has for `usage.db`'s `-shm` sidecar (§1), so no sandbox change was needed.
The page states its own snapshot's age and flags it past ~36h since the last run.

**`/security` (new, direct operator request): a read-only history viewer over the fleet's three
daily security report scripts.** `hermes-pfsense-report.py`, `hermes-canary-probe-report.py`, and
`hermes-nextdns-report.py` already emailed their own output; each now also records itself into
`tools/hermes_security_reports_common.py`'s shared sqlite store (one row per source/calendar-date,
upserted so a manual re-run overwrites rather than duplicates, pruned to 30 days on every write).
Writers call it defensively — a storage failure there is logged and swallowed, never raised, so
this optional history write can never take down the real job (the email). This page adds a subtab
per source and a real HTML5 `<input type="date">` picker, deliberately not a dropdown limited to
dates that happen to have data: picking an empty day is the point the "intelligent missing-data
message" requirement was built around, not an edge case to design past. `render_security_report()`
tells apart a future date, a date older than this feature's own 2026-12-18 launch
(`FIRST_TRACKED_DATE`), a database that doesn't exist yet at all, and a genuinely-missing/failed
run (names the real systemd unit to check, e.g. `hermes-pfsense-report.service`) — each gets its
own plain-language message, never a raw SQL error or a stack trace. Stays strictly read-only: no
new route joins the write whitelist in §1/§4 above, and `check_write_surface()`'s own route count
(still fourteen) is the proof, not an assertion added just for this feature.

**`/security` charts (direct operator follow-up, same session): a pie chart on the NextDNS
subtab, a bar chart beside it, and two 2-series trend charts on the pfSense subtab.** The NextDNS
subtab's pie chart (`render_pie_chart()`) breaks down that day's own block reasons by count,
folding anything past the top six into one "Other" wedge per the dataviz skill's categorical
palette cap; its bar chart (`render_bar_series_chart()`) plots NextDNS's own hourly
`/analytics/status;series` buckets for "when blocks occurred" — genuinely best-effort, since this
profile's own history can come back empty for a settled window that's simply too new to have
accumulated real hour-over-hour variation yet (verified live against the real API before writing
any chart code), so an empty series shows its own "not enough data yet" message rather than a
broken chart. `hermes-nextdns-report.py` (1.2.0) now captures both of these in its own
`raw_json` — previously only the security-flagged reasons were stored, which would have starved
the pie chart of the routine ads/tracker categories that make up most real volume. The pfSense
subtab's two trend charts (`render_multiseries_chart()`, blocked inbound vs. outbound and
botnet/C2 detections inbound vs. outbound) read back up to 30 days of that source's own history —
independent of whichever single date the page's own picker has selected, since a trend is the
point — via a new bulk read, `hermes_security_reports_common.list_reports()` (1.1.0); the three
new fields they need (`lan_out_blocked_total`, `botnet_inbound_count`, `botnet_outbound_count`)
come from `hermes-pfsense-report.py` (1.8.0). All three chart functions follow the dataviz skill
throughout: the documented dark-surface categorical palette as new `--series-1..6`/`--series-other`
CSS custom properties (kept separate from `--accent`, which the pre-existing single-series market
chart keeps using unchanged), a legend at 2+ series, native per-mark `<title>` hover on the pie
and bar charts, and a second, parallel crosshair+tooltip handler in `PAGE_SCRIPT`
(`data-multichart`) generalizing the existing single-series one to show every series at the
nearest date in one tooltip, rather than touching the original. Caught live during verification,
not left in: the first version of `render_multiseries_chart()`'s empty-data guard treated an
all-zero series the same as no data at all, which mislabeled pfSense's own first real day on file
(one day, genuinely zero blocked connections — good news) as "no history recorded for this chart
yet" — fixed so only a truly empty history gets that message; an all-zero series renders as a
flat line, which is itself real information.

**NextDNS's subtab now breaks out blocked domains by category, excluding the noisy ones, direct
operator request.** `hermes-nextdns-report.py` used to claim, in its own docstring, that NextDNS's
`/analytics/domains` endpoint has no filter to scope a domain list to one specific block reason --
checked against the current API docs and verified live against this profile before building on
top of that assumption: it's wrong, `/analytics/domains?reason=<id>&status=blocked` is real,
documented, and an unknown reason id just returns an empty list rather than erroring. Script
1.3.0 now calls it once per reason from that period's own reasons breakdown (already fetched, no
extra API call needed), skipping exactly the two categories named as noise (`blocklist:
nextdns-recommended` / "Ads & Trackers", `parked-domains` / "Parked Domains" -- matched by this
profile's own real reason ids, not a name-substring guess, so lookalikes like "Rotating Ad
Domains" and "Disguised Third-Party Trackers" correctly stay in the "interesting" set), and writes
the result into a new `domains_by_reason` raw_json field. This page's new
`render_nextdns_domains_by_reason()` renders one `<details>` per category -- native HTML
disclosure widgets, the same element `mc_history_section()`'s own "Show/Hide history" toggle
already uses, so "collapsed by default, expand on click, re-collapsible" is free: no new JS, no
CSP exception. `test_fleetops_ui.py` bumped to 3.16.0 (421/421, up from 414/414). Verified live
against the real profile before any UI code was written: a real (non-dry-run-skipping) run on
`dgx-spark` against a temporary copy of the script correctly excluded the two noisy categories and
returned real per-domain breakdowns for "Rotating Ad Domains" and "High-Risk TLDs" (the latter
surfacing `tweetfeed.live`/`api.tweetfeed.live` -- almost certainly this fleet's own
`hermes-botnet-intel-sync` job resolving its own OSINT feed domain over plain DNS, not an actual
intrusion, but exactly the kind of thing this feature exists to surface for a human to confirm).
Also found and flagged, not fixed (a different, pre-existing bug, out of scope for this request):
none of this profile's real reason ids are ever prefixed `security:`, so the existing "SECURITY
BLOCKS" section (`SECURITY_REASON_PREFIX` matching) has likely never fired despite real activity
in categories like High-Risk TLDs -- see `tools/hermes-nextdns-report.py`'s own 1.3.0 changelog
entry and `CLAUDE.md` for the full account.

**The NextDNS "when blocks occurred" chart is now a stacked bar by block reason, direct operator
follow-up: "update the time series graph to be a stacked bar showing why each block of sites was
blocked."** New `render_stacked_bar_chart(times, reasons)` replaces the single-series
`render_bar_series_chart()` call inside `render_nextdns_charts()` -- that generic primitive stays
as-is, still used/tested on its own, only this one call site changes. Reads the new
`reasons_series` raw_json field `hermes-nextdns-report.py` 1.4.0 now writes (replacing
`blocked_series`), via its own live-verified `/analytics/reasons;series` endpoint (confirmed live
that `/analytics/status;series` itself does NOT take a `reason` filter the way `/analytics/domains`
does -- a dedicated per-reason series endpoint is the real mechanism). Follows the dataviz skill's
own stacked-bar guidance: the top `STACKED_BAR_MAX_SERIES=6` categories by whole-period total get
fixed stack order/color (reusing `PIE_COLORS`, same slot-budget reasoning as `PIE_MAX_SLICES`, so a
category's color/position never changes bucket to bucket even though the pie chart computes its own
top-N ranking separately), the remainder folds into one "Other" series; each segment carries a 2px
`var(--bg)` stroke (the skill's "surface gap" spec for touching stacked segments) and its own
native `<title>` tooltip -- no new JS, same no-JS-needed precedent `render_pie_chart()`/
`render_bar_series_chart()` already set; a legend below carries each category's period total and
share so nothing shown on hover is hover-only. An older raw_json with only `blocked_series` (or
none at all) falls through to the same "not enough history yet" empty-state message rather than
crashing on the missing key. `test_fleetops_ui.py` bumped to 3.17.0 (427/427, up from 421/421; new
direct unit coverage for `render_stacked_bar_chart()` -- normal multi-reason stacking, the empty/
all-zero fallback, top-N+Other folding past 6 reasons, and hostile-name escaping -- plus both
existing NextDNS integration fixtures updated from `blocked_series` to `reasons_series`). Verified
live end to end on `dgx-spark`: a real (non-dry-run) run of the deployed report script produced a
real `reasons_series` (3 reasons across 7 hourly buckets), and the live `/security?report=nextdns`
page rendered 9 real stacked segments across those buckets, including two hours where a second,
smaller reason stacks on top of the dominant category with its own correct per-segment percentage.

**`/security`'s canary subtab now shows recognized-system probes instead of hiding them, direct
operator correction.** `hermes-canary-report.py` used to silently drop every honeypot event whose
source was this fleet's own recognized infrastructure (Spark/HomeD13/PMWin11 —
`get_known_infra_ips()`), the only traffic `hermes-canary-verify.py`'s daily reachability probe
ever generates, before this report or `hermes-canary-probe-report.py` ever saw it. Right for
`hermes-status.py`'s ad-hoc "Canary status" check and `hermes-logs.py`'s judgment-based review —
routine fleet-verification traffic shouldn't clutter an attacker-focused view, so neither of those
callers changed — but wrong for this script's own daily run, the only place that traffic was ever
going to be surfaced at all. `hermes-canary-report.py` (1.6.0) now partitions events into external
(unchanged `by_src`/botnet-check/LLM-brief path) and fleet (new, always deterministic-only, never
botnet-checked or LLM-summarized — known-safe by construction, not a candidate incident), reports
the latter in its own "KNOWN-SYSTEM VERIFICATION PROBES" section, and carries per-source counts
through a new `fleet_probes` JSON key. `hermes-canary-probe-report.py` (1.4.0) picks that key up
and records it into `raw_json` on every branch that has one, plus a new `"probed"` status
(`hermes_security_reports_common.py` 1.2.0) for the common daily case of zero external activity
but real recognized-system probe traffic — distinct from a true `"quiet"` day where nothing
happened at all. This page's new `render_canary_probes()` reads `fleet_probes` back out of
`raw_json` (same mechanism NextDNS/pfSense already use for their own chart data) and renders a
plain per-IP event-count list under a "Verification probes (recognized systems)" heading, called
for `source == "canary"` alongside the existing NextDNS/pfSense chart calls; `"probed"` maps to
the same green `r-ok` pill style as `"ok"` in `SECURITY_STATUS_PILL`, since known systems checking
in with zero external activity is good news, not a warning. `test_fleetops_ui.py` bumped to
3.15.0 (414/414, up from 409/409).

**2026-12-25, direct operator instruction: pfSense's own DMZ-side/NAT-hairpin address added as a
known probe source, and the section reworded to say "expected" plainly.** `192.168.1.215`
(pfSense's own DMZ-side interface — admin/fleet traffic bound for the canary's DMZ-side sensor
gets NAT-hairpinned through the router and arrives there as this address rather than the real
source, the same behavior already allow-listed elsewhere in this fleet for SSH) is now in
`hermes_canary_common.get_known_infra_ips()`'s allowlist alongside PMWin11's `10.129.1.10`
(`hermes_canary_common.py` 1.2.0) — both report as known/expected probes instead of risking a
full nmap/security-scan investigation as a candidate attacker. No change to this page's own data
path: `render_canary_probes()` still reads `fleet_probes` out of `raw_json` exactly as before,
since `hermes-canary-report.py`/`hermes-canary-probe-report.py` already partition purely off that
shared allowlist. The one real change here is the heading/note text, reworded from "Verification
probes (recognized systems)" to "Expected probes (known systems)" (`hermes-fleetops-ui.py`
4.18.1) — direct instruction to flag these events as expected rather than merely "recognized,"
without hiding them. `test_fleetops_ui.py` bumped to 3.19.1 (440/440, no new checks needed beyond
updating the existing heading-text assertions, since no behavior changed).

**Everything rendered is escaped.** Not decoration: these pages show Hugging Face repo ids and
advisory text derived from model cards — anyone can publish a repo saying anything — plus
LLM-written digest highlight lines. Responses also carry
`Content-Security-Policy: default-src 'none'` and `X-Frame-Options: DENY`.

## 5. Content-Security-Policy, and the handlers it was silently blocking

Responses carry `default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-<per response>';
form-action 'self'; base-uri 'none'; frame-ancestors 'none'`, plus `X-Frame-Options: DENY` and
`Referrer-Policy: no-referrer`.

**That policy was already there in 1.0.0 and it was quietly breaking the page.** With
`default-src 'none'` and no `script-src`, inline `onclick`/`oninput`/`onsubmit` attributes are
blocked outright — so the copy-command button and the benchmark filter box did nothing at all in a
browser, with no error anywhere a human would look. Found by reading the response headers rather
than by using the page. Attributes cannot carry a nonce (only elements can), so every handler moved
into **one** delegated `<script>` block that does carry one, and a test asserts no `on*=` attribute
ever comes back.

`form-action 'self'` is worth noting separately: it is a second, independent brake on the write
route, since even with a stolen CSRF token a form on someone else's page cannot target this origin.

## 6. Tests

`tests/test_fleetops_ui.py` — 427 offline checks (grown well past the original 231 as the Budget
tab, its AI Review mode, freeform labels + the whole-database re-scan, the account
filter/full-column sort, the auto-applied correction feature, Restaurants, Fitness, the
`/security` tab and its pie/bar/trend charts, Call Volume's dispatcher-backed rewrite, the canary
subtab's recognized-system probes, and the NextDNS subtab's per-category blocked-domain lists
were built), no network, no live store, no socket bound. The
fixtures are the real schemas read off the live stores on 2026-10-09, because the first draft got
two of them wrong from the plan's own prose. Also asserts the things that are easy to break
silently: that the NAS and local history paths still equal `hermes_benchmark_common`'s own
constants (the whole point of "exactly one history, never a second copy drifting"), that a write
through this service's connection is refused, that a missing store raises instead of being created
empty, and that no write handler exists.

```bash
python3 infra/hermes-fleetops-ui/tests/test_fleetops_ui.py
```

## 7. Known state at first deploy

`/highlights` renders an explanatory box rather than a table, because `news_digest_daily` is empty.
That is **not** a bug in this page: S27g found the digest's own unconditional `DELETE` was wiping
the day's highlights on any later run that found nothing, and its "since last run" retrieval was
post-filtering a 57-chunk window out of 97,751 and seeing zero. Both are fixed; the table fills on
the next daily run. S21e's own risk 4 predicted exactly this — "its first real page-load is also
its first live test of the schema, not a known-good read."

**`/recommendations` found a real, large, pre-existing problem on first load, not a page bug.**
`memory.db` holds 227,116 `REC-*` tasks as of 2026-10-09 — 139,853 still `pending`, going back to
2026-09-07 — the overwhelming majority `aide` findings against inherently rotating paths on
`spark`/`spark-2` (e.g. `/var/log/sysstat/sa<DD>`, sysstat's own daily-named activity log) that
were never excluded from `hermes-node-baseline-scan.py`'s aide config, the same class of gap S29
independently found and fixed for LinodeMercury's own tooling/log/apt-cache directories. A naive
`ORDER BY updated_at DESC LIMIT 400` with no state filter spends its entire cap on whichever node
is churning fastest *right now* and buries every other node's genuinely open findings — confirmed
live: that query's top 400 was 388 rows of `spark-2` history and 12 of LinodeMercury's, with
`spark`'s own currently-pending findings nowhere in the window. Fixed by filtering `state !=
'resolved'` **in SQL**, not after the cap, with a separate `COUNT(*)` so the page's "showing N of
total" is never a lie about scale, and an explicit `state=all` escape hatch to see the resolved
history anyway. **Not fixed here, and a real follow-up**: the root cause on spark/spark-2 (the
missing aide excludes) and the 139,853-row pending backlog itself — this page surfaces the
problem honestly, it does not clean it up.

## Decide availability, and the five failures of 2026-10-16 — removed, 3.0.0

This section documented `decide_unavailable()`, the model-scout backlog's own degrade-gracefully
logic for a missing `MEMORY_TOKEN`/gate import. The whole backlog tab is gone (see "Decommissioned"
above); nothing here still exists to document. Kept as a heading only so a link into this file's
git history still lands near the right place — the full account is in the pre-3.0.0 revision of
this file.

## Revision History

| Version | Date | Change |
|---|---|---|
| 3.11.0 | 2026-12-18 | **NextDNS subtab gets per-category blocked-domain lists, excluding Ads & Trackers / Parked Domains, direct operator request** (`hermes-fleetops-ui.py` 4.16.0). `hermes-nextdns-report.py`'s own docstring had wrongly claimed NextDNS's `/analytics/domains` endpoint has no per-reason filter — checked against the real API docs and verified live before building on it: `?reason=<id>&status=blocked` is real and documented. Script 1.3.0 now calls it once per non-excluded reason (matched by real reason id, not a name guess) and writes a new `domains_by_reason` raw_json field; this page's new `render_nextdns_domains_by_reason()` renders one collapsed-by-default `<details>` per category — native disclosure widgets, same element `mc_history_section()` already uses, so no new JS or CSP exception. Full account in §4's new NextDNS paragraph. `test_fleetops_ui.py` bumped to 3.16.0 (421/421, up from 414/414). Verified live against the real profile on `dgx-spark` before any UI code was written. Also found and flagged, not fixed (pre-existing, out of scope): this profile's real reason ids are never `security:`-prefixed, so the existing SECURITY BLOCKS section has likely never fired. Minor bump — new capability, nothing in this README's own scope reversed. |
| 3.13.0 | 2026-12-22 | Dispatcher relocated from HomeD13 to Spark0, direct operator instruction — this file's `ROUTER_URL` override (and `hermes-presenter.service`/`hermes-status.service`'s matching ones, part of the same fleet-wide move) now points at `10.129.1.14:8080`, not `10.129.1.16:8080`. §4's `/models` paragraph updated to note the move rather than left citing the old address as current. No code change in `hermes-fleetops-ui.py` itself — its live unit's `Environment=` line is the thing that changed; full account in `CLAUDE.md`'s entry for this date. |
| 3.14.0 | 2026-12-25 | Direct operator instruction: pfSense's own DMZ-side/NAT-hairpin address (`192.168.1.215`) added to `hermes_canary_common.get_known_infra_ips()` alongside PMWin11's `10.129.1.10`, so both are "known probes" rather than candidate attackers — not hidden, flagged as expected. `render_canary_probes()`'s heading reworded "Verification probes (recognized systems)" → "Expected probes (known systems)" (`hermes-fleetops-ui.py` 4.18.1) to say so plainly. No data-path change; full account in §4's new paragraph. `test_fleetops_ui.py` bumped to 3.19.1 (440/440). |
| 3.12.0 | 2026-12-18 | **NextDNS's "when blocks occurred" chart becomes a stacked bar by block reason, direct operator follow-up** (`hermes-fleetops-ui.py` 4.17.0 `render_stacked_bar_chart()`, `hermes-nextdns-report.py` 1.4.0 `fetch_reasons_series()`/`/analytics/reasons;series`, replacing `fetch_status_series()`/`blocked_series`). Top 6 categories by whole-period volume get fixed stack order/color (reusing `PIE_COLORS`), remainder folds into "Other"; 2px surface-color segment gaps and native per-segment tooltips per the dataviz skill's own bar-chart guidance; legend carries period totals/share. Full account in §4's new paragraph. `test_fleetops_ui.py` bumped to 3.17.0 (427/427, up from 421/421); §6's test count corrected to match. Verified live end to end on `dgx-spark`: a real (non-dry-run) report run plus a real fetch of the rendered page confirmed 9 real stacked segments across 7 hourly buckets, including two hours with a genuine second stacked segment. Minor bump — new capability, nothing in this README's own scope reversed. |
| 3.10.0 | 2026-12-18 | **`/security`'s canary subtab now shows recognized-system probes instead of silently dropping them, direct operator correction** (`hermes-fleetops-ui.py` 4.15.0). `hermes-canary-report.py` used to filter out every honeypot event from this fleet's own recognized systems (Spark/HomeD13/PMWin11) before this report or `hermes-canary-probe-report.py` ever saw it — the only traffic `hermes-canary-verify.py`'s daily reachability probe ever generates, so that probe's own results were never visible anywhere. Fixed at the source (`hermes-canary-report.py` 1.6.0, `hermes-canary-probe-report.py` 1.4.0: partitioned external-vs-fleet events, a new `fleet_probes` JSON key, a new `"probed"` status distinct from true `"quiet"`) and here: new `render_canary_probes()` plus a `"probed"` → `r-ok` pill mapping. Full account in §4's new canary-subtab paragraph. `test_fleetops_ui.py` bumped to 3.15.0 (414/414, up from 409/409). Minor bump — a bug fix (probes now visible) plus a new status value, nothing in this README's own scope reversed. |
| 3.9.0 | 2026-12-18 | **Call Volume fix, direct operator question: "does the Call Volume table reflect calls from systems like OpenCode?"** It did not — `read_usage_windows()` read a local `usage.db` written only by the fully-retired V5 `hermes-router.py`, frozen since 2026-12-15 (confirmed live). Fixed at the source: the V6 dispatcher (`infra/hermes-dispatcher/dispatcher.py` 1.1.0) now logs every call and exposes it over a new `GET /usage/rows`; `read_usage_windows()` fetches and groups those rows instead of opening `USAGE_DB` (now removed, along with `HERMES_USAGE_DB`). Full account in §4's new Call Volume paragraph. `hermes-usage-report.py`'s weekly digest had the identical bug, fixed the same way (not user-visible — that timer is already disabled). `test_fleetops_ui.py` bumped to 3.14.0, new `check_usage()` (409/409, up from 402/402). Minor bump — a bug fix (the table now reflects real traffic) plus removal of dead local-DB code, nothing in this README's own scope reversed. |
| 3.8.0 | 2026-12-18 | **Charts on two of `/security`'s three subtabs, direct operator follow-up, same session** (`hermes-fleetops-ui.py` 4.13.0). NextDNS gets a block-reasons pie chart and a when-blocks-occurred bar chart (best-effort, from NextDNS's own `/analytics/status;series`); pfSense gets two 2-series day-over-day trend charts (blocked inbound/outbound, botnet/C2 detections inbound/outbound) spanning its whole retained history. New `render_pie_chart()`/`render_bar_series_chart()`/`render_multiseries_chart()`, the dataviz skill's documented categorical palette as new `--series-1..6`/`--series-other` CSS vars, and a second crosshair+tooltip JS handler (`data-multichart`) generalized for multiple series, built alongside the existing single-series one rather than changing it. `hermes-nextdns-report.py` (1.2.0) now captures every block reason (not just security-flagged ones) plus hourly blocked-query buckets; `hermes-pfsense-report.py` (1.8.0) surfaces three new top-level fields its own trend chart needs; `hermes_security_reports_common.py` (1.1.0) gains `list_reports()`, a one-query bulk read. Full account in §4's new "`/security` charts" paragraph. Caught live, fixed before being reported as done: the trend chart's first empty-data guard mislabeled an all-zero day (real data — nothing blocked) as "no history recorded," same as a genuinely empty history; fixed so only an actually-empty history gets that message. `test_fleetops_ui.py` bumped to 3.13.0 (402/402, up from 385/385). Verified live end-to-end on `dgx-spark` after both the feature and the fix: ran the real NextDNS and pfSense report scripts, confirmed the pie/bar charts render against real reason/series data (including NextDNS's own series endpoint correctly falling back to its "not enough data yet" message for this still-new profile), and confirmed the pfSense trend charts draw real lines once the all-zero-guard fix was redeployed. Minor bump — new capability on an already-built tab, nothing in this README's own scope reversed. |
| 3.7.0 | 2026-12-18 | **New major tab, `/security`, direct operator request** (`hermes-fleetops-ui.py` 4.12.0). Surfaces the fleet's three daily security report scripts (`hermes-pfsense-report.py`, `hermes-canary-probe-report.py`, `hermes-nextdns-report.py`) as subtabs, read-only, backed by a new shared store (`tools/hermes_security_reports_common.py` 1.0.0) each of those three scripts now writes into alongside their existing email (1.7.0/1.2.0/1.1.0 respectively). 30 days of history, a real date picker rather than a dates-with-data-only dropdown, and `render_security_report()` distinguishing a future date, a pre-launch date, a missing database, and a genuinely-missing/failed run — each with its own plain-language message instead of a raw error. Full account in §4's new `/security` paragraph. `test_fleetops_ui.py` bumped to 3.12.0 (385/385, up from 364/364). Minor bump — new capability, nothing in this README's own scope reversed. |
| 3.6.0 | 2026-12-12 | **AI Review's "Recently auto-applied" feed can now correct a category, not just show it, direct operator request** (`hermes-fleetops-ui.py` 4.7.0). Its rows now render inside the same `<form>`/row-index space as the pending-proposals table above it, each with an editable category input and a checkbox, plus a new "Apply correction to selected" bar reusing the existing `approve_selected` action — zero route-code changes, since that action's `category_proposals` UPDATE has no `WHERE` on the row's starting state, so `'auto_applied' -> 'approved'` runs the identical path `'proposed' -> 'approved'` already did. A corrected row drops off the feed afterward (no longer matches its own `state = 'auto_applied'` filter). Deliberately no reject control and no label editing on these rows — out of scope for what was asked. Full account in §4's new "AI Review's 'Recently auto-applied' feed is no longer read-only" paragraph. `test_fleetops_ui.py` bumped to 3.7.0 (304/304, up from 301/301). Minor bump — new capability on an already-built feed, nothing in this README's own scope reversed. |
| 3.5.0 | 2026-12-12 | **`/budget/rescan` now also resolves a stuck pending AI Review proposal, fixing a real bug found live** (`hermes_finance_common.py` 1.8.0, `hermes-fleetops-ui.py` 4.6.0). Direct operator report: approving one transaction's category and re-scanning left a sibling from the same payee "not re-categorized, and remain un-reviewed." Root cause, found against the real `dgx-spark` `finance.db`: `rescan_corrections()` only ever compared the correction against `transactions.category`; when that already matched, nothing happened, even though the sibling's own `category_proposals` row was still `'proposed'` in the queue — nothing before this ever reconciled that table against the correction cache. `rescan_corrections()` now also promotes a matching payee's pending proposal to `'approved'`, returned as a new third value, `proposals_resolved`, which also counts as "touched" for the bucket/field/reviewed pass. Full account in §4's new "`/budget/rescan` now also resolves a stuck pending AI Review proposal" paragraph. §6's test count corrected to 301 (was stuck at 299). `test_hermes_finance_common.py` bumped to 1.8.0, `test_fleetops_ui.py` to 3.6.0. Minor bump — a bug fix, nothing in this README's own scope reversed. |
| 3.4.0 | 2026-12-12 | **Account filter and a full-column sort across all three `/budget` screens, direct operator request** (`hermes-fleetops-ui.py` 4.5.0). AI Review gains an account filter (narrowing its read-only `auto_applied` audit feed alongside the actionable queue) and its first sort of any kind; Planning's sort grows from 3 columns to 8; Report's account filter scopes its own worksheet sums rather than hiding rows. New shared `account_options_html()`/`account_label()` helpers replace Planning's own inline account-dropdown query. Full account in §4's new "Account filter and a full-column sort" paragraph. Also fixed, found stale while in this exact area: §1's opening paragraph never mentioned AI Review mode at all (added at 3.2.0, never backfilled here), and §6's test count was stuck at 280 since 3.3.0 despite growing to 299. `test_fleetops_ui.py` bumped to 3.5.0 (new `check_budget_report()`; `check_budget_bulk()`/`check_ai_review()` extended with a second seeded account each). Minor bump — new capability plus stale-doc fixes, nothing in this README's own scope reversed. |
| 3.3.0 | 2026-12-11 | **Freeform metadata labels on transactions, plus a whole-database re-scan button, direct operator request** (`hermes-fleetops-ui.py` 4.4.0, `hermes_finance_common.py` 1.7.0). Full account in §4's new "Freeform labels" paragraph and the updated §4 opening paragraph (now three deliberate `finance_common.connect(readonly=False)` exceptions, not one — the third, classify_bulk's own label-write helper, predates this row but was never previously documented here either). §4's routes table, §6's test count (280, up from 260), and §2's scope paragraph all updated to match. Also folds in `hermes-fleetops-ui.py` 4.3.1's self-deadlock fix (2026-12-11, `/budget/review_bulk`'s approve action), which shipped without its own README row — referenced directly in the new label-writes paragraph since this feature's own review_bulk label writes had to deliberately avoid reintroducing that exact bug. Minor bump — new capability, nothing in this README's own scope reversed. |
| 3.2.0 | 2026-12-10 | **New third `/budget` mode, "AI Review," direct operator request ("Dedicated section, and the correction cache.") closing the open item 3.1.0 left behind.** `hermes-fleetops-ui.py` 4.3.0 adds `render_ai_review()`/`category_known_values()` and a new write route, `/budget/review_bulk`, following the same indexed-row bulk-form pattern 3.1.0's own Planning rewrite established: a select checkbox per pending `category_proposals` row, its category input pre-filled with the LLM's own candidate and free to edit, then "Approve selected"/"Reject selected" for the whole selection in one POST. A read-only, most-recent-50 feed of already-`auto_applied` rows sits below it. Approving writes through the new correction cache (`category_corrections` table, `hermes_finance_common.py` 1.6.0) — the one deliberate exception to this file's "every write delegates to a shared-module function, never SQL embedded here" rule is this route's own `category_proposals.state` transition, bracketed inside the one `finance_common.connect(readonly=False)` this file now opens (documented in §4 below, asserted by name in `check_write_surface()` rather than left to slip past its older blanket check). `test_fleetops_ui.py` bumped to 3.3.0 (new `check_ai_review()`; the write-surface checks' route/connection-count expectations updated for three routes and one real write connection; 260 checks total, up from 245). §4's table and §6's stale test count (231, unmaintained since 3.0.0) both corrected while in this exact area. Minor bump — a new mode added to an already-built tab, nothing in this README's own scope reversed. |
| 3.1.1 | 2026-12-10 | Bug fix, found in this service's own real production logs right after 3.1.0/4.2.0 restarted: the operator's prior use of the old single-row route had already stacked its redirect into `GET /budget?saved=1&saved=1&...` (13 copies by the fourth save); 4.2.0's new bulk form inherited the identical bug. `hermes-fleetops-ui.py` 4.2.1 strips any `saved` param from the current page's own URL before embedding it as the next save's `return_to`. `test_fleetops_ui.py` 3.2.1 (new regression check, 245/245). |
| 3.1.0 | 2026-12-10 | **Four concrete `/budget` Planning review-workflow gaps, direct operator request, fixed in `hermes-fleetops-ui.py` 4.2.0.** The account column (and its pre-existing filter dropdown) now shows each account's human-readable `display_name`, not the raw opaque `account_id` Plaid/Privacy actually use — falls back to the raw id only when no `accounts` row exists. The one-form-per-row classify UI is replaced by a single bulk form over the whole table: an indexed select checkbox per row feeds "Mark selected reviewed" (bulk-approves as shown), and every row's own editable bucket/field/reviewed feeds "Save changes" (writes only the rows that actually changed, in one POST). New write route `/budget/classify_bulk` replaces `/budget/classify` outright — same "editing bucket/field always implies reviewed" rule as before, just applied per row. Also corrected the `/budget` sync-status note, found stale while touching this exact page: it still said "not a live sync... still not started" long after `FINANCE_TRACKER_DESIGN.md`'s S47a-d actually landed. `test_fleetops_ui.py` bumped to 3.2.0 (new `check_budget_bulk()`, 243/243 checks). Minor bump — a feature revision and a doc correction, nothing in this README's own scope reversed. |
| 3.0.1 | 2026-12-09 | Found while chasing a false "Fleet status: Critical": `hermes-fleet-health.py` 1.9.0 retired its own vestigial "Sintra" identity in favor of "Spark" (see that file's own changelog). Reworded this file's one current-tense "Sintra's/Amy's/HomeD13's" mention, hermes-fleetops-ui.py's two cosmetic "Sintra/Amy/HomeD13" strings (4.0.1), and the test fixture's identity label (test_fleetops_ui.py 3.0.1) to match. |
| 3.0.0 | 2026-12-08 | **Major — full audit against the V6 architecture, direct operator request ("do all" on seven proposed options).** `/backlog` and every supporting function (`read_backlog()`, `decide_unavailable()`, `apply_decision()`, `render_backlog()`, `bulk_bar()`, and the rest — see "Decommissioned" above) are gone: `hermes-model-scout`/its gate were archived fleet-wide at `CLAUDE.md` 1.5.0 (2026-12-06), and the `/backlog/decide` route had been silently, permanently broken since then (`could not import the scout gate: FileNotFoundError`, confirmed in this service's own startup log). `ROUTER_URL`'s stale default, still pointed at the retired V5 `hermes-router.py`'s dead address, is fixed with a live `ROUTER_URL` override onto the V6 dispatcher (`10.129.1.16:8080`), added to the unit file. `/models` is redesigned for V6's actually-returned schema (`id`/`owned_by`/`description`, confirmed live via `curl`) — V5's `backend_url`/`checkpoint`/`abliterated`/`on_demand` fields no longer exist; `host_of()` is gone with them. Two new `/status` sections, both read-only: **Matrix presenter health**, reading `hermes-memory`'s `agent_state` table directly for `hermes-presenter.py`'s own `pending:<task_id>` records (how many are delivered, and for anything still outstanding, how long it has been waiting — `check_outstanding()` never records which terminal branch a delivered task took, so this cannot break the backlog down further than that); and **Memory embedding backlog**, reading a new `embed_backlog` field off `hermes-memory.py`'s own `/health` (bumped to 1.8.0) rather than querying `vec_turns` directly — it is a sqlite-vec virtual table this file's plain stdlib `sqlite3` connection cannot see, the same constraint `read_backlog()` ran into before the backlog it served was removed. Also added a `MEMORY_URL` override to the unit file: its own default (`127.0.0.1:8102`) only works for a process on `hermes-memory.service`'s own host told to use the loopback alias, and this service binds the real LAN address instead, same as `hermes-presenter.service`/`hermes-status.service` already account for — this file's existing `MEMORY_DB` sqlite read never went over HTTP, so nothing had ever caught this before the new `/health` call needed to. `/budget` gets a one-line sync-status note: CSV import only, no live Privacy.com/Plaid/Schwab sync yet (gated on S47a). All stale "hermes-router.py"/"the router" text throughout reworded to "the V6 dispatcher". Test suite also had three pre-existing, already-known-broken Minecraft-bots checks removed (referencing module attributes a 2026-12-05 decommission had already deleted, blocking the whole suite from completing) — unrelated to this audit's own scope, fixed because it was blocking verification of everything else in this change. hermes-fleetops-ui.py bumped to 4.0.0 (major: removes a whole tab and its write route). 231 offline checks (down from 494: the backlog tests and the three dead Minecraft checks are both gone, `check_models()` rewritten for the new schema, and one new `check_presenter_and_embed_health()` added). |
| 2.24.0 | 2026-12-05 | Botworld decommission: removed the whole "Minecraft bots" tab (`/minecraft`) and both its write routes (Stop/Start/Restart, "Show last 500") — hermes-fleetops-ui.py 2.30.0. Scope section's write-route count and the two large paragraphs describing the override story are removed/corrected; the "read vs write surface" table's three `/minecraft` rows are gone. The Firmament bot-sandbox instance and its bot fleet were stopped, archived, and the sandbox server itself deleted. |
| 2.23.0 | 2026-11-28 | Links to the new Firmament observability stack (hermes-fleetops-ui.py 2.29.0, `FIRMAMENT_OBSERVABILITY_PLAN.md`): a new "Observability (Grafana)" home card, plus a one-line pointer on `/status` and `/minecraft` to the same live Grafana instance on HomeD13, same house rule as `RAG_PORTAL_URL` — linked plainly, its own auth realm, never iframed or proxied. New `GRAFANA_URL` env var, default the tailnet address. No new read path, no sandbox or unit change — plain links, not a fetch. 494 offline checks, unchanged (nothing new to assert for a static link). |
| 2.22.0 | 2026-11-24 | **Show/hide toggle for the "last 500" fetch (hermes-fleetops-ui.py 2.28.0), direct operator request found live right after 2.21.0 shipped.** Once a fetch lands, the table now renders inside a nested, open `<details class="hist-toggle">` whose `<summary>` reads "Hide history" while open and "Show last 500" while closed — two spans swapped by a `[open]` CSS selector, no new JS. "Hide history" needs no server round trip: it only has to stop showing rows beyond the default `MC_ACTIONS_SHOWN` ones already rendered above it. Before this, a successful fetch rendered unconditionally with no way back to the condensed view short of a full reload, which read as "the button does nothing" — confirmed live it wasn't: the fetch and the async request/response split were both already working, the only real gap was this toggle. 3 new offline checks (494 total). |
| 2.21.0 | 2026-11-24 | **New: a "Show last 500" button per bot on the Minecraft tab's action-history section (hermes-fleetops-ui.py 2.27.0), direct operator request** — the default table keeps showing exactly the `MC_ACTIONS_SHOWN` (20) rows it always has; the button fetches more than the one-minute snapshot keeps. Same split as 2.20.0's Stop/Start/Restart, for a read instead of a mutation: this file's sixth write route, `/minecraft/history`, only ever validates the bot name and appends a pending record to the new `MC_HISTORY_PATH` (same directory, same existing `ReadWritePaths` grant); the real `journalctl` call is a new, separate, unsandboxed process, `hermes-minecraft-bots-history.py` (`infra/hermes-minecraft-bots-history/`), on its own 15-second timer, re-validating against its own freshly-discovered roster. `history-requests.json` is a dict keyed by bot name rather than `control-requests.json`'s append-and-trim list — a stale fetched list has no value once a newer click exists, so a new request replaces the old record instead of piling up beside it. `mc_actions_table()` now takes a plain actions list rather than a bot dict, so the same renderer serves both the default table and the fetched one. 14 new offline checks (491 total): `check_write_surface()` now expects six routes, and new `check_minecraft_history()` covers validation, the replace-not-append shape, the rendered form/section, a completed or failed fetch, and the page's own result banner alongside the control one. |
| 2.20.0 | 2026-11-24 | **New: per-bot Stop/Start/Restart on the Minecraft tab (hermes-fleetops-ui.py 2.26.0), overriding this file's own prior "no service control from here" rule, on direct operator request given explicitly as a choice between three options** (build the real thing / read-only command display / route through `hermes-confirm-gate.sh`) — the operator chose to build it. This file's own sandbox did not widen: the fifth write route, `/minecraft/control`, still only ever validates and appends a pending request (`MC_CONTROL_PATH`, already inside the existing state-directory `ReadWritePaths` grant); the real `systemctl` call is a brand-new, separate, unsandboxed process, `hermes-minecraft-bots-control.py` (`infra/hermes-minecraft-bots-control/`), on its own 15-second timer, which re-validates against its own freshly-discovered roster rather than trusting this process's write. Each button carries its own confirmation dialog via a new `data-confirm-one` PAGE_SCRIPT branch (the existing `data-confirm` handler is wired to the bulk-decide checkbox count and would silently no-op a single-button form). 19 new offline checks (477 total): `check_write_surface()` now expects five routes and asserts this file still imports no subprocess, and new `check_minecraft_control()` covers validation, attribution, the rendered form/status cell, the request file's bound, and the page's own result banner. |
| 2.17.0 | 2026-11-08 | New `/selfrepair` tab (S48, `FLEET_SELFREPAIR_DESIGN.md` §4.8, part of that design's Phase 2). Read-only (state, domain, path, problem, dualcoder round count, a collapsible diff preview, any opened PR, any daily-review recommendation) plus a third write route, `/selfrepair/decide`, following this file's own house rule (§"Why this imports the gate instead of reimplementing it" above): the transition table and task/turn writers come from `hermes-self-repair-promote-gate.py` (bumped to 1.1.0 for a new `TRANSITIONS`/`write_turn()` pair built for this), imported through a fail-closed `load_selfrepair_gate()`, mirroring `load_gate()` exactly. No ownership check on this route — unlike model-scout's tasks, self-repair tasks carry no single stable owner agent, so `read_selfrepair_tasks()` selects by `agent LIKE 'selfrepair%'` instead. Also fixes a real latent gap found while wiring this up: `hermes-self-repair-promote-gate.py`'s own `set_task_state()` never returned anything, so no caller could tell a successful write from a failed one except by reading the log line — now returns `True`/`False` like the scout gate's own `set_task_state()` already does. Also corrects this file's own stale "Scope" line, which still said "plus **one** write route" after the market watchlist's add form had already made it two (2.12.0) — now states all three. 43 new offline checks (423 total). |
| 1.0.0 | 2026-10-09 | Initial version — S21a-e built and verified live on spark: port 8103 chosen against a live `ss -ltnp` after 8101 turned out to be `hermes-buzz`, the backlog source corrected from the plan's `GET /tasks` to a read-only sqlite read, benchmark `suites`/`value` schema corrected from the plan's assumed `scores` blob, and all five pages fetched returning HTTP 200 with zero section errors. 64 offline checks. |
| 1.1.0 | 2026-10-09 | Service enabled on spark with its `fleetops-ui` vault item; all five pages verified against the real credential on the tailnet address. Records the one sandbox exception the first real start forced — `usage.db` is WAL, so a read-only connection still needs write access for its `-shm` read mark — and why the two narrower grants are not available (systemd rejects a single file in `ReadWritePaths`; SQLite unlinks `-shm` when the last writer closes, so the sidecars cannot be bind-mounted). States what the grant does not confer: the approvals live in `memory.db` under `/mnt`, which stays read-only. |
| 2.0.0 | 2026-10-09 | **Major — reverses this file's own "no decide buttons" position, on the operator's decision that the Matrix channel is only *perceived* to be more secure, and adds TLS.** The backlog now has approve/defer/reject/un-reject buttons that write the same transition through the same code as the Matrix reply, by importing `hermes-model-scout-gate.py` rather than restating its state machine — failing closed if that import fails. Records the three non-perceptual things that were handled instead of argued about: CSRF (a browser replays Basic Auth cross-origin; Matrix has no equivalent), TLS via `tailscale serve` with a real Let's Encrypt cert, and attribution — `Tailscale-User-Login` now names a person in the audit record, closing the one genuine edge the Matrix route had, while never being used for authentication. States plainly that the service now holds write credentials it did not before. Port 443 was asked for and refused: tailscaled serves the Matrix homeserver there. |
| 2.1.0 | 2026-10-09 | Multi-select on the backlog, on operator request: checkboxes, a bulk bar above and below, select all/none and a live count — a rendering convenience only, since every selected task still goes through the same per-task guard and a row with no legal transition gets no checkbox. Outcomes return as a count per clause, carried in the URL as codes and integers so nothing from a URL is rendered as text. **Also fixes a defect the CSP had been hiding since 1.0.0**: `default-src 'none'` with no `script-src` blocks inline event handlers, so the copy-command button and the benchmark filter never worked in a browser; all handlers moved into one nonced, delegated script block, with `form-action 'self'` added as a second brake on the write route. 167 offline checks. |
| 2.2.0 | 2026-10-09 | Backlog shows **how old each candidate is** — publish date plus a relative age, flagged under a week, from the `created_at` the scout now carries (it used to fetch HF's `createdAt`, filter on it and drop it, so all 51 live candidates had no date). The `fit` cell also states how the size was established (`gguf-metadata` vs `safetensors`), since it reads as a measurement either way. |
| 2.3.0 | 2026-10-09 | **New `/recommendations` page (S21h)**, direct request: surface every `REC-<node>-<date>-<seq>` security/integrity finding written to hermes-memory by `hermes-node-baseline-scan.py` (spark/spark-2/HomeD13, S17) and `hermes-linodemercury-watch.py` (LinodeMercury, S29) — keyed by the `REC-` id prefix rather than an agent allowlist, so a future producer needs no code change here. Read-only; no new write route. **Found a real, large pre-existing problem on first load**: 227,116 `REC-*` rows, 139,853 still pending since 2026-09-07, overwhelmingly `aide` noise against unexcluded rotating paths (`/var/log/sysstat/sa<DD>`) on spark/spark-2 — the same class of gap S29 independently found for LinodeMercury's own directories. A naive capped query buried every node but whichever was churning fastest *right now*; fixed by filtering `state != 'resolved'` in SQL by default (not after the cap), with a separate true-total `COUNT(*)` so "showing N of total" is never misleading, and an explicit `state=all` option to see resolved history anyway. 201 offline checks (19 new). |
| 2.4.0 | 2026-10-16 | Decide availability is now checked at render time and the buttons are hidden with a reason when `MEMORY_TOKEN` or the gate module is missing — after the service ran five days with an empty token from a post-reboot vault failure, rendering buttons that could not work. A 401 on the task lookup no longer reports as `writefail`: `unauthorized`, `readfail` and `notoken` are distinct and each states that nothing was written. Every decide outcome now logs, and the route logs the action and candidates it was asked to apply — the old 401 branch returned bare, leaving only a `303` in the journal. 226 offline checks. |
| 2.5.0 | 2026-10-25 | Direct operator request: `/recommendations` now leads with a "Recommended model swaps" section, ahead of the existing `REC-<node>` security findings, surfacing the S39 spark2 candidate-benchmark run's own outperformance findings (`infra/model-benchmark/spark2-candidate-results.md`) — GLM-4.7-Flash vs. the retired-but-still-resident `coder2`, Hermes-4.3-36B vs. `super` on log-analysis, Nemotron-3.5-Bolt-74B vs. `omni` on vision-judging, and Nemotron-3-Nano-Omni-30B vs. `muse` on persona/override-resistance. `MODEL_SWAP_RECOMMENDATIONS` is a curated constant, not a queried store — there is no live store yet for "a candidate beat an incumbent" the way there is for every other section here, and the page says so plainly, pointing back at the source doc and warning that role assignments on this fleet are confirmed to drift from their own service descriptions. 240 offline checks (14 new). |
| 2.6.0 | 2026-10-25 | New `/market` page (S38i), direct operator request ("add a formatted report to the Fleetops-ui"), fulfilling `MARKET_WATCH_DESIGN.md` §9's deferred "browsable report history" now that S38a-h's real data exists to browse. A date-picked, filterable daily-report table re-sorted into the fixed `REPORT_SECTION_ORDER` (not the table's own alphabetical `item_type` order), read via `hermes_market_common.read_report_items()` — the same function the daily email, Matrix notice and a `market report` gate reply already render from, so this page can never show different numbers for the same day. Plus a read-only "Pending tag candidate proposals" section over S38h's `tag_proposals` table, framed the same "deciding stays a Matrix reply, not a button here" way `/recommendations` already frames its own findings. No new write route. 19 new offline checks (259 total). *(Backfilled into this changelog; the commit itself is `e30746a`.)* |
| 2.7.0 | 2026-10-25 | Direct operator request: `/benchmarks`' "Current" table gets a role filter, a high-to-low score sort, and the value column now shows `value/highest` whenever a higher score for the exact same role/suite/metric has been recorded by any `model_id`. Grouped by `(role_or_endpoint, suite, metric)` rather than suite/metric alone — every eval tool writes `role_or_endpoint` as the fleet ROLE it is scoring a candidate *for*, regardless of which `model_id` is actually behind the endpoint (`hermes-vision-judge-eval.py` always writes `"omni"`), so this is exactly "every result anyone has recorded for this role's suite", computed off the same latest-per-model snapshot the table already builds. `fmt_value()` gained an optional `best` parameter (default `None`, so `render_history_all()`'s own per-run summary and the pre-existing single-argument offline tests are unaffected); `page_benchmarks()` now takes `query` like every other page here. 11 new offline checks. |
| 2.8.0 | 2026-10-25 | Direct operator request to enhance `/market`'s "detail" column: every ticker-level line (movers, 30-day trend, the two AI-watch sections) names the registered company in parens right after its ticker (`"MSFT (Microsoft) rose..."`), via a FleetOps-UI-only cosmetic splice (`with_company_name()`) that never touches the stored `report_items.text` the email/Matrix/gate paths also render from. Sector/tag-trend rows are excluded by an item-type allowlist, not just the splice's own guard. The daily report's single flat table (one row per item, a repeated "section" column) is now one table per section, each under its own divider/title, with "#" (rank) leading each section's own columns. The row-count cap now counts across all sections combined. 19 new offline checks. |
| 2.9.0 | 2026-10-25 | Direct operator request: `/backlog` now leads with a "Recommended for benchmarking" section — every `approved` candidate, plus any still-`proposed` one whose own stored facts clear `hermes_benchmark_common.is_promising()`'s deterministic bar (new in `bc` 1.4.0), never the advisory narrative. `hermes-model-scout.py` 1.4.0 stamps that verdict onto every new candidate's turn at proposal time, so the list grows on its own with each daily run; `recommendation()` falls back to the live heuristic only for a candidate proposed before that field existed, so the two can never disagree. The main table also gets an inline "★ recommended" badge on a qualifying `proposed` row. 13 new offline checks (292 total). |
| 2.10.0 | 2026-10-25 | *(Backfilled into this changelog; the commit itself is `23bda8e`.)* Market Watch S38j: a "Graph" button on every ticker-level `/market` row (movers, 30-day trend, the two AI-watch sections — sector/tag-trend rows get none, since there is no stored per-sector time series) opens `/market/history?ticker=...&days=N` in a new tab. Checked first whether `prices` retains enough history — no pruning exists anywhere, and Yahoo's chart endpoint confirmed 10 years of daily history is available — so the backfill goal was raised from the original ~1.6-year catch-up to 5 years on direct operator instruction. `render_history_chart()` is a server-rendered inline SVG with a hover crosshair/tooltip; a duration `<select>` (1M/3M/6M/1Y/5Y/All) drives it, and `decimate()` keeps it responsive regardless of how much history grows. Caught a real bug along the way: the `ticker` query param, reflected into `section()`'s heading argument (unlike `shell()`'s own title, not auto-escaped), was the first user-controlled value ever passed there — a hostile ticker escaped everywhere else on the page still broke out via the heading, fixed with `esc()` around that one heading. |
| 2.10.1 | 2026-10-25 | *(Backfilled into this changelog; the commit itself is `a24e3d6`.)* Bug fix, found live while deferring the bulk of a mostly-not-recommended backlog (891 proposed, only 7 recommended after `bc` 1.5.0's tightened bar): a bulk decide POST selecting most of a 400-row page comfortably exceeds `do_POST`'s old 8192-byte body cap, and the old code redirected on that without ever reading the body. On this service's persistent HTTP/1.1 connections those unread bytes then sat in the socket, and the next request read off the same connection picked them up as its own request line — surfacing as a spurious `501 "Unsupported method"` whose message was literally the rejected decide's own form-encoded body. Fixed two ways: the cap is now `MAX_DECIDE_BODY` (256 KiB, real headroom over a full-page bulk select, not guessed at), and the reject-without-reading path now sets `self.close_connection = True` so an oversized/invalid body can never desync a reused connection again. |
| 2.11.0 | 2026-10-25 | *(Backfilled into this changelog; the commit itself is `3b1532a`.)* Market Watch S38k: a "Company" button alongside Graph on every ticker-level `/market` row, opening `/market/company?ticker=...` — a short AI-generated company profile via a new `summarize_company()`, the same call shape `hermes-market-sync.py`'s own advisory `dispatch` call already uses (plain stdlib POST, loopback-only). Ticker/name/sector/industry are Wikipedia-scraped and already untrusted elsewhere in this codebase, sanitized and `<DATA>`-wrapped the same way. Deliberately no caching — regenerated fresh on every page load, the same policy `/models` already states for its own router call. Evaluated against CLAUDE.md's benchmark-evaluation rule: same shape/role as the already-evaluated narrative-commentary/tag-scout paths, no new benchmark scenario needed (recorded in `MARKET_WATCH_DESIGN.md` §14). |
| 2.12.0 | 2026-10-25 | *(Backfilled into this changelog; the commit itself is `3b1532a`.)* Market Watch S38l: a "Monitored stocks" section on `/market`, a personal watchlist above the daily report, with an "Add" form (ticker existence checked against the real `instruments` table before anything is written). Seeded with HPE. Storage is a new flat file (`~/.hermes/state/monitored-tickers.yaml`), not a new SQLite table, so the "every SQLite access goes through the single `ro_sqlite()` helper" invariant stays untouched. Found live, on the first real deploy attempt: this service's own `ProtectSystem=strict`/`ProtectHome=read-only` sandboxing makes the entire repo unwritable no matter what the code does — `~/.hermes/state` is the one directory the service's own `ReadWritePaths` already grants. The real architecture change: this file now has a **second** write route, `/market/monitor/add` alongside `/backlog/decide`, both inside the one `do_POST` handler — a deliberate, documented relaxation of "serves only `/backlog/decide`" rather than a silent one. |
| 2.13.0 | 2026-10-26 | *(Backfilled into this changelog; the commit itself is `dd01646`.)* Market Watch S38m: a current share-price column on every ticker-level row — the daily report's own ticker-level sections and the "Monitored stocks" table alike — via the single most recent trading date's `adj_close`, bulk-read once per page render. A sector/tag-trend row never gets this column, since its "group" names a cross-sectional average, not one ticker with one price. Missing price data renders as "—", never a crash or a fabricated 0.00. |
| 2.14.0 | 2026-10-26 | Direct operator request: the benchmark backlog table now defaults to hiding `rejected` candidates, matching `hermes-model-scout.py`'s own `--backlog` CLI convention ("every non-rejected, non-done entry") that this page's table had never followed. A new state filter — a GET-submitted `<select>`, the same pattern `/recommendations`' own state filter already established — shows them again on request: "(open — excludes rejected)" by default, "(every state, including rejected)", or any one state alone. `read_backlog()` now filters in SQL rather than in Python, for the same reason `read_recommendations()` already does: `rejected` is terminal and only grows, so a flat `ORDER BY updated_at DESC LIMIT 400` with no filter would eventually let old rejections crowd out the open proposed/deferred candidates the page exists to surface. The summary pills show true per-state counts across the whole table, not just the loaded/filtered page, so "how many are rejected" stays visible even while the table itself hides them. 15 new offline checks (353 total). |
| 2.15.0 | 2026-10-27 | New `/status` page (S45), direct operator request: Sintra/Amy/HomeD13 compute health (CPU, memory, GPU, disk), plus broker, injection-guard, and inter-node-comms status. This service's sandbox rules out reaching that data live — no subprocess or SSH anywhere in this file — so it reads `hermes-fleet-health.py` 1.7.0's new daily JSON snapshot (`FLEET_HEALTH_PATH`, a subpath of the `ReadWritePaths` grant already held for `usage.db`'s sidecar) instead of probing anything itself. Same per-identity/broker/guard/comms data that script's own daily email already carries; the page states its snapshot's own age and flags it once it's more than ~36h stale. No sandbox or unit changes on either service. 16 new offline checks (377 total). |
| 2.16.0 | 2026-10-27 | S46: `/backlog` gets an "auto-deferred" badge, next to the existing "★ recommended" one, on a `deferred` row whose turn carries `auto_deferred: true` — `hermes-model-scout.py` 1.5.0's new `find_similar_known()` check defaulting a confident near-duplicate candidate straight to `deferred` instead of `proposed`. Titled with the reason and the matched model, so a human can never mistake a scout-made call for a prior human decision — both rendered as an identical plain pill before this change. No read-path change; `read_backlog()`'s existing turn-payload read already carries whatever fields scout.py stamps. 3 new offline checks (380 total). |
| 2.18.0 | 2026-11-11 | New `/minecraft` tab, direct operator request: which Minecraft bots are running, each one's current goal and latest log lines, and its last 20 actions with success or failure. Same reasoning as `/status` — the bots run on spark and spark-2 and this sandbox can reach neither — so it reads a snapshot the new `hermes-minecraft-bots-status.py` writes every minute, under the existing `ReadWritePaths` grant. No write route, no sandbox or unit change. 25 new offline checks (444 total). |
| 2.19.0 | 2026-11-23 | **New `/budget` tab (hermes-fleetops-ui.py 2.23.0–2.25.0, direct operator request), covering several code versions this README fell behind on.** Fidelity Budget Worksheet classification on top of `FINANCE_TRACKER_DESIGN.md` §6a's `finance.db`: **Planning** mode filters/sorts transactions and fixes a category inline, with dependent bucket/field dropdowns (the field column only ever suggests its own bucket's values, re-scoping live via a small `change`-driven script when the bucket input changes) sourced live from `budget_classifications` itself, so a brand-new bucket or field typed and saved becomes a suggested value from then on with no code change. **Report** mode emulates the real worksheet's own layout for one month at a time. The real architecture change: this file's **fourth** write route, `/budget/classify` — the first shaped as one form per row rather than a bulk checkbox-select, and the first whose write lands directly in `finance.db` rather than through hermes-memory's HTTP API or a flat YAML file. Found live, the same way the Market Watch `ReadWritePaths` exception was: the first real Save failed with `sqlite3.OperationalError: attempt to write a readonly database`, since `ProtectSystem=strict` keeps `/mnt/hermes-data` read-only regardless of the file's own Unix permissions — fixed by a second, narrowly-scoped grant, `ReadWritePaths=/mnt/hermes-data/finance`, leaving `memory.db`/`market.db`/`vectors.db` exactly as unwritable as before. `check_write_surface()`/`check_unit_sandbox()` extended to assert both the four-route whitelist and the two-grant shape structurally, not left to accident — 4 new checks there (458 total; the jump from 444 at 2.18.0 to 454 before this entry is undocumented test-suite growth this README fell behind on, not part of this change). |
