#!/usr/bin/env bash
# Run after the clean probe finishes. The run directory holds the frozen tools, cases and input lock.
set -euo pipefail
run=$(realpath "$1")
cd "$run"
python=/root/miniconda3/bin/python
persona=/root/runs/elementary-20m-runs/persona.json
probe="$run/out/clean-twohop"
model="$probe/probe.json"
test -s "$probe/input-lock.json" && test -s "$model.meta.json"
test "$(tail -n 1 logs/clean-twohop.log | cut -d= -f1)" = finished_at
score() {
    local name=$1 cases=$2 pack=$3
    shift 3
    "$python" -u scripts/eval_binding_multihop.py --model "$model" --persona "$persona" \
        --tools "$run/tools" --pack "$pack" --cases "$cases" --out "raw/$name" \
        --device cuda --batch-size 32 --tokens 64 "$@"
}
score train-fit "$probe/fit.jsonl" paired
score seen data/eval-seen.jsonl paired
score held data/eval-holdout.jsonl paired
score binding-held diagnostics/holdout-pool.jsonl binding
score binding-trainpool diagnostics/train-pool.jsonl binding
"$python" -u scripts/eval_multihop_matrix.py eval --model "$model" \
    --persona "$persona" --cases matrix/cases.jsonl --out raw/matrix-probe
"$python" -u scripts/eval_multihop_matrix.py eval --model /root/runs/elementary-20m/init.json \
    --persona "$persona" --cases matrix/cases.jsonl --out raw/matrix-random-init
date -Is
