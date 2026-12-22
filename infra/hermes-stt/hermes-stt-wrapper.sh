#!/usr/bin/env bash
# HERMES_LOCAL_STT_COMMAND target for the Hermes gateway process (runs on Spark1, calls
# Transcribe's whisper.cpp server on Spark0 over the LAN) -- keeps STT load off whichever Spark
# node is running TensorFold TP2, per HermesAgentV7/IMPLEMENTATION_PLAN.md S2.1's Bee-clone note
# ("this also removes the original design's implicit assumption of stealing cycles from whichever
# Spark node is running TP2 -- Bee's STT/summarization load now has a dedicated home instead").
#
# Invoked by speech/transcription/local.py's `_transcribe_local_command()` as:
#   <this script> {input_path} {output_dir} {language}
# via shlex.split() on the rendered HERMES_LOCAL_STT_COMMAND template -- all three placeholders
# are already shell-quoted by the caller. Contract: must write a `.txt` file into `{output_dir}`
# (that function globs `*.txt` and reads the first match back) -- stdout is not read on this path.
set -euo pipefail
input_path="$1"
output_dir="$2"
language="${3:-en}"

curl -sf --max-time 60 http://10.129.1.14:8096/inference \
  -F file="@${input_path}" \
  -F language="${language}" \
  -F response_format=text \
  -o "${output_dir}/transcript.txt"
