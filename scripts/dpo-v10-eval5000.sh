#!/usr/bin/env bash
# Evaluate the 5000-step DPO checkpoint: seven sets, two decodes, Qwen judge.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-dpo-v10
MODEL=$ROOT/data/p0-pilot-run10-step5000.json
TOOLS=$ROOT/tools
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
TEACHER=/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/model
SETS=math,reasoning,chat,chat_mt,essay,tools,cot

mkdir -p "$ROOT/eval"
cd "$ROOT"

/root/miniconda3/bin/python -u tools/eval_six_abilities.py \
  --model "$MODEL" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
  --tools "$TOOLS" --device cuda --sets "$SETS" \
  --dump-pred "$ROOT/eval/run10-5000-greedy.pred.jsonl" \
  --out "$ROOT/eval/run10-5000-greedy.json"

/root/miniconda3/bin/python -u tools/eval_six_abilities.py \
  --model "$MODEL" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
  --tools "$TOOLS" --device cuda --sets "$SETS" \
  --repetition-penalty 1.3 --no-repeat-ngram 4 \
  --dump-pred "$ROOT/eval/run10-5000-best.pred.jsonl" \
  --out "$ROOT/eval/run10-5000-best.json"

/root/miniconda3/bin/python -u tools/judge_dpo_outputs.py \
  --input "$ROOT/eval/run10-5000-best.pred.jsonl" --teacher "$TEACHER" \
  --device cuda --sets essay,chat_mt --out "$ROOT/eval/run10-5000-judge.json"
