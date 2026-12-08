#!/usr/bin/env bash
# Run Stage L alone after the M/P stages, with no concurrent GPU job.
# Re-scores Stage P's planning with the fixed success criteria first.
#
# Sentinel protocol with autoshutdown-after-all.sh:
#   start  -> remove chain-sequence.done, write chain-sequence.armed
#   finish -> write chain-sequence.done (only after the summary exists)
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1

DONE=/root/runs/chain-sequence.done
ARMED=/root/runs/chain-sequence.armed
rm -f "$DONE"
echo "armed $(date -Iseconds) pid=$$" > "$ARMED"

# Never share the GPU: wait for every python worker to exit (the protocol
# probe previously held 30 GB and made L OOM). Cap the wait at 90 minutes so a
# stuck probe cannot block the chain forever.
waited=0
while pgrep -f 'miniconda3/bin/python.*(eval_|torch_train|probe_)' >/dev/null; do
  sleep 20
  waited=$((waited + 20))
  if [ "$waited" -ge 5400 ]; then
    echo "GPU_WAIT_TIMEOUT $(date -Iseconds)" >> "$ARMED"
    break
  fi
done

if [ -f data/math-proof-stageP.json ]; then
  /root/miniconda3/bin/python -u tools/eval_planning.py \
    --model data/math-proof-stageP.json --persona /root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json \
    --probe data/planning-v1/planning.probe.jsonl \
    --out eval/stageP-planning-fixed.json || echo "P_PLANNING_RESCORE_FAILED"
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
echo "STAGE_L_ONLY_DONE $(date -Iseconds)"
echo "done $(date -Iseconds)" > "$DONE"
