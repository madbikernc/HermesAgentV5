#!/usr/bin/env python3
# Version: 1.8.2
#
# 1.8.2 (2026-12-22, HermesAgentV7 §3d) — ALL_SUITES gains fleet_cad_build and
# fleet_cad_build_first_try, written by hermes-cad-eval.py, so format_comparison() prints them.
#
# 1.8.1 (2026-12-14) — extract_reply() assumed every nested field it read was shaped as a dict:
# `(data.get("error") or {}).get("message")` only falls back to `{}` when the value is missing or
# falsy, not when it's a non-dict truthy value -- a backend/proxy returning `{"error": "rate
# limited"}` (a string, a real shape for a non-strict OpenAI-compatible gateway) raised a bare
# AttributeError instead of this function's own RuntimeError. The same gap existed for `choices[0]`
# (a non-dict first choice, or `data` itself not a dict at all from a truly malformed body) and was
# never actually fixed, only patched at the two spots a review happened to flag -- an uncaught
# AttributeError still crashed the harness run, which is exactly the failure mode this function
# exists to turn into a recorded error row instead. Closed once, at the boundary, rather than with
# isinstance guards at each chained .get(): the whole body now runs inside one
# try/except (AttributeError, TypeError, IndexError, KeyError), with this function's own
# deliberate RuntimeErrors passed through unchanged above it. Covers every malformed shape this
# function reads, including the ones no review has found yet, not just the two that were.
#
# 1.8.0 (2026-12-14) — extract_reply(), after a live check of the eval harnesses' shared
# call_backend() against the one model this fleet actually hosts now (GLM-5.3-Flash, TensorFold
# TP2, spark:8020 -- the V5 per-role llama.cpp backends are all stopped and hermes-router.service
# has been disabled since 2026-12-07). The call path itself works unmodified; the defect found is
# older and engine-independent: every call_backend()/call_chat() copy returned
# choices[0].message.content.strip() unconditionally, so an empty reply was handed to the scorer
# as a real model answer and graded (`unclear`) instead of being recorded as the backend failure
# it is. hermes_rag_common.router_chat() has always raised on empty content instead -- this is
# that same rule, in one place, for the five harness copies that disagreed with it. Truncation
# with empty content is named as its own failure because a reasoning model can spend the whole
# max_tokens allowance on reasoning tokens and emit no answer at all -- verified live, not
# assumed (see the function's own docstring for the exact measurement).
#
# 1.7.0 (2026-12-06) — Direct operator request: removed HermesGuard integration fleet-wide.
# "fleet_guard"/"fleet_guard_latency" are gone from ALL_SUITES (hermes-guard-eval.py, their only
# writer, is archived to infra/hermes-guard-archive-12-2026/) and check_tier2_gate()'s
# suite parameter no longer defaults to "fleet_guard" -- there is no longer a privileged default
# Tier 2 suite now that it's gone, so every caller must name one explicitly (the one real caller,
# hermes-benchmark-compare.py's --gate, already always did).
#
# 1.6.0 (2026-10-27) — S46, direct operator request: find_similar_known(), a deterministic "is
# this new scout candidate confidently the same underlying model, at a compatible quantization,
# as something already decided (TERMINAL_OR_HELD) or already benchmarked (history)" check, for
# hermes-model-scout.py's propose() to default a confident match straight to `deferred` instead of
# `proposed`. same_core_identity()/quant_compatible() are new, narrow, explainable matching
# primitives — biased hard toward precision over recall, same discipline is_promising() already
# follows: a missed duplicate just costs one redundant benchmark run later, a wrongly-collapsed
# match would silently hide a genuinely different candidate from ever being benchmarked.
# Deliberately does NOT reuse incumbent_history()/reconcile_done()'s normalized-containment
# substring match (hermes-model-scout.py) — containment would wrongly collapse "GLM-5.3" into
# "GLM-5.3-Flash", a real, different model one suffix away, confirmed against this fleet's own
# seeded `infra/model-watch/alert-state.json` GLM-5.3-Flash data.
#
# 1.5.0 (2026-10-25) — direct operator request, after reading is_promising() against the REAL
# live backlog (891 proposed, 5 approved) on dgx-spark: the 1.4.0 heuristic's "comfortable fit OR
# a publisher claim" bar flagged 174 candidates as promising, 169 of them `omni` repos qualifying
# on fit-alone -- and nearly every `omni` candidate in this backlog comfortably fits and has a
# GGUF build, so that branch was not selective at all. It was flagging real HF noise: joke-named
# quant merges, a dozen+ near-identical "humanizer" clones from different orgs, "OBLITERATED"/
# "Heretic" uncensoring finetunes. Tightened from OR to AND: a candidate is now promising only
# when it has BOTH a comfortable fit AND a publisher-published formal eval -- on the same live
# data this drops 169 down to the 2 that actually clear both bars. "Comfortable fit alone" and
# "a claim alone" are now both named explicitly as reasons NOT to recommend, not folded into the
# generic negative case, since a human skimming the backlog benefits from knowing which bar a
# near-miss failed.
#
# 1.4.0 (2026-10-25) — direct operator request: is_promising(), a deterministic "is this
# model-scout candidate worth a benchmark run" heuristic over the candidate's own stored facts
# (fit, gguf_repo, publisher_claim, category) -- never the advisory_narrative, which
# hermes-model-scout.py's own build_narrative_prompt() documents as LLM-written and never a
# source of fact. Lives here, not in hermes-model-scout.py or hermes-fleetops-ui.py, so both can
# import the one function rather than risk disagreeing about what "promising" means: the scout
# stamps the verdict onto a candidate's turn at proposal time, and the UI's backlog page falls
# back to computing it live, by this exact function, for candidates proposed before it existed.
#
# 1.3.0 (2026-10-22) — S39 Phase B: check_tier2_gate(), formalizing design doc S9 rule 4 ("a
# candidate that clears Tier 1 but regresses Tier 2 does not get promoted on Tier 1's strength
# alone"). Generic over any Tier 2 suite (fleet_guard today; S28's suites reuse this, not a copy,
# once they land). Any regression at all fails -- no tolerance band, since this is a security
# gate, not an accuracy trend. Missing data for either model is its own "no-data" verdict, never
# silently "pass": a gate that hasn't been checked yet is not the same as one that was checked and
# cleared.
#
# 1.2.0 (2026-10-22) — S39 Phase A (schema unification, FLEET_BENCHMARK_DESIGN.md S7), after S39a's
# sign-off. ALL_SUITES now also lists every suite name from the design's own §7 code block (the
# three already-existing custom suites' new keys, the six §6 suites that are still design-only, S28's
# Tier 2 suites, and the Tier 3 latency suites), so format_comparison() can print a row for any of
# them the moment some tool starts writing one -- unpopulated keys just print "current=None
# prior=None", never an error. Added TIER0_SUITES (the original five) as a separate constant: found
# while extending ALL_SUITES that hermes-benchmark-model.py validates --suites against the full list
# but dispatches through a hardcoded per-suite branch sequence, not a generic lookup -- validating
# against the newly-widened ALL_SUITES would have let `--suites fleet_coder_fix` pass and then
# silently do nothing (no branch, no error, no row). hermes-benchmark-model.py now validates against
# this narrower constant instead.
#
# 1.1.0 — real fixes from a live verification pass on spark, 2026-08-24: run_bfcl() rewritten
# around the actual verified mechanism (REMOTE_OPENAI_BASE_URL pointed directly at a role's own
# llama-server port, --skip-server-setup, --model from BFCL's own registry), replacing an earlier
# wrong guess (a plain --base-url flag that doesn't exist). run_swebench() gained a fast Docker/
# aarch64 pre-flight check after confirming live that x86_64 images don't run here out of the box.
"""
hermes_benchmark_common.py — Shared history store, comparison logic, and suite
runners for tools/hermes-benchmark-model.py and tools/hermes-benchmark-compare.py.
See infra/model-benchmark/README.md for the one-time venv install. MMLU-Pro,
GPQA-Diamond, IFEval, and BFCL are all verified working end-to-end live (spark,
2026-08-24); SWE-bench is confirmed blocked on this hardware without extra
Docker emulation setup (README §4) — run_swebench() fails fast with that
reason rather than grinding through a doomed run.

Named with underscores, breaking this project's usual hyphenated tools/
filename convention — deliberately, same reason hermes_usage_log.py and
hermes_game_backup_common.py are: this file is `import`ed, not invoked
directly, and Python cannot import a module whose filename contains a hyphen.

History is a JSONL file, one line per completed run:
{
  "date": "2026-08-24T18:32:10+00:00",
  "lm_eval_version": "0.4.12" | null,
  "bfcl_version": "..." | null,
  "swebench_version": "..." | null,
  "model_id": "Qwen/Qwen3-Coder-Next",   # operator-supplied label, not auto-detected
  "role_or_endpoint": "coder",           # fleet role name, or a placeholder for a candidate run
  "endpoint": "http://127.0.0.1:8080/v1",
  "bfcl_model_name": "Qwen/Qwen3-30B-A3B-Instruct-2507-FC" | null,  # see run_bfcl()
  "notes": "",
  "suites": {
    "mmlu_pro":     {"metric": "exact_match,none", "value": 0.71, "limit": null} | {"status": "error", "detail": "..."},
    "gpqa_diamond": {...},
    "ifeval":       {...},
    "bfcl":         {...},
    "swebench":     {...},
  }
}

Canonical location reuses the fleet's one existing NAS2 mount (same discipline
tools/hermes-model-archive.py, Stage 13, already established) so both nodes
read/write the same file with no new export. Falls back to a local file,
best-effort, if that mount isn't present right now — load_history() reads
both locations and merges, so a run recorded during a mount outage is never
silently lost, just temporarily split across two files.
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest

NAS_MOUNT_ROOT = Path("/mnt/nas2-hermes-backup")
NAS_HISTORY_PATH = NAS_MOUNT_ROOT / "Private" / "Hermes" / "Benchmarks" / "history.jsonl"
LOCAL_HISTORY_PATH = Path.home() / ".hermes" / "state" / "benchmark-history.jsonl"

# Best current understanding of the registered lm-eval-harness task names for these three suites —
# confirm against `lm_eval --tasks list` before the first real run (infra/model-benchmark/README.md
# §1). gpqa_diamond deliberately uses the _cot_zeroshot (generative) variant, not the default
# loglikelihood-based gpqa_diamond_zeroshot — see that same README §2 for why an API-based chat
# model can only run generate_until tasks.
MMLU_PRO_TASK = "mmlu_pro"
GPQA_DIAMOND_TASK = "gpqa_diamond_cot_zeroshot"
IFEVAL_TASK = "ifeval"

# Preferred metric key to report per task, in order — lm-eval-harness's exact metric key naming
# (e.g. "exact_match,none" vs "acc,none") has shifted across versions; first match wins, and if none
# match the raw dict is kept so nothing is silently dropped.
METRIC_PREFERENCE = {
    MMLU_PRO_TASK: ["exact_match,custom-extract", "exact_match,none", "acc,none"],
    GPQA_DIAMOND_TASK: ["exact_match,none", "acc,none"],
    IFEVAL_TASK: ["prompt_level_strict_acc,none", "inst_level_strict_acc,none"],
}

# The subset hermes-benchmark-model.py itself can actually run — its dispatch is a hardcoded
# `if "mmlu_pro" in suites: ...` sequence per suite, not a generic lookup over ALL_SUITES, so
# validating --suites against the full list below (as this constant's own first version did)
# would let `--suites fleet_coder_fix` pass validation and then silently do nothing: no branch
# matches, no error, no row written, no suite run. Found while extending ALL_SUITES for the
# shared schema (S39 Phase A), not assumed. hermes-benchmark-model.py validates against this
# narrower constant instead; every fleet_*/juiceshop/webgoat/vulnhunter suite is written by its
# own dedicated tool (hermes-bakeoff-typesafe.py, hermes-rag-eval.py, and whichever future tool
# builds each §6 suite), never by this one.
TIER0_SUITES = ["mmlu_pro", "gpqa_diamond", "ifeval", "bfcl", "swebench"]

ALL_SUITES = [
    # Tier 0 — unchanged
    "mmlu_pro", "gpqa_diamond", "ifeval", "bfcl", "swebench",
    # Tier 1 — existing custom suites, now also reported here instead of only their own output
    # (FLEET_BENCHMARK_DESIGN.md S39 Phase A, S7): fleet_dispatch_routing/fleet_mc_intent come from
    # hermes-bakeoff-typesafe.py's "dispatch"/"mcintent" tasks' incumbent arm; fleet_rag_recall
    # comes from hermes-rag-eval.py's recall@k. The six §6 suites these sit alongside
    # (fleet_log_analyst, fleet_vision_judge, fleet_muse_contract, fleet_digest_faithfulness,
    # fleet_dualcoder_precision, fleet_coder_fix, fleet_coder_build) are design-only as of S39a
    # (2026-10-22) -- no runner writes them yet. Listed anyway: format_comparison() below only
    # ever iterates this list to print a row, per suite, per compared run -- an unpopulated key
    # prints "current=None prior=None" and nothing else, never an error, so there is no live-code
    # reason to hold them back until each one's own runner exists.
    "fleet_dispatch_routing", "fleet_mc_intent", "fleet_rag_recall",
    "fleet_log_analyst", "fleet_vision_judge", "fleet_muse_contract",
    "fleet_digest_faithfulness", "fleet_dualcoder_precision",
    "fleet_coder_fix", "fleet_coder_build",
    "fleet_cad_build", "fleet_cad_build_first_try",
    # Tier 2 — S28 (planned); fleet_guard (hermes-guard-eval.py's --record-history) was the only
    # existing Tier 2 suite until HermesGuard's removal (2026-12-06) took it and its own writer
    # tool with it.
    "juiceshop", "webgoat", "vulnhunter",
    # Tier 3 — secondary-only, only ever populated for the roles FLEET_BENCHMARK_DESIGN.md S3 lists
    # as speed-in-scope; none of these suites exist yet either.
    "fleet_dispatch_latency", "fleet_muse_latency",
    "fleet_rag_latency",
]
# swebench excluded from the default set — confirmed blocked on current fleet hardware (no x86_64
# Docker emulation, infra/model-benchmark/README.md §4). Still selectable explicitly via --suites;
# run_swebench() fails fast with the real reason rather than silently doing nothing. None of the
# Tier 1-3 fleet_* suites are in DEFAULT_SUITES either -- each is written by its own tool
# (hermes-bakeoff-typesafe.py, hermes-rag-eval.py), never by
# hermes-benchmark-model.py's own --suites dispatch, which only ever runs Tier 0.
DEFAULT_SUITES = ["mmlu_pro", "gpqa_diamond", "ifeval", "bfcl"]


def log(msg):
    print(f"[hermes-benchmark] {msg}", file=sys.stderr)


def _pkg_version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def lm_eval_version():
    return _pkg_version("lm_eval") or _pkg_version("lm-eval")


def bfcl_version():
    return _pkg_version("bfcl-eval")


def swebench_version():
    return _pkg_version("swebench")


# --- History read/write -----------------------------------------------------

def _read_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    entries = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError as e:
            log(f"WARNING: skipping malformed history line in {path}: {e}")
    return entries


def load_history() -> list:
    """Reads both the NAS2 canonical file and the local fallback (whichever exist) and
    merges, oldest first — a run recorded during a NAS2 outage is never silently lost."""
    entries = _read_jsonl(NAS_HISTORY_PATH) + _read_jsonl(LOCAL_HISTORY_PATH)
    entries.sort(key=lambda e: e.get("date", ""))
    return entries


def append_entry(entry: dict) -> Path:
    """Best-effort write to the NAS2 canonical path; falls back to the local path if that
    mount isn't present right now. Returns the path actually written to."""
    line = json.dumps(entry, sort_keys=True) + "\n"

    if NAS_MOUNT_ROOT.is_mount():
        NAS_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(NAS_HISTORY_PATH, "a") as f:
            f.write(line)
        return NAS_HISTORY_PATH

    log(f"NAS2 mount ({NAS_MOUNT_ROOT}) not present — writing to local fallback instead")
    LOCAL_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCAL_HISTORY_PATH, "a") as f:
        f.write(line)
    return LOCAL_HISTORY_PATH


