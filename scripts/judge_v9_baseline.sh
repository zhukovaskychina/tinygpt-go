#!/usr/bin/env bash
# Same judge protocol as run10-5000, applied to the v9 checkpoint.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-dpo-v10
MODEL=/root/autodl-tmp/p0-pilot-20261206-v9/data/p0-pilot-run9.json
TOOLS=$ROOT/tools
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
TEACHER=/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/model
TEACHER_PY=/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python

cd "$ROOT"

/root/miniconda3/bin/python -u tools/eval_six_abilities.py \
  --model "$MODEL" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
  --tools "$TOOLS" --device cuda --sets essay,chat_mt \
  --repetition-penalty 1.3 --no-repeat-ngram 4 \
  --dump-pred "$ROOT/eval/v9-best.pred.jsonl" \
  --out "$ROOT/eval/v9-best.json"

"$TEACHER_PY" -u tools/judge_dpo_outputs.py \
  --input "$ROOT/eval/v9-best.pred.jsonl" --teacher "$TEACHER" \
  --device cuda --sets essay,chat_mt --out "$ROOT/eval/v9-judge.json"
