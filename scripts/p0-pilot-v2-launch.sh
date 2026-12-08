#!/usr/bin/env bash
# Pilot v2: chat pool rebuilt with genuine question-answer pairs (scripts/build_chat_alignment_v2.py).
# Everything else (P0, cot/essay, replay weights, 20k steps) is held identical to v1.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-v2
INIT=/root/autodl-tmp/elementary-core-optimization-20261205-v1/student-training-v1/mixed-2026-12-05-120249-comprehensive-balanced-course.json
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/elementary-training-prep-20261204-v1/evaluation/retention
P0=/root/autodl-tmp/p0-aligned-20261206/v1
P1=/root/autodl-tmp/p1-aligned-20261206/v1
CHAT=/root/autodl-tmp/chat-fix-20261206/v1/chat.train.jsonl
REPLAY=/root/autodl-tmp/elementary-training-prep-20261204-v1/package/train
OUT=$ROOT/data/p0-pilot-run2.json
LOG=/root/runs/p0-pilot-20261206-v2.log
WEIGHTS='{"math.p0":0.21,"reasoning.p0":0.14,"tools.p0":0.09,"cot.p1":0.08,"essay.p1":0.07,"chat.p1":0.11,"dialogue.old":0.03,"dialogue.new":0.03,"essay.old":0.03,"cot.old":0.05,"knowledge.new":0.08,"poetry.new":0.04,"reading.new":0.02,"user_state.new":0.02}'

mkdir -p /root/runs "$ROOT/data"
cd "$ROOT"

if [ "${1:-}" = "mix" ]; then
  /root/miniconda3/bin/python -u tools/mix_p0_pilot.py \
    --p0 "$P0" --p1 "$P1" --chat-train "$CHAT" --replay-dir "$REPLAY" \
    --out "$ROOT/data/mix.jsonl"
  exit 0
fi

if [ "${1:-}" = "smoke" ]; then
  /root/miniconda3/bin/python -u tools/torch_train.py \
    --init "$INIT" --data "$ROOT/data/mix.jsonl" --out "$ROOT/data/smoke.json" \
    --persona "$PERSONA" --steps 3 --batch 4 --lr 1e-4 --seed 20261206 \
    --log-every 1 --save-every 1000 --max-seq 8192 --device cuda \
    --answer-aux-weight 0.5 --sampler category --category-weights "$WEIGHTS"
  exit 0
fi

if [ "${1:-}" = "eval" ]; then
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --out "$ROOT/data/p0-pilot-eval-v2.json"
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
