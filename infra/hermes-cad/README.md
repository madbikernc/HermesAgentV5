# hermes-cad — recreate checklist

**Version:** 1.4.0

Printable CAD parts from a description (`HermesAgentV7/IMPLEMENTATION_PLAN.md` §3d is the design; this
is the recipe). A `cad` broker job runs on HomeD13: `polymath` writes OpenSCAD, OpenSCAD renders it in a
sandbox, `hermes-mesh-verify.py` checks the STL, `observer` reviews a preview. CPU only.

**Status: live on HomeD13 since 2026-12-22** (`HermesAgentV7/MACHINIST_RUNBOOK.md`), chat enabled with
`CAD_ENABLED=1` (§4).

## 0. Where things land

| What | Where |
|---|---|
| **STL files** | `\\10.129.1.167\Hermes\3D-Prints` |
| `.scad`, preview, report | `\\10.129.1.167\Hermes\3D-Prints\Source` |
| Preview image | FleetOps always; also the room that asked, when a room asked |

`3D-Prints` is a new top-level folder in NAS2's `Hermes` share, beside `Images`, `PodCasts` and
`RAGDocs`. The worker creates it. Names look like `fan-duct_80x40x25mm_20261222-190501.stl`, with
`_review-fail` or `_unreviewed` added when the preview did not get a clean pass.

## 1. HomeD13 — packages

```bash
sudo apt install openscad bubblewrap xvfb xauth python3-numpy
sudo apt install fonts-liberation fonts-freefont-ttf fonts-noto-core
bwrap --unshare-all --ro-bind / / true && echo sandbox ok
```

The font packages give the generator the fonts its prompt names (`TEXT_FONTS` in
`hermes-generate-cad.py`), including Noto Music and FreeSerif for music symbols. The sandbox sees them
through its read-only `/usr` and `/etc/fonts`. A font name not installed is refused before rendering,
because OpenSCAD would otherwise substitute another font without a warning.

If that last line fails, stop: unprivileged user namespaces are off, and the worker has no unsandboxed
fallback by design.

The worker does not use Debian's `openscad` (2021.01, the last stable release). Its CGAL backend failed a
real job outright ("The given mesh is not closed! Unable to convert to CGAL_Nef_Polyhedron") and is slow
on heavy boolean work. The worker uses a pinned development snapshot with the Manifold backend under
`/opt/hermes-cad`, bound read-only into the sandbox. The apt package stays installed only because it
pulls in the system libraries the snapshot links against.

```bash
mkdir -p ~/cad-staging && cd ~/cad-staging
f=OpenSCAD-2026.10.11-x86_64.AppImage
curl -sSfLO https://files.openscad.org/snapshots/$f
sha256sum $f    # must be 35b7248e033563cbb6dc0dbe562ef37deeca13bc98de27f64ec9126f13ecad0c (published: $f.sha256)
chmod +x $f && ./$f --appimage-extract >/dev/null    # no FUSE needed
sudo mkdir -p /opt/hermes-cad
sudo cp -a squashfs-root /opt/hermes-cad/openscad-2026.10.11
sudo chown -R root:root /opt/hermes-cad && sudo chmod -R a+rX,go-w /opt/hermes-cad
/opt/hermes-cad/openscad-2026.10.11/usr/bin/openscad --version    # 2026.10.11
```

To move to another snapshot, change the path here and `CAD_OPENSCAD`'s default in
`hermes-generate-cad.py`, then run §8 and the eval: error wording changes between versions, and the
fix loop passes it straight to the model.

## 2. HomeD13 — the NAS2 mount

HomeD13 already mounts `Hermes/Images` (at `/mnt/nas2-hermes-images`), so NAS2 already accepts its
address on this share. It needs the share's root, at the path the Sparks use. In `/etc/fstab`:

```
10.129.1.167:/volume1/Hermes /mnt/nas2Hermes nfs soft,timeo=50,retrans=3,noauto,x-systemd.automount,x-systemd.idle-timeout=300 0 0
```

```bash
sudo mkdir -p /mnt/nas2Hermes && sudo systemctl daemon-reload && sudo systemctl restart remote-fs.target
mkdir -p /mnt/nas2Hermes/3D-Prints && touch /mnt/nas2Hermes/3D-Prints/.t && rm /mnt/nas2Hermes/3D-Prints/.t
```

Compare that line with Spark1's own before using it: it follows the option set this repo documents
for the other NAS2 mounts, not a copy of the live entry.

