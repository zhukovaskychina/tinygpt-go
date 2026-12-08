#!/usr/bin/env bash
# Pilot v9: continue v8 with chat.mt exposure raised 0.06 -> 0.15 for 12k steps.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-v9
INIT=/root/autodl-tmp/p0-pilot-20261206-v8/data/p0-pilot-run8.json
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
RETENTION=/root/autodl-tmp/elementary-training-prep-20261204-v1/evaluation/retention
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
P0=/root/autodl-tmp/p0-aligned-20261206/v1
P1=/root/autodl-tmp/p1-aligned-20261206/v1
CHAT=/root/autodl-tmp/chat-fix-20261206/v3/chat.train.jsonl
ESSAY=/root/autodl-tmp/essay-aligned-20261206/v1/essay.train.jsonl
CHAT_MT=/root/autodl-tmp/chat-multiturn-20261206/v2/chat.train.jsonl
REPLAY=/root/autodl-tmp/elementary-training-prep-20261204-v1/package/train
OUT=$ROOT/data/p0-pilot-run9.json
LOG=/root/runs/p0-pilot-20261206-v9.log
TRAIN_WEIGHTS='{"math.p0":0.17,"reasoning.p0":0.15,"tools.p0":0.09,"cot.p1":0.07,"essay.p1":0.07,"chat.p1":0.06,"chat.mt":0.15,"dialogue.old":0.02,"dialogue.new":0.02,"essay.old":0.03,"cot.old":0.04,"knowledge.new":0.07,"poetry.new":0.02,"reading.new":0.02,"user_state.new":0.02}'
EXTRA="--repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay --essay-punct-weight 3 --essay-eos-weight 4"

mkdir -p /root/runs "$ROOT/data"
cd "$ROOT"

if [ "${1:-}" = "mix" ]; then
  /root/miniconda3/bin/python -u tools/mix_p0_pilot.py \
    --p0 "$P0" --p1 "$P1" --chat-train "$CHAT" --essay-train "$ESSAY" \
    --chat-mt-train "$CHAT_MT" --chat-mt-weight 0.15 \
    --replay-dir "$REPLAY" --weights "$TRAIN_WEIGHTS" --out "$ROOT/data/mix.jsonl"
  exit 0
fi

if [ "${1:-}" = "smoke" ]; then
  /root/miniconda3/bin/python -u tools/torch_train.py \
    --init "$INIT" --data "$ROOT/data/mix.jsonl" --out "$ROOT/data/smoke.json" \
    --persona "$PERSONA" --steps 20 --batch 4 --lr 1e-4 --seed 20261206 \
    --log-every 1 --save-every 1000 --max-seq 8192 --device cuda \
    --answer-aux-weight 0.5 --sampler category --category-weights "$TRAIN_WEIGHTS" $EXTRA
  exit 0
fi

if [ "${1:-}" = "eval" ]; then
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --out "$ROOT/data/p0-pilot-eval-v9-greedy.json"
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --repetition-penalty 1.3 --no-repeat-ngram 4 \
    --out "$ROOT/data/p0-pilot-eval-v9-best.json"
  exit 0
fi

nohup /root/miniconda3/bin/python -u tools/torch_train.py \
  --init "$INIT" \
  --data "$ROOT/data/mix.jsonl" \
  --out "$OUT" \
  --persona "$PERSONA" \
  --steps 12000 --batch 32 --lr 1e-4 --seed 20261207 \
  --log-every 200 --save-every 2000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler category \
  --category-weights "$TRAIN_WEIGHTS" $EXTRA \
  > "$LOG" 2>&1 &

echo "pid=$! log=$LOG out=$OUT"
