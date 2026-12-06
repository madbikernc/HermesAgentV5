#!/usr/bin/env python3
# Version: 1.5.0
#
# 1.5.0 (2026-12-06) — coverage for 2.0.0: egress guard decommissioned fleet-wide. The
# check_destination() stub is gone (the calls it stubbed no longer exist); every
# `acq.hermes_egress_guard.fetch_public_url`/`FetchResult` reference now targets `acq.`
# directly, since fetch_public_url() is inlined into the module under test rather than imported.
# No behavior assertion changed, only what's stubbed and where.
#
# 1.4.0 (2026-12-04) — coverage for 1.1.0: resolve_url()'s new signature
# (tavily_api_key, brave_api_key, search_budget, period) replaces the old (tavily_api_key,
# tavily_budget) pair, so every existing call site in this file needed updating regardless of
# whether it exercised the new behavior. New coverage: hermes_rag_common.get_search_usage()/
# increment_search_usage() directly; Tavily preferred while its tracked monthly usage has room;
# falls back to Brave once that tracked usage already equals TAVILY_MONTHLY_BUDGET; --no-tavily
# disables Tavily specifically, not Brave; no usable provider at all throttles rather than
# failing. make_conn() now also executescript()s SEARCH_USAGE_SCHEMA, since resolve_url() reads/
# writes it on every call that needs a search at all.
#
# 1.3.0 (2026-12-03) — regression coverage for 1.0.3: the real bug this exact scenario was
# caught live by redeploying, not by any offline test, since none existed for it until now. A
# root <html> tag carrying a long hyphenated feature-flag class soup (the exact real Wikipedia
# shape, containing "...header...", "...menu...", "...toc..." as hyphen-delimited segments) must
# never blank the whole page; real article content below it must still extract.
#
# 1.2.0 — coverage for 1.0.2's class/id chrome heuristic: the exact real Wikipedia
# interlanguage-switcher markup shape (a plain <div id="p-lang-btn" class="...mw-portlet-lang">,
# not <nav>/<aside>) is excluded; a void element (<img>/<br>) inside real content never
# desyncs the skip stack for what follows; a legitimate paragraph that happens to contain the
# word "menu" in its own text (not its class/id) is NOT excluded -- the heuristic matches
# attribute values, never text content.
#
# 1.1.0 — coverage for 1.0.1's nav/aside skip: a real page shape (sidebar nav + aside + real
# article text) extracts only the article text.
#
# 1.0.0 — S48: first offline coverage for hermes-rag-discovery-acquire.py (1.0.0).
# No network, no model, no service, no sqlite-vec extension -- every DB fixture is a plain
# in-memory sqlite3 connection built from hermes_rag_common's own schema text, with vec_chunks
# substituted as a plain BLOB-column table instead of a real vec0 virtual table (a deliberate
# test-only simplification; the real table's own vec0-specific behavior has no bearing on any
# check here). rag.embed()/rag.pack_vec() and hermes_egress_guard.fetch_public_url()/
# check_destination() are stubbed throughout, same "stub everything real" rule every other
# offline suite in this project already follows.
#
# What this covers: the schema migration's own idempotency against a legacy-shaped table (not
# hermes_rag_common.py's own test -- that file has none yet, and this is the first real exercise
# of _migrate_discovery_acquisition_columns() against actual pre-existing data), the two free
# URL-resolution regexes, content-type-sniffed dispatch (PDF vs HTML) independent of a
# candidate's own `type`, the unconditional book/podcast "about-page" annotation, Tavily-budget
# throttling (never counted as a failed attempt), attempt-cap exhaustion, a screen-rejected
# document never reaching chunks/vec_chunks, idempotent re-acquisition after a simulated
# mid-run crash, and that --dry-run writes nothing to the database.
import importlib.util
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import hermes_rag_common as rag_common  # noqa: E402 -- underscore-named, directly importable