The worker refuses to run a job when that path is not a live mount, so a dropped NFS mount fails the
job instead of quietly filling the local disk.

## 3. Broker, then worker

Broker first (Spark1): `hermes-broker.py` 1.5.0 adds the preview route, and the unit adds `cad` to
`BROKER_QUIET_TYPES`.

```bash
sudo cp ~/HermesAgentV5/infra/hermes-broker/hermes-broker.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl restart hermes-broker
```

Then HomeD13. No new port and no firewall change: the worker only makes outbound calls, to the broker
and to Spark0's dispatcher (`8080`, already allowed from HomeD13).

```bash
python3 ~/HermesAgentV5/infra/hermes-cad/tests/test_cad.py      # expect every check to pass
sudo cp ~/HermesAgentV5/infra/hermes-cad/hermes-cad-worker.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now hermes-cad-worker
```

Prove the pipeline before turning chat on, from a Spark:

```bash
~/HermesAgentV5/tools/hermes-render-request.sh --type cad \
  --prompt "L bracket, 40 x 30 x 30 mm, 4 mm thick, two 4.5 mm holes in each leg"
```

Expect a path and a sha256, the STL in `3D-Prints`, and a preview in FleetOps. **Open that STL in the
slicer and measure it.** The checker shares this fleet's assumptions; Bambu Studio does not.

## 4. Fleet Tools room

Set the flag for all three services. One without the others half-works.

| Service | Node | What the flag does |
|---|---|---|
| `hermes-dispatch` | Spark0 | Sends CAD requests to `media` instead of the classifier |
| `hermes-media` | Spark2 | Submits `cad` jobs and reports the result |
| `hermes-presenter` | Spark1 | Posts the preview in the asking room; adds the `/help` entry |

```bash
sudo systemctl edit <service>      # [Service]
                                   # Environment="CAD_ENABLED=1"
sudo systemctl restart <service>
```

On Spark0 the unit file is `hermes-dispatch-spark0.service`; use the name it is installed under.

Then, in **Fleet Tools**: `!cad a 20 mm cube with a 5 mm hole through it`. Expect the "routing" ack,
then the STL's location, then its preview, all in that room.

**Kits in chat:** `!cadkit kits/lamp.json` runs kit mode (§9) on a kit file already in the 3D-Prints
share, named relative to it; `!cadkit {...}` takes the kit's JSON instead, with a phone's curly quotes
straightened. The message is sent as typed, never through `hermes-media`'s history rewrite. The reply
names the kit's folder and whether every fit check passed, and the assembly picture follows. A kit
file is the easier way from a phone: write it with OpenCode (or any editor) into the share first.

To turn chat off again, remove the flag from the same three.

## 5. OpenCode (PMWin11, PMWin11-2, HomeNUC)

`tools/hermes-cad-mcp.py` is an MCP server spawned over SSH on Spark1, like `hermes-rag-mcp.py`: no
service, no port, and the broker token never leaves the fleet. Four tools: `cad_create` (starts a
part, returns a job id), `cad_kit_create` (starts a kit, §9), `cad_result` (waits for either),
`cad_preview` (the image, for vision models). A new tool needs no client change: OpenCode starts the
server fresh for each session and lists whatever tools it has.

It uses the venv the other two MCP servers use. On **each** machine, first:

```bash
ssh -T -o BatchMode=yes dgx-spark true && echo ok
```

PMWin11 has that alias. PMWin11-2 has reached Spark1 by SSH before, but which alias it uses is not
recorded here, and nothing here shows that HomeNUC can reach Spark1 at all. A machine that fails needs
its own key authorised on Spark1 and a `Host dgx-spark` entry.

Then add this under `mcp.servers` in `~/.config/opencode/opencode.json` and restart OpenCode:

```json
"hermes-cad": {
  "type": "local",
  "command": ["ssh", "-T", "-o", "BatchMode=yes", "dgx-spark",
              "/opt/hermes/venvs/rag/bin/python3", "/home/pmoney/HermesAgentV5/tools/hermes-cad-mcp.py"]
}
```

The `OpenCodeSync` repo carries the same entry, but its Linux pull skips an `opencode.json` that
differs from the live one, so HomeNUC needs it added by hand. `CAD_ENABLED` is not involved.

## 6. What counts as a CAD request in chat

`tools/hermes_cad_common.py` decides, with no model call, for both the dispatcher and the media agent:

- `!cad <part>` or `cad: <part>`, always
- a 3D-print, STL or CAD-model request naming a functional part or a dimension
- "make/design/build ..." naming a functional part **and** a dimension

