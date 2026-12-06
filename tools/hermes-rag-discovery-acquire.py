#!/usr/bin/env python3
# Version: 2.0.0
#
# 2.0.0 (2026-12-06) — Direct operator instruction: S40 Layer 3 (egress guard) decommissioned
# fleet-wide, archived to infra/hermes-egress-guard-archive-12-2026/. Removed the two
# check_destination() calls (tavily_resolve()/brave_resolve(), a fixed-known-destination policy
# check this file no longer needs). fetch_public_url() is different -- real SSRF-safety for
# fetching an arbitrary URL extracted from untrusted content, the only one of its kind in the
# fleet -- so, direct operator decision, it's INLINED here instead of removed: this file now
# carries its own copy of UnsafeFetchTarget/TooManyRedirects/_assert_public_fetch_target/
# fetch_public_url, no longer imports hermes_egress_guard at all. Behavior unchanged for every
# real call site; only the dependency moved.
#
# 1.1.0 (2026-12-04) — direct operator request: the operator's real Tavily plan is 1,000 API
# credits/month, not an unlimited resource the old TAVILY_RESOLVE_PER_RUN=12 throttle was
# guessing around blind. That throttle is now SEARCH_RESOLVE_PER_RUN=50 (raised, per direct
# request) and governs total search-based resolutions per run regardless of provider; the real
# monthly ceiling is TAVILY_MONTHLY_BUDGET=1000, tracked persistently across every hourly run in
# the new hermes_rag_common.search_api_usage table (1.11.0), keyed by UTC calendar month so it
# resets itself with no separate job. Brave is now a second resolver (brave_resolve(), its own
# vault_get_brave_api_key()): resolve_url() tries Tavily first for every candidate that needs a
# search at all, but only while this month's tracked Tavily usage is still under budget --
# once it isn't, every further resolution this month (not just this run) falls to Brave instead,
# consuming no Tavily credits at all. Usage is recorded for a real API call whether it succeeds
# or fails (the call itself is what consumes a credit/quota unit, same precedent the old
# tavily_budget counter already set by decrementing before the try), and -- inheriting that same
# precedent -- even under --dry-run, since --dry-run has always made a real search call
# (see this file's own usage docstring); only the resulting resolved_url DB write is skipped.
# --no-tavily still means exactly what its name says: it disables Tavily specifically for this
# run, not Brave.
#
# 1.0.3 (2026-12-03) — real regression, caught before it could stay live: redeploying 1.0.2 and
# re-acquiring the same real Reuters page returned "no extractable text" -- 0 chars, the whole
# page blanked. Root cause confirmed against the real markup, not guessed: MediaWiki's `<html>`
# tag itself carries a long CSS feature-flag class soup containing hyphen-delimited segments
# "...header...", "...menu...", "...toc..." (e.g. "vector-feature-language-in-header-enabled"),
# which 1.0.2's own `\b(...)\b` regex matched as isolated words (hyphens are non-word chars, so
# `\b` still finds a boundary around a segment buried inside a long compound token) -- tripping
# the skip at the document ROOT and shadowing every real descendant underneath it. Fix: dropped
# "menu"/"toc"/"header"/"footer" from _CHROME_CLASS_RE entirely (too generic/overloaded as bare
# words against arbitrary real-world class soups); moved header/footer's real signal to
# _SKIP_TAGS instead (exact semantic-tag-name matching, confirmed safe in the same real markup:
# `<header class="vector-header...">` genuinely does wrap exactly the chrome 1.0.1/1.0.2 already
# target); and excluded `<html>`/`<body>` from the class/id check outright, independent of which
# terms remain, since real chrome is never the document root itself -- closing the whole class
# of root-level-class-soup risk, not just today's three words. Re-verified live against the real
# page: extracts real article text again, language-switcher and sidebar-menu panels both still
# correctly excluded. See _TextExtractor's own docstring for the full account.
#
# 1.0.2 (2026-12-03) — direct operator follow-up request ("try to get rid of language switcher
# too"): re-acquiring the same real Wikipedia page under 1.0.1 showed the nav/aside skip fixed
# the sidebar-menu chunk but left the interlanguage switcher in place as the new first chunk.
# Fetched and read the real markup directly before guessing why: it's a plain
# `<div id="p-lang-btn" class="vector-dropdown mw-portlet mw-portlet-lang">`, not `<nav>`/
# `<aside>` at all -- exactly the gap 1.0.1's own docstring had already named as a known
# limitation. _TextExtractor now also skips any element whose class/id matches
# _CHROME_CLASS_RE (nav/menu/dropdown/sidebar/portlet/interlanguage/etc. -- see its own
# docstring for the real markup evidence behind each term), via a proper skip stack rather than
# 1.0.1's flat tag-only counter, since a class/id trigger can start on an arbitrary tag.
#
# 1.0.1 (2026-12-03) — direct operator request, found live on this version's own first real run:
# _TextExtractor now also skips <nav>/<aside> (see its own docstring for why and for the
# deliberate class/id-heuristic scope limit) -- a real acquired Wikipedia page's first two
# chunks were its sidebar menu and interlanguage-link panel, not article text.
#
# 1.0.0 (2026-12-03) — S48: the first real acquisition tool for discovery_candidates.
# hermes-rag-source-discovery.py only ever recorded a decision (archived/archived-indexed/
# declined); nothing fetched, chunked, or embedded anything until now. This tool picks up every
# archived-indexed candidate and actually retrieves it:
#   1. Resolve a URL -- the extractor's own optional capture (hermes-rag-source-discovery.py
#      1.8.0's resolved_url column) first, then a free regex over source_citation (most
#      feeds-corpus citations already carry the real article URL, hermes-feed-reader.py's own
#      build_citation()), and only then a small, conservative Tavily search budget per run
#      (TAVILY_RESOLVE_PER_RUN) -- hermes-websearch.py's own header documents a "never
#      automatic, never first-resort" search philosophy this background use is in real tension
#      with, hence the deliberately small default rather than clearing the backlog fast.
#   2. Fetch it through this file's own fetch_public_url() -- never a raw urllib call. The
#      candidate's title/URL ultimately originates from untrusted, LLM-extracted third-party
#      content (podcast transcripts, news articles), so this goes through an SSRF-safe
#      primitive built specifically for that (1.2.0; inlined locally since 2.0.0 -- see that
#      function's own header comment).
#   3. Extract real text: a PDF (an arXiv paper, or anything else that resolves to one) via
#      hermes_doc_to_markdown.py (already a dependency, pymupdf4llm); everything else via a
#      small stdlib-only HTML extractor (no bs4 — matches hermes-market-sync.py's own stated
#      "stdlib over bs4" policy).
#   4. Screen it through the same L1+L2 content guard hermes-retrieve.py/hermes-websearch.py
#      already apply to untrusted retrieved/searched content, once over the whole document
#      before chunking.
#   5. Chunk (header-aware for the PDF/markdown path, paragraph-grouped for HTML — the exact
#      dispatch-by-shape pattern hermes-rag-ingest-kb.py already uses), embed, and insert under
#      a new "discovered" corpus.
#
# Realistic scope, stated plainly rather than overpromised: `book`/`podcast` candidates can
# only resolve to a page ABOUT the work (a review, a show-notes page) -- there is no general
# mechanism here to acquire a book's full text or an arbitrary podcast's actual transcript
# (that needs per-show fetchers like hermes-podcast-retriever.py already builds for exactly two
# named shows). Every chunk from such a candidate carries an explicit "about-page, not the full
# work" note in its own citation, so a query-time result is never presented as the real thing.
"""
hermes-rag-discovery-acquire.py — S48 (IMPLEMENTATION_PLAN.md). Fetches, chunks, and indexes
discovery_candidates rows already decided `archived-indexed` by hermes-rag-source-discovery.py
(or hermes-rag-discovery-portal.py) -- the "a real yes gets its own narrow, scoped acquisition
tool" step both of those have always deferred, until a real approved backlog existed.

Usage:
    /opt/hermes/venvs/rag/bin/python3 hermes-rag-discovery-acquire.py acquire \\
        [--dry-run] [--limit N] [--type {book,paper,podcast,article,site,other}] [--no-tavily]

--dry-run still performs real URL resolution (including a real Tavily/Brave search, within the
same budgets) and a real fetch/screen/chunk-count, so the printed preview is honest -- it only
skips every database write (resolved_url, acquired_at/acquire_attempts/acquire_error, chunks/
vec_chunks).
"""
import argparse
import datetime
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_doc_to_markdown as doc2md  # noqa: E402
import hermes_injection_guard  # noqa: E402
import hermes_rag_common as rag  # noqa: E402

