#!/usr/bin/env python3
# Version: 1.9.0
#
# 1.9.0 (2026-12-12) — coverage for hermes_finance_common.py 1.9.0's fuzzy normalize_payee(): a
# new digit-run-collapsing section proves two real, differently-coded transactions from the same
# merchant (the live PSYCHIATRIC & PSYCHOLOGI example) normalize to the identical key, a single
# digit survives untouched, and None/whitespace handling is unchanged. New sections for
# apply_correction_retroactively()/apply_labels_retroactively() prove the rewritten Python-side
# equality check still matches siblings whose embedded transaction/store code differs from the
# taught payee's, while every pre-existing fixture in both sections (none of which use embedded
# digit codes) keeps passing with its original expected counts unchanged.
#
# 1.8.0 (2026-12-12) — coverage for hermes_finance_common.py 1.8.0's rescan_corrections() fix
# (a real bug found live: a sibling's own pending category_proposals row stayed stuck in the AI
# Review queue after a re-scan, even once its stored category already matched the just-taught
# correction). Three new fixture rows in the same rescan_corrections() section: rs4 (category
# already matches the correction, proposal still 'proposed' -- proves the proposal resolves and
# counts as touched, reviewed=1/classified_by='rescan', even with zero category change), rs5 (a
# proposal already 'approved' before this rescan runs -- proves it's left alone, not re-counted,
# decided_at untouched), rs6 (no correction taught for its payee at all -- proves an unrelated
# payee's pending proposal is never swept up just because another payee's resolved in the same
# pass). Both pre-existing rescan_corrections() calls in this file updated for the function's new
# three-value return (categories_changed, labels_changed, proposals_resolved), asserting 0
# resolved for both since neither of their rows ever had a category_proposals entry at all.
#
# 1.7.0 (2026-12-11) — coverage for 1.7.0's freeform metadata labels: known_labels() (DEFAULT_LABELS
# always present), set_labels() (full-replace-plus-teach, reports change/no-change correctly),
# find_label_correction() (substring precedence, returns every label ever taught for the winning
# payee, not just the current set), get_labels_for_transactions() (batched, every requested pair
# present), add_labels() (additive only, never teaches), apply_labels_retroactively() (same
# never-reviewed/never-proposed scope apply_correction_retroactively() already has), and
# rescan_corrections() (can overwrite an already-reviewed row, by design; leaves an untouched row
# exactly alone). rescan_corrections()'s own section repoints mod.FINANCE_DB at a second, fresh
# temp file first -- it's the one function here that scans every transaction unconditionally, so
# it needs isolation from every earlier section's accumulated state (same file every prior check
# in this suite shares) to keep its counts exact.
#
# 1.6.1 (2026-12-11) — updated for hermes_finance_common.py 1.6.1: set_category_correction() now
# takes the caller's connection (fixed a self-deadlock, see that file's own changelog) instead of
# opening its own, so every call here now opens a connection first and passes it through.
#
# 1.6.0 (2026-12-10) — coverage for 1.6.0's new correction cache: set_category_correction()/
# find_category_correction() (exact match, substring match, longest-match-wins over a shorter
# generic correction, upsert-in-place, blank payee is a no-op), classify_category() (correction
# wins over the static rule chain, falls back to it, None when neither hits),
# apply_category() (moved here verbatim from tools/hermes-finance-sync.py -- same assertions that
# file's own test suite already had for it, just re-homed), and
# apply_correction_retroactively() (fixes every other never-proposed NULL-category row sharing the
# same normalized payee, skips the caller's own row via `skip`, leaves an already-categorized row
# and a row with a pending category_proposals entry untouched, returns 0 for no match).
#
# 1.5.1 (2026-12-10) — coverage for 1.5.1's new category_pool() exclusion: a Privacy funding-pull
# line (`PWP*Privacy...`) is kept out of the pool even though it's uncategorized and
# never-proposed, the same live-verified finding tools/hermes_finance_common.py's own 1.5.1
# changelog describes.
#
# 1.5.0 (2026-12-10) — coverage for 1.5.0's sanitize_llm_input() (verbatim-copied, so just a
# sanity check, not a re-derivation) and category_pool(): an uncategorized/never-proposed
# transaction is in the pool, an already-categorized one is excluded, and -- the dedup case that
# actually matters -- an uncategorized transaction that already has ANY category_proposals row
# (even a low-confidence 'proposed' one) is excluded too, the mechanism that keeps the pool
# shrinking run over run instead of re-asking forever.
#
# 1.4.0 (2026-12-10) — coverage for 1.4.0's new sync_state table and get_sync_watermark()/
# set_sync_watermark(), the two functions tools/hermes-finance-sync.py's Privacy.com half relies on
# for a cursor-less source.
#
# 1.3.0 (2026-12-10) — coverage for 1.3.0's get_plaid_items()/update_plaid_sync_state(), the two
# functions tools/hermes-finance-sync.py relies on to find linked items and advance their cursor.
#
# 1.2.0 (2026-12-09) — coverage for 1.2.0's new plaid_items table and record_plaid_item():
# confirms the table exists after connect(), that a first link inserts the vault-item-name
# reference (never a token value -- this table deliberately never holds one), and that re-linking
# the same institution_slug replaces its row rather than accumulating duplicates.
#
# 1.1.0 (2026-11-23) — checks for 1.1.0's new budget-bucket layer: load_budget_buckets(),
# classify_budget_rule(), normalize_payee(), find_reviewed_match(), classify_budget(),
# connect()'s schema creation, and set_budget_classification()'s upsert. The DB-dependent checks
# point FINANCE_DB at a temp file (monkeypatched on the loaded module, same technique
# load_categories()'s path argument already uses for file isolation) — still pure stdlib, no
# network, no fleet node, no real finance.db ever touched.
#
# 1.0.0 (2026-11-22) — initial offline checks for tools/hermes_finance_common.py 1.0.0
# (load_categories()/categorize_transaction(), FINANCE_TRACKER_DESIGN.md §6, S47c). Pure stdlib,
# no network, no model, no service — same guarantee every other test file in this repo states.
# Mirrors infra/hermes-market-sync/tests/test_hermes_market_sync.py's own test_tags() shape, the
# direct precedent this module's load_categories() was written to match.
#
# Run: python3 infra/hermes-finance-sync/tests/test_hermes_finance_common.py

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
    spec = importlib.util.spec_from_file_location("finance_common_under_test", TOOLS / "hermes_finance_common.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()

    print("\n[load_categories: a missing file is a named problem, not a silent empty list]")
    missing = Path(tempfile.mkdtemp()) / "does-not-exist.yaml"
    rules, bad = mod.load_categories(missing)
    check("no rules from a missing file", rules == [])
    check("the missing path is named in bad", len(bad) == 1 and str(missing) in bad[0], bad)

    print("\n[load_categories: well-formed, malformed, and edge-case lines]")
    tmpdir = Path(tempfile.mkdtemp())
    cat_path = tmpdir / "categories.yaml"
    cat_path.write_text(
        "# a comment, ignored\n"
        "\n"
        "Groceries | keyword | whole foods\n"
        "Dining | keyword | starbucks\n"
        "Transfer | keyword | online xfer\n"
        "Bogus | notareal | something\n"
        "a line with no pipes at all\n"
        "| keyword | empty category\n"
        "Empty Pattern | keyword | \n"
        "Too | Many | Parts | Here\n",
        encoding="utf-8",
    )
    rules, bad = mod.load_categories(cat_path)
    check("exactly the three well-formed rules parse, in file order",
          rules == [("Groceries", "keyword", "whole foods"),
                    ("Dining", "keyword", "starbucks"),
                    ("Transfer", "keyword", "online xfer")],
          rules)
    check("an unknown match_type is reported with its line number",
          any("line 6" in b and "notareal" in b for b in bad), bad)
    check("a pipe-less line is reported", any("line 7" in b for b in bad), bad)
    check("an empty category is rejected, not added as a blank-category rule",
          any("line 8" in b for b in bad) and not any(r[0] == "" for r in rules), bad)
    check("an empty pattern is rejected, not added as an always-match rule",
          any("line 9" in b for b in bad) and not any(r[2] == "" for r in rules), bad)
    check("a line with the wrong number of parts is rejected",
          any("line 10" in b for b in bad), bad)
    check("every malformed line is reported, none silently dropped", len(bad) == 5, bad)

    print("\n[load_categories: default path is anchored to this module's own location]")
    check("DEFAULT_CATEGORIES_PATH is absolute, not a bare relative string",
          mod.DEFAULT_CATEGORIES_PATH.is_absolute(), mod.DEFAULT_CATEGORIES_PATH)
    check("it points at infra/hermes-finance-sync/categories.yaml under this repo",
          mod.DEFAULT_CATEGORIES_PATH == REPO / "infra" / "hermes-finance-sync" / "categories.yaml",
          mod.DEFAULT_CATEGORIES_PATH)

    print("\n[the real committed categories.yaml parses clean]")
    real_rules, real_bad = mod.load_categories()
    check("the committed seed file parses with no complaints", not real_bad, real_bad)
    check("it is non-empty", len(real_rules) > 0, len(real_rules))
    check("Transfer is present and load-bearing (§6: excluded from income/expense totals)",
          any(c == "Transfer" for c, _mt, _p in real_rules), real_rules)

    print("\n[categorize_transaction: first match wins, in rule order]")
    sample = [("Groceries", "keyword", "whole foods"), ("Shopping", "keyword", "whole")]
    check("the FIRST matching rule wins even though a later rule also matches",
          mod.categorize_transaction("WHOLE FOODS MARKET #123", sample) == "Groceries")
    check("matching is case-insensitive",
          mod.categorize_transaction("whole foods market", sample) == "Groceries")
    check("no match returns None, never a default category",
          mod.categorize_transaction("some unrelated merchant", sample) is None)
    check("empty text returns None", mod.categorize_transaction("", sample) is None)
    check("None text returns None", mod.categorize_transaction(None, sample) is None)
    check("an empty rules list returns None", mod.categorize_transaction("anything", []) is None)

    print("\n[load_budget_buckets: a missing file is a named problem, not a silent empty list]")
    missing = Path(tempfile.mkdtemp()) / "does-not-exist.yaml"
    rules, bad = mod.load_budget_buckets(missing)
    check("no rules from a missing file", rules == [])
    check("the missing path is named in bad", len(bad) == 1 and str(missing) in bad[0], bad)

    print("\n[load_budget_buckets: well-formed, malformed, and edge-case lines]")
    tmpdir = Path(tempfile.mkdtemp())
    bb_path = tmpdir / "budget_buckets.yaml"
    bb_path.write_text(
        "# a comment, ignored\n"
        "\n"
        "Groceries | Groceries | Food\n"
        "Home:Mortgage | Housing | Mortgage\n"
        "Credit Card Payment | Debt & Monthly Obligations | Credit Card Debt\n"
        "Bogus | Not A Real Bucket | Something\n"
        "a line with no pipes at all\n"
        "| Housing | empty category\n"
        "Empty Field | Housing | \n"
        "Too | Many | Parts | Here\n",
        encoding="utf-8",
    )
    rules, bad = mod.load_budget_buckets(bb_path)
    check("exactly the three well-formed rules parse, in file order",
          rules == [("Groceries", "Groceries", "Food"),
                    ("Home:Mortgage", "Housing", "Mortgage"),
                    ("Credit Card Payment", "Debt & Monthly Obligations", "Credit Card Debt")],
          rules)
    check("an unknown bucket is reported with its line number",
          any("line 6" in b and "Not A Real Bucket" in b for b in bad), bad)
    check("a pipe-less line is reported", any("line 7" in b for b in bad), bad)
    check("an empty category is rejected", any("line 8" in b for b in bad), bad)
    check("an empty field is rejected", any("line 9" in b for b in bad), bad)
    check("a line with the wrong number of parts is rejected", any("line 10" in b for b in bad), bad)
    check("every malformed line is reported, none silently dropped", len(bad) == 5, bad)

    print("\n[load_budget_buckets: default path is anchored, and the real committed file parses clean]")
    check("DEFAULT_BUDGET_BUCKETS_PATH is absolute, not a bare relative string",
          mod.DEFAULT_BUDGET_BUCKETS_PATH.is_absolute(), mod.DEFAULT_BUDGET_BUCKETS_PATH)
    check("it points at infra/hermes-finance-sync/budget_buckets.yaml under this repo",
          mod.DEFAULT_BUDGET_BUCKETS_PATH == REPO / "infra" / "hermes-finance-sync" / "budget_buckets.yaml",
          mod.DEFAULT_BUDGET_BUCKETS_PATH)
    real_budget_rules, real_bad_buckets = mod.load_budget_buckets()
    check("the committed mapping file parses with no complaints", not real_bad_buckets, real_bad_buckets)
    check("it is non-empty", len(real_budget_rules) > 0, len(real_budget_rules))
    check("Transfer is absent -- handled in code (classify_budget), never as a mapping line",
          not any(c == "Transfer" for c, _b, _f in real_budget_rules), real_budget_rules)

    print("\n[classify_budget_rule: first match wins, in rule order; no match is (None, None)]")
    bsample = [("Groceries", "Groceries", "Food"), ("Shopping:Clothing", "Personal Care", "Clothing")]
    check("the first matching rule wins", mod.classify_budget_rule("Groceries", bsample) == ("Groceries", "Food"))
    check("an unmapped category returns (None, None)",
          mod.classify_budget_rule("Cash & ATM", bsample) == (None, None))
    check("a falsy category returns (None, None)", mod.classify_budget_rule(None, bsample) == (None, None))
    check("an empty rules list returns (None, None)", mod.classify_budget_rule("Groceries", []) == (None, None))

    print("\n[normalize_payee: lowercase + trim, never raises on None]")
    check("trims and lowercases", mod.normalize_payee("  AMAZON.com  ") == "amazon.com")
    check("None becomes empty string", mod.normalize_payee(None) == "")

    print("\n[normalize_payee: digit-run collapsing, 1.9.0 -- same real merchant, different "
          "embedded transaction/date code]")
    p1 = mod.normalize_payee(
        "DEBIT CARD PURCHASE PSYCHIATRIC & PSYCHOLOGI919-479-1600 NC04142501048019700043 (Cash)")
    p2 = mod.normalize_payee(
        "DEBIT CARD PURCHASE PSYCHIATRIC & PSYCHOLOGI919-479-1600 NC03042501048019700043 (Cash)")
    check("two real transactions differing only by an embedded transaction/date code normalize "
          "to the SAME key", p1 == p2)
    check("the collapsed key still reads as the real merchant, not just digits-stripped-to-empty",
          "psychiatric" in p1 and "psychologi" in p1)
    check("a single digit survives untouched (\"7-Eleven\" stays \"7-eleven\", not collapsed)",
          mod.normalize_payee("7-Eleven") == "7-eleven")
    check("a 2+ digit run inside an otherwise-short payee still collapses",
          mod.normalize_payee("Store #42 Central") == "store # central")
    check("digit-collapsing still trims/lowercases and never raises on None",
          mod.normalize_payee(None) == "" and mod.normalize_payee("  Foo123  ") == "foo")

    print("\n[connect(): idempotent schema creation against a temp finance.db]")
    tmp_db = Path(tempfile.mkdtemp()) / "finance.db"
    mod.FINANCE_DB = tmp_db
    con = mod.connect(readonly=False)
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    check("accounts/transactions/budget_classifications/plaid_items/sync_state all exist",
          {"accounts", "transactions", "budget_classifications", "plaid_items", "sync_state"}
          <= tables, tables)
    con.close()
    con2 = mod.connect(readonly=False)  # re-running must not fail on existing tables
    check("connecting again against the same file does not raise", con2 is not None)
    con2.close()

    def seed_transaction(con, txn_id, payee, category="Shopping"):
        now = "2026-11-23T00:00:00+00:00"
        con.execute("""INSERT INTO accounts (account_id, source, display_name) VALUES (?,?,?)
                        ON CONFLICT (source, account_id) DO NOTHING""",
                    ("acct1", "test", "Test Account"))
        con.execute("""INSERT INTO transactions
                        (txn_id, account_id, date, amount_cents, payee_raw, category, source, created_at)
                        VALUES (?, 'acct1', '2026-11-23', -500, ?, ?, 'test', ?)""",
                    (txn_id, payee, category, now))

    print("\n[find_reviewed_match / classify_budget: the reviewed-match (RAG) layer]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "t1", "WHOLE FOODS MARKET #123")
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at)
                    VALUES ('test', 't1', 'Groceries', 'Food', 'manual', 1, '2026-11-23T00:00:00+00:00')""")
    con.commit()
    check("an exact normalized payee match is found",
          mod.find_reviewed_match(con, "whole foods market #123") == ("Groceries", "Food"))
    check("a containing payee (substring) also matches",
          mod.find_reviewed_match(con, "WHOLE FOODS MARKET #123 EXTRA TEXT") == ("Groceries", "Food"))
    check("an unrelated payee finds nothing", mod.find_reviewed_match(con, "Some Other Merchant") is None)
    check("a falsy payee finds nothing", mod.find_reviewed_match(con, "") is None)

    brules = [("Shopping", "Entertainment", "Other")]
    check("classify_budget: Transfer is excluded outright, reviewed=1",
          mod.classify_budget(con, "Transfer", "Online Transfer To Savings", brules)
          == (None, None, "excluded", 1))
    check("classify_budget: a reviewed match wins over the static rule chain",
          mod.classify_budget(con, "Shopping", "whole foods market #123", brules)
          == ("Groceries", "Food", "reviewed_match", 1))
    check("classify_budget: falls back to the static rule chain, reviewed=0",
          mod.classify_budget(con, "Shopping", "Some Other Merchant", brules)
          == ("Entertainment", "Other", "rule", 0))
    check("classify_budget: neither hits -> unclassified, flagged for review",
          mod.classify_budget(con, "Cash & ATM", "Some Other Merchant", brules)
          == (None, None, "unclassified", 0))
    con.close()

    print("\n[set_budget_classification: upserts, and a fix always stamps reviewed_at]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "t2", "Chewy.com")
    con.commit()
    con.close()
    mod.set_budget_classification("t2", "test", "Child & Dependent Care", "Other Obligations", True)
    con = mod.connect(readonly=True)
    row = con.execute("""SELECT bucket, field, classified_by, reviewed, reviewed_at
                          FROM budget_classifications WHERE source='test' AND txn_id='t2'""").fetchone()
    con.close()
    check("the first write inserts a manual, reviewed row",
          row[:4] == ("Child & Dependent Care", "Other Obligations", "manual", 1) and row[4], row)
    mod.set_budget_classification("t2", "test", "Personal Care", "Clothing", False)
    con = mod.connect(readonly=True)
    row2 = con.execute("""SELECT bucket, field, reviewed, reviewed_at
                           FROM budget_classifications WHERE source='test' AND txn_id='t2'""").fetchone()
    con.close()
    check("a second write updates the same row rather than inserting a new one",
          row2 == ("Personal Care", "Clothing", 0, None), row2)

    print("\n[record_plaid_item: upserts on institution_slug, never stores a secret]")
    con = mod.connect(readonly=False)
    con.close()
    mod.record_plaid_item("item_abc", "wells-fargo", "Wells Fargo", "plaid-item-wells-fargo")
    con = mod.connect(readonly=True)
    row = con.execute("""SELECT item_id, institution_name, vault_item FROM plaid_items
                          WHERE institution_slug='wells-fargo'""").fetchone()
    con.close()
    check("the first link inserts a row with the vault item name, not any token value",
          row == ("item_abc", "Wells Fargo", "plaid-item-wells-fargo"), row)
    mod.record_plaid_item("item_xyz", "wells-fargo", "Wells Fargo", "plaid-item-wells-fargo")
    con = mod.connect(readonly=True)
    rows = con.execute("""SELECT item_id FROM plaid_items
                           WHERE institution_slug='wells-fargo'""").fetchall()
    con.close()
    check("re-linking the same institution replaces its row rather than duplicating it",
          rows == [("item_xyz",)], rows)

    print("\n[get_plaid_items / update_plaid_sync_state: what tools/hermes-finance-sync.py relies on]")
    mod.record_plaid_item("item_sync1", "fidelity", "Fidelity", "plaid-item-fidelity")
    items = {i["institution_slug"]: i for i in mod.get_plaid_items()}
    check("wells-fargo (from the earlier record_plaid_item calls) and fidelity are both present",
          {"wells-fargo", "fidelity"} <= set(items), items)
    check("a freshly-linked item's cursor/last_synced_at are both still unset",
          items["fidelity"]["transactions_cursor"] is None
          and items["fidelity"]["last_synced_at"] is None, items["fidelity"])
    check("no access_token or vault secret field is returned, only vault_item's name",
          items["fidelity"]["vault_item"] == "plaid-item-fidelity"
          and "access_token" not in items["fidelity"], items["fidelity"])
    mod.update_plaid_sync_state("item_sync1", "cursor-abc-123")
    items = {i["institution_slug"]: i for i in mod.get_plaid_items()}
    check("the cursor is advanced and last_synced_at is stamped",
          items["fidelity"]["transactions_cursor"] == "cursor-abc-123"
          and items["fidelity"]["last_synced_at"] is not None, items["fidelity"])
    check("a second item's row (item_id stays the real key) is untouched by the first's update",
          items["wells-fargo"]["transactions_cursor"] is None, items["wells-fargo"])

    print("\n[get_sync_watermark / set_sync_watermark: the cursor-less-source equivalent]")
    check("an unseen (source, account_id) has no watermark yet",
          mod.get_sync_watermark("privacy", "privacy-com-api") is None)
    mod.set_sync_watermark("privacy", "privacy-com-api", "2026-12-01T00:00:00Z")
    check("the watermark is readable right after being set",
          mod.get_sync_watermark("privacy", "privacy-com-api") == "2026-12-01T00:00:00Z")
    mod.set_sync_watermark("privacy", "privacy-com-api", "2026-12-05T00:00:00Z")
    check("setting it again advances the same row rather than duplicating it",
          mod.get_sync_watermark("privacy", "privacy-com-api") == "2026-12-05T00:00:00Z")
    check("a different (source, account_id) pair stays independent",
          mod.get_sync_watermark("plaid", "privacy-com-api") is None)

    print("\n[sanitize_llm_input: strips non-printables, truncates]")
    check("printable text passes through unchanged",
          mod.sanitize_llm_input("Whole Foods #123") == "Whole Foods #123")
    check("a newline is preserved", mod.sanitize_llm_input("line1\nline2") == "line1\nline2")
    check("a non-printable control character is replaced with a space",
          mod.sanitize_llm_input("abc\x00def") == "abc def")
    check("truncates past max_len", mod.sanitize_llm_input("x" * 10, max_len=4) == "xxxx")

    print("\n[category_pool: still-uncategorized, never-before-classified transactions]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "cp1", "Uncategorized Merchant A", category=None)
    seed_transaction(con, "cp2", "Uncategorized Merchant B", category=None)
    seed_transaction(con, "cp3", "Already Categorized", category="Dining")
    seed_transaction(con, "cp4", "PWP*Privacy 2026-1 NY CARD1234", category=None)
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state, proposed_at)
                    VALUES ('test', 'cp2', 'other', 'low confidence', 'low', 'proposed',
                            '2026-12-10T00:00:00+00:00')""")
    con.commit()
    pool_ids = {(s, t) for s, t, _payee, _amount in mod.category_pool(con)}
    check("an uncategorized, never-proposed transaction is in the pool",
          ("test", "cp1") in pool_ids, pool_ids)
    check("an already-categorized transaction is excluded", ("test", "cp3") not in pool_ids, pool_ids)
    check("an uncategorized but already-proposed (even low-confidence) transaction is excluded",
          ("test", "cp2") not in pool_ids, pool_ids)
    check("a Privacy funding-pull line is excluded even though uncategorized and never-proposed "
          "-- correlate_privacy()'s own domain, not the LLM's to guess at",
          ("test", "cp4") not in pool_ids, pool_ids)
    con.close()

    print("\n[set_category_correction / find_category_correction: the correction cache]")
    con = mod.connect(readonly=False)
    mod.set_category_correction(con, "Whole Foods Market #456", "Groceries")
    con.commit()
    con.close()
    con = mod.connect(readonly=True)
    check("an exact normalized payee match is found",
          mod.find_category_correction(con, "whole foods market #456") == "Groceries")
    check("a containing payee (substring) also matches",
          mod.find_category_correction(con, "WHOLE FOODS MARKET #456 EXTRA TEXT") == "Groceries")
    check("an unrelated payee finds nothing",
          mod.find_category_correction(con, "Some Other Merchant") is None)
    check("a falsy payee finds nothing", mod.find_category_correction(con, "") is None)
    con.close()

    con = mod.connect(readonly=False)
    mod.set_category_correction(con, "Amazon", "Shopping")
    mod.set_category_correction(con, "Amazon Prime Video", "Entertainment")
    con.commit()
    con.close()
    con = mod.connect(readonly=True)
    check("the longest matching correction wins over a shorter, more generic one",
          mod.find_category_correction(con, "Amazon Prime Video Monthly Charge") == "Entertainment")
    con.close()

    con = mod.connect(readonly=False)
    mod.set_category_correction(con, "Whole Foods Market #456", "Dining")  # changed mind
    con.commit()
    con.close()
    con = mod.connect(readonly=True)
    check("re-setting the same payee updates in place, not a second row",
          mod.find_category_correction(con, "whole foods market #456") == "Dining")
    con.close()

    con = mod.connect(readonly=False)
    before_count = con.execute("SELECT COUNT(*) FROM category_corrections").fetchone()[0]
    mod.set_category_correction(con, "   ", "Groceries")
    con.commit()
    con.close()
    con = mod.connect(readonly=True)
    after_count = con.execute("SELECT COUNT(*) FROM category_corrections").fetchone()[0]
    con.close()
    check("a blank/whitespace-only payee is a no-op, not an error or a junk row",
          after_count == before_count, (before_count, after_count))

    print("\n[classify_category: the correction cache wins over the static rule chain]")
    crules = [("Shopping", "keyword", "whole foods")]
    con = mod.connect(readonly=False)
    mod.set_category_correction(con, "Whole Foods Market #789", "Groceries")
    con.commit()
    con.close()
    con = mod.connect(readonly=True)
    check("a corrected payee returns the correction, not the static rule's verdict",
          mod.classify_category(con, "whole foods market #789", crules) == "Groceries")
    check("an uncorrected payee falls back to the static rule chain",
          mod.classify_category(con, "Whole Foods Market Other", crules) == "Shopping")
    check("neither corrected nor rule-matched returns None",
          mod.classify_category(con, "Some Unrelated Merchant", crules) is None)
    con.close()

    print("\n[apply_category: sets transactions.category, refreshes budget_classifications unless reviewed]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "ac1", "New Merchant Inc", category=None)
    con.commit()
    mod.apply_category(con, "test", "ac1", "New Merchant Inc", "Shopping", brules)
    con.commit()
    row = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ac1'").fetchone()
    check("the transaction's category is set", row == ("Shopping",), row)
    bc_row = con.execute("""SELECT bucket, field, classified_by, reviewed
                             FROM budget_classifications WHERE source='test' AND txn_id='ac1'""").fetchone()
    check("budget_classifications is refreshed to match (rule match, unreviewed)",
          bc_row == ("Entertainment", "Other", "rule", 0), bc_row)

    seed_transaction(con, "ac2", "Reviewed Merchant", category=None)
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
                    VALUES ('test', 'ac2', 'Personal Care', 'Clothing', 'manual', 1,
                            '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00')""")
    con.commit()
    mod.apply_category(con, "test", "ac2", "Reviewed Merchant", "Shopping", brules)
    con.commit()
    row2 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ac2'").fetchone()
    check("the transaction's category is still set even when budget_classifications is reviewed",
          row2 == ("Shopping",), row2)
    bc_row2 = con.execute("""SELECT bucket, field, reviewed
                              FROM budget_classifications WHERE source='test' AND txn_id='ac2'""").fetchone()
    check("an operator-reviewed budget_classifications row is left untouched",
          bc_row2 == ("Personal Care", "Clothing", 1), bc_row2)
    con.close()

    print("\n[apply_correction_retroactively: bulk-fixes every other never-proposed transaction "
          "sharing the same payee]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "ar1", "Trader Joes #10", category=None)
    seed_transaction(con, "ar2", "Trader Joes #10", category=None)
    seed_transaction(con, "ar3", "Trader Joes #10", category="Already Set")
    seed_transaction(con, "ar4", "Trader Joes #10", category=None)
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state, proposed_at)
                    VALUES ('test', 'ar4', 'other', 'low confidence', 'low', 'proposed',
                            '2026-12-10T00:00:00+00:00')""")
    con.commit()
    fixed = mod.apply_correction_retroactively(con, "Trader Joes #10", "Groceries", brules,
                                                skip={("test", "ar1")})
    con.commit()
    check("exactly one row is fixed -- ar1 is skipped (applied directly by the caller), ar3 "
          "already had a category, ar4 has a pending proposal",
          fixed == 1, fixed)
    row_ar1 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ar1'").fetchone()
    check("ar1 (skipped) is untouched by this sweep", row_ar1 == (None,), row_ar1)
    row_ar2 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ar2'").fetchone()
    check("ar2 got the correction applied", row_ar2 == ("Groceries",), row_ar2)
    row_ar3 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ar3'").fetchone()
    check("ar3 (already categorized) is untouched", row_ar3 == ("Already Set",), row_ar3)
    row_ar4 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ar4'").fetchone()
    check("ar4 (has a pending category_proposals row) is untouched, left for the human to resolve",
          row_ar4 == (None,), row_ar4)
    check("a payee with no matching rows returns 0, not an error",
          mod.apply_correction_retroactively(con, "Totally Unrelated Payee", "X", brules) == 0)
    con.close()

    print("\n[apply_correction_retroactively: 1.9.0 digit-run collapsing -- same merchant, "
          "different embedded transaction code, still matched]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "ad1",
                      "DEBIT CARD PURCHASE PSYCHIATRIC & PSYCHOLOGI919-479-1600 "
                      "NC04142501048019700043 (Cash)", category=None)
    seed_transaction(con, "ad2",
                      "DEBIT CARD PURCHASE PSYCHIATRIC & PSYCHOLOGI919-479-1600 "
                      "NC03042501048019700043 (Cash)", category=None)
    con.commit()
    digit_fixed = mod.apply_correction_retroactively(
        con, "DEBIT CARD PURCHASE PSYCHIATRIC & PSYCHOLOGI919-479-1600 "
             "NC05062501048019700043 (Cash)", "Healthcare", brules)
    con.commit()
    check("a THIRD differently-coded payee_raw still matches both never-reviewed siblings, "
          "since normalize_payee() now collapses the embedded code", digit_fixed == 2, digit_fixed)
    row_ad1 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ad1'").fetchone()
    row_ad2 = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='ad2'").fetchone()
    check("both siblings got the correction applied despite neither sharing the taught payee's "
          "exact embedded code", row_ad1 == ("Healthcare",) and row_ad2 == ("Healthcare",),
          (row_ad1, row_ad2))
    con.close()

    print("\n[known_labels / set_labels / find_label_correction / get_labels_for_transactions: "
          "freeform metadata labels]")
    con = mod.connect(readonly=False)
    defaults = mod.known_labels(con)
    check("DEFAULT_LABELS all show up even with nothing in the database yet",
          set(mod.DEFAULT_LABELS) <= set(defaults), defaults)
    seed_transaction(con, "lb1", "Costco Wholesale #55")
    con.commit()
    changed = mod.set_labels(con, "test", "lb1", "Costco Wholesale #55",
                              ["Dad Expenses", "Discretionary"], who="tester")
    con.commit()
    check("set_labels reports a change when the set actually changes", changed is True, changed)
    lb1_labels = sorted(r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='lb1'").fetchall())
    check("both labels landed on the transaction",
          lb1_labels == ["Dad Expenses", "Discretionary"], lb1_labels)
    changed_again = mod.set_labels(con, "test", "lb1", "Costco Wholesale #55",
                                    ["Dad Expenses", "Discretionary"], who="tester")
    con.commit()
    check("setting the identical set again reports no change", changed_again is False, changed_again)
    mod.set_labels(con, "test", "lb1", "Costco Wholesale #55", ["Gavin Expenses"], who="tester")
    con.commit()
    lb1_labels2 = sorted(r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='lb1'").fetchall())
    check("set_labels REPLACES the set -- the two dropped labels are gone, only the new one remains",
          lb1_labels2 == ["Gavin Expenses"], lb1_labels2)
    hit = mod.find_label_correction(con, "Costco Wholesale #55 Gas")
    check("find_label_correction matches a substring superset of the taught payee, same precedence "
          "find_category_correction() uses, and returns every label that payee ever taught "
          "(both Dad Expenses/Discretionary from the first set_labels call, and Gavin Expenses "
          "from the second -- teaching is add-only, a removed label is never un-taught)",
          set(hit) == {"Dad Expenses", "Discretionary", "Gavin Expenses"}, hit)
    check("an unrelated payee has no label correction", mod.find_label_correction(con, "Nobody Here") == [])
    seed_transaction(con, "lb2", "Unrelated Merchant")
    con.commit()
    batch = mod.get_labels_for_transactions(con, [("test", "lb1"), ("test", "lb2"),
                                                   ("test", "doesnotexist")])
    check("get_labels_for_transactions returns every requested pair, even ones with no labels",
          set(batch) == {("test", "lb1"), ("test", "lb2"), ("test", "doesnotexist")}, batch)
    check("lb1's batched labels match a direct lookup",
          batch[("test", "lb1")] == ["Gavin Expenses"], batch)
    check("lb2 (never labeled) comes back empty, not missing",
          batch[("test", "lb2")] == [], batch)
    con.close()

    print("\n[add_labels: additive only, no teaching]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "al1", "Add Labels Merchant")
    con.commit()
    added = mod.add_labels(con, "test", "al1", ["Discretionary"], "correction")
    con.commit()
    check("the first add reports a change", added is True, added)
    added_again = mod.add_labels(con, "test", "al1", ["Discretionary"], "correction")
    con.commit()
    check("adding a label the transaction already has reports no change",
          added_again is False, added_again)
    mod.add_labels(con, "test", "al1", ["Dad Expenses"], "correction")
    con.commit()
    al1_labels = sorted(r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='al1'").fetchall())
    check("a second add_labels call ADDS to the existing set rather than replacing it",
          al1_labels == ["Dad Expenses", "Discretionary"], al1_labels)
    taught = con.execute(
        "SELECT COUNT(*) FROM label_corrections WHERE payee_norm = ?",
        (mod.normalize_payee("Add Labels Merchant"),)).fetchone()[0]
    check("add_labels never teaches the correction cache, unlike set_labels", taught == 0, taught)
    con.close()

    print("\n[apply_labels_retroactively: additive sweep over never-reviewed, never-proposed siblings]")
    con = mod.connect(readonly=False)
    seed_transaction(con, "lr1", "Target Store T-1234", category=None)
    seed_transaction(con, "lr2", "Target Store T-1234", category=None)
    seed_transaction(con, "lr3", "Target Store T-1234", category=None)
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
                    VALUES ('test', 'lr2', 'Shopping', 'Other', 'manual', 1,
                            '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00')""")
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state, proposed_at)
                    VALUES ('test', 'lr3', 'other', 'low confidence', 'low', 'proposed',
                            '2026-12-10T00:00:00+00:00')""")
    con.commit()
    lr_fixed = mod.apply_labels_retroactively(con, "Target Store T-1234", ["Discretionary"],
                                               skip={("test", "lr1")})
    con.commit()
    check("none of the three qualify yet: lr1 is skipped, lr2 is already reviewed, lr3 has a "
          "pending proposal, so the sweep touches nothing here", lr_fixed == 0, lr_fixed)
    seed_transaction(con, "lr4", "Target Store T-1234", category=None)
    con.commit()
    lr_fixed2 = mod.apply_labels_retroactively(con, "Target Store T-1234", ["Discretionary"],
                                                skip={("test", "lr1")})
    con.commit()
    check("lr4 (never-reviewed, no pending proposal) IS fixed this time", lr_fixed2 == 1, lr_fixed2)
    lr4_labels = [r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='lr4'").fetchall()]
    check("lr4 got the label", lr4_labels == ["Discretionary"], lr4_labels)
    lr2_labels = [r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='lr2'").fetchall()]
    check("lr2 (already reviewed) is untouched by the automatic sweep", lr2_labels == [], lr2_labels)
    seed_transaction(con, "lr5", "Target Store T-5678", category=None)
    con.commit()
    lr_fixed3 = mod.apply_labels_retroactively(con, "Target Store T-9999", ["Discretionary"],
                                                skip={("test", "lr1")})
    con.commit()
    check("1.9.0 digit-run collapsing: a sibling whose embedded store number differs from the "
          "taught payee's still matches, since normalize_payee() collapses both the same way "
          "(lr4 already has the label from the earlier sweep, so only lr5 is newly fixed here)",
          lr_fixed3 == 1, lr_fixed3)
    lr5_labels = [r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='lr5'").fetchall()]
    check("lr5 got the label", lr5_labels == ["Discretionary"], lr5_labels)
    con.close()

    print("\n[rescan_corrections: the manual, broad sweep that CAN overwrite an already-reviewed row]")
    # rescan_corrections() scans EVERY transaction in the database, unlike every other function
    # tested above -- a fresh, isolated finance.db (not the one every earlier section shares)
    # keeps its counts exact instead of also catching leftover rows/corrections from those
    # sections (e.g. lb1's accumulated label_corrections history from the set_labels section
    # above, which would otherwise get re-applied here too and inflate label_changed).
    mod.FINANCE_DB = Path(tempfile.mkdtemp()) / "finance.db"
    con = mod.connect(readonly=False)
    seed_transaction(con, "rs1", "Rescan Payee One", category="Old Category")
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
                    VALUES ('test', 'rs1', 'Old Bucket', 'Old Field', 'manual', 1,
                            '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00')""")
    seed_transaction(con, "rs2", "Rescan Payee Two", category="Untouched Category")
    con.commit()
    mod.set_category_correction(con, "Rescan Payee One", "New Category")
    con.commit()
    cat_changed, label_changed, resolved = mod.rescan_corrections(con, brules)
    con.commit()
    check("rescan reports exactly one category change (rs1), zero label changes (no label "
          "correction taught in this section yet), and zero proposals resolved (neither row "
          "has a category_proposals entry at all)",
          (cat_changed, label_changed, resolved) == (1, 0, 0),
          (cat_changed, label_changed, resolved))
    rs1_row = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='rs1'").fetchone()
    check("rescan overwrote rs1's category even though it was already reviewed -- the one place "
          "in this module where that's allowed by design",
          rs1_row == ("New Category",), rs1_row)
    rs1_bc = con.execute("""SELECT classified_by, reviewed
                             FROM budget_classifications WHERE source='test' AND txn_id='rs1'""").fetchone()
    check("the touched row is stamped classified_by='rescan', reviewed=1",
          rs1_bc == ("rescan", 1), rs1_bc)
    rs2_row = con.execute(
        "SELECT category FROM transactions WHERE source='test' AND txn_id='rs2'").fetchone()
    check("rs2, which no correction touches, is left exactly as it was",
          rs2_row == ("Untouched Category",), rs2_row)
    rs2_bc = con.execute(
        "SELECT classified_by FROM budget_classifications WHERE source='test' AND txn_id='rs2'"
    ).fetchone()
    check("rs2 never got a budget_classifications row at all -- rescan only writes rows it "
          "actually changes", rs2_bc is None, rs2_bc)

    seed_transaction(con, "rs3", "Rescan Label Payee", category=None)
    con.execute("""INSERT INTO budget_classifications
                    (source, txn_id, bucket, field, classified_by, reviewed, classified_at, reviewed_at)
                    VALUES ('test', 'rs3', 'Some Bucket', 'Some Field', 'manual', 1,
                            '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00')""")
    seed_transaction(con, "rs-teacher", "Rescan Label Payee")
    con.commit()
    mod.set_labels(con, "test", "rs-teacher", "Rescan Label Payee", ["Discretionary"], who="tester")
    con.commit()
    cat_changed2, label_changed2, resolved2 = mod.rescan_corrections(con, brules)
    con.commit()
    check("this pass finds one label change (rs3), no category change, and nothing resolved",
          (cat_changed2, label_changed2, resolved2) == (0, 1, 0),
          (cat_changed2, label_changed2, resolved2))
    rs3_labels = [r[0] for r in con.execute(
        "SELECT label FROM transaction_labels WHERE source='test' AND txn_id='rs3'").fetchall()]
    check("rs3 picked up the label correction even though it was already reviewed",
          rs3_labels == ["Discretionary"], rs3_labels)

    # Found live (direct operator report): a sibling payee can carry its OWN pending
    # category_proposals row (S47d proposes independently per transaction, so the same payee can
    # collect several before a human ever reviews one), and nothing before this reconciled that
    # queue against the correction cache a re-scan re-applies -- even when the row's own stored
    # category already matched the correction (rs4 below: both findings share the "nothing to fix
    # in transactions.category" diagnosis, which is exactly what made it look like rescan did
    # nothing, when a pending AI Review entry was the actual stuck state).
    seed_transaction(con, "rs4", "Rescan Proposal Payee", category="New Category")
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state, proposed_at)
                    VALUES ('test', 'rs4', 'Some Other Guess', 'test fixture', 'medium',
                            'proposed', '2026-12-10T00:00:00+00:00')""")
    seed_transaction(con, "rs5", "Rescan Proposal Payee", category="New Category")
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state,
                     proposed_at, decided_at)
                    VALUES ('test', 'rs5', 'New Category', 'test fixture', 'medium', 'approved',
                            '2026-12-08T00:00:00+00:00', '2026-12-09T00:00:00+00:00')""")
    seed_transaction(con, "rs6", "Rescan No Correction Payee", category=None)
    con.execute("""INSERT INTO category_proposals
                    (source, txn_id, candidate_category, rationale, confidence, state, proposed_at)
                    VALUES ('test', 'rs6', 'Other', 'test fixture', 'low',
                            'proposed', '2026-12-10T00:00:00+00:00')""")
    con.commit()
    mod.set_category_correction(con, "Rescan Proposal Payee", "New Category")
    con.commit()
    cat_changed3, label_changed3, resolved3 = mod.rescan_corrections(con, brules)
    con.commit()
    check("rs4's stored category already matched the correction (no category change needed) "
          "but its pending proposal still gets resolved -- one proposal resolved, zero category "
          "changes, from this pass",
          (cat_changed3, resolved3) == (0, 1), (cat_changed3, resolved3))
    rs4_proposal = con.execute(
        "SELECT state, decided_at FROM category_proposals WHERE source='test' AND txn_id='rs4'"
    ).fetchone()
    check("rs4's proposal moved proposed -> approved and got a decided_at stamp",
          rs4_proposal[0] == "approved" and rs4_proposal[1], rs4_proposal)
    rs4_bc = con.execute(
        "SELECT reviewed, classified_by FROM budget_classifications "
        "WHERE source='test' AND txn_id='rs4'").fetchone()
    check("resolving rs4's proposal counts as touched, same as a real category/label change -- "
          "it gets classify_budget()'s own pass and lands reviewed=1, classified_by 'rescan', "
          "rather than a resolved queue entry sitting on an otherwise-untouched row",
          rs4_bc == (1, "rescan"), rs4_bc)
    rs5_proposal = con.execute(
        "SELECT state, decided_at FROM category_proposals WHERE source='test' AND txn_id='rs5'"
    ).fetchone()
    check("rs5's proposal was already 'approved' before this rescan ran -- left exactly alone, "
          "not re-counted, its original decided_at untouched",
          rs5_proposal == ("approved", "2026-12-09T00:00:00+00:00"), rs5_proposal)
    rs6_proposal = con.execute(
        "SELECT state FROM category_proposals WHERE source='test' AND txn_id='rs6'").fetchone()
    check("rs6's payee has no correction taught for it at all -- its pending proposal is left "
          "exactly as it was, not swept up just because some OTHER payee's proposal resolved "
          "in the same pass",
          rs6_proposal == ("proposed",), rs6_proposal)
    con.close()

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
