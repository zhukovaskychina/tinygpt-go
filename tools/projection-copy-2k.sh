#!/usr/bin/env bash
# Bounded gradient-projection experiment (2,000 steps).
# Pass: select >= 50% and every six-ability metric within 5 points of P.
# Fail: stop this route and fall back to runtime/scope options.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval

say() { echo "[$(date -Iseconds)] $*"; }

say "PROJECTION_COPY_START"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train_proj.py --init data/math-proof-stageP.json \
  --replay-data data/lineage-replay/replay.train.jsonl \
  --copy-data data/select-copy-v1/train/select-copy.train.jsonl \
  --out data/projection-copy-2k.json --persona "$PERSONA" \
  --steps 2000 --replay-batch 32 --copy-batch 32 --lr 5e-5 --seed 20261310 \
  --mode nullspace --normalize-copy --log-every 50 --save-every 500 \
  --device cuda || { say PROJECTION_TRAIN_FAILED; exit 1; }
say "PROJECTION_TRAIN_DONE"

$PY -u tools/eval_copy_probe.py --model data/projection-copy-2k.json --persona "$PERSONA" \
  --probe data/select-probe-800.jsonl --out eval/projection-2k-select.json \
  || say PROJECTION_SELECT_FAILED
$PY -u tools/eval_six_abilities.py --model data/projection-copy-2k.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/projection-2k.pred.jsonl --out eval/projection-2k-greedy.json \
  || say PROJECTION_SIX_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/projection-2k-greedy.json \
  --max-drop 5 --json-out eval/projection-2k-gate.json || true
say "PROJECTION_COPY_DONE"
