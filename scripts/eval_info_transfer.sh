#!/usr/bin/env bash
# Download the info-transfer checkpoints and evaluate the information splits with Go.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
REMOTE="/root/runs/info-transfer"
OUT="out/reasoning-expansion/info-transfer-gpu"
PKG="data/reasoning-diagnostics/info-transfer-v1"
PERSONA="data/reasoning-single-fact-semantic/v2/persona.json"
GO="C:/Users/zx187/.cache/codex-runtimes/go1.27.0/bin/go.exe"
STEPS=(2500 5000 10000)

mkdir -p "$OUT"
"$GO" build -o "$OUT/tinygpt.exe" .

for s in "${STEPS[@]}"; do
  ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
    "cd $REMOTE && xz -c -6 out/info-$s.json > out/info-$s.json.xz"
  scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$HOST:$REMOTE/out/info-$s.json.xz" "$OUT/info-$s.json.xz"
  xz -dc "$OUT/info-$s.json.xz" > "$OUT/info-$s.json"
done

for s in "${STEPS[@]}"; do
  for split in dev test; do
    "$OUT/tinygpt.exe" eval-reasoning -model "$OUT/info-$s.json" \
      -cases "$PKG/$split.information.proof.jsonl" -training "$PKG/train.information.proof.jsonl" \
      -persona "$PERSONA" -answer-format proof -tokens 48 \
      -out "$OUT/info-$s-$split.raw.json" > "$OUT/info-$s-$split.log" 2>&1
  done
done

python -I - "$OUT" <<'PY'
import json, sys
from collections import Counter, defaultdict
out = sys.argv[1]
for s in (2500, 5000, 10000):
    for split in ("dev", "test"):
        r = json.load(open(f"{out}/info-{s}-{split}.raw.json", encoding="utf-8-sig"))
        res = r["results"]
        correct = sum(1 for x in res if x.get("correct"))
        by_cat = defaultdict(lambda: [0, 0])
        for x in res:
            cat = x["case"].get("category", "?")
            by_cat[cat][1] += 1
            by_cat[cat][0] += 1 if x.get("correct") else 0
        cats = " ".join(f"{cat}={c}/{n}" for cat, (c, n) in sorted(by_cat.items()))
        print(f"steps={s:5d} {split:4s} {correct}/{len(res)}  {cats}")
PY