REPO_DIR = str(Path.home() / "HermesAgentV5")
VAULT_SCRIPT = f"{REPO_DIR}/tools/vault-get-secret.sh"

SPARK_IP = os.environ.get("SPARK_LAN_IP", "10.129.1.15")
GUARD_URL = os.environ.get("GUARD_URL", f"http://{SPARK_IP}:8096").rstrip("/")
GUARD_TOKEN = os.environ.get("GUARD_TOKEN", "")  # empty by default -- no wrapper injects this
# for a oneshot tool with no wrapper script; L1 (always runs) is the real protection here, L2
# is the same best-effort/fail-open extra every specialist already treats it as when unset.

TAVILY_URL = os.environ.get("TAVILY_URL", "https://api.tavily.com/search")
TAVILY_MAX_RESULTS = int(os.environ.get("TAVILY_MAX_RESULTS", "5"))
BRAVE_URL = os.environ.get("BRAVE_URL", "https://api.search.brave.com/res/v1/web/search")
BRAVE_MAX_RESULTS = int(os.environ.get("BRAVE_MAX_RESULTS", "5"))

CORPUS = "discovered"
MAX_CHUNK_CHARS = 1800
ACQUIRE_LIMIT_PER_RUN = 50
# Raised 12 -> 50, direct operator request (2026-12-04): the real ceiling on background search
# volume is now TAVILY_MONTHLY_BUDGET below, tracked persistently -- this per-run cap just
# bounds how many search-resolution calls (Tavily and/or Brave combined) one run can make, so it
# can safely match ACQUIRE_LIMIT_PER_RUN without risking an unbounded burn against either API.
SEARCH_RESOLVE_PER_RUN = 50
# The operator's actual Tavily plan (2026-12-04): 1,000 API credits/month. Tracked persistently
# in hermes_rag_common.search_api_usage (keyed by UTC calendar month), not an in-process
# counter, since a counter would forget everything a prior hourly run already spent. Once this
# month's tracked Tavily usage reaches it, every further resolution this month falls to Brave
# instead (see brave_resolve()) -- hermes-websearch.py's own "never automatic, never
# first-resort" tension (noted in 1.0.0's own changelog entry above) is why Tavily still goes
# first rather than splitting load evenly: Tavily is the operator's already-paid-for account,
# Brave is the overflow valve once it's genuinely exhausted, not a parallel first choice.
TAVILY_MONTHLY_BUDGET = 1000
MAX_ACQUIRE_ATTEMPTS = 3
FETCH_TIMEOUT = 30
MAX_FETCH_BYTES = 5_000_000
MAX_REDIRECTS = 5
# Same Mozilla-compatible shape hermes-feed-reader.py already found necessary (some hosts 403 a
# bare urllib/curl UA on Akamai-fingerprinted edges, but accept one that looks like a real
# browser-compatible client) -- named for this tool specifically, not copied verbatim, since
# claiming to be a different tool would be dishonest.
USER_AGENT = ("Mozilla/5.0 (compatible; HermesRAGAcquire/1.0; "
              "+https://github.com/madbikernc/HermesAgentV5)")

