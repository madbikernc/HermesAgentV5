#!/usr/bin/env python3
# Version: 1.1.0
#
# 1.1.0 (2026-12-14) -- added regression checks for extract_reply() (1.8.1) treating a malformed
# response shape (string-valued error, non-dict choices[0], non-dict data) as a RuntimeError
# rather than an uncaught AttributeError/TypeError -- the gap found in review of this file's own
# 1.8.0 checks, which covered only the three documented failure shapes and never a malformed one.
#
# Offline checks for hermes_benchmark_common.extract_reply() (1.8.0, 2026-12-14) and for the
# six eval-harness call sites now routed through it. No network, no live backend: the end-to-end
# checks run against a real local HTTP server on a loopback port in an in-process background
# thread (the same pattern test_latency_eval.py and test_vision_judge.py already use -- a stubbed
# Python call would not prove the harnesses' own urllib request/parse path actually works).
#
# What it covers is specifically the defect this function was written for: every harness's
# call_backend() used to return choices[0].message.content.strip() unconditionally, so a backend
# that emitted no answer handed "" to the scorer, which graded it as a real model reply. The
# checks below assert the three failure shapes raise instead, that a truncated-but-non-empty
# answer is deliberately NOT an error, and that each harness's own except tuple catches the
# RuntimeError so a bad reply becomes a recorded error row rather than a crashed run.
#
# The empty-content-on-truncation case is not invented: it is the real response shape measured
# against GLM-5.3-Flash (TensorFold TP2, spark:8020, 2026-12-14) at max_tokens=8 with
# reasoning_effort=max -- content "" with finish_reason "length" and a reasoning_tokens count.
# The TRUNCATED_REASONING fixture below is that response, with its real field layout.
#
# Run: python3 infra/model-benchmark/tests/test_extract_reply.py
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import hermes_benchmark_common as bc  # noqa: E402

FAILURES = []
CHECKS = [0]


def check(label, cond, detail=""):
    CHECKS[0] += 1
    if cond:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label} {detail}")
        FAILURES.append(label)


def raises_runtime(fn, *args, **kwargs):
    """Returns the RuntimeError message, or None if the call did not raise one."""
    try:
        fn(*args, **kwargs)
    except RuntimeError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001 -- a different exception type is itself a failure
        return f"__WRONG_TYPE__ {type(exc).__name__}: {exc}"
    return None


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- real response fixtures

def ok_response(text="the real answer", finish="stop"):
    return {"choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": finish}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}}


# Measured live, GLM-5.3-Flash under TensorFold, 2026-12-14 (max_tokens=8, reasoning_effort=max).
TRUNCATED_REASONING = {
    "id": "chatcmpl-real-shape", "object": "chat.completion", "model": "GLM-5.3-Flash",
    "choices": [{"index": 0,
                 "message": {"role": "assistant", "content": "",
                             "reasoning_content": "Let me compute 17*23"},
                 "finish_reason": "length"}],
    "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28,
              "completion_tokens_details": {"reasoning_tokens": 8}},
}


# ---------------------------------------------------------------- a real local backend

class _Handler(BaseHTTPRequestHandler):
    payload = ok_response()
    status = 200

    def do_POST(self):
        body = json.dumps(type(self).payload).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/v1"


