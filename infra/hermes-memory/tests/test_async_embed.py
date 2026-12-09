#!/usr/bin/env python3
# Version: 1.0.0
#
# Offline check for tools/hermes-memory.py's 1.7.0 change: embedding now happens off the request
# path, in _embed_and_store(), which _create_turn() submits to _embed_executor only after it has
# already committed the turns-table row and sent the 201 response. Can't exercise _create_turn()
# itself here -- it needs the real sqlite_vec extension (connect()'s own docstring says so), not
# available outside the fleet's own venv -- so this checks _embed_and_store() in isolation: a
# successful embed() must reach pack_vec() and an INSERT into vec_turns, and a failing embed()
# (backend down, timeout, dim mismatch) must be swallowed and logged, never raised -- there is no
# HTTP response left for it to surface on by the time this runs.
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
    # never touch the database at all (nothing to insert) --
    def raising_embed(raw):
        raise RuntimeError("embedding backend unreachable: boom")

    mod.embed = raising_embed
    fake_conn.reset_mock()

    try:
        mod._embed_and_store(43, "task-2", "status", "hello")
    except Exception as exc:
        failures.append(f"_embed_and_store raised instead of swallowing a failed embed(): {exc}")

    if fake_conn.execute.call_args_list:
        failures.append("a failed embed() still touched the database")

    for f in failures:
        print("  FAIL", f)
    print(f"{2 - len(failures)}/2 checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
