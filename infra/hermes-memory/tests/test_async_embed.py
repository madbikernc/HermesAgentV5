#!/usr/bin/env python3
# Version: 1.2.0
#
# 1.2.0 (2026-12-09) — coverage for hermes-memory.py 1.8.0's corrected design, after the first
# design (diffing turns against vec_turns) caused a live incident mid-session -- see that file's
# own changelog. embed_backlog is now backed by a dedicated embed_failures table, written
# directly by _embed_and_store()'s own two except blocks via the new _record_embed_failure().
# Rewrote the embed_backlog checks: both failure paths (embed() raising, and the vec_turns INSERT
# itself raising) must now write an embed_failures row, and _embed_backlog_count()'s query is a
# plain COUNT against that one table, no longer expected to reference turns/vec_turns at all. The
# old "a failed embed() never touches the database" assertion is gone -- that was true of the old
# design and is no longer the intended behavior of the new one.
#
# 1.1.0 (2026-12-08) — coverage for hermes-memory.py 1.7.0's own follow-up: a failed background
# embed had no way for anything outside this process to notice (found while auditing the
# fleetops UI for stale/missing capabilities). /health now reports embed_backlog via the new
# _embed_backlog_count() method. Tested the same way as _embed_and_store() below -- mod.connect
# swapped for a fake since the real one needs the sqlite_vec extension -- covering the counting
# query itself and that a DB failure is swallowed and reported as None, never raised (this runs
# on /health, which every caller already polls unauthenticated; it must not be the thing that
# makes a health check fail).
#
# 1.0.0 — Offline check for tools/hermes-memory.py's 1.7.0 change: embedding now happens off the
# request path, in _embed_and_store(), which _create_turn() submits to _embed_executor only
# after it has already committed the turns-table row and sent the 201 response. Can't exercise
# _create_turn() itself here -- it needs the real sqlite_vec extension (connect()'s own docstring
# says so), not available outside the fleet's own venv -- so this checks _embed_and_store() in
# isolation: a successful embed() must reach pack_vec() and an INSERT into vec_turns, and a
# failing embed() (backend down, timeout, dim mismatch) must be swallowed and logged, never
# raised -- there is no HTTP response left for it to surface on by the time this runs.
#
# Run: python3 infra/hermes-memory/tests/test_async_embed.py

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

REPO = Path(__file__).resolve().parents[3]


def load():
    spec = importlib.util.spec_from_file_location("memory_test_target", REPO / "tools" / "hermes-memory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()
    failures = []

    # -- success path: embed() returns a vector, _embed_and_store must INSERT it --
    mod.embed = lambda raw: [0.1, 0.2]
    mod.pack_vec = lambda vec: b"packed"
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    mod.connect = lambda readonly=False: fake_conn

    mod._embed_and_store(42, "task-1", "presenter", "hello")

    inserted = any(
        call.args and "INSERT INTO vec_turns" in call.args[0]
        for call in fake_conn.execute.call_args_list
    )
    if not inserted:
        failures.append("a successful embed() does not reach an INSERT INTO vec_turns")

    # -- failure path: embed() raises, _embed_and_store must swallow it, not raise, and must
    # record it in embed_failures (the whole point of 1.8.0's corrected design) --
    def raising_embed(raw):
        raise RuntimeError("embedding backend unreachable: boom")

    mod.embed = raising_embed
    fake_conn.reset_mock()

    try:
        mod._embed_and_store(43, "task-2", "status", "hello")
    except Exception as exc:
        failures.append(f"_embed_and_store raised instead of swallowing a failed embed(): {exc}")

    recorded = [
        call for call in fake_conn.execute.call_args_list
        if call.args and "INSERT" in call.args[0] and "embed_failures" in call.args[0]
    ]
    if not recorded:
        failures.append("a failed embed() did not write an embed_failures row")
    elif recorded[0].args[1][0] != 43:
        failures.append(f"the embed_failures row recorded the wrong turn_id: {recorded[0].args[1]!r}")

    # -- failure path 2: embed() succeeds but the vec_turns INSERT itself raises -- also recorded --
    mod.embed = lambda raw: [0.1, 0.2]
    fake_conn.reset_mock()
    real_execute = fake_conn.execute

    def failing_insert(sql, *args, **kwargs):
        if "INSERT INTO vec_turns" in sql:
            raise RuntimeError("attempt to write a readonly database")
        return real_execute(sql, *args, **kwargs)

    fake_conn.execute = MagicMock(side_effect=failing_insert)
    try:
        mod._embed_and_store(44, "task-3", "status", "hello")
    except Exception as exc:
        failures.append(f"_embed_and_store raised instead of swallowing a failed vec_turns insert: {exc}")
    recorded2 = [
        call for call in fake_conn.execute.call_args_list
        if call.args and "INSERT" in call.args[0] and "embed_failures" in call.args[0]
    ]
    if not recorded2:
        failures.append("a failed vec_turns insert did not also write an embed_failures row")
    fake_conn.execute = real_execute

    # -- /health's embed_backlog count: a plain query result passes through, no join involved --
    count_conn = MagicMock()
    count_conn.__enter__.return_value = count_conn
    count_conn.__exit__.return_value = False
    count_conn.execute.return_value.fetchone.return_value = (3,)
    mod.connect = lambda readonly=False: count_conn
    count = mod.Handler._embed_backlog_count(None)
    if count != 3:
        failures.append(f"_embed_backlog_count did not return the query result: {count!r}")
    queried = count_conn.execute.call_args_list[0].args[0] if count_conn.execute.call_args_list else ""
    if "embed_failures" not in queried:
        failures.append(f"_embed_backlog_count's query does not reference embed_failures: {queried!r}")
    if "turns t" in queried or "vec_turns" in queried:
        failures.append(f"_embed_backlog_count still scans turns/vec_turns, the old broken design: {queried!r}")

    # -- and a DB failure (store unreachable, extension missing) is swallowed, not raised --
    def raising_connect(readonly=False):
        raise RuntimeError("no such table: vec_turns")

    mod.connect = raising_connect
    try:
        count = mod.Handler._embed_backlog_count(None)
    except Exception as exc:
        failures.append(f"_embed_backlog_count raised instead of swallowing a DB failure: {exc}")
        count = "raised"
    if count is not None and count != "raised":
        failures.append(f"a DB failure should report as None, not {count!r}")

    total = 10
    for f in failures:
        print("  FAIL", f)
    print(f"{total - len(failures)}/{total} checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