VALID_TYPES = {"book", "paper", "podcast", "article", "site", "other"}
ABOUT_PAGE_TYPES = {"book", "podcast"}

# ── SSRF-safe fetch of an arbitrary, previously-unknown public URL ────────────────────────────
#
# Inlined here (2026-12-06), not imported from hermes_egress_guard.py (decommissioned/archived to
# infra/hermes-egress-guard-archive-12-2026/ -- that module's Layer 3 destination-allowlist
# policy is fleet-wide removed). This is NOT that policy: it's basic SSRF safety for fetching a
# URL that originates from untrusted, LLM-extracted third-party content (a search result, a
# scraped title) -- the resolved target must be a real public internet address, never
# private/loopback/link-local/cloud-metadata/fleet-internal, with every redirect hop
# re-validated before being followed. This file is the only one in the fleet that fetches an
# arbitrary, previously-unknown URL at all; every other real external call site has a fixed,
# known destination and needs no equivalent.
_INTERNAL_NETWORKS = [
    ipaddress.ip_network("10.129.1.0/24"),    # control plane
    ipaddress.ip_network("10.129.9.0/30"),    # data plane (bond-fabric0)
    ipaddress.ip_network("10.129.10.0/30"),   # RDMA plane
    ipaddress.ip_network("100.64.0.0/10"),    # tailscale tailnet (CGNAT range)
    ipaddress.ip_network("127.0.0.0/8"),      # loopback -- this same host, not a plane
]

FetchResult = namedtuple("FetchResult", ["final_url", "status", "content_type", "body"])


class UnsafeFetchTarget(Exception):
    """Raised when a resolved fetch target is not a legitimate public internet address."""


class TooManyRedirects(Exception):
    """Raised when a redirect chain exceeds max_redirects -- a loop-safety limit."""


def _fetch_host(url):
    return urllib.parse.urlparse(url).hostname


def _assert_public_fetch_target(url):
    """Raises UnsafeFetchTarget unless `url` is a real, globally-routable http(s) target. Checks
    every resolved address, not just the first. Known, accepted residual risk: a DNS-rebinding
    TOCTOU between this check and the real connection a moment later is not closed -- fine for
    this file's real threat model (untrusted input is an extracted title/search result, not an
    attacker with live DNS control timed to this one fetch)."""
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise UnsafeFetchTarget(f"unsupported scheme {scheme!r} in {url!r}")
    host = _fetch_host(url)
    if not host:
        raise UnsafeFetchTarget(f"could not parse a destination host out of {url!r}")
    try:
        candidates = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            raise UnsafeFetchTarget(f"could not resolve host {host!r}: {exc}") from exc
        candidates = {ipaddress.ip_address(info[4][0]) for info in infos}
    for ip in candidates:
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified
                or any(ip in net for net in _INTERNAL_NETWORKS)):
            raise UnsafeFetchTarget(f"{host!r} resolves to non-public address {ip}")


