# hermes-cad — recreate checklist

**Version:** 1.0.1

Printable CAD parts from a description (`HermesAgentV7/IMPLEMENTATION_PLAN.md` §3d is the design; this
is the recipe). A `cad` broker job runs on HomeD13: `polymath` writes OpenSCAD, OpenSCAD renders it in a
sandbox, `hermes-mesh-verify.py` checks the STL, `observer` reviews a preview. CPU only.

**Status: built and tested off-fleet, not deployed.** The chat side is off until `CAD_ENABLED=1` (§4)
and the worker does not exist until §3, so merging this enables nothing by itself.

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
bwrap --unshare-all --ro-bind / / true && echo sandbox ok
```

If that last line fails, stop: unprivileged user namespaces are off, and the worker has no unsandboxed
fallback by design.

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

To turn chat off again, remove the flag from the same three.

## 5. OpenCode (PMWin11, PMWin11-2, HomeNUC)

`tools/hermes-cad-mcp.py` is an MCP server spawned over SSH on Spark1, like `hermes-rag-mcp.py`: no
service, no port, and the broker token never leaves the fleet. Three tools: `cad_create` (starts a
part, returns a job id), `cad_result` (waits for it), `cad_preview` (the image, for vision models).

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

- **A changed part is redesigned from its description, not edited.** "Make it 5 mm wider" works, but
  details nobody specified may move. For a precise edit, change the `.scad` in `Source`.
- **`polymath` calls over 8 s run twice.** `dispatcher.py` gives `polymath` an 8 s first try, then one
  120 s retry, so nearly every CAD call abandons its first try. Each also counts one failure toward
  the rank0 alert until the retry succeeds. That is existing behaviour for every long `polymath` call;
  it is not changed here.
- **The media agent handles one request at a time.** An image request made in chat during a chat CAD
  job waits. OpenCode and command-line jobs go straight to the broker and do not block it.
- **Failures are retried by the broker** (three attempts), so a part that cannot be made can take
  several minutes to say so.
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
```

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial version, written with the code and before any deployment. |
| 1.0.1 | 2026-12-23 | Corrected every `coder` reference to `polymath` — stale from before `dispatcher.py`'s 2.0.0 rename (`CLAUDE.md` 1.66.0); `CAD_MODEL`'s own default in `hermes-generate-cad.py` had the identical staleness, fixed in the same pass. Found auditing the fleet's MCP servers for deprecated role names; this feature is still gated off and undeployed, so there was no live impact. |
