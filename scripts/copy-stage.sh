#!/usr/bin/env bash
# Copy stage: after Stage L's evaluation, measure the copy baseline on the
# chosen base, train copy-v1 with 40% replay, then re-run the copy probe and
# the six-ability matrix.
#
# Base: Stage L if its gate has no failures, otherwise Stage M.
# Sentinel protocol with autoshutdown-after-all.sh: removes .done now so the
# instance cannot power off before this chain ends; writes it on exit.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
DONE=/root/runs/chain-sequence.done
rm -f "$DONE"
trap 'echo "done $(date -Iseconds) (copy-stage exit)" > "$DONE"' EXIT
echo "armed $(date -Iseconds) pid=$$" > /root/runs/chain-sequence.armed

PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
COPY=data/copy-v1
MIX=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl

# 1. Wait until evalL + the extra L probes are done, and the GPU is free.
waited=0
while [ ! -f eval/stageL-planning.json ]; do
  sleep 30
  waited=$((waited + 30))
  if [ "$waited" -ge 21600 ]; then
    echo "COPY_WAIT_TIMEOUT $(date -Iseconds)"; exit 0
  fi
done
while pgrep -f 'miniconda3/bin/python.*(torch_train|eval_|probe_)' >/dev/null; do
  sleep 20
done

# 2. Pick the base checkpoint.
BASE=$($PY - <<'EOF'
import json, os
path = "eval/stageL-gate.json"
base = "data/math-proof-stageM.json"
if os.path.exists("data/math-proof-stageL.json") and os.path.exists(path):
    gate = json.load(open(path, encoding="utf-8"))
    if not gate.get("failed"):
        base = "data/math-proof-stageL.json"
print(base)
EOF
)
echo "COPY_BASE $BASE $(date -Iseconds)"

# 3. Copy baseline on the chosen base.
$PY -u tools/eval_copy_probe.py --model "$BASE" --persona "$PERSONA" \
  --probe "$COPY/probe/copy.probe.jsonl" --out eval/copy-baseline-probe.json \
  || echo "COPY_BASELINE_FAILED"

# 4. Mix and train.
$PY -u tools/build_copy_mix.py --copy "$COPY/train/copy.train.jsonl" \
  --replay "$MIX" --out "$COPY/stage_copy.train.jsonl" --rows 60000 \
  --copy-share 0.6 --seed 20261221 || echo "COPY_MIX_FAILED"

PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init "$BASE" --data "$COPY/stage_copy.train.jsonl" \
  --out data/math-proof-stageCopy.json --persona "$PERSONA" \
  --steps 4000 --batch 8 --lr 3e-5 --seed 20261221 \
  --log-every 50 --save-every 1000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi || echo "COPY_TRAIN_FAILED"

# 5. Evaluate the copy stage.
if [ -f data/math-proof-stageCopy.json ]; then
  $PY -u tools/eval_copy_probe.py --model data/math-proof-stageCopy.json \
    --persona "$PERSONA" --probe "$COPY/probe/copy.probe.jsonl" \
    --out eval/copy-v1-probe.json || echo "COPY_PROBE_FAILED"
  $PY -u tools/eval_six_abilities.py --model data/math-proof-stageCopy.json \
    --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
    --sets math,reasoning,chat,chat_mt,essay,tools,cot \
    --dump-pred eval/copy-greedy.pred.jsonl --out eval/copy-greedy.json \
    || echo "COPY_SIX_FAILED"
  $PY -u tools/eval_six_abilities.py --model data/math-proof-stageCopy.json \
    --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
    --sets math,reasoning,chat,chat_mt,essay,tools,cot \
    --repetition-penalty 1.3 --no-repeat-ngram 4 \
    --dump-pred eval/copy-best.pred.jsonl --out eval/copy-best.json \
    || echo "COPY_SIX_BEST_FAILED"
  $PY -I tools/six_ability_gate.py --candidate eval/copy-greedy.json \
    --json-out eval/copy-gate.json || true
  echo "COPY_STAGE_DONE $(date -Iseconds)"
else
  echo "NO_COPY_CHECKPOINT $(date -Iseconds)"
fi
