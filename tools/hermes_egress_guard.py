#!/usr/bin/env python3
# Version: 1.3.0
#
# 1.3.0 (2026-12-03) — S48, found while designing hermes-rag-discovery-acquire.py (a new tool
# that fetches an arbitrary, previously-unknown public URL resolved from untrusted LLM-extracted
# content): no SSRF protection existed anywhere in this codebase for that case, and
# check_destination() is structurally the wrong tool for it -- a (caller, pre-registered-
# destination) allowlist that unconditionally ALLOWS this fleet's own internal subnets
# regardless of caller, and has no way to pre-register a destination that isn't known until a
# search/extraction result resolves it. New assert_public_fetch_target()/fetch_public_url()
# (new UnsafeFetchTarget/TooManyRedirects exceptions) close this: reject non-http(s) schemes,
# check every resolved address against both generic `ipaddress` private/loopback/link-local/
# cloud-metadata ranges AND this module's own _is_internal() (neither alone is sufficient --
# this fleet's 100.64.0.0/10 tailnet isn't IANA-private, and plain RFC1918 isn't in
# _INTERNAL_NETWORKS), and re-validate every redirect hop before following it (a plain
# urlopen() would otherwise let a validated URL's 302 silently reach an internal target with no
# second check -- the classic redirect-based SSRF bypass). check_destination()/check_tool_call()
# themselves are unchanged; this is purely additive.
#
# 1.2.0 (2026-10-18) — S40 Phase D (Tier B, design doc §7): check_tool_call(name, arguments_json)
# is the structural tripwire for hermes-router.py's response-handling path. Two checks: `name`
# must be a published tool in the registry (any row, matched by its `name` field, not its
# destination), and any host/URL-shaped string found inside the parsed `arguments` is run through
# check_destination(value, name) -- treating the tool's own name as the caller identity, so a
# registry row only grants a destination to the function name(s) listed in its own
# allowed_callers, the same non-transferable-grant rule Tier A already holds callers to (§5).
# Nothing in the registry lists a function name as an allowed_caller today (every row's own
# callers are script basenames, Tier A's concern) -- so, correctly, every real call into this
# function right now denies, matching the design's own "nothing to catch yet" framing exactly:
# there is no published tool for a model to call in the first place. Added report_denial() as a
# public wrapper over _report_denial() for exactly this case -- a caller outside this module
# (hermes-router.py) that needs to run the §8 pipeline for a reason check_destination() itself
# never sees (an unregistered function name, which never reaches check_destination() at all).
#
# 1.1.0 (2026-10-18) — S40 Phase B: check_destination() now also runs the design doc's §8
# deny-report pipeline before it raises -- a Matrix notice and a hi-pri email (both via
# hermes_alert_common.py, imported lazily to avoid a load-time cycle with that module's own S40
# Phase A import of this one) and a `hermes-memory` `turns` record (task_id "egress-block", same
# sentinel-task-id convention every existing guard-verdict logger already follows). All
# best-effort -- a reporting failure never masks or delays the denial itself, which has already
# happened by the time any of this runs. Guarded against the one real recursion risk this creates
# (a registry-load failure denies mail.hover.com too, which is exactly the destination the hi-pri
# email itself would use) with a single in-flight flag -- see _report_denial()'s own docstring.
"""
hermes_egress_guard.py — Layer 3: constrains what a real outbound network call is allowed to
target. Symmetric to Layer 1 (hermes_injection_guard.py) and Layer 2 (hermes-guard.py)'s INPUT
screens; this one screens OUTPUT — any destination a real call site is about to reach, or (Tier
B, below) any tool call a backend's response asks the fleet to act on. Target design:
EGRESS_GUARD_DESIGN.md (IMPLEMENTATION_PLAN.md S40).

Two entry points:

    check_destination(url_or_host, caller) -> None   # Tier A -- raises EgressDenied if not allowed
    check_tool_call(name, arguments_json, caller="hermes-router.py") -> None   # Tier B, same

Tier A (§7): real call sites import and use this directly, before making their own outbound
request. Tier B (§7): hermes-router.py's own response-handling path calls this for every
tool_calls/function_call entry it finds in (or reconstructs from) a backend's response, before
relaying it to the caller -- forward-looking, explicitly labeled as such rather than claimed as a
live fix (matching S18's own exit-gate framing): no backend emits one today (confirmed, design
doc §3), so every real invocation of check_tool_call() right now is necessarily denying something
that cannot yet happen in production. Its value is closing the gap *before* it can, not patching
anything live today.

Logic (design doc §7): resolve the destination; if it is fleet-internal (§4), allow. Otherwise,
look it up in the tool registry (§6) — allow only if `caller` is named in that entry's
allowed_callers. An entry does not grant access to a sibling script that happens to share the
same destination.

Fail-safe, not fail-open (§7): if the registry file is missing or fails to parse, this denies
every non-internal destination rather than letting it through unchecked — the same discipline
hermes-dispatch.py's own VALID_TARGETS check already holds to ("a bad response is a failure to
route, never a silent guess").

Internal ranges (§4) are anchored to infra/network-planes.md's own documented planes, not a
blanket 10.0.0.0/8 (16 million addresses wider than anything this fleet's numbering actually
uses): control plane 10.129.1.0/24, data plane 10.129.9.0/30, RDMA plane 10.129.10.0/30, the
tailscale tailnet 100.64.0.0/10, plus loopback 127.0.0.0/8 (always — that is just "this same
host," not a plane). The fuller 10.0.0.0/8 is available only as an explicit, named opt-in
(HERMES_EGRESS_ALLOW_FULL_10_8=1), never the silent default — narrowing the original request's
own stated range is itself a decision worth surfacing, not one to make quietly (design doc §4).

Known, stated limitation (never overclaimed — design doc §9's own discipline): internal-ness is
decided from a literal IP address only, never a hostname lookup. Every real internal call site in
this fleet today already uses a raw IP (or "127.0.0.1"/"localhost") rather than a resolvable
hostname, so this costs no real coverage and keeps the check fully offline and deterministic — no
DNS dependency on this module's own hot path. A future internal destination reached only by
hostname would need either a literal-IP caller change or a registry row of its own; it would NOT
be silently misclassified as external-and-denied without a human noticing (the registry lookup
below still runs, and still denies clearly, naming the unrecognized host).

The Matrix homeserver (Continuwuity) needs no registry entry: confirmed via
infra/continuwuity/continuwuity.toml.template (binds 0.0.0.0:6167) and that directory's own
README (ufw-scoped to allow only from 10.129.1.0/24) — it is control-plane-internal, not one of
the real external exceptions in design doc §5. This resolved one of S40a's two open gates.

No PyYAML: infra/firmament-tool-registry.yaml keeps the .yaml extension for continuity with the
design doc's own illustrative syntax, but — same precedent as infra/hermes-feed-reader/feeds.yaml
and infra/hermes-news-digest/topics.yaml — no YAML is actually parsed. It is a flat `|`-delimited
line per entry, deliberately, so every real caller (most run under the bare system python3, no
venv) needs no PyYAML just to make this check.
"""
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin

