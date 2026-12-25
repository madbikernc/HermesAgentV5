#!/usr/bin/env python3
# Version: 1.7.0
#
# 1.7.0 (2026-12-24) — `!cadkit` (hermes-generate-cad-kit.py): a kit of parts that fit together, sent
#   as typed (never through the history rewrite, which would mangle JSON or a file name), and a
#   reply that names the kit's folder and whether every fit check passed. Behind CAD_ENABLED.
# 1.6.1 (2026-12-22) — Direct operator request ("Make the role names honest to current state. Stop
# masking old names on top of new capabilities."): evaluate_image()'s own docstring still cited
# "hermes-dispatch.py calling `super`/`coder` directly already established" as design precedent --
# both retired role names, since consolidated/renamed away. Corrected to the name that file actually
# hardcodes (`dispatch`); no behavior changed, comment only.
#
# 1.6.0 (2026-12-22, HermesAgentV7 §3d) — the `cad` route. A request for a dimensioned, printable
# part (hermes_cad_common.is_cad_request(), or an explicit `!cad ...`) becomes a `cad` broker job,
# which HomeD13 designs in OpenSCAD; no image is rendered. The reply names the STL on NAS2, and a
# pointer in hermes-memory lets hermes-presenter post the preview image in the room that asked.
# OFF by default (CAD_ENABLED=0), and while off nothing about any request changes.
#
# 1.5.0 (2026-12-22) — Found while finishing Observer (IMPLEMENTATION_PLAN.md S4 item 13): this
# agent's own evaluate_image() had been silently broken since Conductor's relocation to Spark0
# (dispatcher.py 1.2.0, 2026-12-21). ROUTER_URL's default (127.0.0.1:8080) assumed co-residency
# with the old spark-2 `omni` backend, per this file's own 1.1.0-era comment -- true once, false
# the moment the router/dispatcher moved off that node. Every evaluation call since then hit a
# real connection refusal on spark-2 (confirmed live: nothing listens on 127.0.0.1:8080 there),
# caught by this function's own deliberate fail-open exception handler -- quiet, not loud, so the
# generate->evaluate->regenerate loop had been silently skipping evaluation and shipping every
# image unevaluated for about a day, not a crash anyone would have noticed. Fixed: ROUTER_URL now
# defaults to Spark0's real LAN address (http://10.129.1.14:8080), and evaluate_image()'s request
# body uses model: "observer" (the real vision-capable checkpoint's new, correctly-named role),
# not model: "omni" (which is now a different thing entirely -- dispatcher.py's own legacy
# text-only GLM alias; sending it there would have gotten a GLM-5.3-Flash text answer, not a
# vision judgement, and likely garbage PASS/FAIL parsing). New ufw rule on Spark0 allows
# 10.129.1.17 (spark-2, where this agent actually runs) on port 8080 -- it wasn't there before,
# since this cross-node call never used to need to leave spark-2 at all. See
# infra/hermes-observer/README.md §5 for the full account.
#
# 1.4.0 (2026-12-06) — Direct operator request: removed HermesGuard integration fleet-wide.
# screen()/log_guard_verdict() and the GUARD_URL/GUARD_TOKEN config are gone; process_media_request()
# no longer screens the prompt text before submitting a broker job. See
# infra/hermes-guard-archive-12-2026/ for where the removed code landed. The image/video byte
# screening hermes-render-worker.py does upstream, inside the broker's own render path, is a
# separate stage and is unaffected.
#
# 1.3.0 (2026-09-27, HermesAgentV5 S19d, pre-node) — the `mesh` route, extending this agent's own
# `media` topic rather than inventing a `fabricate` one (S19d). A request that explicitly asks for
# something printable (MESH_REQUEST_RE: STL, 3D print, printable, 3D model/mesh/object) renders a
# reference image steered toward image-to-3D, runs it through the same evaluate/regenerate loop as
# any render, then submits a `mesh` broker job naming that render as `source_job` and reports the
# STL's name, which carries its size. The structural checks in hermes-mesh-repair.py are the mesh's
# quality gate; the vision evaluator only ever judges the reference image (S19d: a rendered preview
# says nothing about watertightness). OFF by default (MESH_ENABLED=0) until Anvil exists — with no
# mesh worker, a mesh job would queue forever — and while off, nothing about image requests changes.
# `mesh` is a quiet broker type, so the STL is not posted to FleetOps; the completion message points
# at its NAS2 copy (Private/Hermes/Meshes), which Anvil's worker writes and verifies.
#
# 1.2.0 (2026-08-30) — conversation continuity's one genuinely different shape among the
# specialists that got it: this agent never called a model before submitting a prompt to the
# broker at all, so there was no existing call to prepend history to. New synthesize_prompt()
# rewrites the current request into a complete standalone prompt using recent conversation
# history, only when history exists (MAX_REGENERATE_ATTEMPTS's sibling constant,
# ANSWER_HISTORY_TURNS, default 20) -- one extra `dispatch` call, added right after screening,
# before the broker submit. Zero behavior change for the common single-shot case (no history ->
# prompt used exactly as received, same as 1.1.0 and before).
#
# 1.1.0 (2026-08-30) — target §9.2's generate->evaluate->regenerate loop, the co-resident half
# ("Can loop with the co-resident vision evaluator: generate -> evaluate -> regenerate"),
# deliberately not built at S10 (IMPLEMENTATION_PLAN.md: "no consumer for that loop exists yet").
# Synchronous and direct, same reasoning hermes-dispatch.py already established for calling
# `super`/`coder` without a Buzz round-trip -- not a separate Buzz `vision` topic/agent, which
# would be structurally the wrong shape for a co-resident loop and would need its own results-
# watcher this agent doesn't have. Confirmed live before writing any of this: `omni` genuinely
# sees and accurately describes a real generated image via the router's OpenAI-compatible proxy
# (model: "omni", standard image_url data-URI content block, ~3s). The one real gap was moving
# the artifact bytes at all -- this agent runs on Forge (spark-2), the broker's ARTIFACT_DIR is a
# LUKS-mounted path on Watch (spark), and no route existed to serve those bytes remotely;
# hermes-broker.py 1.3.0 added GET /jobs/{id}/artifact for exactly this. Regeneration is bounded
# to MAX_REGENERATE_ATTEMPTS (default 1) -- never an unbounded loop. Evaluation is fail-open:
# any exception evaluating just delivers the image unevaluated (same posture every other
# best-effort step in this fleet takes); a *regenerated* job dying is different and does fail the
# task, since there is then no image left to deliver at all. No new screening added for the image
# bytes themselves -- hermes-render-worker.py already does real magic-byte/size screening on
# every generated artifact before the broker ever sees it (target §8.1 step 1, satisfied
# upstream of this agent already).
#
# hermes-media — the media agent (HermesAgentV5/IMPLEMENTATION_PLAN.md S10; target architecture
# §9.2). Owns the Buzz `media` topic; bridges it to the execution plane that already exists and
# already works (`hermes-broker.py` + `hermes-render-worker.py` on HomeD13) rather than inventing
# a second job model — the plan's own explicit instruction for this stage.
#
# Runs on Forge (spark-2), per target §9.2: "A thin media agent on Node B owns the endpoint" —
# not the dispatcher (would turn the router into a workflow author and block it on slow external
# calls, target §9.2's own rejected alternative) and not the presenter (stays a stylist).
#
# Async contract (target §9.4), the actual point of this stage's own text: **ack the task
# immediately, post completion separately.** The Buzz claim is acked the moment a broker job is
# successfully submitted — not after the render finishes. A 78-second (or ~1400-second video)
# render held open as a live Buzz claim is indistinguishable from a dead agent to
# `hermes-buzz-lockup-check.sh`. Completion is polled from the broker in the same loop iteration
# pattern `hermes-dispatch.py` already uses for `results`, then reported forward via
# `hermes-memory` + Buzz's own `results` topic — the same closure mechanism S6 already built,
# not a second one.
#
# Screening: the actual image/video bytes are screened as early as physically possible — inside
# `hermes-render-worker.py` itself (S10, same stage), on HomeD13, before the broker or Matrix
# ever see the file. This agent no longer additionally screens the *prompt text* — HermesGuard
# (both layers) was removed fleet-wide, see changelog above.
#
# Still does not re-deliver the artifact itself for the human-facing copy: `hermes-broker.py`
# already delivers every successful render (original and, since 1.1.0, any regenerated attempt)
# to Matrix (FleetOps) directly, with its own real sha256 and a human actually seeing the pixels —
# rebuilding that path here would duplicate working infrastructure for no benefit (S10's own
# instruction: use the broker's existing shape). This agent does now fetch the bytes once, purely
# for the evaluation model call (1.1.0) — a private, in-process read, not a second delivery path.
# This agent's own completion report back through hermes-memory/Buzz is a plain text acknowledgment
# ("delivered to FleetOps" or the real failure reason) — `hermes-presenter.py` has no image
# support yet (S7's own explicit scope: builds the seam, not the voice), so a real, honest text
# status is what "escalate verbatim" means for this stage, not a placeholder.
#
# Config, all from the environment (injected by hermes-media-wrapper.sh):
#   BUZZ_URL/BUZZ_TOKEN, MEMORY_URL/MEMORY_TOKEN — required, same as hermes-dispatch.py
#   BROKER_URL      default http://<SPARK_LAN_IP>:8100 (broker always lives on spark)
#   BROKER_TOKEN    required
#   POLL_SECONDS    default 5
#   JOB_POLL_SECONDS default 15 — how often an in-flight broker job's status is checked
#   CLAIMANT        default "hermes-media"
#   ROUTER_URL      default http://10.129.1.14:8080 — Conductor's own dispatcher, Spark0. Was
#                    127.0.0.1:8080 (this agent and the old `omni` backend were co-resident on
#                    Forge/spark-2) until 1.5.0 -- Observer (the real vision-capable checkpoint
#                    `omni` renamed to on relocating to Spark0) is a cross-node call now, same as
#                    every other router-proxied call this fleet makes
#   EVAL_ENABLED    default "1" — set "0" to skip evaluation entirely (revert to 1.0.0 behavior)
#   EVAL_TIMEOUT_SECONDS default 60 — confirmed live a real evaluation takes ~3s; generous margin
#   MAX_REGENERATE_ATTEMPTS default 1 — bounded, never loop more than one regeneration
#   MESH_ENABLED    default "0" — S19: set "1" only once Anvil's mesh worker is live
#   CAD_ENABLED     default "0" — set "1" only once HomeD13's cad worker is live; hermes-dispatch and
#                    hermes-presenter read the same variable (infra/hermes-cad/README.md)

