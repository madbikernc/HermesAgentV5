#!/usr/bin/env python3
# Version: 1.4.0
#
# Checks for the CAD path (HermesAgentV7 IMPLEMENTATION_PLAN.md §3d). Real: OpenSCAD in the real
# sandbox, hermes-mesh-verify.py, hermes-broker.py, hermes-render-worker.py, hermes-render-request.sh,
# the media/dispatch/presenter code and, where the `mcp` package is installed, hermes-cad-mcp.py over
# its real stdio transport. Faked, in one in-process HTTP server: coder, observer, Matrix, Buzz and
# hermes-memory. Nothing touches the live fleet.
#
# Needs openscad, bubblewrap, xvfb, xauth, numpy, bash, curl, jq:
#   python3 infra/hermes-cad/tests/test_cad.py
#
# Revision History: 1.0.0 | 2026-12-22 | Initial checks.
#                   1.1.0 | 2026-12-24 | hermes-generate-cad.py 1.1.0: errors quote the lines they name,
#                   loose pieces and edge-only contacts are located, text() renders in the sandbox, an
#                   uninstalled font is refused and Noto Music renders, 5 attempts per job; the
#                   runaway check uses a loop, since Manifold finishes the old minkowski() in time.
#                   1.2.0 | 2026-12-24 | Kit mode (hermes-generate-cad-kit.py 1.0.0): a fitting kit is stored
#                   with its report; a misfit goes back with its clash, size and previous file and is fixed;
#                   a joint's gap is measured; a misfit kit is marked; Observer reviews a part that fits,
#                   and its FAIL is sent back but stays advisory. Found by it: same-second folder clash.
#                   1.3.0 | 2026-12-24 | Kit jobs (hermes-cad-mcp.py cad_kit_create): only STLs inside the share,
#                   a misfit delivered and marked, a kit through the real broker and worker, a part built off
#                   z = 0 told to move, and cad_kit_create over MCP where the `mcp` package is installed.
#                   1.4.0 | 2026-12-24 | !cadkit in Fleet Tools: a kit file or curly-quoted JSON, through
#                   the real dispatch, media and presenter code; a path outside the share is refused.
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "tools"
TMP = Path(tempfile.mkdtemp(prefix="cad-test-"))
TOKEN = "cad-test-token"
SECRET = "must-not-reach-openscad"
PNG = b"\x89PNG\r\n\x1a\n"
sys.path.insert(0, str(TOOLS))
import hermes_cad_common as common  # noqa: E402

passed = 0
procs = []


