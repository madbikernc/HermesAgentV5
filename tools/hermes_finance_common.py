#!/usr/bin/env python3
# Version: 1.9.0
#
# 1.9.0 (2026-12-12) — direct operator report: real payees often embed a transaction- or
# date-specific code (a settlement date baked into a debit-card string, a long transaction
# reference, a store number) that made the SAME real merchant produce a DIFFERENT exact payee_raw
# on every transaction, defeating every correction-matching layer below. Confirmed live:
# "...PSYCHIATRIC & PSYCHOLOGI919-479-1600 NC04142501048019700043 (Cash)" and "...NC03042501048019
# 700043 (Cash)" are the same real provider a few days apart. normalize_payee() now also collapses
# every run of 2+ consecutive digits to a single space (_DIGIT_RUN_RE) before whitespace cleanup --
# a single digit survives untouched ("7-Eleven" stays "7-eleven"); payee_raw itself is never
# touched, this is a matching-key-only change. find_reviewed_match()/find_category_correction()/
# find_label_correction()/rescan_corrections() all recompute normalize_payee() fresh per call, so
# they inherit the fix with no code change of their own. apply_correction_retroactively() and
# apply_labels_retroactively() previously did their exact-match check in SQL
# (LOWER(TRIM(t.payee_raw)) = ?), which can't express regex-based digit-collapsing -- both now pull
# their existing, unrelated SQL-filtered candidate set and do the final normalize_payee() equality
# check in Python instead, keeping their "exact match only, no substring fallback" conservatism
# at the new, better-canonicalized layer. Migration note: payee_norm as already stored in
# category_corrections/label_corrections was computed by the OLD normalize_payee() at teach-time --
# an existing row's key isn't retroactively rewritten by this change; the one live row this applied
# to was fixed directly (see FINANCE_TRACKER_DESIGN.md's own §6g).
#
# 1.8.0 (2026-12-12) — fixed a real bug found live (direct operator report): rescan_corrections()
# never reconciled category_proposals against the correction cache it was re-applying, so a
# sibling payee's own still-'proposed' AI Review entry kept sitting in the queue after a re-scan,
# unreviewed, even when its transaction's stored category already matched the just-taught
# correction (S47d can propose, and even auto-apply, the same payee's category more than once
# before a human ever reviews one of them, so this wasn't rare). rescan_corrections() now also
# promotes a matching payee's own pending ('proposed') category_proposals row to 'approved',
# counted in a new third return value (categories_changed, labels_changed, proposals_resolved) a
# resolved proposal counts as "touched" the same as an actual category/label change, so it also
# gets classify_budget()'s bucket/field pass and lands reviewed=1, instead of leaving the queue
# entry resolved but the row itself still unclassified. Full root-cause narrative (the live query
# chain that found it) in FINANCE_TRACKER_DESIGN.md's own §6d update.
#
# 1.7.0 (2026-12-11) — direct operator request: freeform metadata labels ("Dad Expenses",
# "Gavin Expenses", "Discretionary", or any other value typed in) reviewable on any transaction-
# review page, feeding the same pre-screening/correction-cache mechanism category corrections
# already use, plus a manual "re-scan" sweep. Unlike bucket/field/category, a transaction can
# carry any number of labels at once (direct operator choice), so this is a membership table
# (transaction_labels) plus a (payee_norm, label) correction cache (label_corrections), not a
# column. New: DEFAULT_LABELS, known_labels(), get_labels_for_transactions(),
# find_label_correction() (mirrors find_category_correction()'s exact-then-longest-substring
# precedence, extended to return every label tied to the winning payee rather than one winner),
# add_labels() (additive-only, no teaching -- ingest/retroactive/rescan's shape),
# set_labels() (full-replace-plus-teach -- a human editing one row's complete label set, mirrors
# apply_category()+set_category_correction() together), apply_labels_retroactively() (mirrors
# apply_correction_retroactively()'s exact never-reviewed/never-proposed scope), and
# rescan_corrections() (direct operator choice: unlike every other correction path here, this one
# CAN overwrite an already-reviewed row, since the whole point of a manual re-scan is letting a
# newer correction win over an older decision; marks every row it touches classified_by 'rescan').
#
# 1.6.1 (2026-12-11) — fixed a self-deadlock in set_category_correction(): it opened its own
# write connection unconditionally, but its one real caller (hermes-fleetops-ui.py's
# /budget/review_bulk approve_selected loop) calls it from inside an already-open, uncommitted
# write transaction on a separate connection. The second connection's write blocked waiting for
# the first connection's lock, held by the same thread now blocked inside the call -- a guaranteed
# "database is locked" after the full busy_timeout, every single bulk approval with at least one
# row, not an intermittent contention issue. Now takes the caller's connection like every sibling
# write helper here (apply_category(), apply_correction_retroactively()) instead of opening its
# own; the caller's existing conn.commit() at the end of its loop covers it.
#
# 1.6.0 (2026-12-10) — direct operator request ("Dedicated section, and the correction cache."),
# after being asked to choose between a dedicated AI Review section vs. folding review into the
# existing Planning tab, and a correction-cache vs. fine-tuning feedback loop: added the correction
# cache itself. New `category_corrections` table (payee_norm PRIMARY KEY), plus
# find_category_correction() (exact-then-longest-substring lookup, mirrors find_reviewed_match()'s
# own precedence over the bucket/field layer), classify_category() (composes the correction cache
# ahead of categorize_transaction()'s static rules, mirrors classify_budget()'s shape),
# set_category_correction() (the one write path, upserts a human's AI-Review decision), and
# apply_correction_retroactively() (bulk-fixes every other never-proposed transaction sharing the
# exact same normalized payee, for free, the same value find_reviewed_match() already gives the
# bucket/field layer). apply_category() moved here verbatim from tools/hermes-finance-sync.py,
# where it originated (S47d) -- hermes-fleetops-ui.py's new AI Review approve/override action is a
# second FILE needing it, not just a second call site in the same one, which is what actually
# earns a shared-module move rather than a speculative one. Checked real table sizes
# (transactions: 5,603 rows; category_proposals: 225) before trusting apply_correction_retroactively()'s
# NOT EXISTS correlated subquery -- this project's own CLAUDE.md 1.19.0 entry records an identical
# pattern pegging a live service's CPU for 3m44s against a 2-million-row table elsewhere in the
# fleet; finance.db is ~4 orders of magnitude smaller, so no special-case optimization is needed
# here. Benchmark-evaluation call: not needed -- no new model call, this is pure SQL acting on
# category_proposals rows an earlier LLM call already produced, same reasoning already recorded for
# the Budget bulk-edit UI work.
#
# 1.5.1 (2026-12-10) — live-verified category_pool() against the real backlog, same day as 1.5.0:
# a real sample run (tools/hermes-finance-sync.py's own 1.2.1 changelog) showed the LLM
# categorizer guessing a confident but fabricated consumer category ('Groceries') for a real
# `PWP*Privacy...` bank-authorization line -- generic ledger text that never carries a real
# merchant name, correlate_privacy()'s own domain to resolve (via Privacy's clearer merchant
# descriptor) or correctly leave as a named anomaly, never the categorizer's to guess at. 319 real
# rows matched this pattern live, confirming real exposure, not a hypothetical. Fixed by excluding
# `payee_raw LIKE '%PRIVACY%'` rows from the pool outright, the same scoping pattern
# correlate_privacy() already uses for its own candidates.
#
# 1.5.0 (2026-12-10) — S47d starts: the LLM categorization fallback (§6), same shape as
# MARKET_WATCH_DESIGN.md S38h's own tag-scout, read from the real current code (tools/
# hermes-market-sync.py) rather than re-derived from the design doc alone. New `category_proposals`
# table -- one real deviation from §7's own sketch, deliberate and documented: that sketch gave it
# `UNIQUE(txn_id)` alone, but every other table here keys on (source, txn_id), the same composite
# identity this schema already uses everywhere else; adopted that instead, with the matching
# FOREIGN KEY. sanitize_llm_input() copied verbatim from hermes_market_common.py's own copy (itself
# copied from hermes_rag_common.py for the same reason: avoiding that module's RAG-venv-only
# sqlite_vec import dependency) rather than re-implemented -- same text, same behavior, same
# "every real LLM-call site in this fleet runs even trivial-looking input through this first" rule.
# category_pool() mirrors tag_scout_pool()'s own dedup shape: every (source, txn_id) with category
# IS NULL and no row yet in category_proposals (any state) -- recording every verdict, including a
# low-confidence/"other" one, is what keeps the pool shrinking run over run instead of re-asking
# the same transaction forever.
#
# 1.4.0 (2026-12-10) — S47c starts for real: tools/hermes-finance-sync.py's Privacy.com half has
# no per-item cursor the way Plaid's plaid_items table gives it (§7's own schema sketch already
# named this gap -- `sync_state`, `[PROPOSED]`). Built now: `sync_state(source, account_id,
# last_synced_date)`, get_sync_watermark()/set_sync_watermark() -- Privacy.com's own pull has no
# natural per-institution key the way a Plaid Item does, so it uses the sentinel account_id
# 'privacy-com-api' (the same string as its own Vaultwarden item name) to mean "the whole account's
# last successful pull," rather than inventing a second identifier for a single credential.
#
# 1.3.0 (2026-12-10) — S47b's Plaid ingest half continues, now that all four institutions are
# actually linked live: new tools/hermes-finance-sync.py needs to know which items are linked and
# to advance each one's sync progress. get_plaid_items() reads every plaid_items row (read-only --
# the access_token itself stays in Vaultwarden, never returned here); update_plaid_sync_state()
# advances an item's transactions_cursor and stamps last_synced_at, mirroring
# set_budget_classification()'s "one function holds the non-read-only connection" role for this
# table, same as record_plaid_item() already does for a fresh link.
#
# 1.2.0 (2026-12-09) — S47b's Plaid ingest half starts: FINANCE_TRACKER_DESIGN.md's §2d gates
# cleared same day (all four of the operator's named institutions confirmed, Plaid Trial account
# live, `plaid-api` Vaultwarden credentials in place) make this the first time any live-vendor
# table is actually needed. New `plaid_items` table -- deliberately NOT the access_token itself
# (that stays in its own `plaid-item-<slug>` Vaultwarden item per §12, written by the new
# tools/hermes-finance-auth-setup.py), just the operational/sync-state half: which institutions are
# linked, which vault item holds their credential, and (once hermes-finance-sync.py's own daily
# pull exists) the `/transactions/sync` cursor for incremental pulls. Same secrets-vs-state split
# this file already draws for `accounts`/`transactions` vs. Vaultwarden's Intuit/Schwab items.
#
# 1.1.0 (2026-11-23) — direct operator request: turn Fidelity's "Budget Worksheet.pdf" into a
# working classification layer on top of S47c's existing granular categorizer, per
# FINANCE_TRACKER_DESIGN.md §6/§7's extended spec. New: `FINANCE_DB`/`SCHEMA`/`connect()` (pulls
# forward a CSV-only slice of S47b's `accounts`/`transactions` tables, plus the new
# `budget_classifications` table, none of it gated on S47a's still-blocked vendor access, the same
# reasoning that already ungated this file's own categorization half). `WORKSHEET_TAXONOMY`, the
# worksheet's own bucket/field vocabulary (plus an `Income` bucket the worksheet itself doesn't
# itemize, added of necessity). `load_budget_buckets()` mirrors `load_categories()` exactly, reading
# the new `budget_buckets.yaml` (`category | bucket | field`), with `bucket` validated against
# `WORKSHEET_TAXONOMY` the same way `load_categories()` validates `match_type` -- `field` is left
# unvalidated so a reasonable new field label needs no code change. `classify_budget()` runs the
# three-step priority order direct operator correction set: a reviewed-match lookup first (the
# "treat reviewed rows like a RAG result" requirement -- `find_reviewed_match()`'s exact-then-
# longest-substring heuristic over every `reviewed=1` row, plain substring matching like every
# other matcher in this codebase, no new dependency), then the static rule chain
# (`categorize_transaction()` -> `budget_buckets.yaml`), then unclassified (bucket/field stay NULL,
# flagged for review) -- `Transfer` is excluded outright, same reporting exclusion §6/§9 already
# give the granular categorizer. `set_budget_classification()` is the one function that holds a
# non-read-only connection, mirroring `hermes_market_common.py`'s own `add_monitored_ticker()` role
# -- callers (the new `tools/hermes-budget-import.py` and `hermes-fleetops-ui.py`'s new `/budget`
# tab) never write SQL of their own.
#
# 1.0.0 (2026-11-22) — initial version. Rule-based transaction categorization for the Firmament
# Finance Tracker (FINANCE_TRACKER_DESIGN.md §6, S47c in IMPLEMENTATION_PLAN.md's build sequence).
# Drafted via hermes-dualcoder.py (tasks financetrack-7e8f6a7c76 through financetrack-cat5-
# ef9df62d65 — five rounds: a first draft that embedded the categories.yaml content as dead code
# instead of only reading it, a second attempt that hit a real hermes-dualcoder.py bug (a leaked
# reasoning tag tripping the router's own guard, fixed separately in that file's own 1.2.0), a
# third that converged but used a bare relative default path and an incomplete malformed-line
# check, and a fourth/fifth round that found and fixed both). Landed here after independent
# verification against the two functions' exact spec.
#
# load_categories() mirrors tools/hermes_market_common.py's own load_tags() in shape and
# error-handling style — same flat-delimited-text convention as tags.yaml/feeds.yaml/topics.yaml
# (despite the .yaml extension, this is NOT real YAML, so no PyYAML dependency), same
# REPO_DIR-anchored default path (never a bare relative string dependent on the process's working
# directory), same `len(parts) != 3 or not all(parts)` malformed-line condition, same (rules, bad)
# two-list return shape with 1-indexed line numbers and specific reasons in `bad`.
#
# categorize_transaction() differs from Market Watch's own tag matching in one deliberate way: a
# ticker can carry many tags, but a transaction gets exactly ONE category, so this stops at the
# first matching rule in file order rather than collecting every match.

