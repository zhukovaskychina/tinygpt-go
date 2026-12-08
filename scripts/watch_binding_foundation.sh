#!/usr/bin/env bash
# Evaluate atomically published snapshots. Keep all raw rows and stop if the trainer disappears.
set -euo pipefail
cd "$(realpath "$1")"
trainer_pid=$2
python=/root/miniconda3/bin/python
persona=/root/runs/elementary-20m-runs/persona.json
folder=out/binding-foundation-v1
dest=raw/binding-foundation
mkdir "$dest"
wait_for() {
    while ! test -s "$1"; do
        if ! ps -p "$trainer_pid" -o stat= | grep -Eq '[RSDT]'; then
            echo "trainer ended before $1"
            exit 2
        fi
        sleep 10
    done
}
panel() {
    local model=$1 key=$2
    echo "panel=$key started_at=$(date -Is)"
    "$python" -u course/verified/eval_binding_multihop.py --model "$model" --persona "$persona" \
        --cases diagnostics/holdout-pool.jsonl --tools "$PWD/tools" --pack binding \
        --hops 1,2,3 --groups-per-cell 6 --out "$dest/$key-binding" --device cuda --batch-size 8 --tokens 64
}
matrix() {
    "$python" -u scripts/eval_multihop_matrix.py eval --model "$1" --persona "$persona" \
        --cases matrix/cases.jsonl --out "$dest/$2-matrix" --device cuda --batch-size 8
}
panel /root/runs/elementary-20m-runs/run1.json run1
for step in 1000 2000 4000 6000 8000; do
    model="$folder/candidate.step$step.json"
    wait_for "$model.meta.json"
    panel "$model" "step$step"
    if test "$step" = 2000 || test "$step" = 6000; then matrix "$model" "step$step"; fi
done
wait_for "$folder/run.json"
model="$folder/candidate.json"
test -s "$model.meta.json"
matrix "$model" final
"$python" -u course/verified/eval_partner_retrieval.py eval --model "$model" --persona "$persona" \
    --tools "$PWD/tools" --selection partner-eval --out "$dest/final-partner" --device cuda --batch-size 32
for entry in 'binding diagnostics/holdout-pool.jsonl hard-held' 'binding diagnostics/train-pool.jsonl hard-trainpool' \
             'paired data/eval-holdout.jsonl paired-held' 'paired data/eval-seen.jsonl paired-pool'; do
    read -r pack cases name <<< "$entry"
    "$python" -u course/verified/eval_binding_multihop.py --model "$model" --persona "$persona" \
        --tools "$PWD/tools" --pack "$pack" --cases "$cases" --out "$dest/final-$name" \
        --device cuda --batch-size 32 --tokens 64
done
echo "finished_at=$(date -Is)"
