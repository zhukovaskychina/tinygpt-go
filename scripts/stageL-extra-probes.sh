#!/usr/bin/env bash
# evalL only covers needle recall + six abilities. L also mixed 3000 planning
# trajectories, so its protocol and planning probes must be measured too.
# Waits for evalL's gate file, then runs both probes on the L checkpoint.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1

waited=0
while [ ! -f eval/stageL-gate.json ]; do
  sleep 30
  waited=$((waited + 30))
  if [ "$waited" -ge 28800 ]; then
    echo "EXTRA_PROBES_TIMEOUT $(date -Iseconds)"
    exit 0
  fi
done

if [ ! -f data/math-proof-stageL.json ]; then
  echo "NO_STAGE_L_CHECKPOINT $(date -Iseconds)"
  exit 0
fi

/root/miniconda3/bin/python -u tools/eval_mcp_format_probe.py \
  --model data/math-proof-stageL.json \
  --persona /root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json \
  --tools tools \
  --mcp data/mcp-v2/probe/tools.probe.jsonl \
  --format data/format-v2/probe/format.probe.jsonl \
  --out eval/stageL-protocol-probe.json || echo "PROTOCOL_PROBE_FAILED"

/root/miniconda3/bin/python -u tools/eval_planning.py \
  --model data/math-proof-stageL.json \
  --persona /root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json \
  --probe data/planning-v1/planning.probe.jsonl \
  --out eval/stageL-planning.json || echo "PLANNING_PROBE_FAILED"

echo "STAGE_L_EXTRA_PROBES_DONE $(date -Iseconds)"
