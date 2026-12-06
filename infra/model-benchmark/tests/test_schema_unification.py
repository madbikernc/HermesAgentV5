#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-06) — coverage for hermes_benchmark_common.py 1.7.0: HermesGuard decommissioned
# fleet-wide. "fleet_guard" dropped from check_all_suites_split()'s expected-ALL_SUITES-members
# loop (it's gone from ALL_SUITES now), and check_guard_eval_adapter() removed entirely --
# hermes-guard-eval.py, the module it loaded and exercised, is archived to
# infra/hermes-guard-archive-12-2026/ along with the rest of HermesGuard.
#
# Offline checks for S39 Phase A (FLEET_BENCHMARK_DESIGN.md S7, after S39a's sign-off 2026-10-22):
# the shared-history adapters added to hermes-rag-eval.py and hermes-bakeoff-typesafe.py, plus
# hermes_benchmark_common.py's ALL_SUITES/TIER0_SUITES split. No network, no live backends, no
# fleet node -- every adapter writes to a temp history file, and each tool's own real-service
# dependency (hermes_rag_common's sqlite-vec connection, the TypeSafe/dispatch/rerank backends) is
# never exercised, only the pure result-list -> history-entry logic each adapter adds around it.
#
# What it covers is specifically the logic that would otherwise only fail in production:
#   * ALL_SUITES vs. TIER0_SUITES: the real validation-gap found while extending ALL_SUITES for
#     the shared schema -- hermes-benchmark-model.py's dispatch is a hardcoded per-suite branch
#     sequence, not a generic lookup, so validating --suites against the newly-widened ALL_SUITES
#     would have let a fleet_* suite name pass validation and then silently do nothing
#   * each adapter writes the right suite key(s) with the right accuracy, under the right
#     role_or_endpoint, and never when the task(s) it depends on didn't run
#
# Run: python3 infra/model-benchmark/tests/test_schema_unification.py
import importlib.util
import os
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def load(name, filename, stub_siblings=None):
    """Loads a hyphenated tool by path, same idiom test_model_scout.py already uses. Optionally
    pre-registers stub sibling modules in sys.modules first, so a tool that imports something
    needing a venv this test doesn't have (sqlite-vec) can still be loaded and exercised for its
    own pure logic."""
    if stub_siblings:
        for mod_name, attrs in stub_siblings.items():
            stub = types.ModuleType(mod_name)
            for k, v in attrs.items():
                setattr(stub, k, v)
            sys.modules[mod_name] = stub
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def redirect_history(mod, tmp):
    """Points this already-loaded tool's own hermes_benchmark_common reference at a temp-only
    history file, so no check below can ever touch a real NAS2 mount or local state file."""
    mod.bc.LOCAL_HISTORY_PATH = Path(tmp) / "hist.jsonl"
    mod.bc.NAS_MOUNT_ROOT = Path(tmp) / "no-such-mount"
    return mod.bc.LOCAL_HISTORY_PATH


def read_entries(path):
    if not path.exists() or not path.read_text().strip():
        return []
    import json
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check_all_suites_split(bc):
    print("\n[ALL_SUITES vs. TIER0_SUITES -- the real validation gap]")
    check("TIER0_SUITES is exactly the original five",
          bc.TIER0_SUITES == ["mmlu_pro", "gpqa_diamond", "ifeval", "bfcl", "swebench"],
          str(bc.TIER0_SUITES))
    check("ALL_SUITES is a strict superset of TIER0_SUITES",
          set(bc.TIER0_SUITES) <= set(bc.ALL_SUITES))
    for name in ("fleet_dispatch_routing", "fleet_mc_intent", "fleet_rag_recall",
                 "fleet_coder_fix", "fleet_coder_build"):
        check(f"{name!r} is in ALL_SUITES but not TIER0_SUITES",
              name in bc.ALL_SUITES and name not in bc.TIER0_SUITES)

    hbm = load("hermes_benchmark_model_svalidate", "hermes-benchmark-model.py")
    # Exercise the real validation line directly rather than re-deriving the logic here.
    sys.argv = ["hermes-benchmark-model.py", "--model-id", "x", "--role", "dispatch",
                "--suites", "fleet_coder_fix"]
    try:
        hbm.main()
        check("a fleet_* suite is rejected by hermes-benchmark-model.py's own --suites validation",
              False, "-- main() did not raise/exit")
    except SystemExit as exc:
        check("a fleet_* suite is rejected by hermes-benchmark-model.py's own --suites validation",
              exc.code != 0, f"exit code {exc.code}")


def check_rag_eval_adapter():
    print("\n[hermes-rag-eval.py: record_shared_history()]")
    stub_rc = {"sanitize_llm_input": lambda *a, **k: "", "router_chat": lambda *a, **k: "",
               "connect": lambda *a, **k: None, "search": lambda *a, **k: []}
    mod = load("hermes_rag_eval_test", "hermes-rag-eval.py",
               stub_siblings={"hermes_rag_common": stub_rc})
    with tempfile.TemporaryDirectory() as tmp:
        hist = redirect_history(mod, tmp)
        mod.record_shared_history("rag (test)", 5, 0.812)
        entries = read_entries(hist)
        check("exactly one entry written", len(entries) == 1, str(entries))
        e = entries[0]
        check("role_or_endpoint is 'rag'", e.get("role_or_endpoint") == "rag")
        check("model_id is carried through", e.get("model_id") == "rag (test)")
        check("fleet_rag_recall carries the right metric/value/limit",
              e["suites"].get("fleet_rag_recall") == {"metric": "recall@5", "value": 0.812, "limit": 5},
              str(e["suites"]))


def check_bakeoff_adapter():
    print("\n[hermes-bakeoff-typesafe.py: record_shared_history()]")
    mod = load("hermes_bakeoff_typesafe_test", "hermes-bakeoff-typesafe.py")
    with tempfile.TemporaryDirectory() as tmp:
        hist = redirect_history(mod, tmp)
        results = [
            {"task": "dispatch", "input": "a", "gold": "x", "local": "x"},
            {"task": "dispatch", "input": "b", "gold": "y", "local": "y"},
            {"task": "dispatch", "input": "c", "gold": "z", "local": "q"},
            {"task": "mcintent", "input": "d", "gold": "GOTO", "local": "GOTO"},
        ]
        mod.record_shared_history(results, "dispatch (test)")
        entries = read_entries(hist)
        check("exactly one entry written for a mixed dispatch+mcintent run",
              len(entries) == 1, str(entries))
        suites = entries[0]["suites"]
        check("fleet_dispatch_routing accuracy is 2/3",
              abs(suites["fleet_dispatch_routing"]["value"] - (2 / 3)) < 1e-9, str(suites))
        check("fleet_mc_intent accuracy is 1/1",
              suites["fleet_mc_intent"]["value"] == 1.0, str(suites))

        hist.write_text("")
        mod.record_shared_history([{"task": "camera", "input": "x", "gold": 1}], "should-not-appear")
        check("a run with neither dispatch nor mcintent writes nothing at all",
              read_entries(hist) == [])


def main():
    import hermes_benchmark_common as bc
    check_all_suites_split(bc)
    check_rag_eval_adapter()
    check_bakeoff_adapter()

    print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
    if FAILURES:
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