import datetime
import os
import re
import sqlite3
import urllib.parse
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
REPO_DIR = TOOLS_DIR.parent
DEFAULT_CATEGORIES_PATH = REPO_DIR / "infra" / "hermes-finance-sync" / "categories.yaml"
DEFAULT_BUDGET_BUCKETS_PATH = REPO_DIR / "infra" / "hermes-finance-sync" / "budget_buckets.yaml"

# The only currently-valid match_type. Same convention as hermes_market_common.py's own
# VALID_MATCH_TYPES set -- extend this if a future rule shape (e.g. regex) is ever added.
VALID_MATCH_TYPES = {"keyword"}

# Fidelity's "Budget Worksheet.pdf" own bucket/field vocabulary, used both to validate
# budget_buckets.yaml's `bucket` column and to populate hermes-fleetops-ui.py's /budget dropdowns.
# `Income` is this module's own addition -- the worksheet itself has no itemized income section
# (just one top-line "take-home pay" figure) -- added so paycheck/interest transactions have
# somewhere to go instead of sitting in the review queue forever.
WORKSHEET_TAXONOMY = {
    "Housing": ["Mortgage", "Rent/Condo Fees", "Property Tax", "Homeowners Insurance", "Electricity",
                "Water/Sewer", "Oil/Gas", "Internet/Telephone", "Cell Phone", "Other"],
    "Groceries": ["Food", "Other"],
    "Healthcare": ["Insurance Paid Out-Of-Pocket", "Prescriptions", "Co-payments, Deductibles, Etc.",
                   "Other"],
    "Transportation": ["Auto Loan or Lease Payment", "Auto Insurance", "Excise Tax/Registration",
                        "Routine Maintenance", "Gasoline", "Other Commuting Expenses", "Other"],
    "Debt & Monthly Obligations": ["Credit Card Debt", "Student Loans", "Loans, Taxes, Borrowing",
                                    "Alimony & Other Obligations", "Other"],
    "Child & Dependent Care": ["Support for Children", "Support for Parent(s)", "Other Obligations"],
    "Personal Care": ["Health and Beauty Aides", "Clothing", "Dry Cleaning", "Other"],
    "Gifts": ["Gifts", "Charitable Donations", "Other"],
    "Recreational": ["Travel and Vacations", "Club Memberships", "Hobbies", "Other"],
    "Entertainment": ["Movies/Theater/Sports Events", "Dining Out", "Other"],
    "Income": ["Paycheck", "Interest", "Other"],
}