class _NoFollowRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Turns every 3xx into a raised HTTPError instead of urllib's default silent auto-follow --
    fetch_public_url()'s own redirect loop re-validates each hop's Location before connecting to
    it, closing the classic redirect-based SSRF bypass."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_public_url(url, timeout=30, max_bytes=5_000_000, max_redirects=5, headers=None):
    """The actual outbound fetch for an arbitrary, previously-unknown public URL. Re-validates
    every redirect hop before following it. Raises UnsafeFetchTarget on an unsafe target or an
    oversized response, TooManyRedirects past `max_redirects`, or lets a non-redirect
    HTTPError/URLError propagate as-is."""
    opener = urllib.request.build_opener(_NoFollowRedirectHandler)
    current = url
    for _ in range(max_redirects + 1):
        _assert_public_fetch_target(current)
        req = urllib.request.Request(current, headers=headers or {})
        try:
            with opener.open(req, timeout=timeout) as resp:
                body = resp.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise UnsafeFetchTarget(f"response from {current!r} exceeded {max_bytes} bytes")
                return FetchResult(current, resp.status, resp.headers.get("Content-Type", ""), body)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise UnsafeFetchTarget(f"redirect from {current!r} with no Location header") from exc
                current = urllib.parse.urljoin(current, location)
                continue
            raise
    raise TooManyRedirects(f"exceeded {max_redirects} redirects starting from {url!r}")

ARXIV_ABS_RE = re.compile(r"^https?://arxiv\.org/abs/([^/?#]+)", re.I)
CITATION_URL_RE = re.compile(r"https?://\S+")


def log(msg):
    print(f"[hermes-rag-discovery-acquire] {msg}", flush=True)