"A photo of a 3D printed bracket" stays an image, and "how do I print a bracket?" stays a question.
"A 3D-printable dragon" is not CAD either, and behaves as it did before.

## 7. Limits worth knowing

- **Errors are made actionable, not just reported.** An OpenSCAD error that names a line comes back with
  that line quoted, and a part in several pieces comes back with each loose piece's position and its
  gap to the main body. The model still has to make the fix: five tries per job, then the broker's
  three retries start again from nothing.
- **Isolated features need their own connectors.** A "grid of squares" or lettering that floats in an
  open frame is several pieces until something joins them. Say how they should be joined, or expect a
  fix attempt to choose.
- **A changed part is redesigned from its description, not edited.** "Make it 5 mm wider" works, but
  details nobody specified may move. For a precise edit, change the `.scad` in `Source`.
- **`polymath` calls over 8 s run twice.** `dispatcher.py` gives `polymath` an 8 s first try, then one
  120 s retry, so nearly every CAD call abandons its first try. Each also counts one failure toward
  the rank0 alert until the retry succeeds. That is existing behaviour for every long `polymath` call;
  it is not changed here.
- **The media agent handles one request at a time.** An image request made in chat during a chat CAD
  job waits. OpenCode and command-line jobs go straight to the broker and do not block it.
- **Failures are retried by the broker** (three attempts, each with up to five model tries), so a part
  that cannot be made can take half an hour or more to say so.
- **The review is advisory.** `observer`'s accuracy on CAD previews has not been measured.
- "Verified" means one closed solid. It says nothing about fit or strength.

## 8. Tests

```bash
python3 infra/hermes-cad/tests/test_cad.py
```

Runs real OpenSCAD in the real sandbox, and the real broker, worker, client and (where the `mcp`
package is installed) MCP server on loopback. `polymath`, `observer`, Matrix and hermes-memory are
faked, so model quality is **not** covered. That is `tools/hermes-cad-eval.py`, against the live backend:

```bash
python3 tools/hermes-cad-eval.py --endpoint http://10.129.1.15:8020
python3 tools/hermes-cad-eval.py --endpoint http://10.129.1.15:8020 --tier hard
```

`--generator <file>` scores another copy of `hermes-generate-cad.py` (e.g. the previous version, from
`git show`) on the same cases, for a like-for-like comparison.

## 9. Kit mode — parts that fit together

`tools/hermes-generate-cad-kit.py` designs several parts and checks that they fit. OpenCode reaches it
through `cad_kit_create` (§5), with the kit as a JSON object; Fleet Tools through `!cadkit` (§4); on
HomeD13 it also runs from the command line.

```bash
CAD_OUTPUT_DIR=/mnt/nas2Hermes/3D-Prints CAD_OUTPUT_MOUNT=/mnt/nas2Hermes \
  python3 ~/HermesAgentV5/tools/hermes-generate-cad-kit.py --kit my-kit.json
```

The kit file names the parts, where each copy sits in the assembled object, and the joints:

```json
{"name": "lamp-kit",
 "parts": [
  {"id": "base", "recipe": "A 60 mm square base, 10 mm tall, with a 20 by 20 mm socket 6 mm deep in the middle of the top.",
   "size": [60, 60, 10]},
  {"id": "post", "recipe": "A 19.6 by 19.6 mm square post, 80 mm tall, standing on z = 0.",
   "place": [{"translate": [20.2, 20.2, 4]}]},
  {"id": "shade", "stl": "shade.stl", "place": [{"translate": [0, 0, 84], "rotate": [0, 0, 45]}]}],
 "joints": [
  {"a": "base", "b": "post", "push": [0, 0, -0.2], "why": "it bottoms out in the socket"}]}
```

- **A part** is a `recipe`, which Polymath designs like any single part, or a ready-made `stl` (a path
  relative to the kit file), which is checked but never changed. `size` (optional) is its own
  bounding box, checked to 0.3 mm.
- **`place`** puts each copy into the assembly: `translate` after `rotate`, as OpenSCAD writes
  `translate(t) rotate(r)`, or a 4×4 `matrix`. One entry per copy; a joint names a copy as `id#2`.
