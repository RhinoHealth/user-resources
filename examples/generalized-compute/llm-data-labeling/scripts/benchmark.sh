#!/usr/bin/env bash
# Runs run.py + evaluate.py for one configuration and stores everything under results/<name>/.
#
#   scripts/benchmark.sh <name> <model_dir> [extra run.py args...]
#
# Example:
#   scripts/benchmark.sh qwen3-8b-awq models/Qwen3-8B-AWQ --max-num-seqs 64
set -euo pipefail
cd "$(dirname "$0")/.."

name="$1"; model="$2"; shift 2
out="results/$name"
mkdir -p "$out"

PY="${PYTHON:-.venv/bin/python}"
"$PY" run.py --input data/notes.csv --output "$out/labels.csv" --model "$model" \
             --metrics-out "$out/metrics.json" "$@" 2>&1 | tee "$out/run.log"
"$PY" evaluate.py --pred "$out/labels.csv" --truth data/ground_truth.csv --json-out "$out/eval.json"

# Make sure the GPU is released before the next configuration starts.
for _ in $(seq 30); do
  used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
  [ "$used" -lt 1000 ] && break
  sleep 2
done