# A new, dedicated SQLite store -- FINANCE_TRACKER_DESIGN.md §7 -- not folded into hermes-memory,
# same bulk-reference-data-vs-conversational-state distinction market.db already draws. Kept out
# of git purely by location (never under the repo's working tree), same as market.db -- see that
# file's own `connect()` docstring for the read/write split this mirrors.
FINANCE_DB = Path(os.environ.get("FINANCE_DB", "/mnt/hermes-data/finance/finance.db"))

# `accounts`/`transactions` (§7's own spec), `budget_classifications`, `plaid_items`,
# `category_proposals` (S47d), and now `category_corrections` (the correction cache a human's own
# AI Review decision feeds, direct operator request) are created here. Deliberately still NOT
# created: `category_rules`, `schwab_auth`, `recurring_charges`, `report_items` -- those stay
# deferred to when the Schwab ingest half actually needs them; an unused table is worse than a
# missing one.
SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id        TEXT NOT NULL,
    source             TEXT NOT NULL,
    display_name       TEXT NOT NULL,
    kind               TEXT,
    plaid_item_id      TEXT,
    last_synced_date   TEXT,
    PRIMARY KEY (source, account_id)
);
CREATE TABLE IF NOT EXISTS transactions (
    txn_id          TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    date            TEXT NOT NULL,
    amount_cents    INTEGER NOT NULL,
    payee_raw       TEXT NOT NULL,
    memo            TEXT,
    category        TEXT,
    source          TEXT NOT NULL,
    matched_txn_id  TEXT,
    created_at      TEXT NOT NULL,
    PRIMARY KEY (source, txn_id)
);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
CREATE TABLE IF NOT EXISTS budget_classifications (
    source          TEXT NOT NULL,
    txn_id          TEXT NOT NULL,
    bucket          TEXT,
    field           TEXT,
    classified_by   TEXT NOT NULL,
    reviewed        INTEGER NOT NULL DEFAULT 0,
    classified_at   TEXT NOT NULL,
    reviewed_at     TEXT,
    PRIMARY KEY (source, txn_id),
    FOREIGN KEY (source, txn_id) REFERENCES transactions(source, txn_id)
);
CREATE TABLE IF NOT EXISTS plaid_items (
    item_id             TEXT NOT NULL PRIMARY KEY,
    institution_slug    TEXT NOT NULL UNIQUE,
    institution_name    TEXT NOT NULL,
    vault_item          TEXT NOT NULL,
    linked_at           TEXT NOT NULL,
    last_synced_at      TEXT,
    transactions_cursor TEXT
);
CREATE TABLE IF NOT EXISTS sync_state (
    source           TEXT NOT NULL,
    account_id       TEXT NOT NULL,
    last_synced_date TEXT NOT NULL,
    PRIMARY KEY (source, account_id)
);
CREATE TABLE IF NOT EXISTS category_proposals (
    source             TEXT NOT NULL,
    txn_id             TEXT NOT NULL,
    candidate_category TEXT NOT NULL,
    rationale          TEXT NOT NULL,
    confidence         TEXT NOT NULL,
    state              TEXT NOT NULL,
    proposed_at        TEXT NOT NULL,
    decided_at         TEXT,
    PRIMARY KEY (source, txn_id),
    FOREIGN KEY (source, txn_id) REFERENCES transactions(source, txn_id)
);
CREATE TABLE IF NOT EXISTS category_corrections (
    payee_norm   TEXT NOT NULL PRIMARY KEY,
    category     TEXT NOT NULL,
    corrected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transaction_labels (
    source      TEXT NOT NULL,
    txn_id      TEXT NOT NULL,
    label       TEXT NOT NULL,
    applied_by  TEXT NOT NULL,
    applied_at  TEXT NOT NULL,
    PRIMARY KEY (source, txn_id, label)
);
CREATE TABLE IF NOT EXISTS label_corrections (
    payee_norm   TEXT NOT NULL,
    label        TEXT NOT NULL,
    corrected_at TEXT NOT NULL,
    PRIMARY KEY (payee_norm, label)
);
"""


def load_categories(path=None):
    """`category | match_type | pattern` per line, # comments and blanks ignored. No YAML is
    parsed -- same precedent as tags.yaml/feeds.yaml/topics.yaml. A malformed line or unknown
    match_type is reported (in `bad`, with its 1-indexed line number and the reason) and skipped,
    never fatal. Returns (rules, bad): rules is a list of (category, match_type, pattern) tuples,
    in file order -- categorize_transaction() relies on that order for its first-match-wins
    semantics.

    No try/except anywhere here, deliberately: an unexpected failure (permissions, encoding, etc.)
    must propagate rather than be silently swallowed. The only handled case is a missing file,
    checked up front with `path.is_file()`, which returns a named problem in `bad` rather than an
    empty rules list with no explanation."""
    if path is None:
        path = DEFAULT_CATEGORIES_PATH
    else:
        path = Path(path)

    if not path.is_file():
        return ([], [f"{path} does not exist"])

    rules = []
    bad = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            raw = line
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split("|")
            if len(parts) != 3 or not all(p.strip() for p in parts):
                bad.append(f"line {lineno}: expected category | match_type | pattern, got {raw!r}")
                continue
            category = parts[0].strip()
            match_type = parts[1].strip()
            pattern = parts[2].strip()
            if match_type not in VALID_MATCH_TYPES:
                bad.append(
                    f"line {lineno}: match_type must be one of {sorted(VALID_MATCH_TYPES)}, "
                    f"got {match_type!r}"
                )
                continue
            rules.append((category, match_type, pattern))

    return (rules, bad)


def categorize_transaction(text, rules):
    """The category of the FIRST rule (in file order) whose keyword matches `text` as a
    case-insensitive substring, or None if `text` is empty/falsy or nothing matches. Never
    guesses, never returns a default category -- an uncategorized transaction stays None for a
    human (or S47d's LLM fallback) to decide, not something this function invents."""
    if not text:
        return None
    text_lower = text.lower()
    for category, match_type, pattern in rules:
        if match_type == "keyword" and pattern.lower() in text_lower:
            return category
    return None


def connect(readonly=False):
    """Writer: mkdir the parent + idempotent CREATE TABLE IF NOT EXISTS + busy_timeout, the same
    shape hermes_market_common.py's own connect() uses for market.db. Reader: opens `mode=ro` by
    URI (hermes-fleetops-ui.py's own ro_sqlite() pattern) -- a bug in a read path cannot write to
    a store it has no business writing to, and a missing file raises instead of silently creating
    an empty one."""
    if readonly:
        return sqlite3.connect(f"file:{urllib.parse.quote(str(FINANCE_DB))}?mode=ro", uri=True,
                                timeout=15)
    FINANCE_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(FINANCE_DB)
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    con.commit()
    return con


def load_budget_buckets(path=None):
    """`category | bucket | field` per line, same shape/error-handling as load_categories(): a
    malformed line or unknown bucket is reported (in `bad`, with its 1-indexed line number and the
    reason) and skipped, never fatal. Returns (rules, bad): rules is a list of
    (category, bucket, field) tuples, in file order.

    `bucket` is validated against WORKSHEET_TAXONOMY the same way load_categories() validates
    match_type -- `field` is deliberately NOT validated against the bucket's own known field list,
    so a reasonable new field label (or the UI's free-text "other" override) never needs a code
    change here."""
    if path is None:
        path = DEFAULT_BUDGET_BUCKETS_PATH
    else:
        path = Path(path)

    if not path.is_file():
        return ([], [f"{path} does not exist"])

    rules = []
    bad = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            raw = line
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split("|")
            if len(parts) != 3 or not all(p.strip() for p in parts):
                bad.append(f"line {lineno}: expected category | bucket | field, got {raw!r}")
                continue
            category = parts[0].strip()
            bucket = parts[1].strip()
            field = parts[2].strip()
            if bucket not in WORKSHEET_TAXONOMY:
                bad.append(
                    f"line {lineno}: bucket must be one of {sorted(WORKSHEET_TAXONOMY)}, "
                    f"got {bucket!r}"
                )
                continue
            rules.append((category, bucket, field))

    return (rules, bad)


def classify_budget_rule(category, budget_rules):
    """The (bucket, field) of the FIRST budget_rules entry (in file order) whose category matches,
    or (None, None) if `category` is falsy or nothing matches -- the static half of
    classify_budget()'s priority order, kept as its own pure function so it's testable without a
    database."""
    if not category:
        return (None, None)
    for rule_category, bucket, field in budget_rules:
        if rule_category == category:
            return (bucket, field)
    return (None, None)


# Direct operator report: many real payees embed a transaction- or date-specific code -- a
# settlement date baked into a debit-card payee string, a long transaction reference, a store
# number -- that makes the SAME real merchant produce a DIFFERENT exact payee_raw on every single
# transaction. Confirmed live: `"...PSYCHIATRIC & PSYCHOLOGI919-479-1600 NC04142501048019700043
# (Cash)"` and `"...NC03042501048019700043 (Cash)"` are the same real provider, a few days apart --
# every matcher below that keys off normalize_payee()'s output needs these to collapse to the
# SAME string, not two unrelated ones, for a taught correction to ever generalize past the one
# transaction it was taught on.
_DIGIT_RUN_RE = re.compile(r"\d{2,}")


def normalize_payee(text):
    """Lowercased, with every run of 2+ consecutive digits collapsed to a single space before
    final whitespace cleanup -- a single digit survives untouched ("7-Eleven" stays "7-eleven"),
    a date/reference/store-number code does not. This function's output is a MATCHING key only,
    never shown to the operator -- `payee_raw` stays verbatim everywhere it is displayed, on every
    `/budget` screen and in every log line. The tradeoff is deliberate and asymmetric: a real
    merchant that genuinely varies only by an embedded code now matches every time, at the cost of
    a slightly higher chance two unrelated merchants collapse onto the same key than exact text
    comparison would allow -- accepted because a correction that never generalizes past the one
    transaction it was taught on is the failure this exists to fix."""
    text = (text or "").lower()
    text = _DIGIT_RUN_RE.sub(" ", text)
    return " ".join(text.split())


def find_reviewed_match(conn, payee_raw):
    """The operator's own confirmed corrections, treated like a RAG result: every `reviewed=1`
    budget_classifications row is a prior human decision for a specific real payee string, and a
    new transaction from that same (or a containing/contained) payee should reuse it rather than
    fall back to the static rule chain or the review queue. Exact match on the normalized payee
    wins outright (normalize_payee() itself already collapses the embedded transaction/date codes
    real payees carry, so two differently-coded transactions from the same merchant usually land
    here, not in the fallback below); otherwise the LONGEST reviewed payee that is a substring of
    the new one (or vice versa) wins, so a short, generic reviewed payee can't swallow an unrelated
    longer one. Plain substring matching, not embeddings -- consistent with every other matcher in
    this codebase.

    Returns (bucket, field) or None. A full table scan per call -- fine at personal-finance scale;
    revisit if `budget_classifications` ever grows large enough for this to matter."""
    target = normalize_payee(payee_raw)
    if not target:
        return None
    rows = conn.execute("""
        SELECT t.payee_raw, b.bucket, b.field FROM budget_classifications b
        JOIN transactions t ON t.source = b.source AND t.txn_id = b.txn_id
        WHERE b.reviewed = 1 AND b.bucket IS NOT NULL
    """).fetchall()
    best = None
    best_len = -1
    for raw_payee, bucket, field in rows:
        candidate = normalize_payee(raw_payee)
        if not candidate:
            continue
        if candidate == target:
            return (bucket, field)
        if candidate in target or target in candidate:
            if len(candidate) > best_len:
                best, best_len = (bucket, field), len(candidate)
    return best


def classify_budget(conn, category, payee_raw, budget_rules):
    """The three-step priority order: a reviewed-match lookup first (the operator's own past
    corrections, treated like a RAG result), then the static rule chain
    (categorize_transaction()'s `category` -> budget_buckets.yaml), then unclassified.
    `Transfer` is excluded outright -- same reporting exclusion FINANCE_TRACKER_DESIGN.md §6/§9
    already give the granular categorizer, never shown as needing review.

    Returns (bucket, field, classified_by, reviewed) -- reviewed is 1 for an excluded or
    reviewed-match row (both inherit confidence already established), 0 for a fresh rule match or
    an unclassified row."""
    if category == "Transfer":
        return (None, None, "excluded", 1)
    reviewed_hit = find_reviewed_match(conn, payee_raw)
    if reviewed_hit is not None:
        bucket, field = reviewed_hit
        return (bucket, field, "reviewed_match", 1)
    bucket, field = classify_budget_rule(category, budget_rules)
    if bucket is not None:
        return (bucket, field, "rule", 0)
    return (None, None, "unclassified", 0)


def set_budget_classification(txn_id, source, bucket, field, reviewed, who=""):
    """The one function that holds a non-read-only connection for this table, mirroring
    hermes_market_common.py's own add_monitored_ticker() role -- callers (hermes-budget-import.py,
    hermes-fleetops-ui.py's /budget/classify route) never write SQL of their own. `who` is logged
    by the caller, not stored here -- this table has no per-row owner concept, just one operator.

    Upserts rather than requiring the row to already exist, so this also serves as the path a
    freshly-unclassified transaction becomes manually classified for the first time."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    reviewed_at = now if reviewed else None
    con = connect(readonly=False)
    try:
        con.execute("""
            INSERT INTO budget_classifications
                (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
            VALUES (?, ?, ?, ?, 'manual', ?, ?, ?)
            ON CONFLICT (source, txn_id) DO UPDATE SET
                bucket=excluded.bucket, field=excluded.field, classified_by='manual',
                reviewed=excluded.reviewed, reviewed_at=excluded.reviewed_at
        """, (source, txn_id, bucket, field, int(bool(reviewed)), now, reviewed_at))
        con.commit()
    finally:
        con.close()


def record_plaid_item(item_id, institution_slug, institution_name, vault_item):
    """Called once by tools/hermes-finance-auth-setup.py right after a real Plaid Link exchange
    succeeds -- records which institution is now linked and which Vaultwarden item holds its
    access_token (never stored here; see this module's own 1.2.0 changelog). Upserts on
    institution_slug so re-linking the same institution (a lapsed consent, §2a's `[RISK]`) replaces
    its row rather than creating a duplicate -- the new item_id naturally differs from the old one
    once Plaid issues a fresh Item, so item_id itself stays the PRIMARY KEY of the live row only."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    con = connect(readonly=False)
    try:
        con.execute("DELETE FROM plaid_items WHERE institution_slug = ? AND item_id != ?",
                    (institution_slug, item_id))
        con.execute("""
            INSERT INTO plaid_items (item_id, institution_slug, institution_name, vault_item, linked_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (item_id) DO UPDATE SET
                institution_slug=excluded.institution_slug, institution_name=excluded.institution_name,
                vault_item=excluded.vault_item, linked_at=excluded.linked_at
        """, (item_id, institution_slug, institution_name, vault_item, now))
        con.commit()
    finally:
        con.close()


def get_plaid_items():
    """Every linked Plaid item, read-only -- everything tools/hermes-finance-sync.py needs to sync
    each one (item_id, institution_slug, institution_name, vault_item, transactions_cursor,
    last_synced_at) and nothing it doesn't; the access_token itself stays in Vaultwarden."""
    con = connect(readonly=True)
    try:
        rows = con.execute("""
            SELECT item_id, institution_slug, institution_name, vault_item,
                   transactions_cursor, last_synced_at
            FROM plaid_items
        """).fetchall()
    finally:
        con.close()
    cols = ("item_id", "institution_slug", "institution_name", "vault_item",
            "transactions_cursor", "last_synced_at")
    return [dict(zip(cols, row)) for row in rows]


def update_plaid_sync_state(item_id, transactions_cursor):
    """Called by tools/hermes-finance-sync.py after a /transactions/sync page (or full pass)
    completes for one item -- advances its cursor so the next call picks up where this one left
    off, and stamps last_synced_at. Never touches access_token/vault_item -- those are set once, at
    link time, by record_plaid_item()."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    con = connect(readonly=False)
    try:
        con.execute("""
            UPDATE plaid_items SET transactions_cursor = ?, last_synced_at = ?
            WHERE item_id = ?
        """, (transactions_cursor, now, item_id))
        con.commit()
    finally:
        con.close()


def get_sync_watermark(source, account_id):
    """The last successfully-synced date for a non-Plaid source with no cursor of its own (§7:
    sync_state), or None if this (source, account_id) has never synced. tools/hermes-finance-sync.py's
    Privacy.com half uses the sentinel account_id 'privacy-com-api' -- see this module's own 1.4.0
    changelog for why."""
    con = connect(readonly=True)
    try:
        row = con.execute(
            "SELECT last_synced_date FROM sync_state WHERE source = ? AND account_id = ?",
            (source, account_id),
        ).fetchone()
    finally:
        con.close()
    return row[0] if row else None


def set_sync_watermark(source, account_id, last_synced_date):
    con = connect(readonly=False)
    try:
        con.execute("""
            INSERT INTO sync_state (source, account_id, last_synced_date) VALUES (?, ?, ?)
            ON CONFLICT (source, account_id) DO UPDATE SET last_synced_date=excluded.last_synced_date
        """, (source, account_id, last_synced_date))
        con.commit()
    finally:
        con.close()


def sanitize_llm_input(s, max_len=4000):
    """Copied verbatim from hermes_market_common.py's own copy (itself copied from
    hermes_rag_common.py to avoid that module's RAG-venv-only sqlite_vec import dependency).
    Strips non-printables, truncates. Every real LLM-call site in this fleet runs even
    trivial-looking input through this first; a payee string scraped from a bank feed is no
    exception."""
    s = "".join(ch if ch.isprintable() or ch == "\n" else " " for ch in s)
    return s[:max_len]


def category_pool(con):
    """[(source, txn_id, payee_raw, amount_cents), ...] -- every transaction whose granular
    category is still NULL (the rule chain in categorize_transaction() found no match, including
    after §5's correlation enrichment had its own chance to fill it) and that has never been
    classified before (any state in category_proposals, including a low-confidence/"other" one).
    Same dedup shape as hermes_market_common.py's own tag_scout_pool(): recording EVERY verdict,
    not just the confident ones, is what keeps this pool shrinking run over run instead of
    re-asking the same transaction forever.

    Excludes any row whose own payee_raw looks like a Privacy.com funding pull (`PWP*Privacy...`,
    the same LIKE pattern correlate_privacy() itself scopes its candidates with) -- live-verified
    finding, S47d: this ledger-side text is always a generic bank authorization string, never a
    real merchant name, so an LLM guessing a consumer category straight from it produces a
    confident-sounding but fabricated answer (seen live: a real funding-pull line guessed
    'Groceries' at high confidence). Matching correlate_privacy() is this text's own correct
    classifier -- it either resolves a real category via Privacy's own clearer merchant
    descriptor, or correctly leaves the row as §5's own named anomaly for a human, never for an
    LLM to paper over with a plausible guess. 319 real rows matched this pattern live when the
    gap was found, confirming this is not a hypothetical edge case."""
    already_classified = {(r[0], r[1]) for r in con.execute(
        "SELECT source, txn_id FROM category_proposals")}
    rows = con.execute("""
        SELECT source, txn_id, payee_raw, amount_cents FROM transactions
        WHERE category IS NULL AND payee_raw NOT LIKE '%PRIVACY%'
        ORDER BY source, txn_id
    """).fetchall()
    return [r for r in rows if (r[0], r[1]) not in already_classified]


def find_category_correction(conn, payee_raw):
    """The correction cache (direct operator request, hermes-fleetops-ui.py's new AI Review
    section): a human's own confirmed category for a specific real payee, approved or typed as an
    override over one of S47d's LLM proposals, treated like a RAG result -- exactly the same
    precedence find_reviewed_match() already gives the bucket/field layer. Exact match on the
    normalized payee wins outright (normalize_payee()'s own digit-run collapsing does most of the
    work here, same as find_reviewed_match()); otherwise the LONGEST corrected payee that is a
    substring of the new one (or vice versa) wins, so a short, generic correction can't swallow an
    unrelated longer payee. Plain substring matching, not embeddings -- consistent with every other
    matcher in this codebase. Returns a category string, or None if nothing matches.

    Note: payee_norm as stored in category_corrections was computed by normalize_payee() at
    teach-time (set_category_correction()) -- a row taught before normalize_payee() gained digit-run
    collapsing keeps its OLD key until re-taught or fixed directly, since this function only
    recomputes the lookup side, never rewrites what's already stored."""
    target = normalize_payee(payee_raw)
    if not target:
        return None
    rows = conn.execute("SELECT payee_norm, category FROM category_corrections").fetchall()
    best = None
    best_len = -1
    for payee_norm, category in rows:
        if not payee_norm:
            continue
        if payee_norm == target:
            return category
        if payee_norm in target or target in payee_norm:
            if len(payee_norm) > best_len:
                best, best_len = category, len(payee_norm)
    return best


def classify_category(conn, payee_raw, category_rules):
    """The granular category for a transaction at ingest time: a human's own confirmed correction
    first (find_category_correction(), the same precedence classify_budget() already gives
    find_reviewed_match() over its own static rule chain), then categorize_transaction()'s static
    keyword rules, then None -- left for S47d's LLM fallback/category_pool() to pick up, exactly
    as before this correction cache existed."""
    corrected = find_category_correction(conn, payee_raw)
    if corrected is not None:
        return corrected
    return categorize_transaction(payee_raw, category_rules)


def set_category_correction(con, payee_raw, category):
    """Upserts a human-confirmed payee->category correction (AI Review's approve/override action)
    into the cache find_category_correction() reads, on the caller's own connection -- the same
    shape apply_category()/apply_correction_retroactively() already use, not a second connection
    of its own: its one real caller holds an outer write transaction open across a bulk loop, and
    a second connection trying to write while that transaction sits uncommitted self-deadlocks on
    the same thread. A blank/unparseable payee is a no-op, not an error: there is nothing useful
    to key a correction on."""
    payee_norm = normalize_payee(payee_raw)
    if not payee_norm:
        return
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    con.execute("""
        INSERT INTO category_corrections (payee_norm, category, corrected_at)
        VALUES (?, ?, ?)
        ON CONFLICT (payee_norm) DO UPDATE SET
            category=excluded.category, corrected_at=excluded.corrected_at
    """, (payee_norm, category, now))


def apply_category(con, source, txn_id, payee, category, budget_rules):
    """Sets a transaction's granular category and refreshes its budget_classifications row to
    match (classify_budget()), unless the operator has already reviewed that row -- shared by
    correlate_privacy()'s enrichment path, propose_categories()'s auto-apply path, and
    hermes-fleetops-ui.py's AI Review approve/override action: the three places outside of first
    ingest (upsert_transaction) that can set a category after the fact. Moved here from
    tools/hermes-finance-sync.py (where it originated, S47d) once a third real call site -- a
    second FILE, not just a second call inside the same one -- needed it; not speculative."""
    con.execute("UPDATE transactions SET category = ? WHERE source = ? AND txn_id = ?",
                 (category, source, txn_id))
    reviewed_row = con.execute(
        "SELECT reviewed FROM budget_classifications WHERE source = ? AND txn_id = ?",
        (source, txn_id)).fetchone()
    if reviewed_row is not None and reviewed_row[0]:
        return
    bucket, field, classified_by, reviewed = classify_budget(con, category, payee, budget_rules)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    con.execute("""
        INSERT INTO budget_classifications
            (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (source, txn_id) DO UPDATE SET
            bucket=excluded.bucket, field=excluded.field, classified_by=excluded.classified_by,
            reviewed=excluded.reviewed, classified_at=excluded.classified_at,
            reviewed_at=excluded.reviewed_at
    """, (source, txn_id, bucket, field, classified_by, reviewed, now, now if reviewed else None))


def apply_correction_retroactively(con, payee_raw, category, budget_rules, skip=()):
    """Once a human confirms payee_raw -> category (AI Review's approve/override), every OTHER
    transaction from the same normalized payee that S47d's LLM fallback has never yet looked at
    (category IS NULL, no category_proposals row in ANY state) is fixed too, for free -- the same
    real value find_reviewed_match()/the reviewed-match layer already gives bucket/field
    corrections, now extended to the granular category layer. Matches on normalize_payee()
    equality only (never its own additional substring fallback, unlike find_category_correction()'s
    single-new-transaction lookup): this sweep can touch many rows in one bulk action with no
    individual review, so it stays conservative at the TEXT-similarity layer, one level past
    plain string equality -- normalize_payee() itself already collapses the embedded transaction/
    date codes that would otherwise make the same real merchant fail even this exact check (see
    its own docstring); widening further to substring containment here is a separate, larger risk
    this sweep still declines to take. The equality check runs in Python, not SQL, since
    normalize_payee()'s digit-collapsing has no SQL equivalent here. Never touches a row the LLM
    already queued or decided on -- that row surfaces in AI Review normally, for the operator to
    resolve by hand once. `skip` excludes the (source, txn_id) pair(s) the caller is already
    applying this same correction to directly, so they're never double-counted. Returns how many
    rows were fixed."""
    payee_norm = normalize_payee(payee_raw)
    if not payee_norm:
        return 0
    candidates = con.execute("""
        SELECT t.source, t.txn_id, t.payee_raw FROM transactions t
        WHERE t.category IS NULL
          AND NOT EXISTS (SELECT 1 FROM category_proposals p
                          WHERE p.source = t.source AND p.txn_id = t.txn_id)
    """).fetchall()
    rows = [r for r in candidates if normalize_payee(r[2]) == payee_norm]
    fixed = 0
    for source, txn_id, row_payee in rows:
        if (source, txn_id) in skip:
            continue
        apply_category(con, source, txn_id, row_payee, category, budget_rules)
        fixed += 1
    return fixed


# Freeform metadata labels (direct operator request): an orthogonal dimension from bucket/field/
# category -- a transaction can carry any number of them at once ("Dad Expenses" AND
# "Discretionary" together), so transaction_labels is a (source, txn_id, label) membership table,
# not a column on budget_classifications. label_corrections mirrors category_corrections but keyed
# on (payee_norm, label) rather than payee_norm alone, for the same multi-valued reason -- the
# correction cache for one payee can teach several labels, not one winner.
DEFAULT_LABELS = ["Dad Expenses", "Gavin Expenses", "Discretionary"]


def known_labels(conn):
    """Every label ever applied to a transaction or taught as a correction, union DEFAULT_LABELS
    -- the same static-set-union-operator-added shape budget_known_taxonomy() already gives
    bucket/field, so the three seed labels always suggest even before anything has used them."""
    rows = conn.execute("""
        SELECT label FROM transaction_labels
        UNION SELECT label FROM label_corrections
    """).fetchall()
    return sorted(set(DEFAULT_LABELS) | {r[0] for r in rows if r[0]})


def get_labels_for_transactions(conn, pairs):
    """{(source, txn_id): [label, ...]} for a batch of transactions, one query per distinct
    source instead of one per row -- both review pages render up to several hundred rows at
    once. `pairs` is an iterable of (source, txn_id); every pair is present in the result, with
    an empty list if the transaction carries no labels."""
    result = {p: [] for p in pairs}
    by_source = {}
    for source, txn_id in result:
        by_source.setdefault(source, []).append(txn_id)
    for source, txn_ids in by_source.items():
        placeholders = ",".join("?" * len(txn_ids))
        rows = conn.execute(
            f"SELECT txn_id, label FROM transaction_labels "
            f"WHERE source = ? AND txn_id IN ({placeholders})",
            [source] + txn_ids).fetchall()
        for txn_id, label in rows:
            result[(source, txn_id)].append(label)
    for labels in result.values():
        labels.sort()
    return result


def find_label_correction(conn, payee_raw):
    """Every label taught for the best-matching payee -- the same exact-then-longest-substring
    precedence find_category_correction() uses to pick ONE winning payee_norm (including the same
    normalize_payee() digit-run collapsing, and the same teach-time-key migration note), extended
    to return every label tied to that winner rather than a single winning value, since one payee
    can teach more than one label. Returns a (possibly empty) list, never None."""
    target = normalize_payee(payee_raw)
    if not target:
        return []
    candidates = {r[0] for r in conn.execute(
        "SELECT DISTINCT payee_norm FROM label_corrections").fetchall() if r[0]}
    best, best_len = None, -1
    for payee_norm in candidates:
        if payee_norm == target:
            best = payee_norm
            break
        if payee_norm in target or target in payee_norm:
            if len(payee_norm) > best_len:
                best, best_len = payee_norm, len(payee_norm)
    if best is None:
        return []
    return [r[0] for r in conn.execute(
        "SELECT label FROM label_corrections WHERE payee_norm = ?", (best,)).fetchall()]


def add_labels(con, source, txn_id, labels, applied_by):
    """Additive only: inserts whatever labels in `labels` the transaction doesn't already carry,
    never removes one and never teaches the correction cache -- the shape an automatic sweep
    (ingest, apply_labels_retroactively(), rescan_corrections()) needs, as opposed to
    set_labels()'s full-replace-plus-teach shape for a human editing one row's complete label set
    directly. A blank/falsy label is dropped. Returns True if anything was actually added."""
    wanted = {l.strip() for l in labels if l and l.strip()}
    if not wanted:
        return False
    existing = {r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source = ? AND txn_id = ?",
        (source, txn_id)).fetchall()}
    new = wanted - existing
    if not new:
        return False
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for label in new:
        con.execute(
            "INSERT INTO transaction_labels (source, txn_id, label, applied_by, applied_at) "
            "VALUES (?, ?, ?, ?, ?)", (source, txn_id, label, applied_by, now))
    return True


def set_labels(con, source, txn_id, payee_raw, labels, who=""):
    """A human setting one transaction's COMPLETE label set, on the caller's own connection like
    every sibling write helper here (apply_category(), set_category_correction()) -- replaces
    (adds what's missing, removes what's no longer wanted) rather than only adding, since the
    operator is stating the full set, not contributing one more label to it. Also teaches
    label_corrections for every label in the resulting set -- add-only, same precedent
    set_category_correction() already set: removing a label from one transaction never un-teaches
    it for the next one from the same payee. Returns True if the transaction's own label set
    actually changed."""
    wanted = {l.strip() for l in labels if l and l.strip()}
    existing = {r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source = ? AND txn_id = ?",
        (source, txn_id)).fetchall()}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for label in wanted - existing:
        con.execute(
            "INSERT INTO transaction_labels (source, txn_id, label, applied_by, applied_at) "
            "VALUES (?, ?, ?, ?, ?)", (source, txn_id, label, who or "manual", now))
    for label in existing - wanted:
        con.execute(
            "DELETE FROM transaction_labels WHERE source = ? AND txn_id = ? AND label = ?",
            (source, txn_id, label))
    payee_norm = normalize_payee(payee_raw)
    if payee_norm:
        for label in wanted:
            con.execute("""
                INSERT INTO label_corrections (payee_norm, label, corrected_at)
                VALUES (?, ?, ?)
                ON CONFLICT (payee_norm, label) DO UPDATE SET corrected_at=excluded.corrected_at
            """, (payee_norm, label, now))
    return wanted != existing


def apply_labels_retroactively(con, payee_raw, labels, skip=()):
    """apply_correction_retroactively()'s exact scope (never-reviewed, never-proposed siblings
    matching on normalize_payee() equality, same conservative one-level-past-plain-text-equality
    choice -- see that function's own docstring) extended to labels -- but additive via
    add_labels() rather than a replace: a label is independent metadata, not a bucket/field/
    category decision, so gaining one doesn't imply the sibling's classification is now reviewed,
    and a sibling's own other labels (set by hand, or by an earlier correction) are never removed
    just because this particular correction doesn't mention them. `skip` excludes the
    (source, txn_id) the caller is already applying this correction to directly. Returns how many
    sibling transactions were actually touched."""
    payee_norm = normalize_payee(payee_raw)
    wanted = {l.strip() for l in labels if l and l.strip()}
    if not payee_norm or not wanted:
        return 0
    candidates = con.execute("""
        SELECT t.source, t.txn_id, t.payee_raw FROM transactions t
        LEFT JOIN budget_classifications b ON b.source = t.source AND b.txn_id = t.txn_id
        WHERE (b.reviewed IS NULL OR b.reviewed = 0)
          AND NOT EXISTS (SELECT 1 FROM category_proposals p
                          WHERE p.source = t.source AND p.txn_id = t.txn_id)
    """).fetchall()
    rows = [r for r in candidates if normalize_payee(r[2]) == payee_norm]
    fixed = 0
    for source, txn_id, _row_payee in rows:
        if (source, txn_id) in skip:
            continue
        if add_labels(con, source, txn_id, wanted, "correction"):
            fixed += 1
    return fixed


def rescan_corrections(con, budget_rules):
    """Direct operator request: a manual, broad re-apply of the CURRENT category and label
    correction caches to every transaction in the database -- unlike
    apply_correction_retroactively()/apply_labels_retroactively()'s automatic, conservative,
    never-reviewed-only sweep, this one can overwrite a transaction already marked reviewed, by
    design: the whole point of a manual re-scan is letting a correction taught AFTER a row was
    reviewed win over that earlier decision. Every row a correction actually changes (its category,
    or a new label) is (re)marked reviewed, classified_by 'rescan', so it stays distinguishable
    from an ordinary rule match or a manual edit. A row no correction touches is left exactly as
    it was, reviewed state included. Labels are still only ever added here, never removed --
    rescan can promote an old decision, it was never asked to erase one.

    Also resolves a sibling's own PENDING category_proposals row (state='proposed') whenever a
    correction exists for its payee -- found live (direct operator report): a payee can collect
    several proposals before the operator ever reviews one of them (S47d proposes for every
    NULL-category row it sees, independently, so the same real-world payee can get proposed, and
    sometimes even auto-applied to the same category, many times over before a human ever acts).
    Approving ONE teaches the correction and fixes every sibling's `transactions.category` that
    was still NULL (apply_correction_retroactively(), at approval time) -- but every sibling that
    ALREADY had its own 'proposed' row sitting untouched in the AI Review queue keeps sitting
    there, correction or not, since nothing before this ever reconciled category_proposals.state
    against the cache. That is true even when the sibling's OWN stored category already matches
    the correction (it can, e.g. from a rule match at ingest, same as the correction itself) --
    exactly the case that made a re-scan look like a no-op: category_changed is correctly False
    (there is truly nothing to fix there), yet the proposal was still pending and the row still
    read as unreviewed. A resolved proposal counts as touched the same as a real category or label
    change -- it gets classify_budget()'s own bucket/field pass and is marked reviewed=1, rather
    than being resolved in the queue while silently left unclassified. Only ever promotes
    'proposed' -> 'approved'; a proposal already 'approved' or 'rejected' is left alone. Returns
    (categories_changed, labels_changed, proposals_resolved), counting transactions (not
    individual labels) for each."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    categories_changed = 0
    labels_changed = 0
    proposals_resolved = 0
    rows = con.execute("SELECT source, txn_id, payee_raw, category FROM transactions").fetchall()
    for source, txn_id, payee_raw, category in rows:
        corrected_category = find_category_correction(con, payee_raw)
        category_changed = corrected_category is not None and corrected_category != category
        effective_category = corrected_category if corrected_category is not None else category
        label_hits = find_label_correction(con, payee_raw)
        label_touched = add_labels(con, source, txn_id, label_hits, "rescan") if label_hits else False
        proposal_resolved = False
        if corrected_category is not None:
            proposal_row = con.execute(
                "SELECT state FROM category_proposals WHERE source = ? AND txn_id = ?",
                (source, txn_id)).fetchone()
            if proposal_row is not None and proposal_row[0] == "proposed":
                con.execute(
                    "UPDATE category_proposals SET state = 'approved', decided_at = ? "
                    "WHERE source = ? AND txn_id = ?", (now, source, txn_id))
                proposal_resolved = True
        if category_changed:
            con.execute("UPDATE transactions SET category = ? WHERE source = ? AND txn_id = ?",
                        (corrected_category, source, txn_id))
            categories_changed += 1
        if label_touched:
            labels_changed += 1
        if proposal_resolved:
            proposals_resolved += 1
        if category_changed or label_touched or proposal_resolved:
            bucket, field, _classified_by, _reviewed = classify_budget(con, effective_category,
                                                                        payee_raw, budget_rules)
            con.execute("""
                INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at,
                     reviewed_at)
                VALUES (?, ?, ?, ?, 'rescan', 1, ?, ?)
                ON CONFLICT (source, txn_id) DO UPDATE SET
                    bucket=excluded.bucket, field=excluded.field, classified_by='rescan',
                    reviewed=1, reviewed_at=excluded.reviewed_at
            """, (source, txn_id, bucket, field, now, now))
    return categories_changed, labels_changed, proposals_resolved
