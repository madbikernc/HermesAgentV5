#!/usr/bin/env python3
# Version: 1.0.0
#
# Initial version (2026-12-22) — FLEET_BENCHMARK_DESIGN.md gap 12 / §6.9. Offline checks, including
# that every case is solvable, are in infra/hermes-cad/tests/test_cad.py.
"""
hermes-cad-eval.py — the fleet_cad_build suite: can the `coder` role design a correct part?

Each case is a description with exactly one right answer for size, volume and number of through
holes, so scoring is arithmetic on the verified STL and no model judges anything (S8.7). The real
production prompt and the real write/render/verify/fix loop run, imported from
hermes-generate-cad.py (S8.5), against the backend directly (S8.1).

PROVENANCE: synthetic. Eight hand-written cases, expected values worked out by hand from the
description and cross-checked against the reference solutions beside them. A small floor, not a
leaderboard.

METRICS, never blended:
  fleet_cad_build            correct part within the loop's normal attempts — what the operator gets
  fleet_cad_build_first_try  correct part on the first reply — how good the model is unaided

Needs OpenSCAD and the sandbox, so run it where the worker runs (HomeD13):
  hermes-cad-eval.py --endpoint http://10.129.1.15:8020 [--model-id "GLM-5.3-Flash"] [--json out.json]
"""
import argparse
import importlib.util
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CASES = TOOLS.parent / "infra" / "hermes-cad" / "eval-cases.json"
sys.path.insert(0, str(TOOLS))
import hermes_benchmark_common as bc  # noqa: E402

SIZE_TOLERANCE_MM = 0.15
VOLUME_TOLERANCE = 0.03   # room for faceted circles, not for a missing feature


def log(msg):
    print(f"[hermes-cad-eval] {msg}", flush=True)


def load_generator():
    spec = importlib.util.spec_from_file_location("_generate_cad", TOOLS / "hermes-generate-cad.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_cases():
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def score(case, report):
    """Every way the part is wrong; empty means correct. Orientation is free, so sizes are sorted."""
    stats, wrong = report["stats"], []
    got, want = sorted(stats["extents_unitless"]), sorted(case["size_mm"])
    if any(abs(g - w) > SIZE_TOLERANCE_MM for g, w in zip(got, want)):
        wrong.append(f"size {[round(g, 2) for g in got]}, expected {want}")
    if abs(stats["volume"] / case["volume_mm3"] - 1) > VOLUME_TOLERANCE:
        wrong.append(f"volume {stats['volume']:.0f} mm3, expected {case['volume_mm3']:.0f}")
    if stats["genus"] != case["through_holes"]:
        wrong.append(f"{stats['genus']} through holes, expected {case['through_holes']}")
    return wrong


def main():
    ap = argparse.ArgumentParser(description="Score a coder backend on designing CAD parts")
    ap.add_argument("--endpoint", required=True, help="the backend itself, bypassing the dispatcher (S8.1)")
    ap.add_argument("--model", default="GLM-5.3-Flash", help="model name the backend expects")
    ap.add_argument("--model-id", default="coder (live)", help="label for the shared history")
    ap.add_argument("--json", help="write per-case rows here")
    args = ap.parse_args()

    gen = load_generator()
    gen.ROUTER_URL, gen.CAD_MODEL = args.endpoint.rstrip("/"), args.model
    rows = []
    for case in load_cases():
        with tempfile.TemporaryDirectory() as tmp:
            try:
                _, report, attempts = gen.design(case["prompt"], Path(tmp))
            except gen.Failure as exc:
                if exc.code == 7:
                    log(f"stopping: {exc}")   # an outage is not a model result
                    return 1
                row = {"case": case["name"], "correct": False, "first_try": False, "wrong": [str(exc)]}
            else:
                wrong = score(case, report)
                row = {"case": case["name"], "correct": not wrong,
                       "first_try": not wrong and len(attempts) == 1, "attempts": len(attempts),
                       "wrong": wrong}
        rows.append(row)
        log(f"[{case['name']:<20}] {'correct' if row['correct'] else 'WRONG'} {'; '.join(row['wrong'])[:200]}")

    n = len(rows)
    results = {"fleet_cad_build": sum(r["correct"] for r in rows),
               "fleet_cad_build_first_try": sum(r["first_try"] for r in rows)}
    print("\n=== fleet_cad_build ===")
    for name, hits in results.items():
        print(f"  {name}: {hits}/{n} = {hits / n:.3f}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    try:
        bc.append_entry({
            "date": datetime.now(timezone.utc).isoformat(),
            "lm_eval_version": None, "bfcl_version": None, "swebench_version": None,
            "model_id": args.model_id, "role_or_endpoint": "coder", "endpoint": args.endpoint,
            "bfcl_model_name": None, "notes": "",
            "suites": {k: {"metric": "accuracy", "value": v / n, "limit": n} for k, v in results.items()},
        })
    except Exception as exc:
        log(f"shared history write failed (the report above is unaffected): {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