import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_cad_common  # noqa: E402
import hermes_conversation_common  # noqa: E402

SPARK_IP = os.environ.get("SPARK_LAN_IP", "10.129.1.15")
BUZZ_URL = os.environ.get("BUZZ_URL", f"http://{SPARK_IP}:8101").rstrip("/")
BUZZ_TOKEN = os.environ.get("BUZZ_TOKEN", "")
MEMORY_URL = os.environ.get("MEMORY_URL", f"http://{SPARK_IP}:8102").rstrip("/")
MEMORY_TOKEN = os.environ.get("MEMORY_TOKEN", "")
BROKER_URL = os.environ.get("BROKER_URL", f"http://{SPARK_IP}:8100").rstrip("/")
BROKER_TOKEN = os.environ.get("BROKER_TOKEN", "")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "5"))
JOB_POLL_SECONDS = int(os.environ.get("JOB_POLL_SECONDS", "15"))
CLAIMANT = os.environ.get("CLAIMANT", "hermes-media")
ROUTER_URL = os.environ.get("ROUTER_URL", "http://10.129.1.14:8080").rstrip("/")
EVAL_ENABLED = os.environ.get("EVAL_ENABLED", "1") == "1"
EVAL_TIMEOUT_SECONDS = int(os.environ.get("EVAL_TIMEOUT_SECONDS", "60"))
MAX_REGENERATE_ATTEMPTS = int(os.environ.get("MAX_REGENERATE_ATTEMPTS", "1"))
ANSWER_HISTORY_TURNS = int(os.environ.get("ANSWER_HISTORY_TURNS", "20"))
# S19: off until Anvil exists. With no mesh worker, a mesh job would sit queued forever and this
# agent would wait on it forever; off, a mesh-shaped request is simply rendered as an image.
MESH_ENABLED = os.environ.get("MESH_ENABLED", "0") == "1"
CAD_ENABLED = os.environ.get("CAD_ENABLED", "0") == "1"  # off until its worker exists, same reason
# Deterministic, not a model call: an explicit ask for something printable. "3D" alone is not
# enough ("a 3D-style render" is an image request), nor is "mesh" (a mesh laundry bag) or "3D
# printer" (a picture of the machine).
MESH_REQUEST_RE = re.compile(
    r"\bstls?\b|\b3-?d[\s-]*print(?!ers?\b)|\bprintable\b|\b3-?d\s+(?:model|mesh|object)s?\b",
    re.IGNORECASE)
