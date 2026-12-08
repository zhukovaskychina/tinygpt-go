#!/usr/bin/env bash
# Wait for Stage G, then probe generalization on the five carry families.
set -euo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
TOOLS=$ROOT/tools
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
P0=/root/autodl-tmp/p0-aligned-20261206/v1
MODEL=$ROOT/data/math-proof-stageG.json

while pgrep -f '[t]orch_train.py.*math-proof-stageG' >/dev/null; do
  sleep 30
done

probe() {
  local data=$1 category=$2
  /root/miniconda3/bin/python -u "$TOOLS/probe_proof_family.py" \
    --model "$MODEL" --data "$data" --category "$category" \
    --persona "$PERSONA" --tools "$TOOLS" --limit 100
}

echo "=== TRAIN (extra corpus) ==="
probe "$ROOT/data/extra/proof.train.jsonl" p0-math-geometry-large
probe "$ROOT/data/extra/proof.train.jsonl" p0-math-parallelogram-large
probe "$ROOT/data/extra/proof.train.jsonl" p0-math-word-book
probe "$ROOT/data/extra/proof.train.jsonl" p0-math-add-large-v3

echo "=== DEV ==="
probe "$P0/math.dev.jsonl" p0-math-geometry-large
probe "$P0/math.dev.jsonl" p0-math-parallelogram-large
probe "$P0/math.dev.jsonl" p0-math-mul-3x2
probe "$P0/math.dev.jsonl" p0-math-word-book
probe "$ROOT/data/add-large-dev.jsonl" p0-math-add-large

echo STAGE_G_PROBE_DONE
