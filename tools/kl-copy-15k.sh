#!/usr/bin/env bash
# KL-anchored copy stage: same balanced mix as before, but a frozen Stage P
# anchor adds KL(base||student) on every non-copy supervised token. Copy rows
# are excluded so the new skill can be learned; replay rows cannot drift.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
BASE=data/math-proof-stageP.json
MIX=data/copy-balance-v1/train/balanced-copy.train.jsonl
COPYV1=data/copy-v1
SELECT=data/select-copy-v1
TAG=${1:-b1}
WEIGHT=${2:-1.0}
STEPS=${3:-15000}

say() { echo "[$(date -Iseconds)] $*"; }

say "KL_COPY_START tag=$TAG weight=$WEIGHT steps=$STEPS"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init "$BASE" --data "$MIX" \
  --out data/klcopy-${TAG}.json --persona "$PERSONA" \
  --steps "$STEPS" --batch 8 --lr 5e-5 --seed 20261277 \
  --log-every 200 --save-every 3000 --max-seq 4096 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi \
  --kl-anchor-model "$BASE" --kl-anchor-weight "$WEIGHT" \
  || { say KL_COPY_TRAIN_FAILED; exit 1; }
say "KL_COPY_TRAIN_DONE"

$PY -u tools/eval_copy_probe.py --model data/klcopy-${TAG}.json --persona "$PERSONA" \
  --probe "$COPYV1/probe/copy.probe.jsonl" --out eval/klcopy-${TAG}-copy.json \
  || say KL_COPY_PROBE_FAILED
$PY -u tools/eval_copy_probe.py --model data/klcopy-${TAG}.json --persona "$PERSONA" \
  --probe "$SELECT/probe/select-copy.probe.jsonl" --out eval/klcopy-${TAG}-select.json \
  || say KL_SELECT_PROBE_FAILED
$PY -u tools/eval_six_abilities.py --model data/klcopy-${TAG}.json \
  --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
  --sets math,reasoning,chat,chat_mt,essay,tools,cot \
  --dump-pred eval/klcopy-${TAG}.pred.jsonl --out eval/klcopy-${TAG}-greedy.json \
  || say KL_SIX_EVAL_FAILED
$PY -u tools/six_ability_gate.py --candidate eval/klcopy-${TAG}-greedy.json \
  --max-drop 5 --json-out eval/klcopy-${TAG}-gate.json || true
$PY tools/check_copy_acceptance.py \
  --copy eval/klcopy-${TAG}-copy.json --select eval/klcopy-${TAG}-select.json \
  --gate eval/klcopy-${TAG}-gate.json --prev-gate eval/stageP-gate.json \
  --json-out eval/klcopy-${TAG}-accept.json || true
say "KL_COPY_DONE tag=$TAG"