# `mesh` is a quiet broker type (nothing posted to FleetOps); Anvil's worker stores every STL here.
MESH_ARCHIVE_LABEL = "Private/Hermes/Meshes"
# Same steering as hermes-render-request.sh --type mesh: image-to-3D wants one whole, isolated object.
MESH_RENDER_STYLE = ("single object, whole object fully in frame, centered, three-quarter view, "
                     "plain white background, soft even lighting, no shadows")

SYNTHESIZE_PROMPT_SYSTEM = (
    "You rewrite an image/video generation request into one complete, standalone prompt, using "
    "recent conversation history for context -- e.g. \"make it a different color\" after a prior "
    "request for \"a red bicycle\" becomes a complete prompt describing that bicycle in a "
    "different color. If the current request is already a complete, standalone prompt on its "
    "own, return it completely unchanged. Never invent details the history and the request don't "
    "actually imply. Reply with only the rewritten prompt -- no preamble, no commentary."
)

# Appended only with CAD on, so image requests get the exact prompt they always had while it is off.
SYNTHESIZE_CAD_NOTE = (
    " If the conversation is about a CAD part, an STL or something to 3D print, the rewritten "
    "request must say \"3D printable\" and restate every dimension given so far."
)

EVAL_SYSTEM_PROMPT = (
    "You judge whether a generated image matches its prompt and looks correct -- no obvious "
    "rendering artifacts, anatomy errors, or missing/garbled elements the prompt asked for. "
    "Answer with a single leading word, PASS or FAIL, followed by a short one-sentence reason. "
    "Be a real judge, not a rubber stamp -- a plausible-looking image that still doesn't match "
    "the prompt is a FAIL."
)


