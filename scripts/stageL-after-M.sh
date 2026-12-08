#!/usr/bin/env bash
# Queue Stage L (ALiBi long-context curriculum) after the Stage M chain, so
# only one training job owns the GPU at a time. Stage L needs no M weights:
# it initializes from stageI (24 layers) when present, else stageH.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT"

while pgrep -f '[s]tageM-after-chain.sh' >/dev/null; do
  sleep 30
done
echo "M_CHAIN_GONE $(date -Iseconds)"

bash tools/math-proof-v2-launch.sh mixL
bash tools/math-proof-v2-launch.sh stageL
while pgrep -f '[t]orch_train.py.*math-proof-stageL' >/dev/null; do
  sleep 30
done
echo "L_TRAIN_DONE $(date -Iseconds)"

if [ -f data/math-proof-stageL.json ]; then
  bash tools/math-proof-v2-launch.sh evalL
  bash tools/math-proof-v2-launch.sh packL
else
  echo "NO_STAGE_L_CHECKPOINT $(date -Iseconds)"
fi
echo "STAGE_L_CHAIN_DONE $(date -Iseconds)"
