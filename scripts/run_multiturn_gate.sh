#!/bin/bash
# Run the retention panels and multiturn dev eval for one checkpoint.
set -u
model=${1:?model}
tag=${2:?tag}
abilities=${3:-}
cd /root/autodl-tmp/multiturn-20261202
export PYTHONPATH=/root/autodl-tmp/rule-multihop/evals
P=/root/runs/elementary-20m-runs/persona.json
SIX=()
if [ -n "$abilities" ]; then SIX=(--six-abilities "$abilities"); fi
/root/miniconda3/bin/python -u scripts/multiturn_retention_eval.py \
  --model "$model" --persona "$P" --out "eval/${tag}-retention" \
  --cases /root/autodl-tmp/multihop-clean-20261201/matrix/cases.jsonl \
  --hops2 /root/autodl-tmp/rule-multihop/data/eval-holdout.hops2.jsonl \
  --hops3 /root/autodl-tmp/rule-multihop/data/eval-holdout.hops3.jsonl \
  --six-limit 100 --reasoning-limit 4000 "${SIX[@]}"
/root/miniconda3/bin/python -u scripts/eval_multiturn_4to8.py \
  --model "$model" --data data/dev.jsonl --persona "$P" \
  --out "eval/${tag}-multiturn" --tokens 48 --batch-size 32 --modes gold,rolling
echo "gate_finished_at=$(date --iso-8601=seconds)"