def _post(url, payload, token=None, timeout=15):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def vault_get_tavily_api_key():
    try:
        result = subprocess.run([VAULT_SCRIPT, "TAVILY_API_KEY", "password"],
                                 capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def vault_get_brave_api_key():
    try:
        result = subprocess.run([VAULT_SCRIPT, "BRAVE_API_KEY", "password"],
                                 capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def arxiv_pdf_url_if_match(url):
    m = ARXIV_ABS_RE.match(url)
    return f"https://arxiv.org/pdf/{m.group(1)}" if m else None


def extract_url_from_citation(source_citation):
    """A plain regex over source_citation -- free, no search needed. hermes-feed-reader.py's
    own build_citation() already appends the real article URL to every feeds-corpus mention, so
    this alone resolves a large share of the backlog before Tavily is ever considered."""
    m = CITATION_URL_RE.search(source_citation or "")
    if not m:
        return None
    return m.group(0).rstrip(").,;]>\"'")


class _TextExtractor(HTMLParser):
    """Visible-text extraction, skipping script/style/head/noscript/nav/aside plus any element
    whose own class/id names it as UI chrome (nav/menu/dropdown/etc.) -- modeled on (not
    imported from) hermes-podcast-retriever.py's own _TextExtractor; one prior caller in a
    hyphenated file doesn't justify forcing a cross-file import. Deliberately joined on blank
    lines, not single newlines, as a `html_to_text()` -- chunk_for_insert() below needs real
    paragraph boundaries to split on (rag.group_blocks() expects `text.split("\\n\\n")`).

    1.0.1 added `<nav>`/`<aside>` (found acquiring a real Wikipedia page, S48's first real run:
    the sidebar/main-menu panel). That alone didn't catch the interlanguage switcher on the
    same page -- fetched and inspected the real markup directly to confirm, not guessed:
    `<div id="p-lang-btn" class="vector-dropdown mw-portlet mw-portlet-lang">` wrapping
    `<ul class="vector-menu-content-list"><li class="interlanguage-link interwiki-af ...">`.
    None of that is `<nav>`/`<aside>` at all -- a plain `<div>`, just like this docstring's own
    prior "known, stated limitation" predicted. _CHROME_CLASS_RE (1.0.2) closes that case and
    the general shape it represents: any element whose class/id names it as navigation/menu/
    dropdown/sidebar/etc, regardless of tag.

    This needs a skip *stack* (`_skip_stack`), not the flat `_skip_depth` counter 1.0.1 still
    used for tag-name-only matching: a class/id trigger can start on an arbitrary tag (a `<div>`,
    here) that nests arbitrary unrelated children, so entering and leaving a skip region must be
    tracked per-element, not just counted. Void elements (`<br>`, `<img>`, ...) are never pushed/
    popped at all -- real-world HTML rarely closes them, and pushing on <img>'s start but never
    popping on a (non-existent) </img> end would silently desync the stack for the rest of the
    page. Known, stated limitation, same discipline as 1.0.1's own: a skip-worthy element using
    none of _CHROME_CLASS_RE's terms in its class/id still leaks through -- this is a heuristic
    over class/id naming conventions, not a layout/visibility analysis.

    1.0.3, found live redeploying 1.0.2 against this exact Wikipedia page: the fix above blanked
    the ENTIRE page (0 chars extracted). Root cause, confirmed by inspecting the real markup
    rather than guessing: MediaWiki puts a long CSS feature-flag class soup on `<html>` itself --
    "...vector-feature-language-in-**header**-enabled vector-feature-main-**menu**-pinned...
    vector-**toc**-available..." -- and `\\bheader\\b`/`\\bmenu\\b`/`\\btoc\\b` all match a
    hyphen-delimited segment of that soup (hyphens are non-word characters, so `\\b` still finds
    a boundary around a segment buried inside a long compound token), tripping the skip at the
    document root and shadowing every real descendant. "toc"/"menu"/"header"/"footer" are too
    generic/overloaded as bare words to safely substring-match against arbitrary real-world class
    soups -- dropped from _CHROME_CLASS_RE entirely (every case 1.0.2 actually fixed, confirmed
    live, matched on "dropdown"/"portlet"/"interlanguage"/"interwiki" instead, so nothing is lost
    by dropping them). `<header>`/`<footer>` moved to _SKIP_TAGS instead -- real, semantic HTML5
    landmark tags (confirmed in the same real markup: `<header class="vector-header...">` really
    does wrap exactly the chrome 1.0.1/1.0.2 already target), same safe exact-tag-name mechanism
    nav/aside already use, carrying none of class-soup substring matching's risk. `<html>`/
    `<body>` are also now excluded from the class/id check outright, independent of which terms
    remain -- real navigational chrome is never the document root itself, only ever a nested
    descendant container, so this closes the whole class of root-level-class-soup risk rather
    than just today's three words."""

    _SKIP_TAGS = {"script", "style", "head", "noscript", "nav", "aside", "header", "footer"}
    _VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"}
    _ROOT_TAGS = {"html", "body"}  # never attribute-matched -- see 1.0.3 docstring note
    # Real evidence, not speculation: "dropdown"/"portlet"/"interlanguage"/"interwiki" all
    # appear verbatim in the live Wikipedia markup quoted above. nav/navigation/sidebar/
    # breadcrumb extend the same standard chrome-naming convention to the rest of the open web
    # generally, not Wikipedia-specific. "menu"/"toc"/"header"/"footer" were tried and REMOVED in
    # 1.0.3 -- all four are common enough as bare words in unrelated feature-flag/state class
    # soups (see 1.0.3's own docstring note) that they cost more in false positives than they
    # were ever worth; header/footer's real signal moved to _SKIP_TAGS above instead.
    _CHROME_CLASS_RE = re.compile(
        r"\b(nav|navigation|sidebar|dropdown|portlet|interlanguage|interwiki|breadcrumb)\b",
        re.I,
    )

    def __init__(self):
        super().__init__()
        self._skip_stack = []  # one bool per currently-open non-void element: did IT trigger?
        self._skip_depth = 0
        self.parts = []

    def _is_chrome(self, tag, attrs):
        if tag in self._ROOT_TAGS:
            return False
        return any(name in ("class", "id") and value and self._CHROME_CLASS_RE.search(value)
                   for name, value in attrs)

    def handle_starttag(self, tag, attrs):
        if tag in self._VOID_ELEMENTS:
            return
        trigger = tag in self._SKIP_TAGS or self._is_chrome(tag, attrs)
        self._skip_stack.append(trigger)
        if trigger:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self._VOID_ELEMENTS:
            return
        if self._skip_stack and self._skip_stack.pop():
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            text = data.strip()
            if text:
                self.parts.append(text)


def html_to_text(html):
    parser = _TextExtractor()
    parser.feed(html)
    return "\n\n".join(parser.parts)


def tavily_resolve(title, candidate_type, api_key):
    """Local duplicate of hermes-websearch.py's own tavily_search() shape -- duplicated rather
    than imported, same hyphenated-filename convention every other cross-tool reuse in this
    project already follows. The actual webpage/PDF this resolves to goes through
    fetch_public_url() above instead (see that function's own docstring for why)."""
    hint = {"book": "book", "podcast": "podcast episode", "paper": "research paper"}.get(candidate_type, "")
    query = f"{title} {hint}".strip()
    body = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "max_results": TAVILY_MAX_RESULTS,
        "include_answer": False,
    }
    result = _post(TAVILY_URL, body, timeout=30)
    results = result.get("results", [])
    return results[0]["url"] if results else None


def brave_resolve(title, candidate_type, api_key):
    """Second resolver (1.1.0), used only once this month's tracked Tavily usage has reached
    TAVILY_MONTHLY_BUDGET -- see resolve_url(). The page this resolves to still goes through
    fetch_public_url() above. Brave's Web Search API is a GET with the key in a header, not a
    JSON POST body like Tavily's, so this can't share tavily_resolve()'s _post() helper."""
    hint = {"book": "book", "podcast": "podcast episode", "paper": "research paper"}.get(candidate_type, "")
    query = f"{title} {hint}".strip()
    url = f"{BRAVE_URL}?q={urllib.parse.quote(query)}&count={BRAVE_MAX_RESULTS}"
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "X-Subscription-Token": api_key},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode())
    results = result.get("web", {}).get("results", [])
    return results[0]["url"] if results else None