REGISTRY_PATH = Path(os.environ.get(
    "HERMES_TOOL_REGISTRY",
    str(Path(__file__).resolve().parent.parent / "infra" / "firmament-tool-registry.yaml")))

MEMORY_URL = os.environ.get("MEMORY_URL", "http://10.129.1.15:8102").rstrip("/")
MEMORY_TOKEN = os.environ.get("MEMORY_TOKEN", "")

_reporting = False  # recursion guard -- see _report_denial()'s own docstring

_INTERNAL_NETWORKS = [
    ipaddress.ip_network("10.129.1.0/24"),    # control plane
    ipaddress.ip_network("10.129.9.0/30"),    # data plane (bond-fabric0)
    ipaddress.ip_network("10.129.10.0/30"),   # RDMA plane
    ipaddress.ip_network("100.64.0.0/10"),    # tailscale tailnet (CGNAT range)
    ipaddress.ip_network("127.0.0.0/8"),      # loopback -- this same host, not a plane
]
if os.environ.get("HERMES_EGRESS_ALLOW_FULL_10_8", "").strip() == "1":
    _INTERNAL_NETWORKS.append(ipaddress.ip_network("10.0.0.0/8"))


class EgressDenied(Exception):
    """Raised by check_destination() for a destination that is neither fleet-internal nor on the
    calling script's own registry entry. Every wrapped call site treats this as a hard failure of
    that one outbound request -- never a silent fallback to making it anyway (design doc §8.1)."""


def _extract_host(url_or_host):
    """Accepts either a full URL (http(s), used by every real call site today) or a bare
    hostname/SSH-alias string (hermes-linodemercury-watch.py's ssh/scp target, which has no
    scheme). Returns None if no host could be parsed out."""
    if "://" in url_or_host:
        return urlparse(url_or_host).hostname
    return url_or_host.split("/")[0].split(":")[0] or None


def _is_internal(host):
    if host == "localhost":
        host = "127.0.0.1"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        # Not a literal IP -- can't be proven internal from the address alone. See the module
        # docstring's "known, stated limitation": the registry decides from here.
        return False
    return any(ip in net for net in _INTERNAL_NETWORKS)


