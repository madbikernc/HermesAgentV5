#!/usr/bin/env python3
# Version: 1.4.0
#
# 1.4.0 (2026-12-12) — coverage for hermes-finance-sync.py 1.4.1's account_display_name() fix (a
# real bug found live: Fidelity's generic official_name "Investment" was winning over the real,
# distinguishing `name` field, so every Fidelity sub-account -- HSA included -- showed the same
# indistinguishable label). Four checks: Fidelity's own generic-official_name shape (twice, two
# different real accounts, proving it's not a one-account fluke), the other three institutions'
# name==official_name shape (a no-op for them), and the official_name fallback when name itself is
# missing.
#
# 1.3.0 (2026-12-11) — coverage for 1.3.0/1.4.0's ingest-time label hook: a brand-new transaction
# from a payee already taught a label correction is labeled automatically; a modified (is_new=
# False) row never re-runs the hook, same guard the budget_classifications insert right above it
# in upsert_transaction() already uses.
#
# 1.2.1 (2026-12-10) — coverage for 1.2.1's confirmation gate: a regression test reproducing the
# real live finding (a batched verdict misattributing a different position's reasoning onto
# "Kia Motors Finance", auto-applying 'Transfer' when the real answer was 'Auto & Transport:Car
# Payment') via a mock that returns a different verdict on the batch call vs. the singleton
# confirmation call -- asserts the mismatched verdict is queued, not auto-applied, the real
# transaction's category stays NULL, and the rejected verdict is still recorded for review. Every
# other stats-dict assertion updated for the new confirmation_rejected key.
#
# 1.2.0 (2026-12-10) — coverage for 1.2.0's S47d categorization fallback: parse_category_reply()'s
# tolerance of malformed/out-of-range lines (mirroring test_hermes_market_sync.py's own
# parse_classification_reply() checks), and propose_categories() against a clean temp finance.db --
# a high-confidence/specific verdict auto-applies (category + budget_classifications both), a
# low-confidence/'other' verdict only queues, a transaction with no parseable verdict gets no
# category_proposals row at all (retried in full next run, not silently dropped), and a dispatch
# failure is isolated (batch_failed, no partial writes) rather than fatal -- same shape as
# test_hermes_market_sync.py's own propose_tag_candidates() failure-isolation check.
# classify_category_batch()/call_dispatch() themselves are NOT exercised -- same live-network split
# as every other real API call in this file's own test coverage; call_dispatch is monkeypatched
# directly, the same technique test_hermes_market_sync.py uses for call_router.
#
# 1.1.0 (2026-12-10) — coverage for 1.1.0's Privacy.com half: privacy_amount_to_cents()'s sign
# flip (already-integer-cents, unlike Plaid's float-dollars amount), and correlate_privacy()'s
# join/enrichment logic against a temp finance.db seeded with a realistic Privacy+ledger pair --
# exactly matched, ambiguous-tiebreak, and unmatched cases, plus the enrichment path's two guards
# (never touches an already-categorized or already-reviewed ledger row). upsert_account()/
# upsert_transaction()/delete_transaction() calls updated for 1.1.0's new `source` argument.
# Deliberately NOT exercised here: sync_privacy()/privacy_get()/fetch_privacy_cards() themselves,
# or sync_transactions()/sync_investments()/plaid_post()/vault_get() -- those need a real
# access_token/api-key and a live network call, the same live-dry-run-not-unit-test split
# tools/hermes-finance-auth-setup.py's own verification already drew.
#
# 1.0.0 (2026-12-10) — initial offline checks for tools/hermes-finance-sync.py 1.0.0. Covers its
# pure/DB-only logic: plaid_amount_to_cents()'s sign flip, investments_window()'s backfill-vs-
# overlap branch, and upsert_account()/upsert_transaction()/delete_transaction() against a temp
# finance.db (same FINANCE_DB-monkeypatch technique test_hermes_finance_common.py already uses).
# Pure stdlib + sqlite, no network, no service.
#
# Run: python3 infra/hermes-finance-sync/tests/test_hermes_finance_sync.py