def _persist_resolved_url(conn, cid, url):
    conn.execute("UPDATE discovery_candidates SET resolved_url=? WHERE id=?", (url, cid))
    conn.commit()


def resolve_url(conn, candidate, tavily_api_key, brave_api_key, search_budget, period,
                 no_tavily, dry_run):
    """Returns (url_or_None, throttled: bool). `throttled` is True only when no real resolution
    attempt could be made at all this run (no usable provider, or search_budget exhausted) --
    distinct from a real search call that ran and found nothing, which IS a real attempt. The
    caller (acquire_one()) must never bump acquire_attempts for a throttled skip: the candidate
    stays eligible next run with fresh budget, forever, until either resolved or a real attempt
    actually fails MAX_ACQUIRE_ATTEMPTS times.

    Provider choice (1.1.0): Tavily first, for every candidate that needs a search at all, as
    long as this month's tracked usage (hermes_rag_common.get_search_usage(), period="YYYY-MM"
    UTC) is still under TAVILY_MONTHLY_BUDGET -- Brave only once that's no longer true (or
    --no-tavily/no key this run). Usage is recorded for the provider actually called, whether
    the call succeeds or fails, the same precedent the old tavily_budget counter already set by
    decrementing before its own try -- a real API call already consumed a credit/quota unit
    either way. Persists a newly-resolved URL immediately (unless dry_run), independent of
    whether fetching/screening/chunking it later succeeds -- so it's never re-searched later."""
    if candidate["resolved_url"]:
        return candidate["resolved_url"], False
    url = extract_url_from_citation(candidate["source_citation"])
    if url:
        if not dry_run:
            _persist_resolved_url(conn, candidate["id"], url)
        return url, False
    if search_budget[0] <= 0:
        return None, True
    tavily_usable = (not no_tavily and tavily_api_key
                      and rag.get_search_usage(conn, "tavily", period) < TAVILY_MONTHLY_BUDGET)
    if not tavily_usable and not brave_api_key:
        return None, True
    search_budget[0] -= 1  # consumed even on --dry-run, so its preview reflects real throttling
    provider = "tavily" if tavily_usable else "brave"
    rag.increment_search_usage(conn, provider, period, 1)
    try:
        if tavily_usable:
            url = tavily_resolve(candidate["title"], candidate["type"], tavily_api_key)
        else:
            url = brave_resolve(candidate["title"], candidate["type"], brave_api_key)
    except Exception as exc:
        log(f"candidate {candidate['id']}: {provider} resolution failed: {exc}")
        return None, False
    if url and not dry_run:
        _persist_resolved_url(conn, candidate["id"], url)
    return url, False


def fetch_and_extract(url, candidate_type):
    """Returns (text, is_markdown, extraction_note). Raises on any failure -- caught by
    acquire_one(), which records the reason as acquire_error. Dispatches by sniffed
    content-type/URL shape, not the candidate's own `type` (a `book` can resolve to a PDF same
    as a `paper` can resolve to an HTML page)."""
    arxiv_pdf = arxiv_pdf_url_if_match(url)
    fetch_url = arxiv_pdf or url
    result = fetch_public_url(
        fetch_url, timeout=FETCH_TIMEOUT, max_bytes=MAX_FETCH_BYTES,
        max_redirects=MAX_REDIRECTS,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*"},
    )
    is_pdf = "pdf" in result.content_type.lower() or result.final_url.lower().endswith(".pdf")
    if is_pdf:
        # Written to its own fresh throwaway directory -- the download is untrusted content,
        # same discipline this project applies to any fetched/extracted archive.
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "document.pdf"
            pdf_path.write_bytes(result.body)
            try:
                text = doc2md.to_markdown(pdf_path)
            except Exception as exc:
                raise RuntimeError(f"could not convert PDF to markdown: {exc}") from exc
        is_markdown = True
    else:
        html = result.body.decode("utf-8", errors="replace")
        text = html_to_text(html)
        is_markdown = False
    if not text.strip():
        raise RuntimeError("no extractable text")
    extraction_note = "about-page, not the full work" if candidate_type in ABOUT_PAGE_TYPES else None
    return text, is_markdown, extraction_note


