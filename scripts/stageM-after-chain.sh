#!/usr/bin/env bash
# Queue Stage M (MCP protocol + user-specified output formats) after the H/I
# chain finishes, so it never contends with Stage I for GPU memory.
# Init is Stage H (the tools-trained weight); if a later candidate wins, rerun
# M from that checkpoint instead.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT"

while pgrep -f '[s]tageHI-restart.sh' >/dev/null; do
  sleep 30
done
echo "CHAIN_GONE $(date -Iseconds)"

if [ ! -f data/math-proof-stageH.json ]; then
  echo "NO_STAGE_H_CHECKPOINT $(date -Iseconds)"
  exit 1
fi
if ! grep -q 'finished_at=' /root/runs/math-proof-v2-stageH.log; then
  echo "STAGE_H_DID_NOT_FINISH $(date -Iseconds)"
  exit 1
fi

bash tools/math-proof-v2-launch.sh mixM
bash tools/math-proof-v2-launch.sh stageM
while pgrep -f '[t]orch_train.py.*math-proof-stageM' >/dev/null; do
  sleep 30
done
echo "M_TRAIN_DONE $(date -Iseconds)"

if [ -f data/math-proof-stageM.json ]; then
  bash tools/math-proof-v2-launch.sh evalM
  bash tools/math-proof-v2-launch.sh packM
else
  echo "NO_STAGE_M_CHECKPOINT $(date -Iseconds)"
fi
echo "STAGE_M_CHAIN_DONE $(date -Iseconds)"
