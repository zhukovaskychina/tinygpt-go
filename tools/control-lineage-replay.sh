#!/usr/bin/env bash
# Replay-only validation on the full-lineage pool (all corpora Stage P's
# weight was trained on, weighted by original exposure). If six abilities
# hold here, the copy stage can use this same pool as its replay half.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
REPLAY=data/lineage-replay/replay.train.jsonl

say() { echo "[$(date -Iseconds)] $*"; }

say "LINEAGE_REPLAY_START"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json --data "$REPLAY" \
  --out data/control-lineage-replay.json --persona "$PERSONA" \
  --steps 3000 --batch 32 --lr 2e-5 --seed 20261302 \
  --log-every 100 --save-every 500 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi --grad-checkpointing \
  --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
  --essay-punct-weight 3 --essay-eos-weight 4 \
  || { say LINEAGE_REPLAY_TRAIN_FAILED; exit 1; }
say "LINEAGE_REPLAY_TRAIN_DONE"

$PY -u tools/eval_six_abilities.py --model data/control-lineage-replay.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/control-lineage-replay.pred.jsonl \
  --out eval/control-lineage-replay-greedy.json || say LINEAGE_REPLAY_EVAL_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/control-lineage-replay-greedy.json \
  --max-drop 5 --json-out eval/control-lineage-replay-gate.json || true
say "LINEAGE_REPLAY_DONE"