def screen(text, tag):
    """Same L1+L2 pattern hermes-retrieve.py/hermes-websearch.py already apply to untrusted
    retrieved/searched content -- run once over the whole extracted document before chunking
    (an injection pattern anywhere in the page is already caught by a whole-text L1 scan, and
    re-running L2 per chunk would just multiply classify calls for no extra safety). Fails open
    on L2-unreachable, same as the precedent."""
    hits = hermes_injection_guard.scan_messages([{"role": "tool", "content": text}])
    severity = hermes_injection_guard.overall_severity(hits)
    if severity == "block":
        categories = sorted({cat for r in hits for cat in r["hits"]})
        log(f"Layer 1 BLOCKED {tag}: categories={categories}")
        return False
    if GUARD_TOKEN:
        try:
            verdict = _post(f"{GUARD_URL}/classify", {"text": text[:8000]}, GUARD_TOKEN, timeout=10)
            if verdict.get("hit"):
                log(f"Layer 2 BLOCKED {tag}: score={verdict.get('score')}")
                return False
        except Exception as exc:
            log(f"Layer 2 unreachable for {tag}, proceeding on Layer 1 alone: {exc}")
    return True


def chunk_for_insert(text, is_markdown):
    """The exact dispatch-by-shape pattern hermes-rag-ingest-kb.py already uses: header-aware
    chunking for markdown-shaped text (the PDF/arXiv path), paragraph-grouped otherwise (the
    HTML path, which has no real heading structure to key on)."""
    if is_markdown:
        return list(rag.chunk_file(text, MAX_CHUNK_CHARS))  # [(header, body), ...]
    return [(None, t) for t in rag.group_blocks(text.split("\n\n"), MAX_CHUNK_CHARS)]


def select_for_acquisition(conn, limit, type_filter=None):
    """Oldest-id-first, a deliberate backlog-drain choice -- unlike
    hermes-rag-source-discovery.py's own newest-first scan, which exists for a different reason
    (that backlog is never meant to fully drain); this one is."""
    cols = ["id", "title", "type", "source_corpus", "source_citation", "resolved_url", "acquire_attempts"]
    q = (f"SELECT {', '.join(cols)} FROM discovery_candidates "
         "WHERE status='archived-indexed' AND acquired_at IS NULL AND acquire_attempts < ?")
    params = [MAX_ACQUIRE_ATTEMPTS]
    if type_filter:
        q += " AND type=?"
        params.append(type_filter)
    q += " ORDER BY id LIMIT ?"
    params.append(limit)
    return [dict(zip(cols, row)) for row in conn.execute(q, params).fetchall()]


def _write_chunks(conn, candidate, url, chunks, extraction_note):
    cid = candidate["id"]
    source_path = f"candidate-{cid}"
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    n = len(chunks)
    # DELETE-before-INSERT, same idiom hermes-rag-ingest-kb.py already uses when a source can
    # change -- makes a re-run after a mid-run crash idempotent by construction, no special-case
    # recovery logic needed.
    conn.execute("DELETE FROM chunks WHERE corpus=? AND source_path=?", (CORPUS, source_path))
    conn.execute(
        "DELETE FROM vec_chunks WHERE chunk_id IN "
        "(SELECT id FROM chunks WHERE corpus=? AND source_path=?)",
        (CORPUS, source_path),
    )
    base_citation = f"{candidate['title']} ({candidate['type']}) — {url}"
    if extraction_note:
        base_citation += f" [{extraction_note}]"
    for idx, (header, chunk_text) in enumerate(chunks):
        if header and header not in ("(preamble)", "(no heading)"):
            citation = f"{base_citation} — {header}"
        elif n > 1:
            citation = f"{base_citation} (part {idx + 1}/{n})"
        else:
            citation = base_citation
        vec = rag.embed(chunk_text)
        cur = conn.execute(
            "INSERT INTO chunks (corpus, source_path, section, chunk_index, chunk_text, "
            "citation, content_hash, ingested_at) VALUES (?,?,?,?,?,?,?,?)",
            (CORPUS, source_path, header, idx, chunk_text, citation, rag.content_hash(chunk_text), now),
        )
        conn.execute(
            "INSERT INTO vec_chunks (chunk_id, embedding) VALUES (?, ?)",
            (cur.lastrowid, rag.pack_vec(vec)),
        )
    conn.execute(
        "UPDATE discovery_candidates SET acquired_at=?, resolved_url=?, acquire_error=NULL WHERE id=?",
        (now, url, cid),
    )
    conn.commit()


