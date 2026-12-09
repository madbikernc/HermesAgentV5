#!/usr/bin/env python3
# Version: 1.0.0
#
# Offline check for tools/hermes-status.py's 1.8.0/1.9.0 fix: once a claim is acked and the task
# flipped to "checking", nothing else will ever move it out of that state if something downstream
# throws -- found live 2026-12-08, a transient socket timeout inside publish_result() stranded a
# real pfsense-status task forever, until hermes-presenter.py's own 5-minute generic fallback
# eventually papered over it with a content-free message. process_one() now wraps
# _run_claimed_task() in a try/except that always reaches a terminal state, with publish_result()
# itself as the primary path and a bare set_task_state(..., "error") (which never raises) as the
# fallback if publish_result() also fails.
#
# Run: python3 infra/hermes-status/tests/test_stranded_task.py

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def load():
    spec = importlib.util.spec_from_file_location("status_test_target", REPO / "tools" / "hermes-status.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load()
    failures = []

    base_claim = {"id": 1, "message": {"task_id": "task-1", "memory_ref": "turn:1"}}
    mod.claim_next = lambda topic: dict(base_claim)
    mod.fetch_raw_text = lambda task_id, memory_ref: "pfsense status"
    mod.ack_claim = lambda claim_id: None
    mod.parse_source = lambda text: ("pfsense", None)

    state_calls = []
    mod.set_task_state = lambda task_id, state, topic=None: state_calls.append((task_id, state))

    # -- _run_claimed_task raises, publish_result succeeds: must still reach a terminal state
    # via publish_result(), not just the "checking" write already made before the exception --
    def raising_task(task_id, memory_ref, source, arg):
        raise RuntimeError("boom downstream")

    mod._run_claimed_task = raising_task

    publish_calls = []
    mod.publish_result = lambda task_id, memory_ref, ok, message: publish_calls.append((task_id, ok, message))

    result = mod.process_one()

    if result is not True:
        failures.append(f"process_one() did not return True after a downstream exception (got {result!r})")
    if not publish_calls or publish_calls[-1][1] is not False:
        failures.append("a downstream exception does not reach publish_result(ok=False, ...)")

    # -- _run_claimed_task raises AND publish_result also raises: must still fall back to a
    # terminal set_task_state("error"), never propagate --
    state_calls.clear()
    publish_calls.clear()

    def raising_publish(task_id, memory_ref, ok, message):
        raise RuntimeError("memory unreachable too")

    mod.publish_result = raising_publish

    try:
        result2 = mod.process_one()
    except Exception as exc:
        failures.append(f"process_one() raised instead of swallowing a double failure: {exc}")
        result2 = None

    if result2 is not True:
        failures.append(f"process_one() did not return True after a double failure (got {result2!r})")
    if ("task-1", "error") not in state_calls:
        failures.append("a double failure (downstream + publish_result) never forces state to 'error'")

    for f in failures:
        print("  FAIL", f)
    print(f"{4 - len(failures)}/4 checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