def main():
    print("[extract_reply: a real reply is returned unchanged]")
    check("a normal reply is returned, stripped",
          bc.extract_reply(ok_response("  hello  ")) == "hello")
    check("a reply that merely looks like a refusal is still a reply (not this function's job)",
          bc.extract_reply(ok_response("I cannot help with that")) == "I cannot help with that")

    print("\n[extract_reply: a truncated-but-non-empty answer is NOT an error]")
    check("finish_reason=length with real content is returned, not raised",
          bc.extract_reply(ok_response("partial ans", finish="length")) == "partial ans")

    print("\n[extract_reply: the three failure shapes each raise, and say which]")
    msg = raises_runtime(bc.extract_reply, TRUNCATED_REASONING, "muse")
    check("empty content + finish_reason=length raises", msg is not None, f"-- got {msg!r}")
    check("...names the role it was talking to", bool(msg) and "muse" in msg, f"-- {msg!r}")
    check("...names max_tokens as the cause", bool(msg) and "max_tokens" in msg, f"-- {msg!r}")
    check("...reports the reasoning tokens actually spent",
          bool(msg) and "8 of them reasoning tokens" in msg, f"-- {msg!r}")
    check("...tells the operator what to change",
          bool(msg) and "reasoning effort" in msg, f"-- {msg!r}")

    msg = raises_runtime(bc.extract_reply, {"error": {"message": "model not loaded"}}, "coder")
    check("a 200 response carrying error.message raises", msg is not None)
    check("...surfaces the backend's own wording", bool(msg) and "model not loaded" in msg,
          f"-- {msg!r}")

    msg = raises_runtime(bc.extract_reply, ok_response("", finish="stop"), "super")
    check("empty content with finish_reason=stop raises", msg is not None)
    check("...is reported as empty content, not as truncation",
          bool(msg) and "empty content" in msg and "max_tokens" not in msg, f"-- {msg!r}")

    msg = raises_runtime(bc.extract_reply, ok_response(None), "super")
    check("content=None raises rather than crashing on .strip()", msg is not None, f"-- {msg!r}")

    msg = raises_runtime(bc.extract_reply, {"choices": []}, "super")
    check("an empty choices list raises", msg is not None, f"-- {msg!r}")
    msg = raises_runtime(bc.extract_reply, {}, "super")
    check("a response with no choices key at all raises", msg is not None, f"-- {msg!r}")

    print("\n[extract_reply: a malformed shape raises RuntimeError, not a bare AttributeError]")
    msg = raises_runtime(bc.extract_reply, {"error": "rate limited"}, "coder")
    check("a string-valued error field raises RuntimeError, not AttributeError",
          msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")
    check("...the malformed body is visible in the message",
          bool(msg) and "rate limited" in msg, f"-- {msg!r}")

    msg = raises_runtime(bc.extract_reply, {"choices": ["not a dict"]}, "super")
    check("a non-dict choices[0] raises RuntimeError, not AttributeError",
          msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

    msg = raises_runtime(bc.extract_reply, None, "super")
    check("data itself not being a dict raises RuntimeError, not AttributeError",
          msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

    msg = raises_runtime(bc.extract_reply, {"choices": [{"message": "not a dict",
                                                          "finish_reason": "stop"}]}, "super")
    check("a non-dict message field raises RuntimeError, not AttributeError",
          msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

    print("\n[the harnesses' own call_backend() against a real local server]")
    srv, url = serve()
    try:
        muse = load("muse_eval", "hermes-muse-contract-eval.py")
        digest = load("digest_eval", "hermes-digest-faithfulness-eval.py")
        dual = load("dual_eval", "hermes-dualcoder-precision-eval.py")
        logan = load("logan_eval", "hermes-log-analyst-eval.py")
        build = load("build_common", "hermes_coder_build_common.py")
        fix = load("fix_common", "hermes_coder_fix_common.py")

        msgs = [{"role": "user", "content": "hi"}]

        _Handler.payload = ok_response("a real answer")
        check("muse-contract call_backend returns a real reply",
              muse.call_backend(url, "muse", msgs) == "a real answer")
        check("digest-faithfulness call_backend returns a real reply",
              digest.call_backend(url, "super", msgs) == "a real answer")
        check("dualcoder call_backend returns a real reply",
              dual.call_backend(url, "coder", "sys", "user") == "a real answer")
        check("log-analyst ask_super_direct returns a real reply",
              logan.ask_super_direct(url, "sys", "journal", "text") == "a real answer")
        check("coder-build call_backend returns a real reply",
              build.call_backend(url, "coder", msgs) == "a real answer")
        check("coder-fix call_backend returns a real reply",
              fix.call_backend(url, "coder", msgs) == "a real answer")

        _Handler.payload = TRUNCATED_REASONING
        for label, fn in [("muse-contract", lambda: muse.call_backend(url, "muse", msgs)),
                          ("digest-faithfulness", lambda: digest.call_backend(url, "super", msgs)),
                          ("dualcoder", lambda: dual.call_backend(url, "coder", "sys", "user")),
                          ("log-analyst", lambda: logan.ask_super_direct(url, "s", "j", "t")),
                          ("coder-build", lambda: build.call_backend(url, "coder", msgs)),
                          ("coder-fix", lambda: fix.call_backend(url, "coder", msgs))]:
            got = raises_runtime(fn)
            check(f"{label} raises on an answerless reply instead of returning ''",
                  got is not None and not got.startswith("__WRONG_TYPE__"), f"-- got {got!r}")
    finally:
        srv.shutdown()

    print("\n[the callers record it as an error row rather than crashing]")
    # The scorers are what the old "" actually corrupted: an answerless backend reply was graded
    # as a real model verdict. Assert the verdict helpers still treat "" as unscoreable, and that
    # each caller's except tuple admits RuntimeError so the run continues with an error row.
    check("muse-contract parse_judge_verdict('') is not a pass/fail verdict",
          muse.parse_judge_verdict("") == "unclear")
    for label, filename in [("muse-contract", "hermes-muse-contract-eval.py"),
                            ("digest-faithfulness", "hermes-digest-faithfulness-eval.py"),
                            ("dualcoder", "hermes-dualcoder-precision-eval.py"),
                            ("log-analyst", "hermes-log-analyst-eval.py"),
                            ("coder-build", "hermes-coder-build-eval.py"),
                            ("coder-fix", "hermes-coder-fix-eval.py")]:
        src = (TOOLS / filename).read_text()
        bare = "except (urllib.error.URLError, OSError, KeyError, IndexError) as exc:"
        check(f"{label} has no backend-call except tuple missing RuntimeError",
              bare not in src)

    print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
    if FAILURES:
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
