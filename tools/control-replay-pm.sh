#!/usr/bin/env bash
# Validate the correct replay distribution: the v12 stage mixes themselves
# (stageM.train = MCP/format + weighted replay, stageP.train = planning +
# weighted replay), not the raw p0 replay pool whose unseen rows are high-loss
# and drift the model. If this keeps six abilities, the copy stage replays
# these mixes instead of mix.jsonl.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
REPLAY=data/replay-pm.train.jsonl

say() { echo "[$(date -Iseconds)] $*"; }

if [ ! -f "$REPLAY" ]; then
  cat data/stageP.train.jsonl data/stageM.train.jsonl > "$REPLAY"
fi
say "REPLAY_PM_START rows=$(wc -l < "$REPLAY")"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json --data "$REPLAY" \
  --out data/control-replay-pm.json --persona "$PERSONA" \
  --steps 2500 --batch 32 --lr 2e-5 --seed 20261255 \
  --log-every 100 --save-every 500 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi --grad-checkpointing \
  --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
  --essay-punct-weight 3 --essay-eos-weight 4 \
  || { say REPLAY_PM_TRAIN_FAILED; exit 1; }
say "REPLAY_PM_TRAIN_DONE"

$PY -u tools/eval_six_abilities.py --model data/control-replay-pm.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/control-replay-pm.pred.jsonl \
  --out eval/control-replay-pm-greedy.json || say REPLAY_PM_EVAL_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/control-replay-pm-greedy.json \
  --max-drop 5 --json-out eval/control-replay-pm-gate.json || true
say "REPLAY_PM_DONE"
