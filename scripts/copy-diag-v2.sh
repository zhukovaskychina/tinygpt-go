#!/usr/bin/env bash
# Two cheap diagnostics before committing to a full copy-v2 run:
#  1. pure copy with lengths 4-8 trained and 9/10 as extrapolation;
#  2. registry copy: one tool, no distractors, no selection.
# Both start from M with no replay; six abilities are not evaluated here (this
# is a capability probe; the earlier pure-copy run already measured the damage).
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
LOG=/root/runs/copy-diag-v2.log
: > "$LOG"

head -n 2000 data/pure-copy-v2/train/pure-copy.train.jsonl > data/pure-copy-v2/train/sample.jsonl
head -n 2000 data/registry-copy-v1/train/registry-copy.train.jsonl > data/registry-copy-v1/train/sample.jsonl

echo "exp1 pure-copy len4-8 started=$(date -Iseconds)" >> "$LOG"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageM.json \
  --data data/pure-copy-v2/train/pure-copy.train.jsonl \
  --out data/diag-pure-copy-v2.json --persona "$PERSONA" \
  --steps 10000 --batch 8 --lr 5e-5 --seed 20261222 \
  --log-every 500 --save-every 5000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi >> "$LOG" 2>&1 \
  || echo "EXP1_TRAIN_FAILED" >> "$LOG"

$PY -u tools/eval_pure_copy.py --model data/diag-pure-copy-v2.json --persona "$PERSONA" \
  --probe data/pure-copy-v2/train/sample.jsonl --out eval/pure-copy-v2-train-sample.json >> "$LOG" 2>&1 \
  || echo "EXP1_TRAIN_EVAL_FAILED" >> "$LOG"
$PY -u tools/eval_pure_copy.py --model data/diag-pure-copy-v2.json --persona "$PERSONA" \
  --probe data/pure-copy-v2/probe/pure-copy.probe.jsonl --out eval/pure-copy-v2-probe.json >> "$LOG" 2>&1 \
  || echo "EXP1_PROBE_FAILED" >> "$LOG"
echo "exp1 done=$(date -Iseconds)" >> "$LOG"

echo "exp2 registry-copy started=$(date -Iseconds)" >> "$LOG"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageM.json \
  --data data/registry-copy-v1/train/registry-copy.train.jsonl \
  --out data/diag-registry-copy.json --persona "$PERSONA" \
  --steps 12000 --batch 8 --lr 5e-5 --seed 20261222 \
  --log-every 500 --save-every 6000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi >> "$LOG" 2>&1 \
  || echo "EXP2_TRAIN_FAILED" >> "$LOG"

$PY -u tools/eval_copy_probe.py --model data/diag-registry-copy.json --persona "$PERSONA" \
  --probe data/registry-copy-v1/train/sample.jsonl --out eval/registry-copy-train-sample.json >> "$LOG" 2>&1 \
  || echo "EXP2_TRAIN_EVAL_FAILED" >> "$LOG"
$PY -u tools/eval_copy_probe.py --model data/diag-registry-copy.json --persona "$PERSONA" \
  --probe data/registry-copy-v1/probe/registry-copy.probe.jsonl --out eval/registry-copy-probe.json >> "$LOG" 2>&1 \
  || echo "EXP2_PROBE_FAILED" >> "$LOG"
echo "COPY_DIAG_V2_DONE $(date -Iseconds)" >> "$LOG"
