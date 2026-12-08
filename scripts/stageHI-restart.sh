#!/usr/bin/env bash
# Restart chain after the torch_train overwrite broke H and I.
# Waits for the restarted Stage H, evaluates it, then upcycles to 24 layers,
# trains Stage I, evaluates, and packs both.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT"

while pgrep -f '[t]orch_train.py.*math-proof-stageH' >/dev/null; do
  sleep 30
done
echo "H_TRAIN_DONE $(date -Iseconds)"
if [ -f data/math-proof-stageH.json ]; then
  bash tools/math-proof-v2-launch.sh evalH
  bash tools/math-proof-v2-launch.sh packH
fi

bash tools/math-proof-v2-launch.sh upcycle24
bash tools/math-proof-v2-launch.sh stageI
while pgrep -f '[t]orch_train.py.*math-proof-stageI' >/dev/null; do
  sleep 30
done
echo "I_TRAIN_DONE $(date -Iseconds)"
if [ -f data/math-proof-stageI.json ]; then
  bash tools/math-proof-v2-launch.sh evalI
  bash tools/math-proof-v2-launch.sh packI
fi
echo "STAGE_HI_CHAIN_DONE $(date -Iseconds)"
