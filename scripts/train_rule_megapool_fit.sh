#!/usr/bin/env bash
# Continue the million-name two-hop probe to 16 epochs (60,000 steps).
# Same init, data, batch, lr and seed as the 20k-step control; only steps change.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
OUT="/root/runs/rule-megapool-fit"
DATA="/root/runs/rule-megapool/data/reasoning-diagnostics/rule-megapool-probe-v1/train.jsonl"

ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
  "mkdir -p $OUT/logs /root/autodl-tmp/rule-megapool-fit/out && cp /root/runs/rule-megapool/torch_gpt.py /root/runs/rule-megapool/torch_train_speed.py /root/runs/rule-megapool/score_rule_pool.py $OUT/ && cd $OUT && nohup /root/miniconda3/bin/python -u torch_train_speed.py --init /root/runs/elementary-20m/init.json --data $DATA --out /root/autodl-tmp/rule-megapool-fit/out/fit.json --persona /root/runs/elementary-20m-runs/persona.json --steps 60000 --batch 16 --lr 0.0003 --seed 42 --log-every 1000 --save-every 5000 --sampler rows --loss-normalization sample --device cuda --amp > $OUT/logs/train.log 2>&1 < /dev/null & echo launched"
echo "log: ssh -i $KEY -p $PORT $HOST \"tail -f $OUT/logs/train.log\""
