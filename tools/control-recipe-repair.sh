#!/usr/bin/env bash
# Recipe-repair control: Stage P's own hyperparameters (batch 128, lr 2e-5,
# category sampler, essay repeat/punct/EOS losses) on replay-only data.
# If this keeps six abilities, the copy stage should use this recipe instead
# of the lr 5e-5 / batch 8 / rows-sampler configuration that drifted.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
REPLAY=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl

say() { echo "[$(date -Iseconds)] $*"; }

say "RECIPE_REPAIR_START"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json --data "$REPLAY" \
  --out data/control-recipe-repair.json --persona "$PERSONA" \
  --steps 4000 --batch 32 --lr 2e-5 --seed 20261266 \
  --log-every 100 --save-every 600 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi --grad-checkpointing \
  --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
  --essay-punct-weight 3.0 --essay-eos-weight 4.0 \
  || { say RECIPE_REPAIR_TRAIN_FAILED; exit 1; }
say "RECIPE_REPAIR_TRAIN_DONE"

$PY -u tools/eval_six_abilities.py --model data/control-recipe-repair.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/control-recipe-repair.pred.jsonl \
  --out eval/control-recipe-repair-greedy.json || say RECIPE_REPAIR_EVAL_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/control-recipe-repair-greedy.json \
  --max-drop 5 --json-out eval/control-recipe-repair-gate.json || true
say "RECIPE_REPAIR_DONE"