FAILURES = []
CHECKS = [0]
PERIOD = "2026-12"  # arbitrary fixed test period -- resolve_url() never calls datetime itself,
# the caller (cmd_acquire() in production, these tests directly) always passes it in


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def make_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(rag_common.SCHEMA)  # chunks + ingest_state
    # Plain BLOB-column table in place of the real sqlite-vec vec0 virtual table -- no
    # sqlite-vec extension needed offline; its own vec0-specific behavior has no bearing here.
    conn.execute("CREATE TABLE vec_chunks (chunk_id INTEGER PRIMARY KEY, embedding BLOB)")
    conn.executescript(rag_common.DISCOVERY_SCHEMA)
    conn.executescript(rag_common.SEARCH_USAGE_SCHEMA)
    return conn


def insert_candidate(conn, title="A Title", ctype="article", source_corpus="feeds",
                      source_citation="Some Feed (ai, confidence=high) — A Title — 2026-12-01 — https://example.com/a",
                      status="archived-indexed", resolved_url=None, acquire_attempts=0):
    now = "2026-12-03T00:00:00+00:00"
    cur = conn.execute(
        "INSERT INTO discovery_candidates (title, type, mention_text, source_corpus, "
        "source_citation, status, created_at, resolved_url, acquire_attempts) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (title, ctype, "x", source_corpus, source_citation, status, now, resolved_url, acquire_attempts),
    )
    return cur.lastrowid


