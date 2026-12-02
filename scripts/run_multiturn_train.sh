#!/bin/bash
# Train one multiturn arm from a fixed parent.
set -u
name=${1:?name}
data=${2:?data}
init=${3:?init}
steps=${4:?steps}
lr=${5:?lr}
stop=${6:-/root/autodl-tmp/multiturn-20261202/weights/STOP}
cd /root/autodl-tmp/multiturn-20261202
P=/root/runs/elementary-20m-runs/persona.json
export PYTHONPATH=/root/autodl-tmp/rule-multihop/evals
/root/miniconda3/bin/python -u scripts/torch_train_multiturn.py \
  --init "$init" --data "$data" --out "weights/${name}.json" --persona "$P" \
  --steps "$steps" --batch 96 --group-batch 48 --rows-per-group 2 \
  --lr "$lr" --seed 42 --max-seq 768 --log-every 100 --save-every 1000 \
  --amp --stop-file "$stop"
echo "train_finished_at=$(date --iso-8601=seconds)"
