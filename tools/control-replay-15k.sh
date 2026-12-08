#!/usr/bin/env bash
# Control for the balanced copy stage: train 15k steps on the replay corpus
# only, same hyperparameters as chunk 1, then run the six-ability gate.
# Purpose: separate "copy rows caused the regression" from "the training
# setup itself (lr 5e-5, batch 8, sampler rows, no essay losses) drifts".
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
REPLAY=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl

say() { echo "[$(date -Iseconds)] $*"; }

say "CONTROL_REPLAY_START steps=15000 lr=5e-5 batch=8"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json --data "$REPLAY" \
  --out data/control-replay-15k.json --persona "$PERSONA" \
  --steps 15000 --batch 8 --lr 5e-5 --seed 20261299 \
  --log-every 200 --save-every 3000 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi \
  || { say CONTROL_REPLAY_TRAIN_FAILED; exit 1; }

say "CONTROL_REPLAY_TRAIN_DONE; running six-ability greedy"
$PY -u tools/eval_six_abilities.py --model data/control-replay-15k.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/control-replay-15k.pred.jsonl \
  --out eval/control-replay-15k-greedy.json \
  || say CONTROL_REPLAY_EVAL_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/control-replay-15k-greedy.json \
  --max-drop 5 --json-out eval/control-replay-15k-gate.json || true
say "CONTROL_REPLAY_DONE"
