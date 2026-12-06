#!/usr/bin/env python3
# Version: 1.0.0
#
# Reads the ComfyUI workflow graph that hermes-render-worker embeds in every rendered PNG's
# `prompt` tEXt chunk (see skills/render-request/SKILL.md) and prints the positive/negative
# prompts, seed, checkpoint and sampler settings. Read-only, local — no broker or network call,
# so it works against any PNG already pulled off the NAS archive or broker artifact path.
#
# Benchmark evaluation (CLAUDE.md): this is a local read-only utility with no model/role backend
# of its own — it doesn't touch any Firmament-dispatched role, so no FLEET_BENCHMARK_DESIGN.md
# scenario applies.

import argparse
import json
import sys
from pathlib import Path

from PIL import Image


def extract(path: Path) -> dict:
    img = Image.open(path)
    raw = img.info.get("prompt")
    if not raw:
        raise ValueError(f"no 'prompt' metadata chunk found in {path}")
    return json.loads(raw)


def summarize(graph: dict) -> dict:
    sampler = next((n for n in graph.values() if n.get("class_type") == "KSampler"), None)
    checkpoint = next((n for n in graph.values() if n.get("class_type") == "CheckpointLoaderSimple"), None)
    text_nodes = {k: v for k, v in graph.items() if v.get("class_type") == "CLIPTextEncode"}

    positive_id = sampler["inputs"]["positive"][0] if sampler else None
    negative_id = sampler["inputs"]["negative"][0] if sampler else None

    return {
        "checkpoint": checkpoint["inputs"]["ckpt_name"] if checkpoint else None,
        "seed": sampler["inputs"].get("seed") if sampler else None,
        "steps": sampler["inputs"].get("steps") if sampler else None,
        "cfg": sampler["inputs"].get("cfg") if sampler else None,
        "sampler_name": sampler["inputs"].get("sampler_name") if sampler else None,
        "positive": text_nodes.get(positive_id, {}).get("inputs", {}).get("text"),
        "negative": text_nodes.get(negative_id, {}).get("inputs", {}).get("text"),
    }


def main():
    ap = argparse.ArgumentParser(
        description="Print the embedded ComfyUI prompt/seed/checkpoint metadata from a fleet-rendered PNG."
    )
    ap.add_argument("image", type=Path, help="path to a PNG produced by hermes-render-request.sh")
    ap.add_argument("--raw", action="store_true", help="print the full raw workflow JSON instead of the summary")
    args = ap.parse_args()

    if not args.image.exists():
        print(f"error: {args.image} does not exist", file=sys.stderr)
        sys.exit(1)

    try:
        graph = extract(args.image)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.raw:
        print(json.dumps(graph, indent=2))
        return

    for key, value in summarize(graph).items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
