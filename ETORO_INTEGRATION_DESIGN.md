# eToro Integration — Target Design

**Version:** 1.0.0

**Status:** Planned, not executed. Direct operator request, 2026-12-13. `IMPLEMENTATION_PLAN.md`'s **S51**
is the stage that tracks building this and points back here for the full spec — the same split S23/S38/
S39/S40/S47/S49/S50 use for their own design docs.

**Purpose:** integrate with eToro's public API for three operator-stated goals — (a) pull the operator's own
eToro portfolio/trade data into the Finance Tracker (`FINANCE_TRACKER_DESIGN.md`) for reporting alongside
the bank/brokerage accounts already tracked there, (b) a trade-automation capability, explicitly scoped to
**propose** a trade and require a human to **approve** it before anything reaches eToro, and (c) read eToro
market/price data. Placement is a new module inside the existing Finance Tracker infrastructure
(`finance.db`, `hermes_finance_common.py`, `hermes-fleetops-ui.py`) — direct operator choice — not a
standalone tool or a separate database.

**Status legend**, same convention as `FINANCE_TRACKER_DESIGN.md`/`firmament-fleet-target-architecture.md`:
- `[DECIDED]` — operator made an explicit choice, or a fact is confirmed against the vendor's own current
  documentation
- `[PROPOSED]` — design recommendation, not yet ratified
- `[UNKNOWN]` — needs discovery/confirmation before building
- `[RISK]` — flagged concern requiring validation or an operator decision

---

## 1. The ask, restated precisely

Direct operator request, 2026-12-13: integrate with eToro's online services. Scoped through three follow-up
questions, each answered directly rather than guessed:

1. **Goal: "potentially all three"** — portfolio/trade data into the Finance Tracker, an automated-trading
   capability, and market/price data.
2. **Placement: a new module in the Finance Tracker**, reusing its existing schema conventions, Vaultwarden
   secrets pattern, and `hermes-fleetops-ui.py` bulk-review-page pattern, rather than a standalone script.
3. **Trading autonomy: "propose, human approves."** Not read-only-only, not fully automated — a trade
   candidate is computed and queued, and a real order is only ever placed after an explicit human approval
   step, the same state-machine shape `FINANCE_TRACKER_DESIGN.md` §6b's `category_proposals` already proved
   for an unrelated domain (LLM categorization verdicts).
4. **Environment: Demo first.** Every endpoint is built and verified against eToro's Demo API (fake money,
   identical endpoint shapes) before a Real-environment API key is ever generated or used. Real-environment
   order execution is named explicitly as a later, separately-gated decision (§9), not assumed as this
   design's own endpoint.

---

## 2. Vendor/access research — eToro public API `[DECIDED]`, live and real, but young and still changing

Checked against eToro's own current API portal (`api-portal.etoro.com`) directly, not a third-party wrapper
or this model's own training-time assumption that eToro has no public API (true for most of its history,
no longer true as of 2026) — the same live-verification bar `FINANCE_TRACKER_DESIGN.md` §2/§2a/§2b hold
every vendor section to.

**Authentication — static API keys, not OAuth.** Every request carries three headers: `x-request-id` (a
UUID), `x-api-key` (identifies the registered app), and `x-user-key` (identifies the eToro account). No
token rotation, no refresh flow — unlike Plaid's `access_token` or Schwab's ~7-day-lived refresh token
(`FINANCE_TRACKER_DESIGN.md` §2a/§2b), an eToro key is durable until the operator revokes or regenerates it
by hand in Settings → Trading → API Key Management. This is simpler to operate than either of those two
vendors, but it also means a leaked key has no automatic expiry working in this fleet's favor — see §6's
safety model.

**Key creation requires a verified eToro account**, and each key is minted with two independent axes that
matter directly to this design's own safety split (§6): **Environment** (`Demo` or `Real` — one key per
environment, never both) and **Permission** (`Read` or `Write`). An optional IP whitelist and expiration
date can be set per key.

**`[UNKNOWN]`, the first real gate, same role §2's Intuit question plays for the Finance Tracker: whether
the operator's eToro account is already verified.** Not guessable from here — key creation is blocked
("If the API key isn't showing in your settings, please finish the verification process") until it is.
Named as S51a's first concrete step (§8) rather than assumed clear.

