#!/usr/bin/env bash
# Download the five GPU dose checkpoints and evaluate them with the Go evaluator.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
REMOTE="/root/runs/name-pool-dose"
OUT="out/reasoning-expansion/name-pool-dose-gpu"
PKG="data/reasoning-diagnostics/name-pool-dose-v1"
V2="data/reasoning-diagnostics/name-pool-scaling-v2"
CAP="data/reasoning-diagnostics/name-pool-capacity-v1"
PERSONA="data/reasoning-single-fact-semantic/v2/persona.json"
TRAIN="data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
GO="C:/Users/zx187/.cache/codex-runtimes/go1.27.0/bin/go.exe"
ARMS=(dose008 dose040 dose160 dose640 dose3200)

mkdir -p "$OUT"
"$GO" build -o "$OUT/tinygpt.exe" .

for arm in "${ARMS[@]}"; do
  ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
    "cd $REMOTE && xz -c -6 out/$arm.json > out/$arm.json.xz"
  scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$HOST:$REMOTE/out/$arm.json.xz" "$OUT/$arm.json.xz"
  xz -dc "$OUT/$arm.json.xz" > "$OUT/$arm.json"
done

sha256sum "$OUT"/dose*.json | tee "$OUT/checkpoints.sha256"

eval_set() {
  local arm=$1 name=$2 cases=$3 training=$4
  "$OUT/tinygpt.exe" eval-reasoning -model "$OUT/$arm.json" -cases "$cases" \
    -training "$training" -persona "$PERSONA" -answer-format direct -tokens 16 \
    -out "$OUT/$arm-$name.raw.json" > "$OUT/$arm-$name.log" 2>&1
}

for arm in "${ARMS[@]}"; do
  eval_set "$arm" "fit" "$PKG/fit-probe.$arm.jsonl" "$PKG/train.$arm.jsonl"
  eval_set "$arm" "synthetic-holdout" "$V2/new-name-holdout.direct.jsonl" "$TRAIN"
  eval_set "$arm" "real-name-holdout" "$CAP/real-name-holdout.direct.jsonl" "$TRAIN"
  eval_set "$arm" "public-anchor-four-directions" "data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl" "$TRAIN"
  eval_set "$arm" "public-size-unknown" "data/reasoning-diagnostics/answer-only-values-v2/old-size-unknown-regression.direct.jsonl" "$TRAIN"
  eval_set "$arm" "public-information-regression" "data/reasoning-diagnostics/answer-only-values-v2/information-regression.direct.jsonl" "$TRAIN"
done

python -I - "$OUT" <<'PY'
import json, sys
from collections import Counter
out = sys.argv[1]
sets = ["fit", "synthetic-holdout", "real-name-holdout",
        "public-anchor-four-directions", "public-size-unknown", "public-information-regression"]
print(f"{'arm':10s} " + " ".join(f"{s:>28s}" for s in sets))
for arm in ("dose008", "dose040", "dose160", "dose640", "dose3200"):
    cells = []
    for s in sets:
        r = json.load(open(f"{out}/{arm}-{s}.raw.json", encoding="utf-8-sig"))
        res = r["results"]
        cells.append(f"{sum(1 for x in res if x.get('correct'))}/{len(res)}")
    print(f"{arm:10s} " + " ".join(f"{c:>28s}" for c in cells))
for arm in ("dose008", "dose040", "dose160", "dose640", "dose3200"):
    r = json.load(open(f"{out}/{arm}-synthetic-holdout.raw.json", encoding="utf-8-sig"))
    print(arm, "pred:", dict(Counter(x["predicted"] for x in r["results"])))
PY