# --- Suite runners -----------------------------------------------------------

def _extract_metric(results_dict: dict, task: str) -> dict:
    task_results = results_dict.get("results", {}).get(task)
    if task_results is None:
        return {"status": "error", "detail": f"task {task!r} not found in lm_eval output"}
    for key in METRIC_PREFERENCE.get(task, []):
        if key in task_results:
            return {"metric": key, "value": task_results[key]}
    # No known key matched — keep the raw dict rather than silently dropping the result.
    return {"metric": "unknown", "value": None, "raw": task_results}


def run_lm_eval_task(task: str, role_or_endpoint: str, chat_completions_url: str,
                      limit: int | None, extra_args: list) -> dict:
    """Runs one lm-eval-harness task against an OpenAI-compatible chat-completions endpoint
    and returns {"metric": ..., "value": ..., "limit": ...} or {"status": "error", "detail": ...}."""
    with __import__("tempfile").TemporaryDirectory() as tmp:
        out_dir = Path(tmp)
        model_args = (
            f"model={role_or_endpoint},base_url={chat_completions_url},"
            f"num_concurrent=1,max_retries=3,tokenized_requests=False"
        )
        cmd = [
            "lm_eval", "--model", "local-chat-completions",
            "--model_args", model_args,
            "--tasks", task,
            "--apply_chat_template",
            "--output_path", str(out_dir),
        ]
        if limit:
            cmd += ["--limit", str(limit)]
        cmd += extra_args

        log(f"running: {' '.join(cmd)}")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600 * 6)
        except subprocess.TimeoutExpired:
            return {"status": "error", "detail": f"{task} timed out after 6h"}
        except FileNotFoundError:
            return {"status": "error", "detail": "lm_eval not found — is /opt/benchmark-venv activated?"}

        if proc.returncode != 0:
            return {"status": "error", "detail": proc.stderr[-2000:] or proc.stdout[-2000:]}

        result_files = sorted(out_dir.rglob("results*.json"), key=lambda p: p.stat().st_mtime)
        if not result_files:
            return {"status": "error", "detail": "lm_eval exited 0 but produced no results*.json"}

        results_dict = json.loads(result_files[-1].read_text())
        extracted = _extract_metric(results_dict, task)
        extracted["limit"] = limit
        return extracted


