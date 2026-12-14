#!/usr/bin/env python3
# Version: 1.0.0
#
# Offline checks for hermes_rag_common.router_chat() (1.12.1, 2026-12-14): a malformed response
# shape (string-valued error, non-dict choices[0], an empty choices list) raises this function's
# own RuntimeError rather than an uncaught AttributeError/IndexError -- the same defect just found
# and fixed in tools/hermes_benchmark_common.py's extract_reply(), which was modeled on this
# function's "raises on any failure or empty content" line in the first place. No network, no
# model: a real local HTTP server on a loopback port (same pattern
# infra/model-benchmark/tests/test_extract_reply.py uses), router_chat()'s own retry loop never
# exercised since every response here is 200 on the first try.
#
# Run: python3 infra/hermes-rag/tests/test_router_chat_malformed.py
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

spec = importlib.util.spec_from_file_location("hermes_rag_common", TOOLS / "hermes_rag_common.py")
rag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rag)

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


class _Handler(BaseHTTPRequestHandler):
    payload = {"choices": [{"message": {"content": "a real answer"}, "finish_reason": "stop"}]}

    def do_POST(self):
        body = json.dumps(type(self).payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def main():
    srv, url = serve()
    rag.ROUTER_URL = url
    try:
        print("[router_chat: a real reply is returned unchanged]")
        _Handler.payload = {"choices": [{"message": {"content": "a real answer"},
                                         "finish_reason": "stop"}]}
        check("a normal reply is returned",
              rag.router_chat([{"role": "user", "content": "hi"}]) == "a real answer")

        print("\n[router_chat: the documented failure shapes still raise]")
        _Handler.payload = {"error": {"message": "model not loaded"}}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("a 200 response carrying error.message raises", msg is not None)
        check("...surfaces the backend's own wording", bool(msg) and "model not loaded" in msg,
              f"-- {msg!r}")

        _Handler.payload = {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("empty content raises", msg is not None, f"-- {msg!r}")

        print("\n[router_chat: a malformed shape raises RuntimeError, not a bare "
              "AttributeError/IndexError]")
        _Handler.payload = {"error": "rate limited"}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("a string-valued error field raises RuntimeError, not AttributeError",
              msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

        _Handler.payload = {"choices": []}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("an empty choices list raises RuntimeError, not IndexError",
              msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

        _Handler.payload = {"choices": ["not a dict"]}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("a non-dict choices[0] raises RuntimeError, not AttributeError",
              msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")

        _Handler.payload = {"choices": [{"message": "not a dict", "finish_reason": "stop"}]}
        msg = raises_runtime(rag.router_chat, [{"role": "user", "content": "hi"}])
        check("a non-dict message field raises RuntimeError, not AttributeError",
              msg is not None and not msg.startswith("__WRONG_TYPE__"), f"-- got {msg!r}")
    finally:
        srv.shutdown()

    print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
    if FAILURES:
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
