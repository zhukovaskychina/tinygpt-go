#!/usr/bin/env bash
# Wait for Stage E, then probe proof-mode accuracy on the 4x4 chain.
set -euo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
TOOLS=$ROOT/tools
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
P0=/root/autodl-tmp/p0-aligned-20261206/v1
PROOF=$ROOT/data/proof.train.jsonl
MODEL=$ROOT/data/math-proof-stageE.json

while pgrep -f '[t]orch_train.py.*math-proof-stageE' >/dev/null; do
  sleep 30
done

probe() {
  local data=$1 category=$2
  /root/miniconda3/bin/python -u "$TOOLS/probe_proof_family.py" \
    --model "$MODEL" --data "$data" --category "$category" \
    --persona "$PERSONA" --tools "$TOOLS" --limit 100
}

echo "=== TRAIN ==="
probe "$PROOF" p0-math-geometry-large
probe "$PROOF" p0-math-parallelogram-large
probe "$PROOF" p0-math-mul-3x2
probe "$PROOF" p0-math-word-book
probe "$ROOT/data/add-large-train.jsonl" p0-math-add-large

echo "=== DEV ==="
probe "$P0/math.dev.jsonl" p0-math-geometry-large
probe "$P0/math.dev.jsonl" p0-math-parallelogram-large
probe "$P0/math.dev.jsonl" p0-math-mul-3x2
probe "$P0/math.dev.jsonl" p0-math-word-book
probe "$ROOT/data/add-large-dev.jsonl" p0-math-add-large

echo STAGE_E_PROBE_DONE