def main():
    acq = load("discovery_acquire_under_test", "hermes-rag-discovery-acquire.py")
    acq.rag.embed = lambda text: [0.0] * 8
    acq.rag.pack_vec = lambda vec: b"fake-vec"

    print("\n[schema migration idempotency against a legacy-shaped table]")
    conn = sqlite3.connect(":memory:")
    conn.execute("""
        CREATE TABLE discovery_candidates (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, type TEXT NOT NULL, mention_text TEXT,
            source_corpus TEXT NOT NULL, source_citation TEXT NOT NULL, chunk_id INTEGER,
            status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, decided_at TEXT,
            notes TEXT
        )""")
    conn.execute("INSERT INTO discovery_candidates (title,type,source_corpus,source_citation,"
                 "status,created_at) VALUES ('t','book','feeds','c','pending','now')")
    conn.commit()
    rag_common._migrate_discovery_acquisition_columns(conn)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(discovery_candidates)")}
    check("all four acquisition columns present after migration",
          {"resolved_url", "acquired_at", "acquire_attempts", "acquire_error"} <= cols, cols)
    row = conn.execute("SELECT title, acquire_attempts FROM discovery_candidates").fetchone()
    check("the pre-existing row survived migration intact", row == ("t", 0), row)
    rag_common._migrate_discovery_acquisition_columns(conn)  # must no-op, not raise
    cols2 = {r[1] for r in conn.execute("PRAGMA table_info(discovery_candidates)")}
    check("running the migration twice is a no-op", cols == cols2)

    print("\n[the two free URL-resolution regexes]")
    check("extract_url_from_citation finds a trailing URL and strips trailing punctuation",
          acq.extract_url_from_citation("Some Feed — Title — https://example.com/a-page).") ==
          "https://example.com/a-page")
    check("extract_url_from_citation returns None with no URL present",
          acq.extract_url_from_citation("no url in here at all") is None)
    check("arxiv_pdf_url_if_match derives the PDF URL from an /abs/ URL",
          acq.arxiv_pdf_url_if_match("https://arxiv.org/abs/2501.01234") ==
          "https://arxiv.org/pdf/2501.01234")
    check("arxiv_pdf_url_if_match returns None for a non-arXiv URL",
          acq.arxiv_pdf_url_if_match("https://example.com/paper.pdf") is None)

    print("\n[content-type-sniffed dispatch, independent of the candidate's own type]")
    acq.doc2md.to_markdown = lambda path: "# Heading\n\nConverted PDF text."
    acq.fetch_public_url = lambda *a, **kw: acq.FetchResult(
        "https://example.com/doc.pdf", 200, "application/pdf", b"%PDF-fake-bytes")
    text, is_markdown, note = acq.fetch_and_extract("https://example.com/doc.pdf", "site")
    check("a PDF content-type routes to doc2md.to_markdown() regardless of candidate type",
          is_markdown and "Converted PDF text." in text)

    acq.fetch_public_url = lambda *a, **kw: acq.FetchResult(
        "https://example.com/page", 200, "text/html; charset=utf-8",
        b"<html><body><p>Real page text.</p></body></html>")
    text, is_markdown, note = acq.fetch_and_extract("https://example.com/page", "paper")
    check("an HTML content-type routes to html_to_text() even for a paper candidate",
          not is_markdown and "Real page text." in text)

    print("\n[book/podcast about-page annotation, unconditional]")
    for ctype, expect_note in (("book", True), ("podcast", True), ("article", False),
                               ("site", False), ("other", False), ("paper", False)):
        _, _, note = acq.fetch_and_extract("https://example.com/page", ctype)
        check(f"type={ctype}: about-page note is {'set' if expect_note else 'absent'}",
              (note is not None) == expect_note, note)

    print("\n[1.0.1: html_to_text() skips nav/aside chrome]")
    page = (
        "<html><body>"
        "<nav id='mw-panel'>Main menu\n\nContents\n\nCurrent events</nav>"
        "<aside class='vector-menu'>ភាសាខ្មែរ\n\n한국어\n\nKurdî</aside>"
        "<p>Reuters is one of the largest news agencies in the world.</p>"
        "<p>It employs around 2,500 journalists.</p>"
        "</body></html>"
    )
    text = acq.html_to_text(page)
    check("nav content is excluded", "Main menu" not in text, text)
    check("aside content is excluded", "한국어" not in text, text)
    check("real article paragraphs are kept",
          "largest news agencies" in text and "2,500 journalists" in text, text)

    print("\n[1.0.2: html_to_text() skips chrome identified by class/id, not just tag name]")
    lang_switcher_page = (
        "<html><body>"
        '<div id="p-lang-btn" class="vector-dropdown mw-portlet mw-portlet-lang">'
        "<label>84 languages</label>"
        '<div class="vector-dropdown-content"><div class="vector-menu-content">'
        '<ul class="vector-menu-content-list">'
        '<li class="interlanguage-link interwiki-af mw-list-item"><a href="x">Afrikaans</a></li>'
        '<li class="interlanguage-link interwiki-ar mw-list-item"><a href="x">العربية</a></li>'
        "</ul></div></div></div>"
        "<p>Reuters is one of the largest news agencies in the world.</p>"
        '<img src="x.png">'
        "<br>"
        "<p>It employs around 2,500 journalists.</p>"
        "</body></html>"
    )
    text = acq.html_to_text(lang_switcher_page)
    check("the real p-lang-btn div (a plain <div>, never <nav>/<aside>) is excluded",
          "84 languages" not in text and "Afrikaans" not in text, text)
    check("void elements (<img>/<br>) inside real content never desync the skip stack -- "
          "both real paragraphs around them still extract",
          "largest news agencies" in text and "2,500 journalists" in text, text)

    menu_word_page = (
        "<html><body><p>The restaurant's dinner menu changes every season.</p></body></html>"
    )
    check("a real paragraph merely containing the word 'menu' in its TEXT (not an attribute) "
          "is not excluded -- the heuristic matches class/id values, never text content",
          "dinner menu changes" in acq.html_to_text(menu_word_page))

    print("\n[1.0.3 regression: a root <html> feature-flag class soup must never blank the page]")
    root_soup_page = (
        '<html class="client-nojs vector-feature-language-in-header-enabled '
        'vector-feature-main-menu-pinned-disabled vector-feature-toc-pinned-clientpref-1" '
        'lang="en">'
        '<body class="mediawiki skin-vector-2022 ns-0">'
        "<p>Reuters is one of the largest news agencies in the world.</p>"
        "<p>It employs around 2,500 journalists.</p>"
        "</body></html>"
    )
    text = acq.html_to_text(root_soup_page)
    check("real article content survives a root <html>/<body> feature-flag class soup "
          "(the exact real bug this version fixes -- 1.0.2 blanked this to 0 chars)",
          "largest news agencies" in text and "2,500 journalists" in text, text)

    print("\n[search_budget throttling -- never counted as a failed attempt]")
    acq.tavily_resolve = lambda title, ctype, key: "https://example.com/found"
    conn2 = make_conn()
    cids = [insert_candidate(conn2, title=f"T{i}", source_citation="no url here") for i in range(4)]
    search_budget = [2]
    resolved, throttled_count = 0, 0
    for cid in cids:
        cand = dict(zip(
            ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"],
            conn2.execute("SELECT id,title,type,source_corpus,source_citation,resolved_url,"
                          "acquire_attempts FROM discovery_candidates WHERE id=?", (cid,)).fetchone()))
        url, throttled = acq.resolve_url(conn2, cand, "fake-key", "", search_budget, PERIOD, False, False)
        if url:
            resolved += 1
        if throttled:
            throttled_count += 1
    check("exactly 2 of 4 candidates resolved within a budget of 2", resolved == 2, resolved)
    check("the other 2 were throttled, not failed", throttled_count == 2, throttled_count)
    check("budget is fully consumed, never negative", search_budget[0] == 0, search_budget)
    unchanged = conn2.execute(
        "SELECT COUNT(*) FROM discovery_candidates WHERE acquire_attempts != 0").fetchone()[0]
    check("a throttle-skip never increments acquire_attempts", unchanged == 0, unchanged)
    check("tavily usage tracked once per real resolution call (2), even all-successful ones",
          rag_common.get_search_usage(conn2, "tavily", PERIOD) == 2,
          rag_common.get_search_usage(conn2, "tavily", PERIOD))

    print("\n[hermes_rag_common.get_search_usage()/increment_search_usage()]")
    usage_conn = make_conn()
    check("get_search_usage returns 0 for an untouched (provider, period)",
          rag_common.get_search_usage(usage_conn, "tavily", PERIOD) == 0)
    rag_common.increment_search_usage(usage_conn, "tavily", PERIOD, 3)
    rag_common.increment_search_usage(usage_conn, "tavily", PERIOD, 4)
    check("increments accumulate within the same (provider, period)",
          rag_common.get_search_usage(usage_conn, "tavily", PERIOD) == 7,
          rag_common.get_search_usage(usage_conn, "tavily", PERIOD))
    check("a different provider's usage is tracked independently",
          rag_common.get_search_usage(usage_conn, "brave", PERIOD) == 0)
    check("a different period starts fresh, independent of a prior month's usage",
          rag_common.get_search_usage(usage_conn, "tavily", "2027-01") == 0)

    print("\n[1.1.0: Tavily preferred while its tracked monthly usage still has room]")
    acq.brave_resolve = lambda title, ctype, key: "https://brave.example.com/found"
    conn_pref = make_conn()
    pref_cid = insert_candidate(conn_pref, title="Needs Search", source_citation="no url here")
    pref_cand = dict(zip(
        ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"],
        conn_pref.execute("SELECT id,title,type,source_corpus,source_citation,resolved_url,"
                          "acquire_attempts FROM discovery_candidates WHERE id=?", (pref_cid,)).fetchone()))
    url_pref, throttled_pref = acq.resolve_url(
        conn_pref, pref_cand, "fake-tavily-key", "fake-brave-key", [10], PERIOD, False, False)
    check("Tavily resolves first when both providers are available and Tavily has budget",
          url_pref == "https://example.com/found", url_pref)
    check("not throttled -- a real call ran", not throttled_pref)
    check("only Tavily usage incremented, Brave untouched",
          rag_common.get_search_usage(conn_pref, "tavily", PERIOD) == 1 and
          rag_common.get_search_usage(conn_pref, "brave", PERIOD) == 0)

    print("\n[1.1.0: Tavily's monthly budget exhausted -> resolve_url falls back to Brave]")
    conn_exh = make_conn()
    rag_common.increment_search_usage(conn_exh, "tavily", PERIOD, acq.TAVILY_MONTHLY_BUDGET)
    exh_cid = insert_candidate(conn_exh, title="Needs Search 2", source_citation="no url here")
    exh_cand = dict(zip(
        ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"],
        conn_exh.execute("SELECT id,title,type,source_corpus,source_citation,resolved_url,"
                         "acquire_attempts FROM discovery_candidates WHERE id=?", (exh_cid,)).fetchone()))
    url_exh, throttled_exh = acq.resolve_url(
        conn_exh, exh_cand, "fake-tavily-key", "fake-brave-key", [10], PERIOD, False, False)
    check("resolves via Brave once Tavily's tracked monthly usage already equals the budget",
          url_exh == "https://brave.example.com/found", url_exh)
    check("not throttled -- Brave genuinely ran", not throttled_exh)
    check("Brave usage incremented once, Tavily usage untouched beyond the pre-seeded exhaustion",
          rag_common.get_search_usage(conn_exh, "brave", PERIOD) == 1 and
          rag_common.get_search_usage(conn_exh, "tavily", PERIOD) == acq.TAVILY_MONTHLY_BUDGET)

    print("\n[1.1.0: --no-tavily disables Tavily specifically, Brave still available]")
    conn_nt = make_conn()
    nt_cid = insert_candidate(conn_nt, title="Needs Search 3", source_citation="no url here")
    nt_cand = dict(zip(
        ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"],
        conn_nt.execute("SELECT id,title,type,source_corpus,source_citation,resolved_url,"
                        "acquire_attempts FROM discovery_candidates WHERE id=?", (nt_cid,)).fetchone()))
    url_nt, throttled_nt = acq.resolve_url(
        conn_nt, nt_cand, "fake-tavily-key", "fake-brave-key", [10], PERIOD, True, False)
    check("--no-tavily routes to Brave even though Tavily has budget and a key",
          url_nt == "https://brave.example.com/found", url_nt)
    check("Tavily usage untouched under --no-tavily",
          rag_common.get_search_usage(conn_nt, "tavily", PERIOD) == 0)

    print("\n[1.1.0: no usable provider at all -> throttled, not failed]")
    conn_none = make_conn()
    none_cid = insert_candidate(conn_none, title="Needs Search 4", source_citation="no url here")
    none_cand = dict(zip(
        ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"],
        conn_none.execute("SELECT id,title,type,source_corpus,source_citation,resolved_url,"
                          "acquire_attempts FROM discovery_candidates WHERE id=?", (none_cid,)).fetchone()))
    url_none, throttled_none = acq.resolve_url(
        conn_none, none_cand, "", "", [10], PERIOD, False, False)
    check("no Tavily key and no Brave key -> throttled, not a failed attempt",
          url_none is None and throttled_none)

    print("\n[attempt-cap exhaustion]")
    conn3 = make_conn()
    bad_cid = insert_candidate(conn3, title="Always Fails", source_citation="https://example.com/x")
    acq.fetch_public_url = lambda *a, **kw: (_ for _ in ()).throw(
        RuntimeError("simulated fetch failure"))
    for attempt in range(acq.MAX_ACQUIRE_ATTEMPTS):
        remaining = acq.select_for_acquisition(conn3, 10)
        check(f"attempt {attempt + 1}: candidate is still eligible before this attempt",
              any(c["id"] == bad_cid for c in remaining))
        cand = remaining[0]
        outcome = acq.acquire_one(conn3, cand, "", "", [0], PERIOD, True, False)
        check(f"attempt {attempt + 1}: outcome is 'failed'", outcome == "failed", outcome)
    remaining_after = acq.select_for_acquisition(conn3, 10)
    check("after MAX_ACQUIRE_ATTEMPTS failures, the candidate is no longer selected",
          not any(c["id"] == bad_cid for c in remaining_after), remaining_after)

    print("\n[a screen-rejected document never reaches chunks/vec_chunks]")
    conn4 = make_conn()
    reject_cid = insert_candidate(conn4, title="Rejected Doc", source_citation="https://example.com/r")
    acq.fetch_public_url = lambda *a, **kw: acq.FetchResult(
        "https://example.com/r", 200, "text/html", b"<p>benign text</p>")
    real_overall_severity = acq.hermes_injection_guard.overall_severity
    acq.hermes_injection_guard.overall_severity = lambda hits: "block"
    try:
        cand = acq.select_for_acquisition(conn4, 10)[0]
        outcome = acq.acquire_one(conn4, cand, "", "", [0], PERIOD, True, False)
        check("outcome is 'failed' when the content screen rejects", outcome == "failed", outcome)
        n_chunks = conn4.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        check("zero chunks rows written on a screen rejection", n_chunks == 0, n_chunks)
        attempts = conn4.execute(
            "SELECT acquire_attempts, acquire_error FROM discovery_candidates WHERE id=?",
            (reject_cid,)).fetchone()
        check("acquire_attempts incremented and acquire_error set",
              attempts[0] == 1 and "screen" in (attempts[1] or ""), attempts)
    finally:
        acq.hermes_injection_guard.overall_severity = real_overall_severity

    print("\n[idempotent re-acquire after a simulated mid-run crash]")
    conn5 = make_conn()
    redo_cid = insert_candidate(conn5, title="Redo Me", source_citation="https://example.com/redo")
    # Pre-seed a stale chunks row under the exact source_path this candidate would use --
    # simulating a crash that inserted chunks but never reached the acquired_at UPDATE.
    conn5.execute(
        "INSERT INTO chunks (corpus, source_path, section, chunk_index, chunk_text, citation, "
        "content_hash, ingested_at) VALUES ('discovered', ?, NULL, 0, 'stale', 'stale citation', "
        "'stalehash', '2026-01-01T00:00:00+00:00')",
        (f"candidate-{redo_cid}",),
    )
    conn5.commit()
    acq.fetch_public_url = lambda *a, **kw: acq.FetchResult(
        "https://example.com/redo", 200, "text/html", b"<p>fresh real content here</p>")
    cand = acq.select_for_acquisition(conn5, 10)[0]
    outcome = acq.acquire_one(conn5, cand, "", "", [0], PERIOD, True, False)
    check("outcome is 'acquired'", outcome == "acquired", outcome)
    rows = conn5.execute(
        "SELECT chunk_text FROM chunks WHERE corpus='discovered' AND source_path=?",
        (f"candidate-{redo_cid}",)).fetchall()
    check("the stale row was replaced, not duplicated (exactly one chunk)", len(rows) == 1, rows)
    check("the surviving row is the fresh content, not the stale placeholder",
          rows and rows[0][0] != "stale", rows)
    acquired_at = conn5.execute(
        "SELECT acquired_at FROM discovery_candidates WHERE id=?", (redo_cid,)).fetchone()[0]
    check("acquired_at is set after a successful re-acquire", acquired_at is not None)

    print("\n[--dry-run writes nothing]")
    conn6 = make_conn()
    dry_cid = insert_candidate(conn6, title="Dry Run Me", source_citation="https://example.com/dry")
    acq.fetch_public_url = lambda *a, **kw: acq.FetchResult(
        "https://example.com/dry", 200, "text/html", b"<p>would be indexed</p>")
    cand = acq.select_for_acquisition(conn6, 10)[0]
    outcome = acq.acquire_one(conn6, cand, "", "", [0], PERIOD, True, dry_run=True)
    check("outcome is 'dry-run'", outcome == "dry-run", outcome)
    row = conn6.execute(
        "SELECT resolved_url, acquired_at, acquire_attempts FROM discovery_candidates WHERE id=?",
        (dry_cid,)).fetchone()
    check("resolved_url/acquired_at/acquire_attempts are all untouched by --dry-run "
          "(the URL is resolved in memory for the preview, but never persisted)",
          row == (None, None, 0), row)
    n_chunks = conn6.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    check("zero chunks rows written by --dry-run", n_chunks == 0, n_chunks)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