- **Every recipe part must be built sitting on z = 0** (the generator's own rule), since `place` moves
  it from there. A part built off it is told to move, not reshape: a post written as
  `cube(..., center = true)` came out z −15..15, clashed, and was notched instead of moved.
- **Every two copies that come near each other must not overlap.** **Each joint must touch:** copy `b`,
  moved by `push`, must then overlap copy `a`, while unmoved it does not. Use a small push (0.2 mm)
  towards the surface it should rest on.
- **A failure goes back to the part at fault,** with the problem in that part's own coordinates (where
  it clashes; which way it must move and how far it is off; which axis is too large and by how much) and
  its previous file, so the fix can be an edit. The part at fault is the joint's `fix` if given, else
  the one that is a recipe, else the later one in `parts`: list the reference parts first. Up to
  `KIT_ROUNDS` (3) rounds.
- **Observer looks at each recipe part once it fits** (the same four-view preview and request as a single
  part), because the fit checks can't see inside a part: a redesigned plaque with its two lines of text
  stacked on each other passed every one of them. A FAIL goes back to Polymath like any other problem
  while rounds remain. It stays advisory: one still standing after the last round adds `_review-fail`
  to the folder name but never fails the kit. `_unreviewed` means a part got no verdict. `CAD_REVIEW=0`
  skips it.
- **Output:** a folder in `3D-Prints`, `<name>_<time>/` (`_misfit` added if a check still fails), with one
  STL per part and `Source/` holding each part's `.scad`, `assembly.scad` (every copy placed, for
  viewing), `assembly.png` and `kit-report.json`. Exit 0 when every check passed, 5 when not.

**From OpenCode,** `cad_kit_create` (and from Fleet Tools, `!cadkit`, §4) sends the kit as an ordinary `cad` job whose prompt starts `KIT `,
so the broker and worker are unchanged; `hermes-generate-cad.py` hands it to kit mode. Differences from
the command line:
- A ready-made `stl` must be inside the 3D-Prints share, given relative to it (for example a part from
  an earlier kit, `old-kit_20261224-1200/clef.stl`). Any other path is refused, since otherwise a request
  could have HomeD13 copy a file of its choosing to NAS2. A kit is also bounded: 20 parts, 60 copies,
  100 joints, 8000 characters per recipe.
- The job's artifact is the assembled view, `<folder>-assembled-view-do-not-print_<size>mm.stl` inside
  the kit's folder, with the assembly picture as the job's preview in FleetOps. `cad_result` returns the
  folder, `fit` and `review`.
- A kit that still misfits is a finished job, marked `_misfit`, not a failed one: the broker reruns a
  failed job from scratch.
- `KIT_SECONDS` (1000) stops new rounds and reviews in time to finish inside the worker's 1500 s
  `JOB_TIMEOUT`, which would otherwise kill the job and have it rerun. A large kit can run out of rounds
  for that reason; the command line has the same budget unless `KIT_SECONDS` is raised.

The recipes still need the mating sizes worked out: kit mode checks a fit and sends back what is
wrong, it does not design how parts join. Give each part exact shapes and positions (corner
coordinates, not angles in words).

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial version, written with the code and before any deployment. |
| 1.0.1 | 2026-12-23 | Corrected every `coder` reference to `polymath` — stale from before `dispatcher.py`'s 2.0.0 rename (`CLAUDE.md` 1.66.0); `CAD_MODEL`'s own default in `hermes-generate-cad.py` had the identical staleness, fixed in the same pass. Found auditing the fleet's MCP servers for deprecated role names; this feature is still gated off and undeployed, so there was no live impact. |
| 1.1.0 | 2026-12-24 | Complex parts (`hermes-generate-cad.py` 1.1.0): OpenSCAD 2026.10.11 snapshot (Manifold) under `/opt/hermes-cad`, install steps in §1; errors now quote the lines they name and locate loose pieces (§7); 5 attempts per job; eval `--tier`/`--generator` in §8; font packages in §1, named in the prompt (Noto Music for music symbols), an uninstalled font refused. Also corrected the status line, still "not deployed" though the path has been live since 2026-12-22. |
| 1.2.0 | 2026-12-24 | §9 kit mode (`tools/hermes-generate-cad-kit.py` 1.0.0): the kit file, the checks, who is sent back to fix a misfit, the advisory Observer review of each part that fits, and the output folder. Direct operator requests. |
| 1.3.0 | 2026-12-24 | Kit mode reachable from OpenCode: `cad_kit_create` in §5 and §9 (the `KIT ` job prompt, STLs only from inside the share, the assembled view as the artifact, a misfit delivered not failed, `KIT_SECONDS`); recipe parts checked for sitting on z = 0. Direct operator request. |
| 1.4.0 | 2026-12-24 | Kits in Fleet Tools chat: `!cadkit` with a kit file in the share or the kit's JSON (§4, §9). Direct operator request. |
