#!/usr/bin/env bash
# Continue DPO v10 from the 1000-step checkpoint for 4000 more steps
# (5000 total), same pairs / replay / hyperparameters.
set -euo pipefail

ROOT=/root/autodl-tmp/p0-pilot-20261206-dpo-v10
INIT=$ROOT/data/p0-pilot-run10.json
MIX=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
OUT=$ROOT/data/p0-pilot-run10-step5000.json
LOG=/root/runs/p0-pilot-20261206-dpo-v10-continue.log

mkdir -p /root/runs
cd "$ROOT"

nohup /root/miniconda3/bin/python -u tools/torch_train.py \
  --dpo --init "$INIT" --data "$ROOT/data/dpo-pairs.train.jsonl" --replay-data "$MIX" \
  --out "$OUT" --persona "$PERSONA" \
  --steps 4000 --batch 8 --lr 5e-6 --seed 20261208 \
  --log-every 200 --save-every 1000 --max-seq 8192 --device cuda \
  --dpo-beta 0.1 --dpo-sft-weight 0.1 --dpo-replay 0.2 \
  > "$LOG" 2>&1 &

echo "pid=$! log=$LOG out=$OUT"
