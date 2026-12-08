#!/usr/bin/env bash
set -euo pipefail
if (( $# < 8 )); then
  echo "usage: bash run_bridge_gpu.sh preflight|launch|rescore INIT INIT_SHA DATA SCORER LOCK LOCK_SHA FRESH_OUT [other run_bridge_stage flags]" >&2
  exit 2
fi
here=$(cd "$(dirname "$0")" && pwd)
a=/root/autodl-tmp/multihop-clean-20261201
cmd=("$1" --init "$2" --expected-sha "$3" --bridge "$4" --bridge-scorer "$5" --bridge-lock "$6" --bridge-lock-sha "$7" --out "$8")
shift 8
exec /root/miniconda3/bin/python -u "$here/run_bridge_stage.py" "${cmd[@]}" --a "$a" \
  --char "$a/course/char-diagnostic-v1" --c-pkg /root/autodl-tmp/char-tools-continuation-20261202-pkg-v2 \
  --persona /root/runs/elementary-20m-runs/persona.json --replay "$a/replay/public-info-proof-v2.jsonl" "$@"
