#!/usr/bin/env bash
# P0 aligned-data pilot on the 3号 GPU (RTX 6000D). Not a delivery checkpoint.
# Data: /root/autodl-tmp/p0-aligned-20261206/v1 (P0) mixed with the frozen
# elementary replay pools into /root/autodl-tmp/p0-pilot-20261206-v1/data/mix.jsonl.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-v1
INIT=/root/autodl-tmp/elementary-core-optimization-20261205-v1/student-training-v1/mixed-2026-12-05-120249-comprehensive-balanced-course.json
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/elementary-training-prep-20261204-v1/evaluation/retention
OUT=$ROOT/data/p0-pilot-run1.json
LOG=/root/runs/p0-pilot-20261206-v1.log
WEIGHTS='{"math.p0":0.21,"reasoning.p0":0.14,"tools.p0":0.09,"cot.p1":0.08,"essay.p1":0.07,"chat.p1":0.11,"dialogue.old":0.03,"dialogue.new":0.03,"essay.old":0.03,"cot.old":0.05,"knowledge.new":0.08,"poetry.new":0.04,"reading.new":0.02,"user_state.new":0.02}'

mkdir -p /root/runs
cd "$ROOT"

if [ "${1:-}" = "eval" ]; then
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --out "$ROOT/data/p0-pilot-eval.json"
  exit 0
fi

nohup /root/miniconda3/bin/python -u tools/torch_train.py \
  --init "$INIT" \
  --data "$ROOT/data/mix.jsonl" \
  --out "$OUT" \
  --persona "$PERSONA" \
  --steps 20000 --batch 32 --lr 1e-4 --seed 20261206 \
  --log-every 200 --save-every 2000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler category \
  --category-weights "$WEIGHTS" \
  > "$LOG" 2>&1 &

echo "pid=$! log=$LOG out=$OUT"