def log(msg):
    print(f"[hermes-media] {msg}", flush=True)


def _get(url, token=None, timeout=15):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _get_bytes(url, token=None, timeout=15):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        content_type = resp.headers.get("Content-Type", "application/octet-stream")
        return resp.read(), content_type


def _post(url, payload, token=None, timeout=15):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def claim_next(topic):
    try:
        return _post(f"{BUZZ_URL}/claims/next", {"topic": topic, "claimant": CLAIMANT}, BUZZ_TOKEN).get("claim")
    except Exception as exc:
        log(f"claim_next({topic!r}) failed: {exc}")
        return None


def ack_claim(claim_id):
    try:
        _post(f"{BUZZ_URL}/claims/{claim_id}/ack", {"claimant": CLAIMANT}, BUZZ_TOKEN)
    except Exception as exc:
        log(f"ack_claim({claim_id}) failed: {exc}")


def fetch_raw_text(task_id, memory_ref):
    turns = _get(f"{MEMORY_URL}/turns?task_id={task_id}&limit=50", MEMORY_TOKEN).get("turns", [])
    if not turns:
        return None
    if memory_ref:
        for t in turns:
            if str(t["id"]) == str(memory_ref) or memory_ref == f"turn:{t['id']}":
                return t["raw"]
    return turns[-1]["raw"]


def set_task_state(task_id, state, topic=None):
    try:
        payload = {"id": task_id, "agent": "media", "state": state}
        if topic:
            payload["topic"] = topic
        _post(f"{MEMORY_URL}/tasks", payload, MEMORY_TOKEN)
    except Exception as exc:
        log(f"set_task_state({task_id!r}, {state!r}) failed: {exc}")


