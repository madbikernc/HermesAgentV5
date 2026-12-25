#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-24) — a `hard` tier (eval-cases.json 1.1.0: multi-feature parts, hole grids,
#   counterbores, rounded corners, a gusset) scored as its own metrics, never blended with the
#   original eight, so fleet_cad_build stays comparable with its 2026-12-22 result. --generator loads
#   another copy of hermes-generate-cad.py (e.g. the previous version, for a same-day baseline). History rows now say `polymath`, the role's
#   name since dispatcher.py 2.0.0 (CLAUDE.md 1.66.0).
# 1.0.0 (2026-12-22) — FLEET_BENCHMARK_DESIGN.md gap 12 / §6.9. Offline checks, including
#   that every case is solvable, are in infra/hermes-cad/tests/test_cad.py.
"""
hermes-cad-eval.py — the fleet_cad_build suite: can the `polymath` role design a correct part?

Each case is a description with exactly one right answer for size, volume and number of through
holes, so scoring is arithmetic on the verified STL and no model judges anything (S8.7). The real
production prompt and the real write/render/verify/fix loop run, imported from
hermes-generate-cad.py (S8.5), against the backend directly (S8.1).

PROVENANCE: synthetic. Fifteen hand-written cases (eight `base`, seven `hard`), expected values
worked out by hand from the description and cross-checked against the reference solutions beside
them. A small floor, not a leaderboard.

METRICS, never blended:
  fleet_cad_build                 base tier, correct within the loop's normal attempts
  fleet_cad_build_first_try       base tier, correct on the first reply
  fleet_cad_build_hard            hard tier, correct within the loop's normal attempts
  fleet_cad_build_hard_first_try  hard tier, correct on the first reply

Needs OpenSCAD and the sandbox, so run it where the worker runs (HomeD13):
  hermes-cad-eval.py --endpoint http://10.129.1.15:8020 [--tier hard] [--generator old.py]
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
METRIC = {"base": "fleet_cad_build", "hard": "fleet_cad_build_hard"}


def log(msg):
    print(f"[hermes-cad-eval] {msg}", flush=True)


def load_generator(path=None):
    spec = importlib.util.spec_from_file_location("_generate_cad", path or TOOLS / "hermes-generate-cad.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_cases():
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def tier(case):
    return case.get("tier", "base")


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
    ap = argparse.ArgumentParser(description="Score a polymath backend on designing CAD parts")
    ap.add_argument("--endpoint", required=True, help="the backend itself, bypassing the dispatcher (S8.1)")
    ap.add_argument("--model", default="GLM-5.3-Flash", help="model name the backend expects")
    ap.add_argument("--model-id", default="polymath (live)", help="label for the shared history")
    ap.add_argument("--tier", choices=("base", "hard", "all"), default="all")
    ap.add_argument("--generator", help="another hermes-generate-cad.py to test, e.g. a previous version")
    ap.add_argument("--json", help="write per-case rows here")
    args = ap.parse_args()

    gen = load_generator(args.generator)
    gen.ROUTER_URL, gen.CAD_MODEL = args.endpoint.rstrip("/"), args.model
    cases = [c for c in load_cases() if args.tier in ("all", tier(c))]
    rows = []
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                result = gen.design(case["prompt"], Path(tmp))
            except gen.Failure as exc:
                if exc.code == 7:
                    log(f"stopping: {exc}")   # an outage is not a model result
                    return 1
                row = {"case": case["name"], "tier": tier(case), "correct": False, "first_try": False,
                       "wrong": [str(exc)]}
            else:
                report, attempts = result[1], result[2]
                wrong = score(case, report)
                row = {"case": case["name"], "tier": tier(case), "correct": not wrong,
                       "first_try": not wrong and len(attempts) == 1, "attempts": len(attempts),
                       "wrong": wrong}
        rows.append(row)
        log(f"[{case['name']:<22}] {'correct' if row['correct'] else 'WRONG'} {'; '.join(row['wrong'])[:200]}")

    results = {}
    for name, metric in METRIC.items():
        tier_rows = [r for r in rows if r["tier"] == name]
        if tier_rows:
            n = len(tier_rows)
            results[metric] = (sum(r["correct"] for r in tier_rows), n)
            results[f"{metric}_first_try"] = (sum(r["first_try"] for r in tier_rows), n)
    print("\n=== fleet_cad_build ===")
    for name, (hits, n) in results.items():
        print(f"  {name}: {hits}/{n} = {hits / n:.3f}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    notes = f"generator {args.generator}" if args.generator else ""
    try:
        bc.append_entry({
            "date": datetime.now(timezone.utc).isoformat(),
            "lm_eval_version": None, "bfcl_version": None, "swebench_version": None,
            "model_id": args.model_id, "role_or_endpoint": "polymath", "endpoint": args.endpoint,
            "bfcl_model_name": None, "notes": notes,
            "suites": {k: {"metric": "accuracy", "value": h / n, "limit": n} for k, (h, n) in results.items()},
        })
    except Exception as exc:
        log(f"shared history write failed (the report above is unaffected): {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
