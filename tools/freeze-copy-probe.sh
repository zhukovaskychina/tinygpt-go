#!/usr/bin/env bash
# Frozen-lower-layers copy probe: train only the last 4 blocks + head on the
# multi-tool select corpus, then check copy learning and six abilities.
# Rationale: full-weight copy training (every prior attempt) destroyed old
# abilities; if the skill can live in the upper blocks, lower layers stay
# untouched and forgetting is structurally bounded.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval

say() { echo "[$(date -Iseconds)] $*"; }

say "FREEZE_COPY_START"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json \
  --data data/select-copy-v1/train/select-copy.train.jsonl \
  --out data/freeze-copy-10k.json --persona "$PERSONA" \
  --steps 10000 --batch 8 --lr 5e-5 --seed 20261270 \
  --log-every 200 --save-every 2500 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi --train-last-blocks 4 \
  || { say FREEZE_COPY_TRAIN_FAILED; exit 1; }
say "FREEZE_COPY_TRAIN_DONE"

head -n 800 data/select-copy-v1/probe/select-copy.probe.jsonl > data/select-probe-800.jsonl
$PY -u tools/eval_copy_probe.py --model data/freeze-copy-10k.json --persona "$PERSONA" \
  --probe data/select-probe-800.jsonl --out eval/freeze-copy-select.json \
  || say FREEZE_COPY_SELECT_FAILED
$PY -u tools/eval_six_abilities.py --model data/freeze-copy-10k.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/freeze-copy.pred.jsonl --out eval/freeze-copy-greedy.json \
  || say FREEZE_COPY_SIX_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/freeze-copy-greedy.json \
  --max-drop 5 --json-out eval/freeze-copy-gate.json || true
say "FREEZE_COPY_DONE"
