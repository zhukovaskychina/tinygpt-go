#!/usr/bin/env bash
# First mixed checkpoint for entity binding and short-chain judgements.
set -euo pipefail
run=$(realpath "$1")
cd "$run"
python=/root/miniconda3/bin/python
persona=/root/runs/elementary-20m-runs/persona.json
init=/root/runs/elementary-20m-runs/run1.json
out="$run/out/binding-foundation-v1"
test ! -e "$out"
echo "started_at=$(date -Is) phase=verify"
sha256sum --check <<'HASHES'
cf015266fb6131b8534c7c57548dc11a780e985980d7dbcce7ebeac3f61b1297  replay/replay.jsonl
6529fc9ba103cc74cd0c106047d7d70c0b8a41cfe8bb0bb774f551bb33ef8287  curriculum/train-binding.jsonl
fe52370d86e48bf5aea5e17fd8a99dbaf18257777c665e091f20b8f5ae171628  partner/train.jsonl
f3463781666969a2505e2a4275205b29111dd281a573f3446d3bb14315c3ebdf  curriculum/train-hops1.jsonl
7b18124c4663e18bc6fefaab473068859978c0f25f548628131f96f4f436aefc  curriculum/train-hops2.jsonl
ca9f444c2066c97991b9349d0d66238a1747e0d09ab51ad7c9b3afb4ff4497a5  matrix/cases.jsonl
8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888  /root/runs/elementary-20m-runs/persona.json
d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e  /root/runs/elementary-20m-runs/run1.json
HASHES
sha256sum "$python" course/scripts/train_binding_course.py tools/*.py matrix/cases.jsonl \
    partner-eval/*.json* diagnostics/*jsonl data/eval-*.jsonl > logs/binding-foundation-inputs.sha256
exec "$python" -u course/scripts/train_binding_course.py --init "$init" --persona "$persona" --tools "$run/tools" \
    --new curriculum/train-binding.jsonl --new partner/train.jsonl \
    --new curriculum/train-hops1.jsonl --new curriculum/train-hops2.jsonl --weights 30,35,15,20 \
    --replay replay/replay.jsonl --out-dir "$out" --batch 120 --steps 10000 --lr 0.0001 \
    --seed 42 --log-every 250 --save-every 1000 --device cuda --amp
