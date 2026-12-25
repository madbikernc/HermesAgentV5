#!/usr/bin/env python3
# Version: 1.0.0
#
# Which units hermes-restart-fleet.sh restarts, on which node, for a given diff. The real script runs
# against a throwaway git repo with stand-ins for systemctl, sudo, ssh and mountpoint first on PATH, so
# nothing real is ever restarted. Run: python3 infra/hermes-repo-sync/tests/test_restart_fleet.py
#
# Revision History: 1.0.0 | 2026-12-25 | Initial checks.
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "tools" / "hermes-restart-fleet.sh"
TMP = Path(tempfile.mkdtemp(prefix="restart-fleet-"))
BIN, REPO, LOG = TMP / "bin", TMP / "repo", TMP / "restarts"
BIN.mkdir()
REPO.mkdir()
FAKES = {
    # STATES: "node/unit=enablement:running" pairs; anything unlisted is enabled and running.
    "systemctl": r'''node="${FAKE_NODE:-local}"; unit="${@: -1}"; state=enabled:yes
for pair in $STATES; do [ "${pair%%=*}" = "$node/$unit" ] && state="${pair#*=}"; done
case "$1" in
  is-enabled) echo "${state%%:*}"; [ "${state%%:*}" = enabled ] ;;
  is-active) [ "${state##*:}" = yes ] ;;
  restart) [ "${state%%:*}" != not-found ] && echo "$node/$unit" >> "$RESTARTS" ;;
esac''',
    "sudo": 'exec "$@"',
    "ssh": 'FAKE_NODE="$1"; export FAKE_NODE; shift; exec bash -c "$*"',
    "mountpoint": "exit 0",
}
for name, body in FAKES.items():
    (BIN / name).write_text("#!/bin/bash\n" + body + "\n")
    (BIN / name).chmod(0o755)


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


git("init", "-q")
git("commit", "-q", "--allow-empty", "-m", "base")


def run(node, changed=None, states="", *flags):
    """Returns (units restarted, exit code, log) for a commit touching `changed`, or for no diff."""
    LOG.write_text("")
    args = [*(["--node", node] if node else []), *flags]
    if changed:
        before = git("rev-parse", "HEAD")
        for path in changed:
            target = REPO / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(target.read_text() + "x" if target.exists() else "x")
        git("add", "-A")
        git("commit", "-q", "-m", "change")
        args += ["--since", before, "--to", git("rev-parse", "HEAD")]
    env = {**os.environ, "PATH": f"{BIN}:{os.environ['PATH']}", "PMONEY_REPO": str(REPO), "PAUSE_SECONDS": "0",
           "RESTARTS": str(LOG), "STATES": states}
    proc = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=60)
    return LOG.read_text().split(), proc.returncode, proc.stdout + proc.stderr


CLASSIFIER, WAKER = "hermes-dispatch.service", "hermes-model-wake-worker-spark0.service"


def spark0_restarts_only_what_changed():
    for path in ("tools/hermes-dispatch.py", "tools/hermes_cad_common.py", "tools/hermes_conversation_common.py",
                 "tools/hermes-dispatch-wrapper.sh"):
        assert run("spark0", [path])[:2] == ([f"local/{CLASSIFIER}"], 0), path
    assert run("spark0", ["tools/hermes-model-wake-worker.py"])[:2] == ([f"local/{WAKER}"], 0)
    assert run("spark0", ["README.md", "infra/hermes-dispatcher/dispatcher.py"])[:2] == ([], 0)
    assert run("spark0")[0] == [f"local/{WAKER}", f"local/{CLASSIFIER}"]


def spark0_faults_are_loud():
    for svc in (CLASSIFIER, WAKER):
        restarted, code, out = run("spark0", None, f"local/{svc}=not-found:no")
        assert code == 1 and f"restart failed for spark0:{svc}" in out and len(restarted) == 1, out
    assert run("spark0", None, f"local/{CLASSIFIER}=disabled:no")[:2] == ([f"local/{WAKER}"], 0)
    assert run("spark0", None, "", "--dry-run")[:2] == ([], 0)


def retired_units_stay_off():
    change = ["tools/hermes-dispatch.py", "infra/hermes-omni/README.md", "tools/hermes-media.py"]
    off = " ".join([f"local/{CLASSIFIER}=disabled:no", "local/llama-dispatch.service=disabled:no",
                    *(f"local/llama-{role}.service=static:no" for role in ("omni", "super", "coder", "muse"))])
    assert run("spark", change, off)[0] == []
    assert run("spark2", change, off)[0] == ["local/hermes-media.service"]
    # On-demand but awake right now: new code still has to reach it.
    assert "local/llama-omni.service" in run("spark2", change, "local/llama-omni.service=static:yes")[0]


def full_run_reaches_every_node():
    restarted, code, _ = run("", None, "", "--force")
    nodes = [r.split("/")[0] for r in restarted]
    assert code == 0 and list(dict.fromkeys(nodes)) == ["local", "spark0", "spark2", "homed13"], nodes
    assert f"spark0/{CLASSIFIER}" in restarted and f"spark0/{WAKER}" in restarted


def every_synced_node_is_accepted():
    sync = (ROOT / "tools" / "hermes-repo-sync.sh").read_text()
    names = set(re.findall(r"\) echo (\w+) ;;", sync))
    assert {"spark", "spark0", "spark2", "homed13"} <= names, names
    for name in names:
        assert run(name, ["README.md"])[1] == 0, name
    assert run("spark9")[1] == 2


for check in (spark0_restarts_only_what_changed, spark0_faults_are_loud, retired_units_stay_off,
              full_run_reaches_every_node, every_synced_node_is_accepted):
    check()
    print(f"PASS: {check.__name__.replace('_', ' ')}")
