#!/usr/bin/env bash
# After Stage M: finish the M probes (protocol, planning, gate), decide whether
# to train Stage P, then run Stage L (long context) and write the summary.
# Safe to re-run: existing probe outputs are reused when present.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT"

while pgrep -f '^bash tools/stageM-after-chain' >/dev/null; do
  sleep 30
done
echo "M_CHAIN_GONE $(date -Iseconds)"

if [ -f data/math-proof-stageM.json ] && [ ! -f eval/stageM-planning.json ]; then
  echo "RUNNING_EVALM_PROBES $(date -Iseconds)"
  bash tools/math-proof-v2-launch.sh evalMprobes || true
fi

if [ -f data/math-proof-stageM.json ]; then
  if [ -f eval/stageM-planning.json ]; then
    RATE=$(/root/miniconda3/bin/python -c "import json;d=json.load(open('eval/stageM-planning.json'));s=d['summary'];r=sum(v['rows'] for v in s.values());print(0 if not r else sum(v['success'] for v in s.values())/r)")
    echo "PLANNING_BASELINE=$RATE"
    if /root/miniconda3/bin/python -c "import sys;sys.exit(0 if float('$RATE') < 0.40 else 1)"; then
      echo "PLANNING_LOW -> STAGE_P $(date -Iseconds)"
      bash tools/math-proof-v2-launch.sh mixP
      bash tools/math-proof-v2-launch.sh stageP
      if [ -f data/math-proof-stageP.json ]; then
        bash tools/math-proof-v2-launch.sh evalP || true
        bash tools/math-proof-v2-launch.sh packP || true
      else
        echo "NO_STAGE_P_CHECKPOINT $(date -Iseconds)"
      fi
    else
      echo "PLANNING_OK -> SKIP_STAGE_P $(date -Iseconds)"
    fi
  else
    echo "NO_PLANNING_PROBE -> SKIP_STAGE_P $(date -Iseconds)"
  fi
else
  echo "NO_STAGE_M_CHECKPOINT -> SKIP_STAGE_P $(date -Iseconds)"
fi

bash tools/math-proof-v2-launch.sh mixL
bash tools/math-proof-v2-launch.sh stageL
echo "L_TRAIN_DONE $(date -Iseconds)"
if [ -f data/math-proof-stageL.json ]; then
  bash tools/math-proof-v2-launch.sh evalL || true
  bash tools/math-proof-v2-launch.sh packL || true
else
  echo "NO_STAGE_L_CHECKPOINT $(date -Iseconds)"
fi

bash tools/overnight-summary.sh now
echo "STAGE_PL_CHAIN_DONE $(date -Iseconds)"
