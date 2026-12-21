#!/usr/bin/env python3
# Version: 1.0.0
#
# 1.0.0 (2026-12-18) — coverage for hermes-memory.py 1.8.1's fix: every call site in that file
# does `with connect() as conn:`, relying on the `with` block to close the connection -- but
# sqlite3.Connection's own __exit__ only commits/rolls back, never closes, which leaked one open
# connection (two fds) per call for the life of the process and was caught live on dgx-spark after
# an 8-day uptime pegged the service at its 1024-fd limit. _ConnCtx is the wrapper that makes
# `with connect() as conn:` actually close. Tested directly against a real sqlite3 connection (no
# sqlite_vec needed -- _ConnCtx has no dependency on the extension) rather than mocked, since the
# whole point is to prove a real .close() happens, which a MagicMock-based test (like
# test_async_embed.py's) cannot catch.
#
# Run: python3 infra/hermes-memory/tests/test_connect_closes.py

import importlib.util
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def load():
    spec = importlib.util.spec_from_file_location("memory_test_target", REPO / "tools" / "hermes-memory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()
    failures = []

    # -- normal exit: __enter__ returns the real connection, __exit__ commits and closes --
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (x)")
    with mod._ConnCtx(conn) as c:
        if c is not conn:
            failures.append("__enter__ did not return the wrapped connection itself")
        c.execute("INSERT INTO t VALUES (1)")
    try:
        conn.execute("SELECT 1")
        failures.append("connection is still open after a normal `with` exit -- not closed")
    except sqlite3.ProgrammingError:
        pass  # expected: closed connections raise on any further use

    # -- a committed change is visible to a fresh connection (proves commit, not just close) --
    import tempfile
    import os
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        real_conn = sqlite3.connect(path)
        real_conn.execute("CREATE TABLE t (x)")
        with mod._ConnCtx(real_conn) as c:
            c.execute("INSERT INTO t VALUES (99)")
        check_conn = sqlite3.connect(path)
        row = check_conn.execute("SELECT x FROM t").fetchone()
        check_conn.close()
        if row != (99,):
            failures.append(f"a normal `with` exit did not commit the pending write: {row!r}")
    finally:
        os.remove(path)

    # -- exception exit: rolls back (not commit) and still closes, and re-raises --
    conn3 = sqlite3.connect(":memory:")
    conn3.execute("CREATE TABLE t (x)")
    raised = False
    try:
        with mod._ConnCtx(conn3) as c:
            c.execute("INSERT INTO t VALUES (3)")
            raise RuntimeError("boom")
    except RuntimeError:
        raised = True
    if not raised:
        failures.append("__exit__ swallowed the exception instead of propagating it")
    try:
        conn3.execute("SELECT 1")
        failures.append("connection is still open after an exceptional `with` exit -- not closed")
    except sqlite3.ProgrammingError:
        pass

    # -- the fd-leak regression itself: many sequential connect()-shaped uses must not accumulate
    # open connections. Exercises _ConnCtx directly (not connect(), which needs sqlite_vec) against
    # a real file-backed db, since :memory: connections don't share fds the way file-backed ones do.
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        setup = sqlite3.connect(path)
        setup.execute("CREATE TABLE t (x)")
        setup.commit()
        setup.close()
        open_conns = []
        for i in range(200):
            raw = sqlite3.connect(path)
            with mod._ConnCtx(raw) as c:
                c.execute("INSERT INTO t VALUES (?)", (i,))
            open_conns.append(raw)  # keep a reference; if close() worked, using it now must fail
        still_usable = sum(1 for c in open_conns if _is_open(c))
        if still_usable > 0:
            failures.append(f"{still_usable}/200 connections were still open after their `with` "
                             f"block exited -- the fd leak this fix exists to close")
    finally:
        os.remove(path)

    total = 5
    for f in failures:
        print("  FAIL", f)
    print(f"{total - len(failures)}/{total} checks passed")
    sys.exit(1 if failures else 0)


def _is_open(conn):
    try:
        conn.execute("SELECT 1")
        return True
    except sqlite3.ProgrammingError:
        return False


if __name__ == "__main__":
    main()
