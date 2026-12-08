#!/usr/bin/env bash
# Two follow-up diagnostics:
#  A. pure copy of random CJK strings (lengths 2-4 trained, 2-6 probed);
#  B. multi-tool selection with copy-friendly (number/date/code) arguments,
#     trained to convergence, names 4-8 chars random.
# Both start from M; no replay (capability probes, not delivery runs).
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
LOG=/root/runs/copy-diag-v3.log
: > "$LOG"

head -n 2000 data/pure-copy-cjk-v1/train/pure-copy.train.jsonl > data/pure-copy-cjk-v1/train/sample.jsonl
head -n 2000 data/select-copy-v1/train/select-copy.train.jsonl > data/select-copy-v1/train/sample.jsonl

echo "expA cjk-copy started=$(date -Iseconds)" >> "$LOG"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageM.json \
  --data data/pure-copy-cjk-v1/train/pure-copy.train.jsonl \
  --out data/diag-pure-copy-cjk.json --persona "$PERSONA" \
  --steps 10000 --batch 8 --lr 5e-5 --seed 20261223 \
  --log-every 500 --save-every 5000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi >> "$LOG" 2>&1 \
  || echo "EXP_A_TRAIN_FAILED" >> "$LOG"

$PY -u tools/eval_pure_copy.py --model data/diag-pure-copy-cjk.json --persona "$PERSONA" \
  --probe data/pure-copy-cjk-v1/train/sample.jsonl \
  --out eval/pure-copy-cjk-train-sample.json >> "$LOG" 2>&1 \
  || echo "EXP_A_TRAIN_EVAL_FAILED" >> "$LOG"
$PY -u tools/eval_pure_copy.py --model data/diag-pure-copy-cjk.json --persona "$PERSONA" \
  --probe data/pure-copy-cjk-v1/probe/pure-copy.probe.jsonl \
  --out eval/pure-copy-cjk-probe.json >> "$LOG" 2>&1 \
  || echo "EXP_A_PROBE_FAILED" >> "$LOG"
echo "expA done=$(date -Iseconds)" >> "$LOG"

echo "expB select-copy started=$(date -Iseconds)" >> "$LOG"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageM.json \
  --data data/select-copy-v1/train/select-copy.train.jsonl \
  --out data/diag-select-copy.json --persona "$PERSONA" \
  --steps 30000 --batch 8 --lr 5e-5 --seed 20261223 \
  --log-every 500 --save-every 10000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi >> "$LOG" 2>&1 \
  || echo "EXP_B_TRAIN_FAILED" >> "$LOG"

$PY -u tools/eval_copy_probe.py --model data/diag-select-copy.json --persona "$PERSONA" \
  --probe data/select-copy-v1/train/sample.jsonl \
  --out eval/select-copy-train-sample.json >> "$LOG" 2>&1 \
  || echo "EXP_B_TRAIN_EVAL_FAILED" >> "$LOG"
$PY -u tools/eval_copy_probe.py --model data/diag-select-copy.json --persona "$PERSONA" \
  --probe data/select-copy-v1/probe/select-copy.probe.jsonl \
  --out eval/select-copy-probe.json >> "$LOG" 2>&1 \
  || echo "EXP_B_PROBE_FAILED" >> "$LOG"
echo "COPY_DIAG_V3_DONE $(date -Iseconds)" >> "$LOG"
