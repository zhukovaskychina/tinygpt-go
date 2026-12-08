#!/usr/bin/env bash
# Large-batch / few-update copy probe.
# Diagnostics learned copy with ~80k samples but 10k updates (batch 8), which
# destroyed abilities; Stage P stayed stable with 77k samples and only 600
# updates (batch 128). This tests whether the same sample budget delivered in
# 600 large-batch updates learns copy without moving the weights enough to
# forget the six abilities.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
STEPS=${1:-600}
TAG=${2:-b600}

say() { echo "[$(date -Iseconds)] $*"; }

say "LARGEBATCH_COPY_START steps=$STEPS tag=$TAG"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageP.json \
  --data data/select-copy-v1/train/select-copy.train.jsonl \
  --out data/largebatch-copy-${TAG}.json --persona "$PERSONA" \
  --steps "$STEPS" --batch 128 --lr 5e-5 --seed 20261280 \
  --log-every 50 --save-every 300 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi --grad-checkpointing \
  || { say LARGEBATCH_COPY_TRAIN_FAILED; exit 1; }
say "LARGEBATCH_COPY_TRAIN_DONE"

$PY -u tools/eval_copy_probe.py --model data/largebatch-copy-${TAG}.json --persona "$PERSONA" \
  --probe data/select-probe-800.jsonl --out eval/largebatch-${TAG}-select.json \
  || say LARGEBATCH_COPY_PROBE_FAILED
$PY -u tools/eval_six_abilities.py --model data/largebatch-copy-${TAG}.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/largebatch-${TAG}.pred.jsonl --out eval/largebatch-${TAG}-greedy.json \
  || say LARGEBATCH_SIX_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/largebatch-${TAG}-greedy.json \
  --max-drop 5 --json-out eval/largebatch-${TAG}-gate.json || true
say "LARGEBATCH_COPY_DONE tag=$TAG"