def synthesize_prompt(prompt, history):
    """Conversation continuity's one genuinely different shape in this file: unlike the other
    specialists (which prepend history before an answer-generating model call they already had),
    this agent never called a model before submitting a prompt to the broker at all -- `prompt`
    went straight from fetch_raw_text() to submit_broker_job(), verbatim. A follow-up like "make
    it a different color" is meaningless as a standalone render prompt without the prior request,
    so when history exists, one extra `dispatch` call rewrites it into a complete prompt first.
    Only called when history is non-empty (see call site) -- the common single-shot case is
    completely unchanged, zero extra latency or cost."""
    body = {
        "model": "dispatch",
        "messages": (
            [{"role": "system", "content": SYNTHESIZE_PROMPT_SYSTEM
              + (SYNTHESIZE_CAD_NOTE if CAD_ENABLED else "")}]
            + hermes_conversation_common.as_messages(history)
            + [{"role": "user", "content": prompt}]
        ),
        "max_tokens": 400,
    }
    result = _post(f"{ROUTER_URL}/v1/chat/completions", body, timeout=30)
    rewritten = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    return rewritten or prompt


def submit_broker_job(prompt):
    return _post(f"{BROKER_URL}/jobs", {"type": "render", "payload": {"prompt": prompt}}, BROKER_TOKEN)


def is_mesh_request(text):
    return MESH_ENABLED and bool(MESH_REQUEST_RE.search(text))


def submit_mesh_job(prompt, source_job):
    """S19b: TRELLIS.2 is image-to-3D, so the mesh job names the finished render job whose image
    Anvil's worker fetches through the broker — no image bytes pass through this agent."""
    return _post(f"{BROKER_URL}/jobs", {"type": "mesh",
                                        "payload": {"prompt": prompt, "source_job": source_job}},
                 BROKER_TOKEN)


def submit_cad_job(prompt):
    return _post(f"{BROKER_URL}/jobs", {"type": "cad", "payload": {"prompt": prompt}}, BROKER_TOKEN)


def finish_cad(task_id, memory_ref, job_id, kit=False):
    """The cad worker's filename carries everything worth saying: <what>_<size>mm_<time>, plus
    _review-fail or _unreviewed when the preview did not get a clean pass. A kit's names its folder
    (hermes_cad_common.describe_kit())."""
    status = wait_for_job(job_id)
    if status.get("state") == "dead":
        what = "No kit was made" if kit else "No STL was made"
        publish_result(task_id, memory_ref, False,
                       f"{what}: {hermes_cad_common.failure_reason(status.get('error'))[:600]}")
        log(f"cad job {job_id}: dead, task {task_id!r} closed with failure")
        return
    if kit:
        found = hermes_cad_common.describe_kit(status.get("artifact"))
        lines = ["Your kit is ready:", found["path"],
                 "Every fit check passed." if found["fit"] == "passed" else "",
                 "One STL per part there; print each as many times as it has copies. The "
                 "assembled-view STL is for looking at, not printing. Units are millimetres."]
        if found["warning"]:
            lines.append(found["warning"])
        lines.append(f"Each part's .scad, the assembly and the kit report are in the "
                     f"{hermes_cad_common.SUPPORT_SUBDIR} folder there.")
        lines = [ln for ln in lines if ln]
    else:
        part = hermes_cad_common.describe(os.path.basename(status.get("artifact") or ""))
        lines = ["Your STL is ready:", part["path"],
                 f"Size: {' x '.join(f'{v:g}' for v in part['size_mm'])} mm (X x Y x Z). Import it as "
                 "millimetres." if part["size_mm"] else "Units are millimetres."]
        if part["warning"]:
            lines.append(part["warning"])
        lines.append(f"The editable .scad and the build report are in the "
                     f"{hermes_cad_common.SUPPORT_SUBDIR} folder there.")
    try:
        # hermes-presenter attaches this job's preview to the reply, in the room that asked.
        # Recorded before publish_result(), which is what lets the reply go out.
        _post(f"{MEMORY_URL}/state", {"agent": "media", "key": f"preview:{task_id}",
                                      "value": {"job_id": job_id}}, MEMORY_TOKEN)
    except Exception as exc:
        log(f"cad job {job_id}: preview pointer not recorded: {exc}")
    publish_result(task_id, memory_ref, True, "\n".join(lines))
    log(f"cad job {job_id}: done, task {task_id!r} closed")


