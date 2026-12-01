#!/usr/bin/env bash
# Download the direct-target size-complexity checkpoint and evaluate four sets.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
REMOTE="/root/runs/scx-direct"
OUT="out/reasoning-expansion/scx-direct-gpu"
K="data/reasoning-diagnostics/size-complexity-v1"
P="data/persona/rabbit.json"
B="out/reasoning-expansion/real-bigvocab-gpu/tinygpt.exe"

mkdir -p "$OUT"
ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
  "cd $REMOTE && xz -c -6 out/scx-direct-50k.json > out/scx-direct-50k.json.xz"
scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$HOST:$REMOTE/out/scx-direct-50k.json.xz" "$OUT/"
xz -dc "$OUT/scx-direct-50k.json.xz" > "$OUT/scx-direct-50k.json"

run() {
  local tag=$1 cases=$2
  "$B" eval-reasoning -model "$OUT/scx-direct-50k.json" -cases "$cases" \
    -training "$K/train.jsonl" -persona "$P" -answer-format direct -tokens 16 \
    -out "$OUT/$tag.raw.json" > "$OUT/$tag.log" 2>&1
}

run dev "$K/dev.jsonl" &
run test "$K/test.jsonl" &
wait
run public "data/reasoning-expansion/v2/size-test.proof.jsonl" &
run trainprobe "out/reasoning-expansion/size-complexity-gpu/train-probe500.jsonl" &
wait

python -I - "$OUT" <<'PY'
import json, sys
from collections import Counter, defaultdict
out = sys.argv[1]
for tag in ("trainprobe", "dev", "test", "public"):
    r = json.load(open(f"{out}/{tag}.raw.json", encoding="utf-8-sig"))
    res = r["results"]
    by = defaultdict(lambda: [0, 0])
    for x in res:
        k = x["case"].get("template", "?")
        by[k][1] += 1
        by[k][0] += 1 if x.get("correct") else 0
    print(f"{tag:10s} {sum(1 for x in res if x.get('correct'))}/{len(res)} "
          f"byfact={dict(sorted(by.items()))} pred={dict(Counter(x.get('predicted') for x in res))}")
PY
