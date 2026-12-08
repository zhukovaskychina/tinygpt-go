#!/usr/bin/env bash
# Upload the million-name probe and train it on the 20M random init.
# Run only when the GPU is free (after rh-v2).
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
PKG="data/reasoning-diagnostics/rule-megapool-probe-v1"
OUT="/root/runs/rule-megapool"
BUNDLE="/tmp/rule-megapool.tar.xz"

tar -cf - -C . "$PKG" | xz -c -6 > "$BUNDLE"
scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$BUNDLE" "$HOST:/root/rule-megapool.tar.xz"
ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
  "mkdir -p $OUT/out $OUT/logs /root/autodl-tmp/rule-megapool/out && tar -xJf /root/rule-megapool.tar.xz -C $OUT && cp /root/runs/rule-pool/torch_gpt.py /root/runs/rule-pool/torch_train_speed.py /root/runs/rule-pool/scripts/score_rule_pool.py $OUT/ && ls $OUT"
ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
  "cd $OUT && nohup /root/miniconda3/bin/python -u torch_train_speed.py --init /root/runs/elementary-20m/init.json --data $PKG/train.jsonl --out /root/autodl-tmp/rule-megapool/out/mega.json --persona /root/runs/elementary-20m-runs/persona.json --steps 20000 --batch 16 --lr 0.0003 --seed 42 --log-every 500 --save-every 2000 --sampler rows --loss-normalization sample --device cuda --amp > logs/train.log 2>&1 & echo launched"
echo "log: ssh -i $KEY -p $PORT $HOST \"tail -f $OUT/logs/train.log\""