**Endpoint coverage, relevant to all three of the operator's stated goals:**
- **Portfolio/balances** (goal a): `GET /api/v1/balances`, `GET /api/v1/trading/info/aggregate-portfolio`
  (and a filtered `POST` variant), `GET /api/v1/me`.
- **Trading** (goal b): `POST /api/v3/trading/execution/orders` (async), `DELETE
  /api/v3/trading/execution/orders/{orderId}`, `PATCH /api/v2/trading/positions/{positionId}` (stop-loss/
  take-profit edits), `POST /api/v2/trading/info/costs`. A full **Demo** mirror exists for every trading
  endpoint (e.g. `/api/v3/trading/execution/demo`), which is what makes building and testing goal (b)
  possible before any Real-environment key exists at all.
- **Market data** (goal c): `GET /api/v2/market-data/instruments`, `GET /api/v2/market-data/rates`, `GET
  /api/v2/market-data/instruments/search`, `GET /api/v1/data/instruments/{instrumentId}/candles`, plus
  `GET /api/v1/price-alerts`.
- Also present, not needed for this design's MVP: watchlists, copy-trading (`/api/v2/trading/copy`), social
  feed/posts, sub-accounts.

**`[DECIDED]`, a real mitigating factor for this design's whole risk posture: withdrawals are not reachable
through this API at all.** eToro's own changelog records the crypto-withdrawal endpoints
(`/api/v1/money/withdraw/crypto`) being removed on 2026-07-22, with the explicit statement "withdrawals are
not currently available through the public API." A compromised key — Read or Write, Demo or Real — cannot
be used to move money out of the account; the worst case is unwanted trading activity inside the account,
not fund theft. This is a materially better starting position than most of `FINANCE_TRACKER_DESIGN.md`'s
own vendor integrations, none of which could make the same guarantee about their own API surface.

**Rate limits, per user key, 1-minute rolling window, 429 on excess:** 60/min for most reads (market data,
portfolio, watchlist reads); 20/min for writes to watchlists/social and user trade-info lookups; trading
order/eligibility calls scale with the account's eToro Club tier (Bronze 20/min up to Diamond 200/min,
identical limits for Real and Demo). No published API pricing or fee was found for the API itself.

**`[RISK]`, the second-most important finding after the withdrawal guarantee above: this API is young and
its own changelog shows real churn within weeks, not months.** Within roughly two months of entries
(September–October 2026) the changelog shows endpoints both added and **withdrawn**: the original v1 order
endpoints were removed in favor of v2/v3, social-feed and "agent-portfolio" endpoints were added and then
pulled, and cash-account endpoints were pulled back in June. **Practical consequence for this design:** pin
the exact endpoint versions named above, and re-check `api-portal.etoro.com/changelog.md` before starting
each build phase below rather than trusting this section's own endpoint list to still be exactly current —
the same "verify from raw output, don't trust a stale snapshot" discipline
`LESSONS_LEARNED.md` §6 already states and this project's own `CLAUDE.md` 1.5.0/1.9.0/1.20.0 entries have
each independently re-learned the hard way on other vendors/services.

---

## 3. Scope for the MVP `[PROPOSED]`

**Phase 1 — read-only.** Portfolio/balance sync and on-demand market-data/price-alert reads, against the
**Demo** environment, using a **Read**-permission key only. Satisfies goals (a) and (c) with the lowest
possible risk — no order-placement code exists yet in this phase at all, not merely disabled by a flag.