def finish_mesh(task_id, memory_ref, prompt, render_job_id):
    set_task_state(task_id, "meshing")
    try:
        mesh_job = submit_mesh_job(prompt, render_job_id)
    except Exception as exc:
        publish_result(task_id, memory_ref, False,
                       f"The reference image was delivered to FleetOps, but the 3D mesh job could "
                       f"not be submitted: {exc}")
        return
    log(f"task {task_id!r}: render {render_job_id} -> mesh job {mesh_job['id']}, polling")
    status = wait_for_job(mesh_job["id"])
    if status.get("state") == "dead":
        publish_result(task_id, memory_ref, False,
                       "The reference image was delivered to FleetOps, but no viable STL could be "
                       f"made from it: {status.get('error', '')[:300]}")
        log(f"mesh job {mesh_job['id']}: dead, task {task_id!r} closed with failure")
        return
    name = os.path.basename(status.get("artifact") or "")
    publish_result(task_id, memory_ref, True,
                   f"3D-printable STL generated and saved to NAS2 at {MESH_ARCHIVE_LABEL}/{name} "
                   f"(broker job {mesh_job['id']}) — watertight and verified, not sliced. STL "
                   "carries no units; the numbers in the filename are its size in the model's own "
                   "units, so check the scale in your slicer.")
    log(f"mesh job {mesh_job['id']}: done, task {task_id!r} closed")


def broker_job_status(job_id):
    return _get(f"{BROKER_URL}/jobs/{job_id}", BROKER_TOKEN)


def fetch_artifact_bytes(job_id):
    """This agent runs on Forge (spark-2); the broker's ARTIFACT_DIR is a LUKS-mounted path on
    Watch (spark). hermes-broker.py 1.3.0's GET /jobs/{id}/artifact is the only route that moves
    the actual bytes across that gap."""
    return _get_bytes(f"{BROKER_URL}/jobs/{job_id}/artifact", BROKER_TOKEN, timeout=30)