def _record_failure(conn, cid, reason, dry_run):
    if dry_run:
        print(f"[dry-run] candidate {cid}: would record failure: {reason}")
        return
    conn.execute(
        "UPDATE discovery_candidates SET acquire_attempts=acquire_attempts+1, acquire_error=? WHERE id=?",
        (reason, cid),
    )
    conn.commit()


def acquire_one(conn, candidate, tavily_api_key, brave_api_key, search_budget, period,
                 no_tavily, dry_run):
    """Wrapped in a broad except so one candidate's unexpected failure never aborts the whole
    run -- same resilience precedent hermes-rag-source-discovery.py's own per-batch guard
    already follows. Returns one of "acquired"/"failed"/"throttled"/"dry-run"."""
    cid = candidate["id"]
    try:
        url, throttled = resolve_url(conn, candidate, tavily_api_key, brave_api_key,
                                      search_budget, period, no_tavily, dry_run)
        if not url:
            if throttled:
                return "throttled"
            _record_failure(conn, cid, "could not resolve a URL", dry_run)
            return "failed"

        text, is_markdown, extraction_note = fetch_and_extract(url, candidate["type"])

        if not screen(text, tag=f"candidate-{cid}"):
            _record_failure(conn, cid, "content screen rejected (L1/L2)", dry_run)
            return "failed"

        chunks = chunk_for_insert(text, is_markdown)
        if not chunks:
            _record_failure(conn, cid, "no chunks produced", dry_run)
            return "failed"

        if dry_run:
            note = f" [{extraction_note}]" if extraction_note else ""
            print(f"[dry-run] candidate {cid} ({candidate['type']}) {candidate['title']!r} "
                  f"-> {url}: {len(chunks)} chunk(s) would be (re)embedded{note}")
            return "dry-run"

        _write_chunks(conn, candidate, url, chunks, extraction_note)
        log(f"candidate {cid}: acquired, {len(chunks)} chunk(s) from {url}")
        return "acquired"
    except Exception as exc:
        _record_failure(conn, cid, str(exc)[:500], dry_run)
        log(f"candidate {cid}: failed: {exc}")
        return "failed"


def cmd_acquire(args):
    conn = rag.connect_discovery()
    tavily_api_key = "" if args.no_tavily else vault_get_tavily_api_key()
    if not args.no_tavily and not tavily_api_key:
        log("WARNING: could not fetch TAVILY_API_KEY from vault -- Tavily resolution disabled "
            "for this run, falling back to Brave (if available)")
    brave_api_key = vault_get_brave_api_key()
    if not brave_api_key:
        log("WARNING: could not fetch BRAVE_API_KEY from vault -- no fallback once this "
            "month's Tavily budget is exhausted")
    search_budget = [SEARCH_RESOLVE_PER_RUN]
    period = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")

    candidates = select_for_acquisition(conn, args.limit, args.type)
    if not candidates:
        print("No candidates ready for acquisition.")
        return 0

    tavily_before = rag.get_search_usage(conn, "tavily", period)
    brave_before = rag.get_search_usage(conn, "brave", period)
    counts = {}
    for candidate in candidates:
        outcome = acquire_one(conn, candidate, tavily_api_key, brave_api_key, search_budget,
                               period, args.no_tavily, args.dry_run)
        counts[outcome] = counts.get(outcome, 0) + 1
    tavily_used = rag.get_search_usage(conn, "tavily", period) - tavily_before
    brave_used = rag.get_search_usage(conn, "brave", period) - brave_before
    tavily_month_total = tavily_before + tavily_used

    print(f"{len(candidates)} candidate(s) attempted: {counts.get('acquired', 0)} acquired, "
          f"{counts.get('failed', 0)} failed, {counts.get('throttled', 0)} throttle-skipped "
          f"(retry next run), {tavily_used} Tavily + {brave_used} Brave search(es) used this "
          f"run ({tavily_month_total}/{TAVILY_MONTHLY_BUDGET} Tavily credits used in {period}).")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_acquire = sub.add_parser("acquire")
    p_acquire.add_argument("--dry-run", action="store_true")
    p_acquire.add_argument("--limit", type=int, default=ACQUIRE_LIMIT_PER_RUN)
    p_acquire.add_argument("--type", choices=sorted(VALID_TYPES), default=None)
    p_acquire.add_argument("--no-tavily", action="store_true")

    args = ap.parse_args()
    if args.cmd == "acquire":
        return cmd_acquire(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
