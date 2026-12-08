#!/usr/bin/env bash
# Pure-copy diagnostic: can the model copy random strings at all?
# Train on lengths 4/6 only; probe 4/6 (seen lengths, unseen codes) and 8/10
# (length extrapolation). No replay: this is a capacity probe, not a delivery
# run, and its six-ability numbers are reported only to size the damage.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
DATA=data/pure-copy-v1
OUT=data/diagnostic-pure-copy.json
LOG=/root/runs/pure-copy-diag.log
: > "$LOG"

echo "pure-copy diagnostic base=M started=$(date -Iseconds)" >> "$LOG"
$PY -u tools/eval_pure_copy.py --model data/math-proof-stageM.json \
  --persona "$PERSONA" --probe "$DATA/probe/pure-copy.probe.jsonl" \
  --out eval/pure-copy-baseline.json > /root/runs/pure-copy-baseline.log 2>&1 \
  || echo "BASELINE_EVAL_FAILED" >> "$LOG"

PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
$PY -u tools/torch_train.py --init data/math-proof-stageM.json \
  --data "$DATA/train/pure-copy.train.jsonl" --out "$OUT" \
  --persona "$PERSONA" --steps 8000 --batch 8 --lr 5e-5 --seed 20261221 \
  --log-every 250 --save-every 4000 --max-seq 8192 --device cuda \
  --answer-aux-weight 0.5 --sampler rows --alibi >> "$LOG" 2>&1 \
  || echo "TRAIN_FAILED" >> "$LOG"

for ck in "${OUT%.json}.step4000.json" "$OUT"; do
  [ -f "$ck" ] || continue
  tag=$(basename "$ck" .json)
  $PY -u tools/eval_pure_copy.py --model "$ck" --persona "$PERSONA" \
    --probe "$DATA/probe/pure-copy.probe.jsonl" \
    --out "eval/${tag}-probe.json" >> "$LOG" 2>&1 \
    || echo "PROBE_FAILED $tag" >> "$LOG"
done

if [ -f "$OUT" ]; then
  $PY -u tools/eval_six_abilities.py --model "$OUT" \
    --data-dir "$EVAL_DIR" --persona "$PERSONA" --tools tools --device cuda \
    --sets math,reasoning,chat,chat_mt,essay,tools,cot \
    --dump-pred eval/pure-copy-greedy.pred.jsonl --out eval/pure-copy-greedy.json \
    >> "$LOG" 2>&1 || echo "SIX_ABILITY_FAILED" >> "$LOG"
  $PY -I tools/six_ability_gate.py --candidate eval/pure-copy-greedy.json \
    --json-out eval/pure-copy-gate.json >> "$LOG" 2>&1 || true
fi

echo "PURE_COPY_DIAG_DONE $(date -Iseconds)" >> "$LOG"