**Phase 2 — trade proposals, still Demo-only.** A rule-based (not LLM-driven — see §7's benchmark-evaluation
call) proposal engine computes candidate trades from the synced portfolio/market data and queues them; a
human approves or rejects through the Finance Tracker's `/etoro` tab (§5) before anything is sent to eToro.
Execution against an approved proposal still only ever targets the **Demo** environment, now using a
separate **Write**-permission Demo key (§6's key-separation principle). This is as far as this design goes
on its own authority.

**Real-environment order execution is explicitly out of this design's current scope — named here, not
silently assumed as a later phase of the same build.** Promoting from Demo to Real is a materially higher-
stakes decision (real money, a Write-permission Real key) that needs its own explicit, separate operator
go-ahead once Phase 2 has run against Demo long enough to be trusted — the same "a decision this
significant gets asked, not inferred" posture `FINANCE_TRACKER_DESIGN.md` §2b gives Schwab's own
Real-account-only testing constraint, applied here in the opposite direction (Demo access is cheap and
safe; Real access is the thing that needs asking for). §9 names this as an explicit open item rather than
a build stage.

---

## 4. Storage `[PROPOSED]`

New tables in the existing `finance.db` (`hermes_finance_common.py`'s `SCHEMA`), reusing that module's
`accounts` table for the eToro account itself (`source='etoro'`) the same way Plaid/Schwab/Privacy.com
sources already share it, rather than standing up a second database:

```
etoro_api_keys(account_id, environment, permission, vault_ref, created_at,
               UNIQUE(account_id, environment, permission))
               -- environment: 'demo' | 'real'
               -- permission: 'read' | 'write' -- a key is minted with exactly one; Phase 1/2 never
               -- create or reference a 'real' row at all (§3)
               -- vault_ref: the Vaultwarden item name holding that key's x-api-key/x-user-key pair

etoro_positions(account_id, environment, position_id, instrument_id, instrument_name, direction,
                units, open_rate, current_rate, pnl, pnl_pct, opened_at, is_open, synced_at,
                PRIMARY KEY (account_id, environment, position_id))
                -- current-state snapshot per position, overwritten on each sync -- the same
                -- "current status, not an append-only ledger" character `accounts` already has,
                -- not `transactions`'. A closed position flips is_open rather than being deleted,
                -- so a closed trade stays visible on the next sync instead of silently vanishing.

etoro_trade_proposals(proposal_id, account_id, environment, instrument_id, instrument_name, action,
                       units_or_amount, rationale, source, state, proposed_at, decided_at,
                       order_id, PRIMARY KEY (proposal_id))
                       -- action: 'open_long' | 'open_short' | 'close' | 'modify_stop_loss' |
                       --         'modify_take_profit'
                       -- source: 'rule:<name>' -- what generated it; no 'llm:*' value exists in
                       -- this design (§7) -- naming the column this way rather than omitting it
                       -- leaves room for a future, separately-evaluated LLM source without a
                       -- schema change, the same forward-compatible-but-unbuilt shape
                       -- category_proposals' own 'state' column already models.
                       -- state: 'proposed' | 'approved' | 'rejected' | 'executed' | 'execution_failed'
                       -- order_id: eToro's own returned order id once executed, else NULL
```

Price/market-data reads (goal c) are deliberately **not** persisted into a new historical table in this
MVP — they are on-demand lookups through the `/etoro` tab or a Matrix gate command (§5), read live from
eToro's own API each time. `MARKET_WATCH_DESIGN.md` already owns this fleet's general equity/index
price-history tracking (`market.db`); duplicating a second price-history store for eToro's own instrument
catalog (CFDs, crypto, and other eToro-specific instruments Market Watch's own public-market sources don't
cover) is named here as a real future option, not built — the same "further report types are a data change
later, not a rebuild" framing `FINANCE_TRACKER_DESIGN.md` §9 already gives its own report list.

**`[RISK]`, same sensitivity tier `FINANCE_TRACKER_DESIGN.md` §7 already names for `finance.db` as a
whole**: real position sizes, real (if Demo-fake) P&L, and a Write-permission key's existence are all
sensitive. Nothing here changes that file's existing "local only, never in the git tree" posture — these
tables live in the same already-excluded `finance.db`, no new `.gitignore` entry needed.

---

## 5. The propose → approve → execute flow, and its UI/Matrix surface `[PROPOSED]`

**A fourth `/etoro` tab-set on `hermes-fleetops-ui.py`**, alongside the existing `/budget` tab's
Planning/Report/AI Review modes, reusing that page's own established patterns rather than inventing new
ones:

- **Portfolio** (read-only): `etoro_positions`, rendered the same read-only-table shape `/budget`'s Report
  mode already uses, filterable by account/environment.
- **Proposals** (Phase 2): `etoro_trade_proposals` rows in `state='proposed'`, shown as the exact same
  bulk-editable-form pattern `/budget`'s AI Review mode already established for `category_proposals` — a
  select checkbox per row, the proposed action/size pre-filled and editable, **Approve selected** or
  **Reject selected** in one POST. Approving a row is the only code path in this entire design that is
  ever allowed to call eToro's order-execution endpoint — there is no other caller.
- A read-only **recent executions** feed (approved → executed, or execution_failed with the real error
  text) below it, the same audit-visibility role `/budget`'s own "Recently auto-applied" feed plays for
  S47d's categorization pipeline.

**Matrix gate commands**, same dedicated-grammar pattern as `FINANCE_TRACKER_DESIGN.md` §10's
`finance *` commands (never free text routed through a model):

| Command | Behavior |
|---|---|
| `etoro portfolio` | Current Demo positions and balance. |
| `etoro proposals` | List proposals awaiting a decision. |
| `etoro approve <proposal_id>` | Approve and execute (Demo only, per §3). |
| `etoro reject <proposal_id>` | Reject, permanently until `override`. |
| `etoro price <instrument>` | On-demand market-data lookup (goal c), no persistence. |

---

## 6. Safety model `[DECIDED]`

1. **Read and Write keys are always separate eToro API keys, never one key used for both.** The routine
   portfolio/market-data sync (§3 Phase 1) only ever uses a Read-permission key; the order-execution step
   (§5's Approve action) only ever uses a Write-permission key, and only once a proposal's `state` has
   actually transitioned to `approved`. This mirrors eToro's own key-permission model directly rather than
   layering an app-side permission check on top of a single over-privileged key.
2. **Demo and Real are separate keys, separate `environment` rows, and this design never creates or uses a
   Real-environment key.** Promoting to Real is explicitly out of scope (§3, §9) — a separate, later
   decision, not a flag this code ships already able to flip.
3. **No code path to order execution exists until Phase 2 is actually built**, not "exists but disabled" —
   the safest version of a kill switch is the one where the switch doesn't exist yet.
4. **Withdrawals are categorically unreachable through this API** (§2) — a leaked or misused key's blast
   radius is confined to trading activity inside the account, never fund exfiltration.
5. **Rate limits are respected, with backoff on `429`**, per the real per-tier limits §2 found, rather than
   assumed generous.
6. **IP whitelisting**, available as an optional field at key-creation time, is a `[PROPOSED]` hardening
   step once the fleet's own stable egress IP for whichever node calls eToro is known — recommended, not
   yet required, since the account-verification gate (§2) must clear first.
7. **API-instability awareness**: before building each phase below, re-check `api-portal.etoro.com/
   changelog.md` for the specific endpoints that phase depends on, given §2's own finding that endpoints
   have been added and withdrawn within weeks.

---

## 7. Benchmark evaluation (`CLAUDE.md` versioning/benchmark-evaluation rule)

Evaluated against `FLEET_BENCHMARK_DESIGN.md` §4's gap structure, call recorded rather than skipped, same
discipline `FINANCE_TRACKER_DESIGN.md` §15 and every S47 build-status row already hold to.

**Call: not needed for Phase 1 or Phase 2 as scoped here.** Phase 1 is a plain data sync (portfolio/balance
pull, on-demand market-data read) — no model call anywhere. Phase 2's proposal engine is explicitly
rule-based (§3), the same "deterministic computation, no model in the numbers path" discipline
`FINANCE_TRACKER_DESIGN.md` §9 holds its own report computations to — nothing here touches
`hermes-router.py`/a dispatcher chat-completions role.

**Forward note, not a current finding**: if a later phase adds an LLM-elaborated trade rationale or
signal-generation step (the same kind of fallback `FINANCE_TRACKER_DESIGN.md` §6/S47d added for
transaction categorization), that addition would need this same evaluation repeated at that time — and,
given §6b's own real incident (a wrong auto-applied category) and this domain's real-money stakes, it
should almost certainly land as a propose-only input to §5's existing human-approval gate, never a second
path to auto-execution. Not built, not scheduled — named so a future reader doesn't assume it was
considered and silently dropped.

---

## 8. Secrets `[PROPOSED]`

New Vaultwarden items, resolved through the existing `vault-get-secret.sh` convention — no new secrets
mechanism, same reuse `FINANCE_TRACKER_DESIGN.md` §12 already establishes for every other vendor here:

- `etoro-api-demo-read` — `username` field holds the app's `x-api-key`, `password` field holds the
  account's Demo, Read-permission `x-user-key`. Created by the operator once account verification (§2)
  clears and a Demo Read key is minted in eToro's own Settings.
- `etoro-api-demo-write` — same two-field shape, Demo environment, **Write** permission. Created only when
  Phase 2 actually begins, not up front with the Read key — minimizing how long a Write-capable credential
  exists unused.
- No `etoro-api-real-*` item of either permission is created by this design. Creating one is itself the
  concrete first action of whatever future decision promotes this to Real (§3/§9), not a step this design
  performs on the operator's behalf.

---

## 9. Explicitly out of scope, risks, and open questions

1. **`[UNKNOWN]`, blocking (§2) — whether the operator's eToro account is already verified.** Nothing past
   S51a can be built against real data (even Demo) until this is confirmed, since key creation itself is
   gated on it.
2. **Real-environment order execution is out of scope for this design as written** (§3/§6/§8) — a
   separate, later, explicitly-requested decision, not an implicit next phase of Demo work.
3. **Copy-trading (`/api/v2/trading/copy`) is out of scope.** Named here because it exists in the API
   surface §2 found, not because it was asked for.
4. **Watchlists, social feed/posts, and sub-accounts are out of scope** — present in the API, not part of
   any of the three stated goals.
5. **`[RISK]` (§2/§6) — this API is young and has shown real churn (endpoints added and withdrawn within
   weeks).** Re-verify against the live changelog before each build phase rather than trusting this
   document's own endpoint list indefinitely.
6. **Historical eToro-specific price tracking (beyond on-demand lookups) is out of scope** (§4) — a future
   data/compute addition, not a rebuild, if ever wanted; `MARKET_WATCH_DESIGN.md` is the fleet's existing
   home for general price-history tracking and is the first place to extend rather than duplicate.
7. **No OAuth, no key rotation** (§2) — unlike Plaid/Schwab, there is no refresh flow to build or monitor
   for staleness; the operational burden instead is entirely on key-permission discipline (§6) and manual
   revocation if a key is ever suspected compromised.

---

## 10. Build sequence

- **S51a** — Vendor/access confirmation: verify the operator's eToro account status (§2's blocking
  `[UNKNOWN]`), then create the Demo, Read-permission API key and its `etoro-api-demo-read` Vaultwarden
  item (§8). Gates every other sub-stage, the same role S38a/S47a play for their own designs.
- **S51b** — Schema (§4) added to `hermes_finance_common.py`; `tools/hermes-etoro-sync.py` (new) — Demo
  portfolio/balance pull (`/api/v1/balances`, `/api/v1/trading/info/aggregate-portfolio`) into
  `etoro_positions`, plus an on-demand market-data/price-alert read path for goal (c). Phase 1 (§3).
- **S51c** — `/etoro` Portfolio tab on `hermes-fleetops-ui.py` (§5), read-only.
- **S51d** — `etoro_trade_proposals` rule engine (§3/§7 Phase 2) + the Proposals tab's approve/reject bulk
  form (§5) + the `etoro-api-demo-write` key (§8) + the actual Demo order-execution call, wired only to the
  Approve action.
- **S51e** — Matrix gate commands (§5's table).
- **S51f** — Offline tests + live verification against the real Demo environment, mirroring S47g/S38f.
- Real-environment promotion is deliberately **not** a lettered sub-stage here (§3/§9) — it is named as an
  open decision, to be scoped as its own follow-on once S51a-f are done and trusted.

---

## Build status

| Stage | Status | Date | Notes |
|---|---|---|---|
| S51a | not started | 2026-12-13 | Next concrete step: confirm the operator's eToro account verification status, then mint the Demo Read key. |
| S51b | not started | 2026-12-13 | Gated on S51a. |
| S51c | not started | 2026-12-13 | Gated on S51b. |
| S51d | not started | 2026-12-13 | Gated on S51c. |
| S51e | not started | 2026-12-13 | Gated on S51d. |
| S51f | not started | 2026-12-13 | Gated on S51a-e. |

---

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial design. Direct operator request to integrate with eToro's online services, scoped via three follow-up questions to: all three of portfolio-data/trading/market-data, placed as a new module inside the existing Finance Tracker, trading autonomy set to "propose, human approves," and Demo environment first. Vendor research done before writing the spec down, same discipline `FINANCE_TRACKER_DESIGN.md` §2 applies: eToro's public API is confirmed real and live (launched 2026, `api-portal.etoro.com`), static API-key auth (no OAuth), a full Demo mirror of every trading endpoint, and a confirmed API-level block on withdrawals — a real, structural mitigating factor for this design's whole risk posture. Real-environment order execution named explicitly as out of scope, a separate future decision, not an implicit later phase. `IMPLEMENTATION_PLAN.md`'s new **S51** points back here. |
