#!/usr/bin/env bash
# Pilot v6: v5 (repeat unlikelihood 0.1) plus essay-only punctuation/EOS loss
# weights: 。！？ x3, EOS x4. Everything else unchanged.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-v6
INIT=/root/autodl-tmp/elementary-core-optimization-20261205-v1/student-training-v1/mixed-2026-12-05-120249-comprehensive-balanced-course.json
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/elementary-training-prep-20261204-v1/evaluation/retention
DATA=/root/autodl-tmp/p0-pilot-20261206-v4/data/mix.jsonl
OUT=$ROOT/data/p0-pilot-run6.json
LOG=/root/runs/p0-pilot-20261206-v6.log
TRAIN_WEIGHTS='{"math.p0":0.19,"reasoning.p0":0.16,"tools.p0":0.10,"cot.p1":0.08,"essay.p1":0.07,"chat.p1":0.12,"dialogue.old":0.03,"dialogue.new":0.03,"essay.old":0.03,"cot.old":0.05,"knowledge.new":0.07,"poetry.new":0.03,"reading.new":0.02,"user_state.new":0.02}'
EXTRA="--repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay --essay-punct-weight 3 --essay-eos-weight 4"

mkdir -p /root/runs "$ROOT/data"
cd "$ROOT"

if [ "${1:-}" = "smoke" ]; then
  /root/miniconda3/bin/python -u tools/torch_train.py \
    --init "$INIT" --data "$DATA" --out "$ROOT/data/smoke.json" \
    --persona "$PERSONA" --steps 20 --batch 4 --lr 1e-4 --seed 20261206 \
    --log-every 1 --save-every 1000 --max-seq 8192 --device cuda \
    --answer-aux-weight 0.5 --sampler category --category-weights "$TRAIN_WEIGHTS" $EXTRA
  exit 0
fi

if [ "${1:-}" = "eval" ]; then
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --out "$ROOT/data/p0-pilot-eval-v6-greedy.json"
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --repetition-penalty 1.3 --no-repeat-ngram 4 \
    --out "$ROOT/data/p0-pilot-eval-v6-best.json"
  exit 0
fi

nohup /root/miniconda3/bin/python -u tools/torch_train.py \
  --init "$INIT" \
  --data "$DATA" \
  --out "$OUT" \
  --persona "$PERSONA" \
  --steps 22000 --batch 32 --lr 1e-4 --seed 20261206 \
  --log-every 200 --save-every 2000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler category \
  --category-weights "$TRAIN_WEIGHTS" $EXTRA \
  > "$LOG" 2>&1 &

echo "pid=$! log=$LOG out=$OUT"