import datetime
import importlib.util
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def load():
    sys.path.insert(0, str(TOOLS))  # hermes_finance_common.py, the module under test's own import
    spec = importlib.util.spec_from_file_location(
        "finance_sync_under_test", TOOLS / "hermes-finance-sync.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()

    print("\n[plaid_amount_to_cents: Plaid's sign convention is negated to match this project's own]")
    check("a Plaid-positive (money OUT) becomes a negative expense",
          mod.plaid_amount_to_cents(42.50) == -4250)
    check("a Plaid-negative (money IN) becomes a positive inflow",
          mod.plaid_amount_to_cents(-1200.00) == 120000)
    check("zero stays zero", mod.plaid_amount_to_cents(0) == 0)

    print("\n[account_display_name: `name` wins over Plaid's own `official_name`]")
    # Real, live-confirmed (2026-12-12): Fidelity returns the literal string "Investment" as
    # official_name for every one of an account holder's sub-accounts, while `name` is the real
    # distinguishing label ("Health Savings Account", "Rollover IRA", ...). This fixture mirrors
    # that exact shape rather than inventing a hypothetical one.
    check("Fidelity's generic official_name loses to the real, distinguishing name",
          mod.account_display_name(
              {"name": "Health Savings Account", "official_name": "Investment"})
          == "Health Savings Account")
    check("a second Fidelity sub-account with the same generic official_name still gets its "
          "own distinct name, not Investment for every account alike",
          mod.account_display_name({"name": "Rollover IRA", "official_name": "Investment"})
          == "Rollover IRA")
    check("Wells Fargo/Truliant/Merrill Lynch all return name == official_name live, so "
          "preferring name is a no-op for them",
          mod.account_display_name(
              {"name": "Everyday Checking ...3230", "official_name": "Everyday Checking ...3230"})
          == "Everyday Checking ...3230")
    check("official_name is still the fallback if name itself is ever missing",
          mod.account_display_name({"official_name": "Only Official Name"})
          == "Only Official Name")

    print("\n[INVESTMENT_SLUGS / INVESTMENT_CASH_TYPES: sanity]")
    check("exactly the two brokerages linked with the investments product (§2a/§2d)",
          mod.INVESTMENT_SLUGS == {"fidelity", "merrill-lynch"}, mod.INVESTMENT_SLUGS)
    check("cash movements kept; trading activity (buy/sell) is not in the kept set",
          mod.INVESTMENT_CASH_TYPES == {"cash", "fee"}
          and "buy" not in mod.INVESTMENT_CASH_TYPES
          and "sell" not in mod.INVESTMENT_CASH_TYPES, mod.INVESTMENT_CASH_TYPES)

    print("\n[investments_window: first run backfills, a later run uses last_synced_at minus overlap]")
    today = datetime.date(2026, 12, 10)
    start, end = mod.investments_window(None, today=today)
    check("first run (no last_synced_at) backfills INVESTMENTS_BACKFILL_DAYS",
          start == today - datetime.timedelta(days=mod.INVESTMENTS_BACKFILL_DAYS) and end == today,
          (start, end))
    start, end = mod.investments_window("2026-12-01T00:00:00+00:00", today=today)
    check("a later run starts INVESTMENTS_OVERLAP_DAYS before the item's own last_synced_at date",
          start == datetime.date(2026, 12, 1) - datetime.timedelta(days=mod.INVESTMENTS_OVERLAP_DAYS)
          and end == today,
          (start, end))

    print("\n[upsert_account / upsert_transaction / delete_transaction: against a temp finance.db]")
    tmp_db = Path(tempfile.mkdtemp()) / "finance.db"
    mod.fc.FINANCE_DB = tmp_db
    con = mod.fc.connect(readonly=False)

    mod.upsert_account(con, "plaid", "acc1", "Everyday Checking", "checking", "item_wf", "2026-12-10")
    row = con.execute("""SELECT display_name, kind, plaid_item_id, last_synced_date
                          FROM accounts WHERE source='plaid' AND account_id='acc1'""").fetchone()
    check("a new account is inserted with the fields given",
          row == ("Everyday Checking", "checking", "item_wf", "2026-12-10"), row)
    mod.upsert_account(con, "plaid", "acc1", "Everyday Checking Renamed", "checking", "item_wf",
                       "2026-12-11")
    row = con.execute("""SELECT display_name, last_synced_date
                          FROM accounts WHERE source='plaid' AND account_id='acc1'""").fetchone()
    check("re-upserting the same account_id updates in place, not a duplicate row",
          row == ("Everyday Checking Renamed", "2026-12-11"), row)
    count = con.execute("SELECT COUNT(*) FROM accounts WHERE source='plaid'").fetchone()[0]
    check("still exactly one row for this account", count == 1, count)

    category_rules = [("Dining", "keyword", "starbucks")]
    budget_rules = [("Dining", "Entertainment", "Dining Out")]
    mod.upsert_transaction(con, "plaid", category_rules, budget_rules, "txn1", "acc1", "2026-12-05",
                            -550, "STARBUCKS #123", is_new=True)
    row = con.execute("""SELECT category, amount_cents FROM transactions
                          WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    check("a new (added) transaction is categorized via categories.yaml-style rules",
          row == ("Dining", -550), row)
    bclass = con.execute("""SELECT bucket, field, reviewed FROM budget_classifications
                             WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    check("a new transaction also gets a first budget_classifications row (rule match, unreviewed)",
          bclass == ("Entertainment", "Dining Out", 0), bclass)

    con.execute("""UPDATE budget_classifications SET reviewed=1, bucket='Recreational',
                    field='Hobbies' WHERE source='plaid' AND txn_id='txn1'""")
    con.commit()
    mod.upsert_transaction(con, "plaid", category_rules, budget_rules, "txn1", "acc1", "2026-12-05",
                            -575, "STARBUCKS #123", is_new=False)
    row = con.execute("""SELECT amount_cents FROM transactions
                          WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    check("a modified transaction's own fields (e.g. pending->posted amount) update in place",
          row == (-575,), row)
    bclass = con.execute("""SELECT bucket, field, reviewed FROM budget_classifications
                             WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    check("a modified transaction never re-runs classify_budget -- the operator's own manual "
          "review (reviewed=1) survives untouched",
          bclass == ("Recreational", "Hobbies", 1), bclass)

    mod.delete_transaction(con, "plaid", "txn1")
    row = con.execute("""SELECT 1 FROM transactions
                          WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    bclass = con.execute("""SELECT 1 FROM budget_classifications
                             WHERE source='plaid' AND txn_id='txn1'""").fetchone()
    check("a removed transaction's row is gone", row is None)
    check("its budget_classifications row is gone too, no orphan left behind", bclass is None)
    con.commit()

    print("\n[upsert_transaction: a new row picks up any label correction its payee already taught]")
    mod.fc.set_labels(con, "plaid", "label-teacher", "COSTCO WHSE #99", ["Discretionary"],
                       who="tester")
    con.commit()
    mod.upsert_transaction(con, "plaid", category_rules, budget_rules, "txn2", "acc1",
                            "2026-12-05", -4200, "COSTCO WHSE #99", is_new=True)
    con.commit()
    labels = sorted(r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='plaid' AND txn_id='txn2'").fetchall())
    check("a brand-new transaction from an already-labeled payee is labeled automatically at ingest",
          labels == ["Discretionary"], labels)
    con.execute("""UPDATE transactions SET payee_raw='COSTCO WHSE #99 UPDATED'
                    WHERE source='plaid' AND txn_id='txn2'""")
    con.commit()
    mod.upsert_transaction(con, "plaid", category_rules, budget_rules, "txn2", "acc1",
                            "2026-12-05", -4300, "COSTCO WHSE #99", is_new=False)
    con.commit()
    labels_after = sorted(r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='plaid' AND txn_id='txn2'").fetchall())
    check("a modified (not new) row never re-runs the label hook, same guard budget_classifications "
          "already uses -- still just the one label from ingest, nothing added or removed",
          labels_after == ["Discretionary"], labels_after)

    print("\n[privacy_amount_to_cents: already integer cents, just sign-negated]")
    check("a purchase (Privacy-positive) becomes a negative expense",
          mod.privacy_amount_to_cents(9007) == -9007)
    check("a refund (seen negative in Privacy's own live data) becomes a positive inflow",
          mod.privacy_amount_to_cents(-500) == 500)
    check("zero stays zero", mod.privacy_amount_to_cents(0) == 0)

    print("\n[correlate_privacy: exact match, ambiguous tiebreak, unmatched, and enrichment guards]")
    con.execute("""INSERT INTO accounts (account_id, source, display_name) VALUES ('card1', 'privacy', 'Test Card')
                    ON CONFLICT (source, account_id) DO NOTHING""")
    con.execute("""INSERT INTO accounts (account_id, source, display_name) VALUES ('bank1', 'plaid', 'Checking')
                    ON CONFLICT (source, account_id) DO NOTHING""")
    now = "2026-12-10T00:00:00+00:00"

    def seed(txn_id, source, date, amount_cents, payee, category=None):
        account_id = "card1" if source == "privacy" else "bank1"
        con.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (txn_id, account_id, date, amount_cents, payee, category, source, now))

    # Case 1: a clean 1:1 match, ledger side uncategorized -> should enrich.
    seed("p1", "privacy", "2026-12-05", -1500, "WIDGETCO INC")
    seed("b1", "plaid", "2026-12-06", -1500, "PWP*Privacy 2026-1 NY CARD1234")
    # Case 2: an ambiguous pair -- two same-amount ledger candidates, closer one should win.
    seed("p2", "privacy", "2026-12-01", -2000, "SOME MERCHANT")
    seed("b2a", "plaid", "2026-12-04", -2000, "PWP*Privacy far CARD1234")
    seed("b2b", "plaid", "2026-12-02", -2000, "PWP*Privacy near CARD1234")
    # Case 3: genuinely unmatched -- no ledger row in the window at all.
    seed("p3", "privacy", "2026-12-10", -999, "LONE MERCHANT")
    # Case 4: a ledger row that already has a category -- must not be overwritten even if matched.
    seed("p4", "privacy", "2026-12-08", -300, "ANOTHER MERCHANT")
    seed("b4", "plaid", "2026-12-08", -300, "PWP*Privacy CARD1234", category="Shopping")
    # Case 5: category is still NULL, but the operator already manually reviewed this row --
    # enrichment must not silently overwrite a human decision just because category happens to be NULL.
    seed("p5", "privacy", "2026-12-09", -4000, "WIDGETCO INC")
    seed("b5", "plaid", "2026-12-09", -4000, "PWP*Privacy CARD1234")
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at)
                    VALUES ('plaid', 'b5', 'Personal Care', 'Other', 'manual', 1, ?)""", (now,))
    con.commit()

    category_rules = [("Widgets", "keyword", "widgetco")]
    budget_rules = []
    stats = mod.correlate_privacy(con, category_rules, budget_rules)
    check("exactly 4 matches (p1/b1, p2/b2b, p4/b4, p5/b5), p3 stays unmatched",
          stats["matched"] == 4 and stats["unmatched"] == 1, stats)
    check("the ambiguous pair is flagged as resolved by tiebreak", stats["ambiguous_tiebreak"] == 1, stats)

    row = con.execute("SELECT matched_txn_id FROM transactions WHERE source='privacy' AND txn_id='p1'").fetchone()
    check("p1 is cross-referenced to b1", row == ("b1",), row)
    row = con.execute("SELECT matched_txn_id FROM transactions WHERE source='plaid' AND txn_id='b1'").fetchone()
    check("b1 is cross-referenced back to p1", row == ("p1",), row)
    row = con.execute("SELECT category FROM transactions WHERE source='plaid' AND txn_id='b1'").fetchone()
    check("b1's own category was enriched from Privacy's clearer merchant name",
          row == ("Widgets",), row)

    row = con.execute("SELECT matched_txn_id FROM transactions WHERE source='privacy' AND txn_id='p2'").fetchone()
    check("the ambiguous match picked the closer-date candidate (b2b), not the farther one (b2a)",
          row == ("b2b",), row)
    row = con.execute("SELECT matched_txn_id FROM transactions WHERE source='plaid' AND txn_id='b2a'").fetchone()
    check("the losing candidate (b2a) is left unmatched, not claimed by mistake", row == (None,), row)

    row = con.execute("SELECT matched_txn_id FROM transactions WHERE source='privacy' AND txn_id='p3'").fetchone()
    check("p3 (no ledger candidate at all) stays unmatched, not forced onto a wrong row", row == (None,), row)

    row = con.execute("SELECT matched_txn_id, category FROM transactions WHERE source='plaid' AND txn_id='b4'").fetchone()
    check("b4 is matched (p4/b4) but its pre-existing category ('Shopping') is left untouched",
          row == ("p4", "Shopping"), row)

    row = con.execute("SELECT matched_txn_id, category FROM transactions WHERE source='plaid' AND txn_id='b5'").fetchone()
    check("b5 is matched (p5/b5) even though its category is NULL", row[0] == "p5", row)
    bclass = con.execute("""SELECT bucket, field, reviewed FROM budget_classifications
                             WHERE source='plaid' AND txn_id='b5'""").fetchone()
    check("b5's own manually-reviewed budget_classifications row survives untouched -- "
          "a NULL category alone is not license to overwrite an operator's own review",
          bclass == ("Personal Care", "Other", 1), bclass)

    con.close()

    print("\n[parse_category_reply: numeric-indexed, tolerant of malformed/out-of-range lines]")
    parsed = mod.parse_category_reply(
        "1: Dining | high | coffee shop purchase\n"
        "2: other | low | not sure what this is\n"
        "garbage line with no pipes\n"
        "5: Shopping | high | out of range for a 3-item batch\n",
        3,
    )
    check("a well-formed high-confidence line parses",
          parsed.get(1) == ("Dining", "high", "coffee shop purchase"), parsed)
    check("a well-formed low-confidence/'other' line parses the same way",
          parsed.get(2) == ("other", "low", "not sure what this is"), parsed)
    check("a line with no pipes is skipped, not fatal", 3 not in parsed and len(parsed) == 2, parsed)
    check("a position outside the batch size is dropped even if well-formed", 5 not in parsed, parsed)

    print("\n[propose_categories: classify, auto-apply high-confidence, queue the rest, dedup]")
    tmp_db3 = Path(tempfile.mkdtemp()) / "finance.db"
    mod.fc.FINANCE_DB = tmp_db3
    con3 = mod.fc.connect(readonly=False)
    con3.execute("INSERT INTO accounts (account_id, source, display_name) VALUES ('bank1', 'plaid', 'Checking')")
    cat_rules3 = [("Widgets", "keyword", "widgetco")]
    budget_rules3 = [("Dining", "Entertainment", "Dining Out")]

    def seed3(txn_id, payee):
        con3.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source, created_at)
                        VALUES (?, 'bank1', '2026-12-05', -450, ?, NULL, 'plaid', ?)""", (txn_id, payee, now))
    seed3("ct1", "STARBUCKS #45")
    seed3("ct2", "UNKNOWN MERCHANT XYZ")
    seed3("ct3", "SOME VAGUE SHOP")
    con3.commit()

    def fake_dispatch_ok(payload):
        return {"choices": [{"message": {"content":
            "1: Dining | high | coffee shop purchase\n"
            "2: other | low | cannot tell what this merchant sells\n"}}]}
    mod.call_dispatch = fake_dispatch_ok
    stats = mod.propose_categories(con3, cat_rules3, budget_rules3)
    check("1 auto-applied (high-confidence, specific), 1 queued ('other'), 1 with no verdict",
          stats == {"auto_applied": 1, "queued": 1, "batch_failed": 0, "no_verdict": 1,
                    "confirmation_rejected": 0}, stats)

    row = con3.execute("SELECT category FROM transactions WHERE source='plaid' AND txn_id='ct1'").fetchone()
    check("ct1's category was auto-applied", row == ("Dining",), row)
    bclass = con3.execute("""SELECT bucket, field, reviewed FROM budget_classifications
                              WHERE source='plaid' AND txn_id='ct1'""").fetchone()
    check("ct1's budget_classifications row was refreshed to match the new category",
          bclass == ("Entertainment", "Dining Out", 0), bclass)
    row = con3.execute("SELECT category FROM transactions WHERE source='plaid' AND txn_id='ct2'").fetchone()
    check("ct2's category is left NULL -- a low-confidence/'other' verdict only queues, never guesses",
          row == (None,), row)

    props = {t: (cat, conf, state) for t, cat, conf, state in con3.execute(
        "SELECT txn_id, candidate_category, confidence, state FROM category_proposals").fetchall()}
    check("ct1 is recorded auto_applied", props.get("ct1") == ("Dining", "high", "auto_applied"), props)
    check("ct2 is recorded proposed, queued for a human reply",
          props.get("ct2") == ("other", "low", "proposed"), props)
    check("ct3 (no parseable verdict) gets no row at all -- retried in full next run",
          "ct3" not in props, props)

    pool_ids = {t for _s, t, _p, _a in mod.fc.category_pool(con3)}
    check("ct1/ct2 leave the pool (both now have a category_proposals row); ct3 stays",
          pool_ids == {"ct3"}, pool_ids)

    def fake_dispatch_ct3(payload):
        return {"choices": [{"message": {"content": "1: Shopping | high | general retail\n"}}]}
    mod.call_dispatch = fake_dispatch_ct3
    stats2 = mod.propose_categories(con3, cat_rules3, budget_rules3)
    check("a re-run only classifies the still-unresolved transaction",
          stats2 == {"auto_applied": 1, "queued": 0, "batch_failed": 0, "no_verdict": 0,
                     "confirmation_rejected": 0}, stats2)
    pool_after = {t for _s, t, _p, _a in mod.fc.category_pool(con3)}
    check("the pool is now empty -- dedup prevents re-classification", pool_after == set(), pool_after)
    con3.close()

    print("\n[propose_categories: a batch verdict that fails singleton confirmation is queued, "
          "not auto-applied -- regression test for a real live finding, 1.2.1's own changelog]")
    tmp_db5 = Path(tempfile.mkdtemp()) / "finance.db"
    mod.fc.FINANCE_DB = tmp_db5
    con5 = mod.fc.connect(readonly=False)
    con5.execute("INSERT INTO accounts (account_id, source, display_name) VALUES ('bank1', 'plaid', 'Checking')")
    con5.execute("""INSERT INTO transactions
                    (txn_id, account_id, date, amount_cents, payee_raw, category, source, created_at)
                    VALUES ('ctm1', 'bank1', '2026-12-05', -42489, 'Kia Motors Finance', NULL, 'plaid', ?)""",
                 (now,))
    con5.commit()

    dispatch_calls = []

    def fake_dispatch_mismatch(payload):
        dispatch_calls.append(payload)
        if len(dispatch_calls) == 1:
            # the batch call: a wrong, overconfident verdict -- mirrors the real live finding
            return {"choices": [{"message": {"content": "1: Transfer | high | looks like a reversal\n"}}]}
        # the singleton confirmation call: the correct verdict
        return {"choices": [{"message": {"content":
            "1: Auto & Transport:Car Payment | high | car loan payment\n"}}]}
    mod.call_dispatch = fake_dispatch_mismatch
    stats4 = mod.propose_categories(con5, cat_rules3, budget_rules3)
    check("the mismatched verdict is NOT auto-applied -- it's queued instead",
          stats4 == {"auto_applied": 0, "queued": 1, "batch_failed": 0, "no_verdict": 0,
                     "confirmation_rejected": 1}, stats4)
    row = con5.execute("SELECT category FROM transactions WHERE source='plaid' AND txn_id='ctm1'").fetchone()
    check("the real transaction's category is left NULL, not wrongly set to 'Transfer'",
          row == (None,), row)
    prop = con5.execute("""SELECT candidate_category, state FROM category_proposals
                            WHERE source='plaid' AND txn_id='ctm1'""").fetchone()
    check("the rejected batch verdict is still recorded for review, as 'proposed' not 'auto_applied'",
          prop == ("Transfer", "proposed"), prop)
    check("exactly 2 dispatch calls were made -- one batch call, one singleton confirmation",
          len(dispatch_calls) == 2, len(dispatch_calls))
    con5.close()

    print("\n[propose_categories: a dispatch failure is isolated, not fatal]")
    tmp_db4 = Path(tempfile.mkdtemp()) / "finance.db"
    mod.fc.FINANCE_DB = tmp_db4
    con4 = mod.fc.connect(readonly=False)
    con4.execute("INSERT INTO accounts (account_id, source, display_name) VALUES ('bank1', 'plaid', 'Checking')")
    con4.execute("""INSERT INTO transactions
                    (txn_id, account_id, date, amount_cents, payee_raw, category, source, created_at)
                    VALUES ('ctf1', 'bank1', '2026-12-05', -100, 'FAILCO', NULL, 'plaid', ?)""", (now,))
    con4.commit()

    def fake_dispatch_boom(payload):
        raise OSError("dispatch unreachable")
    mod.call_dispatch = fake_dispatch_boom
    stats3 = mod.propose_categories(con4, cat_rules3, budget_rules3)
    check("a dispatch failure returns batch_failed, never raises",
          stats3 == {"auto_applied": 0, "queued": 0, "batch_failed": 1, "no_verdict": 0,
                     "confirmation_rejected": 0}, stats3)
    count = con4.execute("SELECT COUNT(*) FROM category_proposals").fetchone()[0]
    check("a failed batch writes nothing, so it's retried in full next run", count == 0, count)
    con4.close()

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
