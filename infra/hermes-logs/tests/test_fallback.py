#!/usr/bin/env python3
# Version: 2.0.0
#
# 2.0.0 (2026-12-22) — Direct operator request, fleet-wide role-naming honesty pass: rewritten
# from scratch. `ask_super()` (renamed `ask_polymath()`, hermes-logs.py 1.9.0) no longer has a
# fallback at all -- `log-analyst` and `super` had both consolidated onto the same shared backend
# before either name was retired, so the 502/503-triggered retry-under-a-different-name this file
# used to test was already meaningless, and infra/hermes-dispatcher/dispatcher.py 2.0.0 now
# rejects both names outright regardless. What's left to check: a single call to `polymath`, its
# content returned untouched, and that ANY HTTP error (not just a 400) now propagates -- there is
# no longer a status-code-dependent branch to mask one but not another.
#
# 1.0.0 (2026-11-04) — Offline checks for hermes-logs.py 1.7.0's ask_super() fallback (retired,
# see above).
#
# No network: hermes-logs' _post() is replaced with a fake router.
#
# What it covers:
#   * a normal call -> one call, to polymath, its content returned
#   * any HTTP error (502, 503, 400 alike) -> raises, nothing catches or retries it
#
# Run: python3 infra/hermes-logs/tests/test_fallback.py
import importlib.util
import io
import sys
import urllib.error
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if not cond:
        FAILURES.append(f"{label} {detail}".strip())
        print(f"FAIL: {label} {detail}")
    else:
        print(f"PASS: {label}")


spec = importlib.util.spec_from_file_location("hermes_logs", REPO / "tools" / "hermes-logs.py")
logs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logs)


def fake_router(http_error_status=None):
    calls = []

    def post(url, payload, token=None, timeout=15, analysis=False):
        calls.append(payload["model"])
        if http_error_status:
            raise urllib.error.HTTPError(url, http_error_status, "err", {}, io.BytesIO(b""))
        return {"choices": [{"message": {"content": f"answer from {payload['model']}"}}]}

    logs._post = post
    return calls


calls = fake_router()
out = logs.ask_polymath("check", "raw", "some log lines")
check("a normal call goes to polymath, once", out == "answer from polymath" and calls == ["polymath"], str(calls))

for status in (502, 503, 400):
    calls = fake_router(status)
    try:
        logs.ask_polymath("check", "raw", "some log lines")
        check(f"a {status} is not masked by any fallback", False, "no exception raised")
    except urllib.error.HTTPError as exc:
        check(f"a {status} is not masked by any fallback",
              exc.code == status and calls == ["polymath"], str(calls))

print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} passed")
sys.exit(1 if FAILURES else 0)
