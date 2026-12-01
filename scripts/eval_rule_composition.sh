#!/usr/bin/env bash
# Download E06 checkpoints and evaluate seen vs held-out operator pairs.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
REMOTE="/root/runs/e06"
OUT="out/reasoning-expansion/rule-composition-gpu"
PKG="data/reasoning-diagnostics/rule-composition-v1"
PERSONA="data/reasoning-single-fact-semantic/v2/persona.json"
GO="C:/Users/zx187/.cache/codex-runtimes/go1.27.0/bin/go.exe"
STEPS=(5000 20000)

mkdir -p "$OUT"
"$GO" build -o "$OUT/tinygpt.exe" .

for s in "${STEPS[@]}"; do
  ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST" \
    "cd $REMOTE && xz -c -6 out/e06-$s.json > out/e06-$s.json.xz"
  scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$HOST:$REMOTE/out/e06-$s.json.xz" "$OUT/e06-$s.json.xz"
  xz -dc "$OUT/e06-$s.json.xz" > "$OUT/e06-$s.json"
done

for s in "${STEPS[@]}"; do
  for split in seen-combos heldout-combos; do
    "$OUT/tinygpt.exe" eval-reasoning -model "$OUT/e06-$s.json" \
      -cases "$PKG/$split.test.jsonl" -training "$PKG/train.jsonl" \
      -persona "$PERSONA" -answer-format direct -tokens 16 \
      -out "$OUT/e06-$s-$split.raw.json" > "$OUT/e06-$s-$split.log" 2>&1
  done
done

python -I - "$OUT" <<'PY'
import json, sys
from collections import Counter, defaultdict
out = sys.argv[1]
for s in (5000, 20000):
    for split in ("seen-combos", "heldout-combos"):
        r = json.load(open(f"{out}/e06-{s}-{split}.raw.json", encoding="utf-8-sig"))
        res = r["results"]
        correct = sum(1 for x in res if x.get("correct"))
        combo_name = {0: ">>", 1: ">=", 2: "><", 3: "=>", 4: "==", 5: "=<", 6: "<>", 7: "<=", 8: "<<"}
        by = defaultdict(lambda: [0, 0])
        for x in res:
            t = combo_name.get(x["case"].get("template"), "?")
            by[t][1] += 1
            by[t][0] += 1 if x.get("correct") else 0
        combos = " ".join(f"{t}={c}/{n}" for t, (c, n) in sorted(by.items()))
        print(f"steps={s:5d} {split:16s} {correct}/{len(res)}  {combos}")
        print(f"    pred={dict(Counter(x.get('predicted') for x in res))}")
PY