def evaluate_image(image_bytes, content_type, prompt):
    """Target §9.2's generate->evaluate->regenerate loop: a direct call to `observer` (the real
    vision-capable checkpoint formerly called `omni`, now on Spark0 -- see
    infra/hermes-observer/README.md) via the router, not a Buzz round-trip (this loop is
    synchronous by design, same reasoning hermes-dispatch.py calling `dispatch` directly
    already established). No longer co-resident as of 1.5.0 -- this is a real cross-node call to
    Spark0 now. Returns (passed: bool, reason: str). Confirmed live before trusting this again: a
    real image + this exact image_url data-URI shape gets a real, accurate description back from
    observer through the dispatcher."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    mime = content_type if content_type.startswith("image/") else "image/png"
    body = {
        "model": "observer",
        "messages": [
            {"role": "system", "content": EVAL_SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": f"Prompt: {prompt}"},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ]},
        ],
        "max_tokens": 150,
    }
    result = _post(f"{ROUTER_URL}/v1/chat/completions", body, timeout=EVAL_TIMEOUT_SECONDS)
    verdict = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    passed = verdict.upper().startswith("PASS")
    return passed, verdict


def publish_result(task_id, memory_ref, ok, message):
    """Reports completion the same way a real specialist eventually will: a `turns` row with the
    outcome, the task marked done, and a pointer published to Buzz's `results` topic so
    hermes-dispatch's own results-watcher (built in S6, unchanged since) closes the loop —
    exactly the same closure mechanism, not a second one."""
    turn = _post(f"{MEMORY_URL}/turns", {
        "task_id": task_id, "agent": "media", "role": "assistant",
        "raw": message, "presented": message,
    }, MEMORY_TOKEN)
    set_task_state(task_id, "done" if ok else "error")
    _post(f"{BUZZ_URL}/messages", {
        "from": "media", "topic": "results", "task_id": task_id,
        "memory_ref": f"turn:{turn['id']}",
    }, BUZZ_TOKEN)


def process_media_request():
    claim = claim_next("media")
    if not claim:
        return False

    claim_id = claim["id"]
    msg = claim["message"]
    task_id, memory_ref = msg.get("task_id"), msg.get("memory_ref")

    if not task_id:
        log(f"claim {claim_id}: message has no task_id — acking and dropping")
        ack_claim(claim_id)
        return True

    prompt = fetch_raw_text(task_id, memory_ref)
    if not prompt:
        log(f"claim {claim_id}: task {task_id!r} has no raw text — acking and dropping")
        ack_claim(claim_id)
        set_task_state(task_id, "error-no-content")
        return True

    asked = prompt
    # A kit is sent exactly as typed: the history rewrite below exists for prose follow-ups and
    # would mangle JSON or a file name.
    if CAD_ENABLED and hermes_cad_common.is_kit_request(prompt):
        kit = hermes_cad_common.kit_job_prompt(prompt)
        if not kit:
            publish_result(task_id, memory_ref, False, "A !cadkit message needs a kit: a .json kit file "
                           "in the 3D-Prints share (\"!cadkit kits/lamp.json\") or the kit's JSON.")
            ack_claim(claim_id)
            return True
        try:
            job = submit_cad_job(kit)
        except Exception as exc:
            log(f"claim {claim_id}: cad kit submit failed: {exc} — leaving unacked for retry")
            return True
        set_task_state(task_id, "designing", topic="media")
        ack_claim(claim_id)
        log(f"claim {claim_id}: task {task_id!r} -> cad kit job {job['id']}, acked, polling")
        finish_cad(task_id, memory_ref, job["id"], kit=True)
        return True

    conv_id = hermes_conversation_common.fetch_conv_id(MEMORY_URL, MEMORY_TOKEN, task_id, memory_ref)
    history = hermes_conversation_common.fetch_history(
        MEMORY_URL, MEMORY_TOKEN, conv_id, limit=ANSWER_HISTORY_TURNS) if conv_id else []
    if history:
        try:
            prompt = synthesize_prompt(prompt, history)
        except Exception as exc:
            log(f"claim {claim_id}: prompt synthesis failed, using request as-is: {exc}")

    # Both texts: rewriting a follow-up supplies what "make it 5 mm wider" leaves out, but may also
    # drop the `!cad` prefix a fresh request was explicitly made with.
    if CAD_ENABLED and (hermes_cad_common.is_cad_request(asked)
                        or hermes_cad_common.is_cad_request(prompt)):
        try:
            job = submit_cad_job(hermes_cad_common.strip_prefix(prompt))
        except Exception as exc:
            log(f"claim {claim_id}: cad submit failed: {exc} — leaving unacked for retry")
            return True
        # topic is repeated because hermes-memory's upsert clears it when omitted, and the
        # presenter's "routing this to ..." ack needs it.
        set_task_state(task_id, "designing", topic="media")
        ack_claim(claim_id)
        log(f"claim {claim_id}: task {task_id!r} -> cad job {job['id']}, acked, polling")
        finish_cad(task_id, memory_ref, job["id"])
        return True

    mesh = is_mesh_request(prompt)
    request = prompt
    if mesh:
        # The reference render is the image the mesh is built from — evaluated (and possibly
        # regenerated) below against this steered prompt, like any other render.
        prompt = f"{prompt}, {MESH_RENDER_STYLE}"
    try:
        job = submit_broker_job(prompt)
    except Exception as exc:
        log(f"claim {claim_id}: broker submit failed: {exc} — leaving unacked for retry")
        return True  # not acked — Buzz's own lease reclaims it, no state kept here

    job_id = job["id"]
    set_task_state(task_id, "rendering")
    ack_claim(claim_id)  # target §9.4: ack immediately once work is genuinely in flight
    log(f"claim {claim_id}: task {task_id!r} -> broker job {job_id}, acked, polling")

    # Deliberately not a separate persistent index of "jobs I'm waiting on": if this process
    # restarts mid-poll, the task simply sits in "rendering"/"evaluating" state until an operator
    # or a future stage adds a resync sweep. No claim is held open across the wait (already acked
    # above), so nothing looks like a dead agent.
    status = wait_for_job(job_id)
    if status.get("state") == "dead":
        publish_result(task_id, memory_ref, False,
                        f"Image generation failed after retries: {status.get('error', '')[:300]}")
        log(f"job {job_id}: dead, task {task_id!r} closed with failure")
        return True

    note = ""
    if EVAL_ENABLED:
        ok, note, status, job_id = evaluate_and_maybe_regenerate(task_id, prompt, job_id, status)
        if not ok:
            publish_result(task_id, memory_ref, False,
                            f"Image generation failed during regeneration: {status.get('error', '')[:300]}")
            log(f"job {job_id}: regenerated job died, task {task_id!r} closed with failure")
            return True

    if mesh:
        finish_mesh(task_id, memory_ref, request, job_id)
        return True
    publish_result(task_id, memory_ref, True, f"Image generated and delivered to FleetOps.{note}")
    log(f"job {job_id}: done, task {task_id!r} closed")
    return True


def wait_for_job(job_id):
    """Polls a broker job to a terminal state (done/dead), tolerating transient status-check
    failures forever — same infinite-retry shape the 1.0.0 poll loop already used, just factored
    out so both the initial render and an evaluation-triggered regeneration can share it."""
    while True:
        try:
            status = broker_job_status(job_id)
        except Exception as exc:
            log(f"job {job_id}: status check failed: {exc}, retrying")
            time.sleep(JOB_POLL_SECONDS)
            continue
        if status.get("state") in ("done", "dead"):
            return status
        time.sleep(JOB_POLL_SECONDS)


def evaluate_and_maybe_regenerate(task_id, prompt, job_id, status):
    """Target §9.2's loop: generate -> evaluate -> regenerate, bounded to
    MAX_REGENERATE_ATTEMPTS. Never fails the task over an evaluation *problem* — any exception
    here (artifact fetch, omni call, anything) just skips straight to delivering the
    already-generated image, unevaluated, same fail-open posture every other best-effort step in
    this fleet already takes. A *regenerated job dying* is different and does fail the task —
    there is no image left to deliver at all in that case. Returns
    (ok, note_for_completion_message, final_status, final_job_id)."""
    attempts = 0
    while True:
        try:
            image_bytes, content_type = fetch_artifact_bytes(job_id)
            passed, verdict = evaluate_image(image_bytes, content_type, prompt)
        except Exception as exc:
            log(f"job {job_id}: evaluation failed, delivering unevaluated: {exc}")
            return True, "", status, job_id

        log(f"job {job_id}: evaluation {'PASS' if passed else 'FAIL'} — {verdict}")
        if passed or attempts >= MAX_REGENERATE_ATTEMPTS:
            suffix = " (evaluated: pass)" if passed else " (evaluated: did not pass after regeneration)"
            return True, suffix, status, job_id

        attempts += 1
        set_task_state(task_id, "regenerating")
        log(f"job {job_id}: regenerating (attempt {attempts}/{MAX_REGENERATE_ATTEMPTS})")
        try:
            new_job = submit_broker_job(prompt)
        except Exception as exc:
            log(f"job {job_id}: regenerate submit failed, delivering original: {exc}")
            return True, " (evaluated: did not pass, regeneration failed)", status, job_id
        job_id = new_job["id"]
        set_task_state(task_id, "rendering")
        status = wait_for_job(job_id)
        if status.get("state") == "dead":
            return False, "", status, job_id


def main():
    if not BUZZ_TOKEN or not MEMORY_TOKEN or not BROKER_TOKEN:
        sys.exit("BUZZ_TOKEN, MEMORY_TOKEN, and BROKER_TOKEN are all required")
    log(f"watching Buzz topic 'media', polling every {POLL_SECONDS}s, "
        f"bridging to broker job type 'render' at {BROKER_URL}")
    while True:
        try:
            did_work = process_media_request()
        except Exception as exc:
            log(f"unhandled error this cycle, continuing: {exc}")
            did_work = False
        if not did_work:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
