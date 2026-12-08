#!/usr/bin/env bash
# DPO v10: Qwen-chosen vs student-rejected pairs, then DPO + RPO anchor
# + 20% SFT replay from the v9 mix. Single variable vs v9: the loss.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-dpo-v10
INIT=/root/autodl-tmp/p0-pilot-20261206-v9/data/p0-pilot-run9.json
MIX=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl
TEACHER=/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/model
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
ESSAY_DATA=/root/autodl-tmp/essay-aligned-20261206/v1/essay.train.jsonl
CHAT_DATA=/root/autodl-tmp/chat-fix-20261206/v3/chat.train.jsonl
MT_DATA=/root/autodl-tmp/chat-multiturn-20261206/v2/chat.train.jsonl
PAIRS=$ROOT/data/dpo-pairs.train.jsonl
OUT=$ROOT/data/p0-pilot-run10.json
LOG=/root/runs/p0-pilot-20261206-dpo-v10.log
EVAL_SETS=math,reasoning,chat,chat_mt,essay,tools,cot

mkdir -p /root/runs "$ROOT/data" "$ROOT/eval"
cd "$ROOT"

if [ "${1:-}" = "pairs" ]; then
  /root/miniconda3/bin/python -u tools/build_dpo_pairs.py \
    --model "$INIT" --tools "$ROOT/tools" --persona "$PERSONA" --teacher "$TEACHER" \
    --essay-data "$ESSAY_DATA" --chat-data "$CHAT_DATA" --mt-data "$MT_DATA" \
    --chosen gold --essay-limit 800 --chat-limit 800 --mt-limit 1500 \
    --student-batch 32 \
    --temperature 0.9 --top-p 0.95 --device cuda --seed 20261207 \
    --out "$PAIRS" --manifest "$ROOT/data/dpo-pairs.manifest.json" \
    2>&1 | tee /root/runs/p0-pilot-20261206-dpo-v10-pairs.log
  exit 0
fi

if [ "${1:-}" = "smoke" ]; then
  /root/miniconda3/bin/python -u tools/torch_train.py \
    --dpo --init "$INIT" --data "$PAIRS" --replay-data "$MIX" \
    --out "$ROOT/data/smoke.json" --persona "$PERSONA" \
    --steps 20 --batch 4 --lr 5e-6 --seed 20261207 \
    --log-every 1 --save-every 1000 --max-seq 8192 --device cuda \
    --dpo-beta 0.1 --dpo-sft-weight 0.1 --dpo-replay 0.2
  exit 0
fi

if [ "${1:-}" = "eval" ]; then
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --sets "$EVAL_SETS" \
    --dump-pred "$ROOT/eval/run10-greedy.pred.jsonl" \
    --out "$ROOT/eval/run10-greedy.json"
  /root/miniconda3/bin/python -u tools/eval_six_abilities.py \
    --model "$OUT" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
    --tools "$ROOT/tools" --device cuda --sets "$EVAL_SETS" \
    --repetition-penalty 1.3 --no-repeat-ngram 4 \
    --dump-pred "$ROOT/eval/run10-best.pred.jsonl" \
    --out "$ROOT/eval/run10-best.json"
  exit 0
fi

if [ "${1:-}" = "judge" ]; then
  /root/miniconda3/bin/python -u tools/judge_dpo_outputs.py \
    --input "$ROOT/eval/run10-best.pred.jsonl" --teacher "$TEACHER" \
    --device cuda --sets essay,chat_mt --out "$ROOT/eval/run10-judge.json"
  exit 0
fi

nohup /root/miniconda3/bin/python -u tools/torch_train.py \
  --dpo --init "$INIT" --data "$PAIRS" --replay-data "$MIX" \
  --out "$OUT" --persona "$PERSONA" \
  --steps 1000 --batch 8 --lr 5e-6 --seed 20261207 \
  --log-every 50 --save-every 250 --max-seq 8192 --device cuda \
  --dpo-beta 0.1 --dpo-sft-weight 0.1 --dpo-replay 0.2 \
  > "$LOG" 2>&1 &

echo "pid=$! log=$LOG out=$OUT"