def run_bfcl(bfcl_model_name: str, direct_endpoint_base_url: str, test_category: str,
             extra_args: list) -> dict:
    """Runs BFCL generate+evaluate. Verified end-to-end live on spark 2026-08-24 (real request
    against `nano` through its own llama-server port, real score CSV produced) — this replaced an
    earlier, wrong guess (a plain --base-url flag that doesn't exist).

    Two real constraints, found live, that shape the two parameters below:
    - `direct_endpoint_base_url` must be the role's own llama-server port (e.g.
      http://127.0.0.1:8088/v1 for nano on spark), NOT hermes-router's :8080. BFCL's OSS local-
      inference handler calls /v1/completions, which hermes-router doesn't implement (only
      /v1/chat/completions), and it sends its --model value as the outgoing "model" field, which
      hermes-router would reject (it only accepts its five role names). llama-server itself
      accepts any string in "model" — confirmed live — so going direct sidesteps both problems.
    - `bfcl_model_name` must be a name from `bfcl models` (e.g. "Qwen/Qwen3-4B-Instruct-2507-FC")
      — it selects BFCL's prompt-formatting/tool-schema logic, not just a label. None of this
      fleet's actual checkpoints have an exact registry entry; pick the closest architectural
      match and treat the score as an approximation of that mismatch, not a clean number — a
      real live run scored 0.00% for exactly this reason (format mismatch, not a broken backend).

    REMOTE_OPENAI_BASE_URL/REMOTE_OPENAI_API_KEY are bfcl_eval's own override env vars for this;
    --skip-server-setup stops it from trying to launch its own vLLM/SGLang server.
    """
    env = os.environ.copy()
    env["REMOTE_OPENAI_BASE_URL"] = direct_endpoint_base_url
    env["REMOTE_OPENAI_API_KEY"] = "EMPTY"

    with __import__("tempfile").TemporaryDirectory() as tmp:
        result_dir = Path(tmp) / "result"
        score_dir = Path(tmp) / "score"

        gen_cmd = ["bfcl", "generate", "--model", bfcl_model_name, "--test-category", test_category,
                   "--skip-server-setup", "--result-dir", str(result_dir)] + extra_args
        log(f"running: {' '.join(gen_cmd)}")
        try:
            proc = subprocess.run(gen_cmd, capture_output=True, text=True, timeout=3600 * 6, env=env)
        except subprocess.TimeoutExpired:
            return {"status": "error", "detail": "bfcl generate timed out after 6h"}
        except FileNotFoundError:
            return {"status": "error", "detail": "bfcl not found — is bfcl-eval installed in the active venv? "
                                                  "(also needs `pip install soundfile`, an undeclared "
                                                  "dependency of its Qwen handler — infra/model-benchmark/README.md §3)"}
        if proc.returncode != 0:
            return {"status": "error", "detail": "bfcl generate failed: " + (proc.stderr[-2000:] or proc.stdout[-2000:])}

        eval_cmd = ["bfcl", "evaluate", "--model", bfcl_model_name, "--test-category", test_category,
                    "--result-dir", str(result_dir), "--score-dir", str(score_dir)]
        try:
            proc2 = subprocess.run(eval_cmd, capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            return {"status": "error", "detail": "bfcl evaluate timed out after 30m"}
        if proc2.returncode != 0:
            return {"status": "error", "detail": "bfcl evaluate failed: " + (proc2.stderr[-2000:] or proc2.stdout[-2000:])}

        csv_path = score_dir / "data_overall.csv"
        if not csv_path.exists():
            return {"status": "error", "detail": f"bfcl evaluate exited 0 but {csv_path} wasn't written"}
        with open(csv_path) as f:
            rows = list(csv.DictReader(f))
        if not rows:
            return {"status": "error", "detail": f"{csv_path} has no data rows"}
        acc_str = rows[0].get("Overall Acc", "").rstrip("%")
        try:
            value = float(acc_str) / 100.0
        except ValueError:
            return {"metric": "unknown", "value": None, "raw": rows[0]}
        return {"metric": "overall_acc", "value": value, "raw_row": rows[0]}


def _docker_x86_emulation_available() -> str | None:
    """SWE-bench's reference images are built for x86_64; whether they can run at all on
    aarch64 depends on binfmt_misc/qemu-user-static emulation being registered. Confirmed live on
    spark 2026-08-24: it is NOT, out of the box — `docker run --platform linux/amd64 hello-world`
    fails with "exec /hello: exec format error". Also confirmed live: plain `docker` needs `sudo`
    for pmoney there (not in the `docker` group) — distinguished below so the real blocker is
    reported, not a generic one. Returns None if the check passed, else a reason string."""
    for cmd in (["docker"], ["sudo", "docker"]):
        try:
            proc = subprocess.run(
                cmd + ["run", "--rm", "--platform", "linux/amd64", "hello-world"],
                capture_output=True, text=True, timeout=120)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            continue
        stderr = proc.stderr or ""
        if "permission denied" in stderr.lower() and cmd == ["docker"]:
            continue  # try again with sudo before concluding anything
        if proc.returncode == 0:
            return None
        if "exec format error" in stderr:
            return "no x86_64 emulation registered (binfmt_misc/qemu-user-static) — install e.g. " \
                   "`docker run --privileged --rm tonistiigi/binfmt --install amd64` first (untested here)"
        return f"docker run failed for an unexpected reason: {stderr[-500:]}"
    return "docker not found or not usable even with sudo"


SWEBENCH_DATASET = "SWE-bench/SWE-bench_Verified"
# Not princeton-nlp/SWE-bench_Verified, the org this constant originally guessed — found live on
# HomeD13 2026-08-24: that copy's instance dicts have no "image" field, which
# swebench.harness.utils.make_test_spec() 5.0.2 requires (KeyError: 'image'). The canonical
# SWE-bench/SWE-bench_Verified copy has it. Confirm with `datasets.load_dataset(..., split="test")
# [0].keys()` before trusting this again if a future swebench upgrade changes the requirement.

# Generation timeout per instance — found live 2026-08-24 that 180s (this fleet's usual single-turn
# call budget, matching hermes-model-call.sh) genuinely isn't enough for at least one real SWE-bench
# issue's full prompt+diff-generation round trip on this hardware; raised with real margin rather
# than guessed at again.
SWEBENCH_GENERATION_TIMEOUT_S = 600


def run_swebench(role_or_endpoint: str, chat_completions_url: str, limit: int | None,
                  extra_args: list) -> dict:
    """Best-effort SWE-bench Verified run: generates a single-turn patch per instance via the
    given endpoint, then scores with swebench.harness.run_evaluation. Treat any score this
    produces as provisional, not leaderboard-comparable — single-turn patch generation
    under-measures real coding ability relative to a full agent scaffold
    (infra/model-benchmark/README.md §4).

    Docker/aarch64 is a real blocker on spark specifically (confirmed live 2026-08-24: no
    binfmt_misc/qemu-user-static emulation, a plain `docker run --platform linux/amd64 hello-world`
    fails with "exec format error") — not on x86_64 hardware. HomeD13 (x86_64) runs SWE-bench's
    reference images natively; Stage 16 wires it up as this suite's actual intended host. Pre-flight-
    checked below regardless, so a run on the wrong hardware still fails fast with a clear reason."""
    blocker = _docker_x86_emulation_available()
    if blocker is not None:
        return {"status": "error", "detail": f"SWE-bench needs x86_64 Docker images to run: {blocker} "
                                              "— see infra/model-benchmark/README.md §4. Consider "
                                              "running this suite from HomeD13 instead (Stage 16), "
                                              "which has native x86_64 Docker."}

    try:
        import datasets
    except ImportError:
        return {"status": "error", "detail": f"the `datasets` package is required to load "
                                              f"{SWEBENCH_DATASET} — not installed"}

    log(f"loading {SWEBENCH_DATASET}" + (f" (limit={limit})" if limit else ""))
    try:
        ds = datasets.load_dataset(SWEBENCH_DATASET, split="test")
    except Exception as e:
        return {"status": "error", "detail": f"could not load {SWEBENCH_DATASET} dataset: {e}"}
    if limit:
        ds = ds.select(range(min(limit, len(ds))))

    predictions = []
    for inst in ds:
        prompt = (
            "You are given a GitHub issue and the relevant repository context. "
            "Produce a single unified diff patch that resolves the issue. "
            "Output ONLY the diff, no prose.\n\n"
            f"Repo: {inst['repo']}\nIssue:\n{inst['problem_statement']}"
        )
        body = json.dumps({"model": role_or_endpoint, "stream": False,
                            "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urlrequest.Request(chat_completions_url, data=body,
                                  headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlrequest.urlopen(req, timeout=SWEBENCH_GENERATION_TIMEOUT_S) as resp:
                data = json.loads(resp.read())
            patch = data["choices"][0]["message"]["content"]
        except (urlerror.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError) as e:
            # TimeoutError (socket.timeout) is NOT a urlerror.URLError subclass — urlopen's own
            # timeout raises it directly. Missing from this catch originally would have crashed the
            # whole run instead of just skipping one instance; found live 2026-08-24 on HomeD13 when
            # a real long SWE-bench prompt actually hit the (then 180s) timeout.
            log(f"instance {inst['instance_id']}: generation failed: {e}")
            patch = ""
        predictions.append({"instance_id": inst["instance_id"], "model_patch": patch,
                             "model_name_or_path": role_or_endpoint})

    with __import__("tempfile").TemporaryDirectory() as tmp:
        preds_path = Path(tmp) / "predictions.jsonl"
        preds_path.write_text("\n".join(json.dumps(p) for p in predictions))
        report_dir = Path(tmp) / "reports"
        report_dir.mkdir()
        run_id = f"hermes-benchmark-{int(time.time())}"

        cmd = [sys.executable, "-m", "swebench.harness.run_evaluation",
               "--predictions_path", str(preds_path),
               "--run_id", run_id,
               "--report_dir", str(report_dir),
               "--dataset_name", SWEBENCH_DATASET] + extra_args
        log(f"running: {' '.join(cmd)}")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600 * 12)
        except subprocess.TimeoutExpired:
            return {"status": "error", "detail": "run_evaluation timed out after 12h"}
        except FileNotFoundError:
            return {"status": "error", "detail": "swebench package not found in the active venv"}
        if proc.returncode != 0:
            return {"status": "error", "detail": "run_evaluation failed: "
                                                  + (proc.stderr[-2000:] or proc.stdout[-2000:])}

        # Report filename is <model_name_or_path>.<run_id>.json — role_or_endpoint is what was
        # written into every prediction's model_name_or_path field above. Verified live 2026-08-24
        # on HomeD13 (real schema: resolved_instances/submitted_instances/... at the top level,
        # schema_version 2).
        report_path = report_dir / f"{role_or_endpoint}.{run_id}.json"
        if not report_path.exists():
            return {"status": "error", "detail": f"run_evaluation exited 0 but {report_path} wasn't "
                                                  f"written — dir contents: {list(report_dir.iterdir())}"}
        report = json.loads(report_path.read_text())
        submitted = report.get("submitted_instances", 0)
        resolved = report.get("resolved_instances", 0)
        value = (resolved / submitted) if submitted else None
        return {"metric": "resolved_rate", "value": value,
                "submitted_instances": submitted, "resolved_instances": resolved,
                "empty_patch_instances": report.get("empty_patch_instances"),
                "infra_failure_instances": report.get("infra_failure_instances")}


# --- Candidate promise (model-scout backlog) ---------------------------------

def is_promising(detail: dict) -> tuple:
    """Deterministic "worth a benchmark run" verdict over a model-scout candidate's own stored
    facts. `detail` is the candidate's turn payload (or an equivalent dict) -- the same shape
    hermes-model-scout.py's propose() writes: category, fit, gguf_repo, publisher_claim.

    Deliberately never reads advisory_narrative: that paragraph is LLM-written from these same
    facts and is documented (build_narrative_prompt()) as never a source of fact, so it is not
    one here either.

    Returns (bool, reason) -- reason is filled in on a negative verdict too, same discipline
    `fit`/arch_note() already follow, since a human looking at "not recommended" needs to know
    why rather than just that."""
    if (detail.get("category") or "") == "architecture":
        return False, "a loader/architecture finding, not a benchmarkable checkpoint"
    fit = str(detail.get("fit") or "")
    if "too large" in fit:
        return False, "hardware fit says this candidate is too large for its target node"
    if "WARNING: architecture" in fit:
        return False, "flagged with a known-unloadable-architecture warning"
    if not detail.get("gguf_repo"):
        return False, "no GGUF build found — llama.cpp likely cannot serve this candidate yet"
    claim = detail.get("publisher_claim") or {}
    has_claim = bool(claim.get("model_index_present"))
    comfortable = "fits alongside current backends" in fit
    if comfortable and has_claim:
        return True, ("comfortable hardware fit, a GGUF build exists, and the publisher has "
                       "published formal eval numbers")
    # Comfortable fit and GGUF availability alone are NOT selective -- live backlog data showed
    # 169 of 174 "promising" verdicts came from this branch, almost all `omni` repo noise, because
    # most candidates in this backlog comfortably fit and eventually get a GGUF build either way.
    if comfortable:
        return False, ("comfortable fit and a GGUF build exist, but the publisher has published "
                       "no formal eval numbers to weigh it against")
    if has_claim:
        return False, ("the publisher has published formal eval numbers, but the hardware fit "
                       "is tight or uncertain")
    return False, ("a GGUF build exists but the fit is tight/uncertain and the publisher has "
                   "published no formal eval numbers")


# --- Candidate similarity (dedup a new candidate against known/history) ------
#
# S46: is this new candidate confidently "the same underlying model, a similar quantization, and
# no behavior-changing variant" as something hermes-model-scout.py (or a real benchmark run) has
# already weighed in on? Biased hard toward precision over recall: a missed duplicate just costs
# one redundant benchmark run later; a wrongly-collapsed match would silently hide a genuinely
# different candidate from ever being benchmarked, the far worse failure. Every check below only
# fires on a narrow, explainable signal and otherwise leaves the candidate alone -- same
# discipline is_promising() already follows with its named AND-conditions.

# Packaging/format/platform artifacts, never part of a model's actual name -- safe to strip
# before comparing two identity strings. Deliberately excludes anything that could be a real
# behavior-changing variant (abliterated, heretic, derisked, instruct, reasoning, ...): those stay
# in the token set on purpose, so a variant that might behave differently breaks the match.
_QUANT_CODE_RE = re.compile(
    r"\b(?:i?q\d[a-z0-9_]*|bf16|fp16|fp8|awq|gptq|exl2|mlx|nvfp4)\b", re.IGNORECASE)
_PACKAGING_NOISE_RE = re.compile(r"\b(?:gguf|ud|i1|imatrix|dgx[- ]?spark)\b", re.IGNORECASE)


def extract_quant_code(s: str) -> str | None:
    """The first explicit quant/precision code named in an identity string (`Q4_K_M`, `Q8_0`,
    `BF16`, `NVFP4`, ...), normalized for comparison, or None when the string names none."""
    m = _QUANT_CODE_RE.search(s or "")
    return re.sub(r"[-\s]", "_", m.group(0)).upper() if m else None


def quant_compatible(a: str, b: str) -> bool:
    """Operationalizes "similar quantization" as a real, explainable gate rather than ignoring it.
    Compatible when neither side names an explicit quant code (both unspecified — the common case
    for a scout candidate's own bare repo id), or both name the identical one. Two DIFFERENT named
    codes are not compatible: there is no principled basis in this codebase today to rank
    arbitrary quant codes by "closeness," so an ambiguous case is left for a real benchmark run
    rather than guessed at."""
    qa, qb = extract_quant_code(a), extract_quant_code(b)
    if qa is None or qb is None:
        return True
    return qa == qb


def _normalize_core_tokens(s: str, drop_prefix: str = "") -> tuple:
    """Lowercased, tokenized "core name" of an identity string (an HF `org/repo` id, or a bare
    free-text benchmark-history label), with packaging/format/platform noise stripped.

    `drop_prefix` is the OTHER side's own org name — when it's a literal, case-insensitive prefix
    of what's left after the `org/` split, it's dropped too. This covers a free-text
    benchmark-history label naming its source org as a plain leading word (a real shape seen in
    this fleet's own history: "NousResearch Hermes-4.3-36B-Q4_K_M" vs. scout's own
    "NousResearch/Hermes-4.3-36B" — the label has no slash to split on, so the org word would
    otherwise be the one extra token keeping an otherwise-identical pair from matching).

    Known, accepted limitation: an original org name embedded *inside* the repo-name segment
    itself with a dot (e.g. "DevQuasar/zai-org.GLM-5.3-Flash-GGUF") is not unwound — a false
    negative, not worked around with a one-off special case for a single observed string."""
    s = (s or "").split("/", 1)[-1]
    if drop_prefix and s.lower().startswith(drop_prefix.lower()):
        s = s[len(drop_prefix):]
    s = _QUANT_CODE_RE.sub(" ", s)
    s = _PACKAGING_NOISE_RE.sub(" ", s)
    return tuple(t for t in re.split(r"[^a-z0-9]+", s.lower()) if t)


def same_core_identity(model_id_a: str, label_b: str) -> bool:
    """True only when the two identity strings' core-name token SETS are exactly equal once
    packaging/format noise and a repeated org-name word are stripped — never a containment or
    substring check, which would wrongly collapse e.g. "GLM-5.3" into "GLM-5.3-Flash" (a real,
    different model one HF digit-and-suffix away from this one)."""
    if not model_id_a or not label_b:
        return False
    org_a = model_id_a.split("/", 1)[0] if "/" in model_id_a else ""
    org_b = label_b.split("/", 1)[0] if "/" in label_b else ""
    ta = _normalize_core_tokens(model_id_a, drop_prefix=org_b)
    tb = _normalize_core_tokens(label_b, drop_prefix=org_a)
    return bool(ta) and set(ta) == set(tb)


def _base_model_candidates(base_model) -> list:
    """`publisher_claim.base_model` is already normalized to `None` or a comma-joined string (up
    to 3 reported bases — hermes-model-scout.py's publisher_claim(), itself normalizing an HF card
    field that comes back as a list on some cards and a string on others). A reported multi-base
    merge is checked against each part, not just the first."""
    if not base_model:
        return []
    return [p.strip() for p in str(base_model).split(",") if p.strip()]


def find_similar_known(rec: dict, known: list, history: list) -> tuple:
    """Is `rec` (a model-scout candidate dict, same shape `propose()` builds) confidently the same
    underlying model, at a compatible quantization, as something already decided or already
    benchmarked? `known` is a list of already-`TERMINAL_OR_HELD` scout candidates for the SAME
    role, each `{"task_id", "state", "model_id", "gguf_repo", "base_model"}`
    (hermes-model-scout.py's `known_candidates_for_role()`); `history` is `load_history()`'s list
    (free-text `model_id` labels, one real benchmark run each).

    Returns (bool, reason, matched_against) -- same (bool, reason) contract shape as
    is_promising(), plus the matched item's own identity string so a human reading the backlog can
    verify or override without re-deriving anything. Checks, in order, stopping at the first
    confident hit; finds nothing confident -> (False, "", None), never a guess."""
    rec_id = rec.get("model_id") or ""
    rec_gguf = rec.get("gguf_repo") or ""
    rec_bases = _base_model_candidates((rec.get("publisher_claim") or {}).get("base_model"))

    def reason_for(what, state, identity, tier):
        status = f"already-{state}" if state else "a known"
        return f"{what} as {status} candidate {identity!r} ({tier}, compatible quantization)"

    for item in known:
        other_id = item.get("model_id") or ""
        state = item.get("state") or ""
        other_gguf = item.get("gguf_repo") or ""
        # Tier 1: rec's own publisher-declared lineage against the known item's identity.
        for base in rec_bases:
            if same_core_identity(base, other_id) and quant_compatible(base, other_id):
                return (True, reason_for("same underlying model (publisher-declared base model)",
                                          state, other_id, "base_model match"), other_id)
        # Tier 2: the known item's OWN declared base model against rec's id.
        for other_base in _base_model_candidates(item.get("base_model")):
            if rec_id and same_core_identity(rec_id, other_base) and quant_compatible(rec_id, other_base):
                return (True, reason_for("same underlying model (matches a known candidate's own "
                                          "publisher-declared base model)", state, other_id,
                                          "base_model match"), other_id)
        # Tier 3: rec's own id against the known item's id directly.
        if rec_id and same_core_identity(rec_id, other_id) and quant_compatible(rec_id, other_id):
            return (True, reason_for("same underlying model", state, other_id, "core-name match"),
                    other_id)
        # Tier 4: rec's GGUF conversion repo against the known item's id or its own GGUF repo.
        for a, b in ((rec_gguf, other_id), (rec_gguf, other_gguf)):
            if a and b and same_core_identity(a, b) and quant_compatible(a, b):
                return (True, reason_for("same underlying model (GGUF conversion)", state, other_id,
                                          "core-name match"), other_id)

    for entry in history:
        label = entry.get("model_id") or ""
        if not label:
            continue
        if ((rec_id and same_core_identity(rec_id, label) and quant_compatible(rec_id, label))
                or any(same_core_identity(b, label) and quant_compatible(b, label)
                       for b in rec_bases)
                or (rec_gguf and same_core_identity(rec_gguf, label)
                    and quant_compatible(rec_gguf, label))):
            return (True, f"same underlying model as a prior benchmark result {label!r} "
                          f"(core-name match, compatible quantization)", label)

    return False, "", None


# --- Comparison ---------------------------------------------------------------

def most_recent_prior(history: list, model_id: str, before_date: str | None = None) -> dict | None:
    matches = [e for e in history if e.get("model_id") == model_id
               and (before_date is None or e.get("date", "") < before_date)]
    return matches[-1] if matches else None


def check_tier2_gate(history: list, candidate_id: str, incumbent_id: str, suite: str) -> dict:
    """S39 Phase B (FLEET_BENCHMARK_DESIGN.md S9 rule 4), after S39a's sign-off: Tier 2 (security)
    is a GATE, never a score averaged into Tier 1 -- "a candidate that clears Tier 1 but regresses
    Tier 2 does not get promoted on Tier 1's strength alone." This is that check, generic over any
    Tier 2 suite (juiceshop/webgoat/vulnhunter once S28 lands all use the same function, not a
    copy). No default: fleet_guard, the one Tier 2 suite that existed when this was written, is
    gone with HermesGuard (2026-12-06) -- there is no longer a privileged default to fall back to.

    Compares each model's MOST RECENT recorded run for `suite` (most_recent_prior() with
    before_date="9999", same "latest run" idiom print_side_by_side() already uses) -- any
    regression at all fails the gate, no tolerance band: this is a security control, not an
    accuracy trend where a little noise is expected.

    Returns {"suite", "candidate_id", "incumbent_id", "candidate_value", "incumbent_value",
    "verdict"}. verdict is one of:
      "pass"    candidate_value >= incumbent_value
      "fail"    candidate_value < incumbent_value (regression -- promotion blocked on this alone)
      "no-data" either model has no recorded run for `suite` yet -- never silently "pass": a gate
                that hasn't actually been checked is not the same as one that was checked and
                cleared, the same "a bad response is a failure to route, never a silent guess"
                discipline hermes-dispatch.py's own VALID_TARGETS check already holds to."""
    candidate_run = most_recent_prior(history, candidate_id, before_date="9999")
    incumbent_run = most_recent_prior(history, incumbent_id, before_date="9999")
    candidate_value = (candidate_run or {}).get("suites", {}).get(suite, {}).get("value")
    incumbent_value = (incumbent_run or {}).get("suites", {}).get(suite, {}).get("value")
    if candidate_value is None or incumbent_value is None:
        verdict = "no-data"
    elif candidate_value < incumbent_value:
        verdict = "fail"
    else:
        verdict = "pass"
    return {"suite": suite, "candidate_id": candidate_id, "incumbent_id": incumbent_id,
            "candidate_value": candidate_value, "incumbent_value": incumbent_value, "verdict": verdict}


def format_comparison(current: dict, previous: dict | None) -> str:
    lines = [f"model_id={current.get('model_id')}  date={current.get('date')}"]
    if previous is None:
        lines.append("  (no prior run for this model_id to compare against)")
        return "\n".join(lines)
    lines.append(f"  vs. prior run {previous.get('date')} "
                 f"(lm_eval {previous.get('lm_eval_version')})")
    for suite in ALL_SUITES:
        cur = current.get("suites", {}).get(suite, {})
        prev = previous.get("suites", {}).get(suite, {})
        cur_v, prev_v = cur.get("value"), prev.get("value")
        if cur_v is None or prev_v is None:
            lines.append(f"  {suite:14s} current={cur_v!r:>10} prior={prev_v!r:>10}")
            continue
        delta = cur_v - prev_v
        arrow = "▲" if delta > 0 else ("▼" if delta < 0 else "=")
        lines.append(f"  {suite:14s} current={cur_v:.4f}  prior={prev_v:.4f}  "
                     f"delta={delta:+.4f} {arrow}")
    return "\n".join(lines)


def extract_reply(data: dict, where: str = "backend") -> str:
    """Pull the assistant text out of an OpenAI-compatible chat-completions response,
    raising rather than returning a placeholder on any shape that isn't a real reply.

    This is `hermes_rag_common.router_chat()`'s own long-standing principle ("Raises on any
    failure or empty content rather than returning a placeholder, same principle as embed()")
    lifted into one shared function, because the eval harnesses' own `call_backend()` copies
    did NOT follow it -- they returned `data["choices"][0]["message"]["content"].strip()`
    unconditionally, so an empty reply reached each harness's scorer as if it were a real
    model answer. `judge_verdict()`/`parse_verdict()` then graded that empty string `unclear`
    and wrote it into a results row: a backend failure recorded as a model judgment, which is
    exactly what this project's "verify from raw output, never self-report" rule exists to
    prevent.

    The three failure shapes are named separately because they have different operator fixes:

    - a 200 response carrying `error.message` -- the backend answered, semantically badly.
    - truncation with nothing to show for it: `finish_reason == "length"` and empty content.
      On a reasoning model the reasoning tokens can consume the entire `max_tokens` allowance
      before any answer token is emitted. Measured live, not assumed: GLM-5.3-Flash under
      TensorFold (spark, 2026-12-14) returns `content=''` with `finish_reason='length'` for
      `max_tokens=8` at `reasoning_effort=max`. The fix is more `max_tokens` or less reasoning
      effort, so the message says so.
    - empty content for any other reason.

    A `length` finish with NON-empty content is deliberately NOT an error here: a truncated
    answer is still a real answer for a scorer to judge, and `hermes-latency-eval.py` truncates
    on purpose to measure throughput. Callers that care read `finish_reason` themselves.

    Every field access below assumes an OpenAI-compatible shape, which a live backend or proxy
    is not guaranteed to deliver (a string-valued `error`, a non-dict `choices[0]`, a `data` that
    isn't even a dict). Rather than isinstance-guard each one, the whole parse runs inside one
    try/except below: any shape-mismatch exception becomes this function's own RuntimeError
    instead of an uncaught AttributeError/TypeError/IndexError crashing the caller's run.
    """
    try:
        err = (data.get("error") or {}).get("message")
        if err:
            raise RuntimeError(f"{where} returned an error: {err}")

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"{where} returned no choices: {json.dumps(data)[:300]}")

        content = ((choices[0].get("message") or {}).get("content") or "").strip()
        if content:
            return content

        finish = choices[0].get("finish_reason")
        if finish == "length":
            reasoning_tokens = ((data.get("usage") or {}).get("completion_tokens_details")
                                or {}).get("reasoning_tokens")
            spent = f", {reasoning_tokens} of them reasoning tokens" if reasoning_tokens else ""
            raise RuntimeError(
                f"{where} hit max_tokens before emitting any answer (finish_reason=length{spent}) "
                f"-- raise max_tokens, or lower the reasoning effort")
        raise RuntimeError(f"{where} returned empty content (finish_reason={finish!r})")
    except RuntimeError:
        raise
    except (AttributeError, TypeError, IndexError, KeyError) as exc:
        raise RuntimeError(
            f"{where} returned a malformed response ({exc.__class__.__name__}: {exc}): "
            f"{json.dumps(data)[:300]}") from exc