def check(name, fn):
    global passed
    fn()
    passed += 1
    print(f"PASS: {name}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def load(filename, **env):
    os.environ.update(env)
    name = re.sub(r"\W", "_", filename)
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- the fakes ---------------------------------------------------------------------------------

BLOCK = "```openscad\n$fn = 32;\ndifference() { cube([20, 20, 20]); translate([10, 10, -1]) cylinder(d = 5, h = 22); }\n```"
BROKEN = "```openscad\ncube([20, 20, height]);\n```"


class Fake(BaseHTTPRequestHandler):
    coder = []          # replies to hand out in order; the last one repeats
    verdict = "PASS. A cube with one hole."
    asked = []          # every chat request body
    uploads, events = {}, []
    state, tasks, turns, buzz = {}, {}, [], []

    def log_message(self, *a):
        pass

    def reply(self, obj, code=200):
        blob = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self):
        path = urllib.parse.unquote(self.path)
        if path == "/state/presenter":
            return self.reply({"state": [{"key": k, "value": v} for (a, k), v in Fake.state.items()
                                         if a == "presenter"]})
        if path.startswith("/state/"):
            agent, key = path.split("/")[2:4]
            value = Fake.state.get((agent, key))
            return self.reply({"value": value}) if value is not None else self.reply({}, 404)
        if path.startswith("/tasks/"):
            return self.reply(Fake.tasks[path.split("/")[2]])
        if path.startswith("/turns"):
            return self.reply({"turns": Fake.turns})
        self.reply({}, 404)

    def do_PUT(self):
        room = urllib.parse.unquote(self.path).split("/rooms/")[1].split("/")[0]
        Fake.events.append((room, json.loads(self.body())))
        self.reply({"event_id": "$1"})

    def do_POST(self):
        raw = self.body()
        if self.path.startswith("/_matrix/media/"):
            uri = f"mxc://test/{len(Fake.uploads)}"
            Fake.uploads[uri] = raw
            return self.reply({"content_uri": uri})
        body = json.loads(raw)
        if self.path == "/v1/chat/completions":
            Fake.asked.append(body)
            if body["model"] == "observer":
                if Fake.verdict is None:
                    return self.reply({"error": "failed to wake"}, 503)
                text = Fake.verdict
            else:
                text = Fake.coder.pop(0) if len(Fake.coder) > 1 else Fake.coder[0]
            return self.reply({"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})
        if self.path == "/state":
            Fake.state[(body["agent"], body["key"])] = body["value"]
        elif self.path == "/tasks":   # like the real one: an omitted topic is cleared
            Fake.tasks[body["id"]] = {"state": body["state"], "topic": body.get("topic")}
        elif self.path == "/turns":
            Fake.turns.append({"id": len(Fake.turns) + 1, **body})
            return self.reply({"id": len(Fake.turns)}, 201)
        elif self.path == "/messages":
            Fake.buzz.append(body)
        self.reply({"id": 1})


server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
FAKE = f"http://127.0.0.1:{server.server_port}"
BROKER = f"http://127.0.0.1:{free_port()}"
OUT = TMP / "nas" / common.OUTPUT_FOLDER
gen = load("hermes-generate-cad.py", ROUTER_URL=FAKE, CAD_OUTPUT_DIR=str(OUT), BROKER_TOKEN=SECRET,
           CAD_WORK_DIR=str(TMP / "work"))


def workdir():
    return Path(tempfile.mkdtemp(dir=TMP))


def bad(scad):
    try:
        gen.verify(gen.render(scad, workdir()))
    except gen.BadPart as exc:
        return str(exc)
    raise AssertionError(f"accepted: {scad}")


# ---- requests -----------------------------------------------------------------------------------

def requests_recognised():
    for text in ("!cad a hook", "cad: 20 mm cube", "design a 3D printable bracket", "make me an STL of a phone stand",
                 "3d print a 40mm fan duct", "design a wall mount 80 mm wide", "write an openscad model of a gear, make it",
                 "Can you make a 25mm spacer?", "I need a CAD model of an enclosure, 3 in wide"):
        assert common.is_cad_request(text), text
    for text in ("a photo of a 3D printed bracket", "how do I 3d print a bracket?", "a 3D-printable dragon",
                 "design a bracket matching function in python", "what is an STL file?", "!cad", "make a picture of a box 40 mm",
                 "a red bicycle at sunset", "check the camera", "pfsense status", "the academy: a history", ""):
        assert not common.is_cad_request(text), text
    assert common.strip_prefix("!cad  a hook") == "a hook" and common.strip_prefix("CAD: a hook") == "a hook"
    assert common.is_cad_request("!cadkit kits/lamp.json") and not common.is_cad_request("!cadkit ")
    assert common.kit_job_prompt("!cadkit {\u201cname\u201d: 1}") == 'KIT {"name": 1}'
    assert not common.is_kit_request("!cad a hook")


# ---- OpenSCAD -----------------------------------------------------------------------------------

def bad_parts_explained():
    assert "unknown variable" in bad("cube([1, 2, height]);")
    assert "2 disconnected" in bad("cube(5); translate([9, 0, 0]) cube(5);")
    assert "not a 3D object" in bad("square(5);")
    assert "self-contained" in bad("include </etc/passwd>\ncube(5);")
    assert "self-contained" in bad('import("/etc/passwd"); cube(5);')
    # The line an error names is quoted, with its neighbours, since the model sees no line numbers.
    msg = bad("a = 1;\nb = 2;\nc = 3;\ncube([1, 2, height]);\nd = 4;\ne = 5;\nf = 6;")
    assert ">   4| cube([1, 2, height]);" in msg and "   2| b = 2;" in msg and "   7|" not in msg, msg
    # A loose piece is located, with its real gap, not just counted.
    msg = bad("cube(5); translate([5.5, 0, 0]) cube(5);")
    assert "comes within 0.50 mm of the main body" in msg and "x 5.5..10.5" in msg, msg
    assert "sealed hollow" in bad("difference() { cube(20, center = true); cube(10, center = true); }")
    # Shapes that only touch along an edge are located too: the shared edge runs x=y=10, z 0..10.
    msg = bad("cube(10); translate([10, 10, 0]) cube(10);")
    assert "only touch" in msg and "near (10.0, 10.0, " in msg, msg
    # Fonts reach the sandbox: raised lettering on a plaque is one solid.
    gen.verify(gen.render('cube([40, 15, 3]); translate([20, 7.5, 2.9]) linear_extrude(1) '
                          'text("Hi!", size = 6, halign = "center", valign = "center");', workdir()))
    # A font that is not installed is refused with the installed list, since OpenSCAD would silently
    # substitute one; the music font renders a treble clef as one solid.
    msg = bad('linear_extrude(2) text("\\U01D11E", size = 20, font = "Bravura");')
    assert "'Bravura' is not installed" in msg and "Noto Music" in msg, msg
    gen.verify(gen.render('linear_extrude(2) text("\\U01D11E", size = 20, font = "Noto Music");', workdir()))
    gen.render('f = "Liberation Sans:style=Bold"; linear_extrude(2) text("Hi", size = 8, font = f);', workdir())
    # Mentioning them in a comment is fine.
    gen.verify(gen.render("// no import(...) or include <x> here\ncube(5);", workdir()))


def sandbox_holds():
    w = workdir()
    probe = gen.sandbox(w, ["sh", "-c", "env; ls -d /home /root /etc/passwd /mnt; touch /usr/x; "
                                        "grep -vc 'lo:' /proc/net/dev; touch /work/ok"], 20)
    assert SECRET not in probe.stdout and "TOKEN" not in probe.stdout, probe.stdout
    assert probe.stderr.count("No such file") == 4 and "Read-only" in probe.stderr, probe.stderr
    assert probe.stdout.strip().endswith("2"), "an interface other than lo exists"  # two header lines
    assert (w / "ok").exists()


def runaway_stopped():
    gen.CAD_RENDER_TIMEOUT = 3
    try:
        # 10^10 loop steps and no memory. (The old nested minkowski() of spheres finishes inside 3s on
        # the Manifold backend, so it no longer runs away.)
        assert "did not finish" in bad("x = [for (i = [0:1e5]) for (j = [0:1e5]) if (i < 0) i];\ncube(5);")
    finally:
        gen.CAD_RENDER_TIMEOUT = 120


def eval_cases_solvable():
    ev = load("hermes-cad-eval.py")
    cases = ev.load_cases()
    reports = {c["name"]: gen.verify(gen.render(c["reference"], workdir())) for c in cases}
    for case in cases:
        assert ev.score(case, reports[case["name"]]) == [], (case["name"], ev.score(case, reports[case["name"]]))
        assert case["reference"] not in case["prompt"]
    plate = next(c for c in cases if c["name"] == "four-hole-plate")
    assert any("holes" in w for w in ev.score(plate, gen.verify(gen.render("cube([60, 40, 5]);", workdir()))))
    assert len(ev.score(plate, reports["washer"])) == 3


# ---- one job -------------------------------------------------------------------------------------

def loop_fixes_and_stores():
    Fake.asked.clear()
    Fake.coder = [BROKEN, BLOCK]
    stl = gen.generate("a 20 mm cube with a 5 mm hole")
    assert re.fullmatch(r"cube-hole_20x20x20mm_\d{8}-\d{6}\.stl", stl.name), stl.name
    fix = Fake.asked[1]["messages"][-1]["content"]
    assert re.search(r"unknown variable ['\"]height['\"]", fix), fix   # 2021.01 quotes ', 2026 "
    assert ">   1| cube([20, 20, height]);" in fix, "the named line is quoted"
    assert [p.name for p in OUT.glob("*.*")] == [stl.name], "only STLs belong in the operator's folder"
    support = OUT / common.SUPPORT_SUBDIR
    assert {p.suffix for p in support.iterdir()} == {".scad", ".png", ".json"}
    report = json.loads((support / f"{stl.stem}.json").read_text())
    assert report["review"]["outcome"] == "pass" and len(report["attempts"]) == 2
    image = Fake.asked[-1]["messages"][1]["content"][1]["image_url"]["url"]
    assert Fake.asked[-1]["model"] == "observer" and image.startswith("data:image/png;base64,")
    assert sum(b["model"] == "observer" for b in Fake.asked) == 1
    for path in list(OUT.glob("*.*")) + list(support.iterdir()):
        path.unlink()


def review_is_advisory():
    Fake.coder = [BLOCK]
    for verdict, flag in (("FAIL. The hole is missing.", "_review-fail"), (None, "_unreviewed"),
                          ("I think it looks nice", "_unreviewed")):
        Fake.verdict = verdict
        assert gen.generate("a hook").stem.endswith(flag), verdict
        time.sleep(1.1)   # names are per second
    Fake.verdict = "PASS. Fine."


def failures_are_honest():
    def code(**changes):
        before = {k: getattr(gen, k) for k in changes}
        for k, v in changes.items():
            setattr(gen, k, v)
        try:
            gen.generate("a hook")
        except gen.Failure as exc:
            return exc.code
        finally:
            for k, v in before.items():
                setattr(gen, k, v)
    count = len(list(OUT.glob("*.stl")))
    Fake.coder = [BROKEN]
    assert code() == 5
    asked = len(Fake.asked)
    assert code(CAD_DESIGN_SECONDS=0) == 5
    assert len(Fake.asked) - asked == 1, "the design budget stops new attempts"
    Fake.coder = [BLOCK]
    assert code(ROUTER_URL="http://127.0.0.1:9") == 7
    assert code(CAD_OUTPUT_DIR="") == 2
    assert code(CAD_OUTPUT_MOUNT=str(TMP)) == 8, "wrote under a path that is not a mount"
    assert code(CAD_OUTPUT_DIR="/proc/nope") == 8
    assert len(list(OUT.glob("*.stl"))) == count


# ---- the pipeline --------------------------------------------------------------------------------

def start(script, **env):
    log = open(TMP / f"{Path(script).stem}.log", "w")
    procs.append(subprocess.Popen([sys.executable, str(TOOLS / script)], stdout=log, stderr=log,
                                  env={**os.environ, **env}))


def http(path, data=None, headers=None):
    req = urllib.request.Request(BROKER + path, data=data,
                                 headers={"Authorization": f"Bearer {TOKEN}", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def start_pipeline():
    os.environ.pop("CAD_OUTPUT_MOUNT", None)
    start("hermes-broker.py", BROKER_TOKEN=TOKEN, BROKER_BIND="127.0.0.1", BROKER_PORT=BROKER.rsplit(":", 1)[1],
          BROKER_DB=str(TMP / "jobs.db"), BROKER_ARTIFACTS=str(TMP / "artifacts"), MATRIX_HOMESERVER=FAKE,
          FLEETOPS_MATRIX_TOKEN="t", FLEETOPS_ROOM="!fleetops", BROKER_QUIET_TYPES="embed,wake,mesh,cad",
          BROKER_MAX_ATTEMPTS="1")
    for _ in range(50):
        try:
            http("/health")
            break
        except OSError:
            time.sleep(0.2)
    start("hermes-render-worker.py", BROKER_URL=BROKER, BROKER_TOKEN=TOKEN, JOB_TYPE="cad", POLL_SECONDS="1",
          GENERATE_SCRIPT=str(TOOLS / "hermes-generate-cad.py"))


def request_cli(prompt):
    return subprocess.run([str(TOOLS / "hermes-render-request.sh"), "--type", "cad", "--prompt", prompt],
                          capture_output=True, text=True, timeout=120,
                          env={**os.environ, "BROKER_URL": BROKER, "BROKER_TOKEN": TOKEN, "POLL_INTERVAL": "1"})


def client_to_fleetops():
    Fake.coder, Fake.events = [BLOCK], []
    proc = request_cli("a 20 mm cube with a 5 mm hole")
    assert proc.returncode == 0, proc.stderr
    artifact, sha = proc.stdout.split()
    assert hashlib.sha256(Path(artifact).read_bytes()).hexdigest() == sha
    assert hashlib.sha256((OUT / Path(artifact).name).read_bytes()).hexdigest() == sha
    # The quiet STL stays out of the room; its preview does not.
    assert len(Fake.events) == 1, Fake.events
    room, event = Fake.events[0]
    assert room == "!fleetops" and event["msgtype"] == "m.image" and Path(artifact).name in event["body"]
    assert Fake.uploads[event["url"]].startswith(PNG)


def plain_box_survives():
    """684 bytes of STL: below the floor every other artifact type has to clear."""
    Fake.coder = ["```openscad\ncube([30, 20, 10]);\n```"]
    proc = request_cli("a plain box 30 x 20 x 10 mm")
    assert proc.returncode == 0, proc.stderr
    assert Path(proc.stdout.split()[0]).stat().st_size == 684


def failed_job_shows_nothing():
    Fake.coder, Fake.events = [BROKEN], []
    proc = request_cli("a hook")
    assert proc.returncode == 1 and "FAILED: no viable part after 5 attempts" in proc.stderr, proc.stderr
    assert not Fake.events


def preview_route_guarded():
    def refused(path, data=None, **headers):
        try:
            http(path, data, headers)
        except urllib.error.HTTPError as exc:
            return exc.code
    job = json.loads(http("/jobs", json.dumps({"type": "other", "payload": {}}).encode()))["id"]
    png = PNG + b"x"
    sha = {"X-Sha256": hashlib.sha256(png).hexdigest()}
    assert refused(f"/jobs/{job}/preview") == 404
    assert refused(f"/jobs/{job}/preview", png, **sha) == 409, "accepted for a job nobody is running"
    http("/jobs/claim?type=other&worker=t")
    assert refused(f"/jobs/{job}/preview", b"<svg/>", **sha) == 400
    assert refused(f"/jobs/{job}/preview", png, **{"X-Sha256": "0"}) == 400
    assert refused("/jobs/..%2f..%2fx/preview", png, **sha) == 400
    http(f"/jobs/{job}/preview", png, sha)
    assert refused(f"/jobs/{job}/preview") == 404, "served before the job is done"


# ---- Fleet Tools -----------------------------------------------------------------------------------

ROOM = "!fleet-tools"


def fleet_tools_round_trip(enabled=True, coder=BLOCK, text="!cad a 20 mm cube with a 5 mm hole"):
    flag = "1" if enabled else "0"
    common_env = dict(CAD_ENABLED=flag, MEMORY_URL=FAKE, BUZZ_URL=FAKE, BROKER_URL=BROKER, BROKER_TOKEN=TOKEN,
                      MATRIX_HOMESERVER=FAKE, STYLE_ENABLED="0", JOB_POLL_SECONDS="1", ROUTER_URL=FAKE)
    dispatch = load("hermes-dispatch.py", **common_env)
    media = load("hermes-media.py", **common_env)
    presenter = load("hermes-presenter.py", **common_env)
    Fake.coder, Fake.events, Fake.asked = [coder], [], []
    Fake.state, Fake.tasks, Fake.turns, Fake.buzz = {}, {}, [], []

    presenter.resolve_conversation = lambda room, body: "conv"
    presenter.handle_message(ROOM, {"content": {"msgtype": "m.text", "body": text}})
    for mod, topic in ((dispatch, "dispatch"), (media, "media")):
        mod.hermes_conversation_common.fetch_conv_id = lambda *a: None
        mod.claim_next = lambda t, topic=topic: next(
            ({"id": 1, "message": m} for m in Fake.buzz if m["topic"] == topic and t == topic), None)
        mod.ack_claim = lambda claim_id: None
    dispatch.choose_topic = lambda *a, **k: "code"      # what the classifier plausibly says
    dispatch.process_one()
    presenter.check_outstanding()                       # the "routing this to ..." ack
    media.process_media_request()
    presenter.check_outstanding()
    return presenter, media


def room_events():
    return [e for room, e in Fake.events if room == ROOM]


def fleet_tools_creates_and_previews():
    fleet_tools_round_trip()
    ack, answer, picture = room_events()
    assert "routing this to media" in ack["body"], ack
    path = answer["body"].splitlines()[1]
    folder, name = path.rsplit("\\", 1)
    assert folder == r"\\10.129.1.167\Hermes\3D-Prints" and (OUT / name).is_file(), path
    assert "20 x 20 x 20 mm" in answer["body"]
    assert picture["msgtype"] == "m.image" and Fake.uploads[picture["url"]].startswith(PNG)
    assert [r for r, _ in Fake.events].count("!fleetops") == 1


def fleet_tools_kit():
    # `!cadkit` with a kit file in the share, and with the JSON itself in phone-style curly quotes;
    # neither goes through the history rewrite, and the reply names the kit's folder.
    place_socket()
    kit = kit_prompt()[len(common.KIT_PREFIX):]
    (OUT / "kits").mkdir(exist_ok=True)
    (OUT / "kits" / "peg.json").write_text(kit)
    curly = "".join(("\u201c" if i % 2 == 0 else "\u201d") if c == '"' else c
                    for i, c in enumerate(kit) for _ in [0])
    for text in ("!cadkit kits/peg.json", "!cadkit " + curly):
        fleet_tools_round_trip(coder=peg(9.6), text=text)
        ack, answer, picture = room_events()
        assert "routing this to media" in ack["body"], ack
        lines = answer["body"].splitlines()
        assert lines[0] == "Your kit is ready:" and "Every fit check passed." in answer["body"], answer
        folder = lines[1].rsplit("\\", 1)[1]
        assert (OUT / folder / "peg.stl").is_file(), lines
        assert picture["msgtype"] == "m.image"
    fleet_tools_round_trip(coder=peg(9.6), text="!cadkit ../outside.json")
    assert "No kit was made" in room_events()[1]["body"], room_events()


def fleet_tools_failure():
    fleet_tools_round_trip(coder=BROKEN)
    ack, answer = room_events()
    assert answer["body"].startswith("No STL was made: no viable part after 5 attempts"), answer


def lost_preview_still_answers():
    real = Fake.do_POST
    def broken(self):
        if self.path.startswith("/_matrix/media/"):
            self.body()
            return self.reply({}, 500)
        real(self)
    Fake.do_POST = broken
    try:
        fleet_tools_round_trip()
    finally:
        Fake.do_POST = real
    bodies = [e["body"] for e in room_events()]
    assert "Your STL is ready" in bodies[1] and "could not be attached" in bodies[2], bodies


def slow_part_not_abandoned():
    presenter, _ = fleet_tools_round_trip()
    for state, age, abandoned in (("designing", 1400, False), ("designing", 5000, True), ("rendering", 400, True)):
        Fake.events = []
        Fake.tasks["t"] = {"state": state, "topic": "media"}
        Fake.state = {("presenter", "pending:t"): {"room_id": ROOM, "requested_at": time.time() - age,
                                                   "delivered": False, "acked": True}}
        presenter.check_outstanding()
        assert bool(room_events()) == abandoned, (state, age)


def paths_never_restyled():
    presenter, _ = fleet_tools_round_trip()
    assert presenter.looks_technical("Saved to " + common.OUTPUT_LABEL + "\\x.stl")
    assert not presenter.looks_technical("Image generated and delivered to FleetOps.")


def off_means_off():
    stock = subprocess.run(["git", "show", "HEAD:tools/hermes-dispatch.py"], cwd=REPO, capture_output=True, text=True)
    presenter = load("hermes-presenter.py", CAD_ENABLED="0")
    media = load("hermes-media.py", CAD_ENABLED="0")
    dispatch = load("hermes-dispatch.py", CAD_ENABLED="0")
    assert "CAD" not in dispatch.ROUTING_SYSTEM_PROMPT and "!cad" not in presenter.HELP_MESSAGE
    assert stock.returncode or dispatch.TOPIC_DESCRIPTIONS["media"] in stock.stdout
    renders = []
    media.claim_next = lambda t: {"id": 1, "message": {"task_id": "t", "memory_ref": "turn:1"}}
    media.fetch_raw_text = lambda *a: "!cad a hook"
    media.hermes_conversation_common.fetch_conv_id = lambda *a: None
    media.submit_broker_job = lambda p: renders.append(p) or {"id": "r"}
    media.wait_for_job = lambda j: {"state": "done"}
    media.EVAL_ENABLED = False
    media.publish_result = media.set_task_state = media.ack_claim = lambda *a, **k: None
    media.process_media_request()
    assert renders == ["!cad a hook"]


# ---- OpenCode (MCP) ----------------------------------------------------------------------------------

def mcp_round_trip():
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=[str(TOOLS / "hermes-cad-mcp.py")],
                                       env={**os.environ, "BROKER_URL": BROKER, "BROKER_TOKEN": TOKEN})
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            assert [t.name for t in (await session.list_tools()).tools] == [
                "cad_create", "cad_kit_create", "cad_result", "cad_preview"]

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                failed = getattr(result, "is_error", getattr(result, "isError", None))
                item = result.content[0]
                return failed, item if item.type == "image" else item.text

            async def make(description):
                _, text = await call("cad_create", description=description)
                job = json.loads(text)["job_id"]
                assert json.loads((await call("cad_result", job_id=job, wait_seconds=0))[1])["status"] != "done"
                return job, json.loads((await call("cad_result", job_id=job, wait_seconds=60))[1])

            Fake.coder, Fake.verdict = [BLOCK], "FAIL. No slot."
            job, result = await make("a 20 mm cube with a slot")
            assert result["status"] == "done" and result["size_mm"] == [20, 20, 20], result
            assert result["path"].startswith("\\\\10.129.1.167\\Hermes\\3D-Prints\\") and "WARNING" in result["warning"]
            assert (OUT / result["file"]).is_file()
            _, image = await call("cad_preview", job_id=job)
            assert image.type == "image" and len(image.data) > 1000

            Fake.coder, Fake.verdict = [BROKEN], "PASS."
            _, result = await make("a hook")
            assert result["status"] == "failed" and result["error"].startswith("no viable part"), result
            place_socket()
            Fake.coder, Fake.verdict = [peg(9.6)], "PASS."
            _, text = await call("cad_kit_create", kit=json.loads(kit_prompt()[len(common.KIT_PREFIX):]))
            job = json.loads(text)["job_id"]
            result = json.loads((await call("cad_result", job_id=job, wait_seconds=120))[1])
            assert result["status"] == "done" and result["kit"] and result["fit"] == "passed", result
            assert result["path"].startswith("\\\\10.129.1.167\\Hermes\\3D-Prints\\job-kit_"), result
            for tool, args, reason in (("cad_create", {"description": "!cad "}, "description is empty"),
                                       ("cad_kit_create", {"kit": {"name": "x"}}, "non-empty \"parts\""),
                                       ("cad_result", {"job_id": "../x"}, "must be the id"),
                                       ("cad_result", {"job_id": "missing"}, "no such job")):
                failed, text = await call(tool, **args)
                assert failed and reason in text, (tool, args, text)

    asyncio.run(asyncio.wait_for(go(), 180))


# ---- kit mode -----------------------------------------------------------------------------------

def peg(side):
    """Built on z = 0, as every part must be; the kit places it on the pocket floor."""
    return f"```openscad\ntranslate([{(20 - side) / 2}, {(20 - side) / 2}, 0]) cube([{side}, {side}, 8]);\n```"


def run_kit(parts, joints, lift=5.0):
    for p in parts:
        p.setdefault("place", [{"translate": [0, 0, lift]}])
    kit_mod = load("hermes-generate-cad-kit.py")
    socket_stl = gen.render("difference() { cube([20, 20, 10]); translate([5, 5, 5]) cube([10, 10, 6]); }",
                            workdir())
    d = workdir()
    shutil_copy = __import__("shutil").copy
    shutil_copy(socket_stl, d / "socket.stl")
    spec = {"name": "test-kit", "parts": [{"id": "socket", "stl": "socket.stl"}] + parts, "joints": joints}
    (d / "kit.json").write_text(json.dumps(spec))
    out, ok, _ = kit_mod.run(d / "kit.json")
    return out, ok, json.loads((out / common.SUPPORT_SUBDIR / "kit-report.json").read_text())


SEATED = [{"a": "socket", "b": "peg", "push": [0, 0, -0.2], "why": "it sits on the pocket floor"}]


def polymath_asks():
    return [b["messages"][1]["content"] for b in Fake.asked if b["model"] != "observer"]


def kit_fits_and_stores():
    Fake.coder, Fake.asked = [peg(9.6)], []
    out, ok, report = run_kit([{"id": "peg", "recipe": "a 9.6 mm square peg", "size": [9.6, 9.6, 8]}], SEATED)
    assert ok and out.name.startswith("test-kit_") and not out.name.endswith("_misfit"), out
    assert sorted(p.name for p in out.glob("*.stl")) == ["peg.stl", "socket.stl"]
    assert {"assembly.scad", "kit-report.json", "peg.scad"} <= {p.name for p in (out / common.SUPPORT_SUBDIR).iterdir()}
    assert [r["check"] for r in report["checks"]] == ["sits on z = 0", "size", "no overlap", "joint"], report["checks"]
    assert len(polymath_asks()) == 1 and report["reviews"]["peg"]["outcome"] == "pass", report["reviews"]


def kit_misfit_sent_back_and_fixed():
    # Round 1's peg is too big for its pocket; round 2 gets the clash, in the peg's own coordinates,
    # with the previous file, and fixes it. The ready-made socket is never the one asked to change.
    Fake.coder, Fake.asked = [peg(10.4), peg(9.6)], []
    out, ok, report = run_kit([{"id": "peg", "recipe": "a square peg", "size": [9.6, 9.6, 8]}], SEATED)
    assert ok and len(report["rounds"]) == 2 and report["rounds"][1]["built"] == ["peg"], report["rounds"]
    ask = polymath_asks()[-1]
    assert "overlaps 'socket'" in ask and "came out 10.40 x 10.40 x 8.00 mm" in ask and "x is 0.80 mm too large" in ask, ask
    assert "cube([10.4, 10.4, 8])" in ask, ask


def kit_part_built_off_z0_is_moved():
    # Right size, wrong place: a peg centred in z clashes with its socket. The feedback names the
    # cause (z_min), so the fix is a move, not a reshaping.
    Fake.coder, Fake.asked = ["```openscad\ntranslate([5.2, 5.2, 1]) cube([9.6, 9.6, 8], center = true);\n```", peg(9.6)], []
    out, ok, report = run_kit([{"id": "peg", "recipe": "a square peg", "size": [9.6, 9.6, 8]}], SEATED)
    first = report["rounds"][0]["failed"]
    assert ok and any(f["check"] == "sits on z = 0" and f["z_min"] == -3.0 for f in first), first
    assert "Its lowest point is z = -3.00" in polymath_asks()[-1] and "Move it" in polymath_asks()[-1]


def kit_gap_located():
    # A peg built 1 mm too high never touches the floor; the report says how far off it is, and a
    # kit that still misfits after its rounds is stored, marked, with a non-zero exit.
    Fake.coder, Fake.asked = [peg(9.6)], []
    os.environ["KIT_ROUNDS"] = "2"
    try:
        out, ok, report = run_kit([{"id": "peg", "recipe": "a square peg"}], SEATED, lift=6.0)
    finally:
        os.environ.pop("KIT_ROUNDS")
    joint = report["checks"][-1]
    assert not ok and out.name.endswith("_misfit") and joint["gap_mm"] == 1.0, joint
    assert "first touches when moved about 1.0 mm" in polymath_asks()[-1]
    assert "direction [0.00, 0.00, -1.00]" in polymath_asks()[-1]


def kit_review_sends_back_but_never_fails():
    # Observer looks at a part only once it fits. A FAIL goes back to Polymath as one more problem;
    # one still standing after the last round marks the folder, never the kit's result.
    Fake.coder, Fake.asked, Fake.verdict = [peg(9.6)], [], "FAIL. The two lines of text overlap."
    os.environ["KIT_ROUNDS"] = "2"
    try:
        out, ok, report = run_kit([{"id": "peg", "recipe": "a square peg"}], SEATED)
    finally:
        os.environ.pop("KIT_ROUNDS")
        Fake.verdict = "PASS. A cube with one hole."
    asks = polymath_asks()
    assert ok and out.name.endswith("_review-fail") and len(asks) == 2, (out, len(asks))
    assert "The two lines of text overlap." in asks[1] and "cube([9.6, 9.6, 8])" in asks[1], asks[1]
    assert [len(r["reviews"]) for r in report["rounds"]] == [1, 1], report["rounds"]
    # A part that never fits is never shown to Observer.
    Fake.coder, Fake.asked = [peg(10.4)], []
    os.environ["KIT_ROUNDS"] = "1"
    try:
        out, ok, report = run_kit([{"id": "peg", "recipe": "a square peg"}], SEATED)
    finally:
        os.environ.pop("KIT_ROUNDS")
    assert not ok and out.name.endswith("_misfit") and not any(b["model"] == "observer" for b in Fake.asked)


def kit_prompt(peg_recipe="a square peg", socket="ref/socket.stl"):
    return common.KIT_PREFIX + json.dumps({
        "name": "job-kit", "parts": [{"id": "socket", "stl": socket},
                                     {"id": "peg", "recipe": peg_recipe, "size": [9.6, 9.6, 8],
                                      "place": [{"translate": [0, 0, 5]}]}],
        "joints": SEATED})


def place_socket():
    ref = OUT / "ref"
    ref.mkdir(parents=True, exist_ok=True)
    stl = gen.render("difference() { cube([20, 20, 10]); translate([5, 5, 5]) cube([10, 10, 6]); }", workdir())
    (ref / "socket.stl").write_bytes(stl.read_bytes())


def kit_job_safe_and_delivered():
    # A kit sent as a job may only use ready-made STLs inside the 3D-Prints share: anything else
    # would have HomeD13 copy a file of its choosing to NAS2.
    place_socket()
    for bad in ("../../../../etc/hostname", "/etc/hostname", "ref/../../outside.stl", "ref/socket.scad"):
        assert gen.main(["--prompt", kit_prompt(socket=bad)]) == 2, bad
    assert gen.main(["--prompt", common.KIT_PREFIX + "{not json"]) == 2
    assert gen.main(["--prompt", common.KIT_PREFIX + '{"name": "x", "parts": [{"id": "a", "recipe": 5}]}']) == 2
    # A kit that still misfits is delivered, marked, exit 0: a failed job would be rerun whole.
    Fake.coder = [peg(10.4)]
    os.environ["KIT_ROUNDS"] = "1"
    try:
        assert gen.main(["--prompt", kit_prompt()]) == 0
    finally:
        os.environ.pop("KIT_ROUNDS")
    folder = max(OUT.glob("job-kit_*"), key=lambda p: p.stat().st_mtime)
    assert folder.name.endswith("_misfit"), folder
    view = next(folder.glob(f"*{common.KIT_VIEW}*.stl"))
    assert view.with_suffix(".png").is_file()
    facts = common.describe_kit(str(view))
    assert facts["fit"] == "failed" and facts["path"].endswith("\\" + folder.name) and facts["warning"], facts


def kit_through_broker():
    # The same broker job type and worker as one part: the worker takes the assembled view as the
    # job's artifact and posts the assembly picture to FleetOps.
    place_socket()
    Fake.coder, Fake.events = [peg(9.6)], []
    proc = request_cli(kit_prompt())
    assert proc.returncode == 0, proc.stderr
    artifact = proc.stdout.split()[0]
    assert common.KIT_VIEW in artifact and "_misfit" not in artifact, artifact
    folder = next(OUT.glob(f"*/{Path(artifact).name}")).parent
    assert Path(artifact).name.startswith(folder.name), (artifact, folder)
    assert {"peg.stl", "socket.stl"} <= {p.name for p in folder.glob("*.stl")}, list(folder.iterdir())
    assert common.describe_kit(artifact)["path"].endswith("\\" + folder.name)
    assert common.describe_kit(artifact)["fit"] == "passed"
    assert any(e["msgtype"] == "m.image" for _, e in Fake.events), Fake.events


try:
    check("CAD requests are recognised; pictures, questions and organic shapes are not", requests_recognised)
    check("an invalid part is refused with an error the model can act on", bad_parts_explained)
    check("the sandbox has no secrets, no home, no network and a read-only system", sandbox_holds)
    check("a runaway render is stopped", runaway_stopped)
    check("every benchmark case is solvable, and scoring catches a wrong part", eval_cases_solvable)
    check("a broken first draft is fixed; the STL lands alone in the operator's folder", loop_fixes_and_stores)
    check("the review never blocks a part, and always shows in its name", review_is_advisory)
    check("each failure has its own exit code and leaves no STL", failures_are_honest)
    check("kit mode: parts that fit are stored together with their report", kit_fits_and_stores)
    check("kit mode: a misfitting part goes back with its clash and is fixed", kit_misfit_sent_back_and_fixed)
    check("kit mode: a joint that does not touch reports its gap; a misfit is marked", kit_gap_located)
    check("kit mode: a part built off z = 0 is told to move, not reshape", kit_part_built_off_z0_is_moved)
    check("kit mode: Observer's FAIL goes back once more and marks the folder, never fails the kit",
          kit_review_sends_back_but_never_fails)
    check("kit job: only STLs inside the share; a misfit is delivered, marked, not failed", kit_job_safe_and_delivered)
    start_pipeline()
    check("client -> broker -> worker -> NAS folder, with the preview in FleetOps", client_to_fleetops)
    check("kit job: through the real broker and worker, assembled view as the artifact", kit_through_broker)
    check("a plain 684-byte box is not rejected as too small", plain_box_survives)
    check("a failed job posts no picture and reports the real reason", failed_job_shows_nothing)
    check("the preview route refuses wrong states, types, checksums and ids", preview_route_guarded)
    check("Fleet Tools: a message becomes an ack, the STL's location and its preview", fleet_tools_creates_and_previews)
    check("Fleet Tools: a failure is reported as one", fleet_tools_failure)
    check("Fleet Tools: !cadkit with a kit file or curly-quoted JSON names the kit's folder", fleet_tools_kit)
    check("Fleet Tools: a lost preview does not lose the answer", lost_preview_still_answers)
    check("Fleet Tools: a slow part is not abandoned at 300 s", slow_part_not_abandoned)
    check("a NAS path is never sent through the styling model", paths_never_restyled)
    check("with CAD_ENABLED unset, routing, help and media behave as before", off_means_off)
    if importlib.util.find_spec("mcp"):
        check("OpenCode: create, wait, result, preview and errors over real MCP stdio", mcp_round_trip)
    else:
        print("SKIP: MCP checks (no `mcp` package here; run on Spark1 with /opt/hermes/venvs/rag/bin/python3)")
finally:
    for p in procs:
        p.terminate()
print(f"\n{passed} checks passed")
