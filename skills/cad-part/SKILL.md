---
name: cad-part
description: "Design a dimensioned, 3D-printable part (bracket, mount, enclosure, spacer, adapter...) in OpenSCAD and get back a verified STL, via the fleet's job broker. Use this when The Boss wants a functional part with real sizes."
version: 1.0.0
author: HermesAgentV5
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [OpenSCAD, CAD, STL, 3D-printing, job-broker, NAS]
prerequisites:
  commands: [curl, jq]
---

# CAD Part

**Version:** 1.0.0

> **Not live until `infra/hermes-cad/README.md` has been run.** Before then a `cad` job waits for a
> worker that does not exist and the command below times out. If asked for a part before then, say
> plainly that CAD parts are not available yet.

One broker job on HomeD13: `coder` writes an OpenSCAD file, OpenSCAD renders it, an independent
check confirms it is one watertight solid, and `observer` compares a preview with the request.

## How to use it

```bash
~/HermesAgentV5/tools/hermes-render-request.sh --type cad --prompt "<the part, with its dimensions>"
```

Pass a generous terminal timeout (`timeout=1500`). On success it prints the STL's path in the
broker's own storage, which you can't open, and its sha256. **Tell The Boss the filename and this
folder**, where the file really is:

```
\\10.129.1.167\Hermes\3D-Prints
```

The `.scad`, preview image and report are in `Source` there. The preview is also posted to FleetOps.

Nobody needs this command in the Fleet Tools room, where describing the part or starting with `!cad`
is enough, or in OpenCode, which has the `hermes-cad` MCP tools.

## Writing the prompt

- **Give every dimension you were given, with units.** Pass sizes on exactly; don't round or convert.
- Say what it attaches to and what fits through or into it ("M4 screws", "a 25 mm pipe").
- If The Boss left out a size that matters, ask. Otherwise a sensible value is chosen and recorded as
  an assumption in the report.
- One part per job.

**Wrong tool for** figures, animals, faces and other organic shapes. Those need image-to-3D
(`mesh-gen`), so say so instead of submitting one.

## Reading the result

- The filename carries the measured size in millimetres.
- `_review-fail` means `observer` thinks the part does not match the request. `_unreviewed` means the
  check did not run. Say so; never leave it out.
- **Verified means one closed, printable solid. It does not mean the part fits, or is strong enough.**
  Never claim either. Nothing is sliced.

## When it fails

Report the error verbatim and stop.

- **"no viable part after 3 attempts"** — the design never became one valid solid. A simpler or more
  specific description helps.
- **"call to ... failed"** — `coder` is unreachable.
- **"NAS2 ..."** — the STL could not be stored where The Boss can reach it.

## Rules

- **Never describe or claim an STL without a real filename and checksum from this command**
  (`LESSONS_LEARNED.md` §2).
- Don't write a `.scad` yourself and present it as a finished part, and don't run
  `tools/hermes-generate-cad.py` directly. It belongs to HomeD13's worker.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial version, written before the worker is installed and marked not-live accordingly. |