def _load_registry(path=None):
    """Returns {destination_hostname: {"name", "kind", "allowed_callers": set(...)}}. Raises on a
    missing or malformed file -- check_destination() treats that as a reason to deny, never a
    reason to skip the check (§7's fail-safe rule)."""
    path = Path(path or REGISTRY_PATH)
    text = path.read_text(encoding="utf-8")  # raises FileNotFoundError if missing -- on purpose
    entries = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 4 or not all(parts):
            raise ValueError(f"{path} line {lineno}: expected "
                              f"'name | kind | allowed_callers | destination', got {raw!r}")
        name, kind, callers, destination = parts
        entries[destination.lower()] = {
            "name": name,
            "kind": kind,
            "allowed_callers": {c.strip() for c in callers.split(",") if c.strip()},
        }
    return entries


def _record_denial(caller, attempted, reason, ts):
    """Writes one row to hermes-memory's `turns` table (design doc §8.4): task_id sentinel
    "egress-block", agent "egress-guard", role "system", a JSON blob in `raw` -- the same
    sentinel-task-id convention every existing guard-verdict logger already follows. Best-effort
    -- silently skipped with no MEMORY_TOKEN, and any failure here must never mask the denial
    itself, which has already happened by the time this runs."""
    if not MEMORY_TOKEN:
        return
    raw = json.dumps({"caller": caller, "attempted": attempted, "reason": reason, "timestamp": ts})
    req = urllib.request.Request(
        f"{MEMORY_URL}/turns",
        data=json.dumps({"task_id": "egress-block", "agent": "egress-guard", "role": "system",
                          "raw": raw}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {MEMORY_TOKEN}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except Exception:
        pass


def _report_denial(caller, attempted, reason):
    """Best-effort -- never raises, and never delays or masks the denial itself (check_destination()
    has already decided to deny by the time this runs; this only reports that decision). Design doc
    §8's pipeline: Matrix notice + hi-pri email, both via hermes_alert_common.py (imported lazily --
    that module itself imports this one for its own S40 Phase A egress checks, so importing it back
    at this module's top level would be a load-time cycle), plus the hermes-memory record above.

    Recursion guard: the one real loop this design creates is a registry-load failure, which denies
    EVERY non-internal destination fail-safe -- including mail.hover.com, the hi-pri email's own
    destination. Without this flag, that nested denial would call back into this function, try to
    email again, deny again, and so on. The Matrix notice still gets through in that exact scenario
    (Matrix resolves fleet-internal and never touches the registry), which is the channel that
    matters most when non-internal egress is failing fleet-wide."""
    global _reporting
    if _reporting:
        return
    _reporting = True
    try:
        ts = datetime.now(timezone.utc).isoformat()
        text = f"caller={caller} attempted={attempted!r} reason={reason}"
        try:
            import hermes_alert_common
            hermes_alert_common.matrix_notice(f"[EGRESS DENIED] {text}")
            hermes_alert_common.send_email(f"Egress denied: {caller} -> {attempted}",
                                            f"{text}\ntimestamp={ts}", priority="critical")
        except Exception:
            pass
        _record_denial(caller, attempted, reason, ts)
    finally:
        _reporting = False


def check_destination(url_or_host, caller):
    """Raises EgressDenied if `url_or_host` is neither fleet-internal (§4) nor on `caller`'s own
    whitelist entry in the tool registry (§6). `caller` is the script actually making the
    outbound call (its own basename, e.g. "hermes-websearch.py") -- not whoever invoked it, for a
    shared module like hermes_alert_common.py that several scripts import.

    Every deny path below also runs the §8 report pipeline (_report_denial()) before raising --
    see that function's own docstring."""
    host = _extract_host(url_or_host)
    if not host:
        reason = f"could not parse a destination host out of {url_or_host!r}"
        _report_denial(caller, url_or_host, reason)
        raise EgressDenied(f"{caller}: {reason}")
    if _is_internal(host):
        return
    try:
        registry = _load_registry()
    except Exception as exc:
        reason = f"tool registry unavailable ({exc}) -- denying non-internal egress fail-safe"
        _report_denial(caller, host, reason)
        raise EgressDenied(f"{caller}: {reason}") from exc
    entry = registry.get(host.lower())
    if entry is None or caller not in entry["allowed_callers"]:
        reason = f"{host!r} is not on this caller's egress whitelist"
        _report_denial(caller, host, reason)
        raise EgressDenied(f"{caller}: {reason}")


# ── SSRF-safe fetch of an arbitrary, previously-unknown public URL (1.3.0, S48) ────────────────
#
# check_destination() above is the wrong tool for this: it's a (caller, pre-registered-
# destination) allowlist, and it unconditionally ALLOWS this fleet's own internal subnets
# (_is_internal(), regardless of caller or registry) -- exactly backwards for "fetch an
# arbitrary public URL, block private/internal targets," which has no destination to
# pre-register in the first place. This is a second, narrower sub-question under this module's
# same ownership (Layer 3: what an outbound call is allowed to target): not "is this a known
# destination" but "is this resolved network location a legitimate public target at all."

FetchResult = namedtuple("FetchResult", ["final_url", "status", "content_type", "body"])


class UnsafeFetchTarget(Exception):
    """Raised by assert_public_fetch_target()/fetch_public_url() when a resolved destination is
    not a legitimate public internet target. Deliberately distinct from EgressDenied: that one
    is an allowlist mismatch against a KNOWN destination; this one means there was never a
    registry row to check -- the destination is arbitrary, resolved from untrusted content
    (an LLM-extracted candidate title, a search result), and turned out to resolve to a
    private/loopback/link-local/fleet-internal address instead of a real public one."""


class TooManyRedirects(Exception):
    """Raised by fetch_public_url() when a redirect chain exceeds max_redirects -- a loop-safety
    limit, kept distinct from UnsafeFetchTarget (which is a verdict about one target, not a
    limit on how many hops were followed to find it)."""


def assert_public_fetch_target(url, caller):
    """Raises UnsafeFetchTarget unless `url` is a real, globally-routable http(s) target.
    Checks the union of two independent conditions -- neither is sufficient alone:

      - Python's own `ipaddress` per-address properties (is_private/is_loopback/is_link_local/
        is_multicast/is_reserved/is_unspecified) -- covers RFC1918 (10/8, 172.16/12, 192.168/16)
        and link-local/cloud-metadata (169.254.0.0/16, e.g. the AWS/GCP/Azure metadata endpoint
        at 169.254.169.254), none of which _is_internal() below treats as internal (by design --
        see its own module-level docstring: 10.0.0.0/8 is NOT blanket-internal here).
      - This module's own _is_internal()/_INTERNAL_NETWORKS (line 105) -- catches this fleet's
        own specific control/data/RDMA/tailnet subnets, including 100.64.0.0/10 (tailscale's
        CGNAT range), which the generic `ipaddress` properties do NOT classify as private.

    Every resolved address is checked, not just the first -- a resolver can legitimately return
    a public address alongside a private one for the same hostname. Returns the validated host
    on success.

    Named, deliberately accepted residual risk: a DNS-rebinding TOCTOU between this check and
    the real connection a moment later (fetch_public_url(), below) is NOT closed -- both
    independently re-resolve the hostname rather than pinning one address for the actual
    socket. Accepted for this fleet's real threat model here (the untrusted input is an
    extracted title or search query, not an attacker with live DNS control timed to this one
    fetch), stated plainly rather than silently assumed covered."""
    scheme = urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise UnsafeFetchTarget(f"{caller}: unsupported scheme {scheme!r} in {url!r}")
    host = _extract_host(url)
    if not host:
        raise UnsafeFetchTarget(f"{caller}: could not parse a destination host out of {url!r}")
    try:
        candidates = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            raise UnsafeFetchTarget(f"{caller}: could not resolve host {host!r}: {exc}") from exc
        candidates = {ipaddress.ip_address(info[4][0]) for info in infos}
    for ip in candidates:
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified or _is_internal(str(ip))):
            raise UnsafeFetchTarget(f"{caller}: {host!r} resolves to non-public address {ip}")
    return host


class _NoFollowRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Turns every 3xx into a raised HTTPError instead of urllib's own default silent
    auto-follow. fetch_public_url()'s own redirect loop (below) re-validates each hop's
    Location via assert_public_fetch_target() BEFORE ever connecting to it -- without this
    override, urlopen() would follow a validated URL's malicious redirect straight to an
    internal target with no second check at all, the classic redirect-based SSRF bypass."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_public_url(url, caller, timeout=30, max_bytes=5_000_000, max_redirects=5, headers=None):
    """The actual outbound fetch for an arbitrary, previously-unknown public URL. Re-validates
    every redirect hop via assert_public_fetch_target() before following it, so validation and
    connection are never separated by an exploitable gap at a redirect boundary (see
    _NoFollowRedirectHandler's own docstring for why that gap matters). Raises UnsafeFetchTarget
    on an unsafe target (initial or any redirect hop) or an oversized response, TooManyRedirects
    past `max_redirects`, or lets a non-redirect HTTPError/URLError propagate as-is."""
    opener = urllib.request.build_opener(_NoFollowRedirectHandler)
    current = url
    for _ in range(max_redirects + 1):
        assert_public_fetch_target(current, caller)
        req = urllib.request.Request(current, headers=headers or {})
        try:
            with opener.open(req, timeout=timeout) as resp:
                body = resp.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise UnsafeFetchTarget(
                        f"{caller}: response from {current!r} exceeded {max_bytes} bytes")
                return FetchResult(current, resp.status, resp.headers.get("Content-Type", ""), body)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise UnsafeFetchTarget(
                        f"{caller}: redirect from {current!r} with no Location header") from exc
                current = urljoin(current, location)
                continue
            raise
    raise TooManyRedirects(f"{caller}: exceeded {max_redirects} redirects starting from {url!r}")


def report_denial(caller, attempted, reason):
    """Public wrapper over _report_denial() (§8's Matrix+email+record pipeline) for a caller
    outside this module that needs to run it for a reason check_destination() itself never sees
    -- Tier B's "unregistered function name" case below never reaches check_destination() at all,
    since there is no destination to check yet at that point, only a name."""
    _report_denial(caller, attempted, reason)


# ── Tier B: the router-level structural tripwire (§7) ──────────────────────────────────────────

_IP_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
# Requires a final all-alphabetic label of 2+ characters (a TLD shape) so an ordinary decimal
# number or version string ("3.14", "1.2.3") never false-positives into a destination check --
# found while writing this, not assumed; see check_tool_call()'s own docstring for the tradeoff
# this leaves (a bare hostname with no dot, e.g. "localhost", is not caught by this heuristic).
_HOSTNAME_RE = re.compile(
    r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*\.[a-zA-Z]{2,}$")
_URL_RE = re.compile(r"^https?://\S+$", re.I)


def _looks_like_host_or_url(value):
    v = value.strip()
    return bool(_URL_RE.match(v) or _IP_RE.match(v) or _HOSTNAME_RE.match(v))


def _iter_strings(obj):
    """Walks an arbitrarily-nested JSON value (dict/list/scalar) and yields every string found,
    at any depth -- a tool call's arguments object has no fixed shape, so there is no single key
    name to check."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_strings(v)


def is_registered_function(name):
    """True if `name` appears as some registry row's own `name` field (any kind) -- Tier B's
    first check: is this even a published tool, regardless of what it was called with. Fail-safe
    like check_destination(): a registry that can't be loaded means nothing is registered, never
    that everything is."""
    try:
        registry = _load_registry()
    except Exception:
        return False
    return any(entry["name"] == name for entry in registry.values())


def check_tool_call(name, arguments_json, caller="hermes-router.py"):
    """Tier B (design doc §7): validates one model-returned tool call before hermes-router.py
    ever relays it to the caller. Raises EgressDenied if `name` is not a published tool in the
    registry (checked unconditionally -- an unregistered tool with no URL-shaped argument at all
    must still deny, so this cannot be folded into the loop below), or if any host/URL-shaped
    string found inside `arguments_json` (a JSON-encoded string, the wire shape both OpenAI's
    `tool_calls[].function.arguments` and the legacy `function_call.arguments` use) fails
    check_destination() for that same name -- the tool's own name is the caller identity, so a
    registry row only grants its destination to the function name(s) actually listed in its own
    allowed_callers, never implicitly to whichever script happens to be running the router.

    Malformed `arguments_json` (not valid JSON, or valid JSON that isn't a string/dict/list) is
    treated as "no arguments to check" rather than a parse error to raise on -- the name check
    above already ran and already denies an unregistered tool regardless; a registered tool that
    sent unparseable arguments has a bug worth noticing elsewhere, not a reason for this function
    to raise something other than EgressDenied.

    Known, stated limitation (same discipline as check_destination()'s own): the host/URL
    heuristic below requires a dot (`_HOSTNAME_RE`), so a bare single-label hostname with no TLD
    shape (e.g. "localhost") inside an argument is not caught. Every real internal call site in
    this fleet already uses a literal IP or "127.0.0.1" rather than a bare hostname (§4's own
    note), so this is not believed to cost real coverage today, but it is a real gap in the
    heuristic, not a secretly-complete one."""
    if not is_registered_function(name):
        reason = f"{name!r} is not a published tool in the registry"
        report_denial(caller, name, reason)
        raise EgressDenied(f"{caller}: {reason}")
    try:
        args = json.loads(arguments_json) if arguments_json else None
    except (ValueError, TypeError):
        args = None
    for value in _iter_strings(args):
        if _looks_like_host_or_url(value):
            check_destination(value, name)  # raises + reports on its own, same as Tier A
