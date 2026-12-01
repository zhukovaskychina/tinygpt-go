#!/usr/bin/env bash
# Download both pilot checkpoints and compare direct vs trace on the same dev rows.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST="root@connect.cqa1.seetacloud.com"
PORT=33090
REMOTE="/root/runs/trace-pilot"
OUT="out/reasoning-expansion/trace-pilot"
PKG="data/reasoning-diagnostics/brute-force-trace-pilot-v1"
PERSONA="data/reasoning-single-fact-semantic/v2/persona.json"
GO="C:/Users/zx187/.cache/codex-runtimes/go1.27.0/bin/go.exe"

mkdir -p "$OUT"
"$GO" build -o "$OUT/tinygpt.exe" .

for arm in direct trace; do
  scp -i "$KEY" -P "$PORT" -o BatchMode=yes "$HOST:$REMOTE/out/$arm-20k.json" "$OUT/$arm-20k.json"
done
sha256sum "$OUT"/direct-20k.json "$OUT"/trace-20k.json | tee "$OUT/checkpoints.sha256"

for arm in direct trace; do
  "$OUT/tinygpt.exe" eval-reasoning -model "$OUT/$arm-20k.json" -cases "$PKG/direct/dev.jsonl" \
    -training "$PKG/$arm/train.jsonl" -persona "$PERSONA" -answer-format direct -tokens 128 \
    -limit 2000 -out "$OUT/$arm-dev.raw.json" > "$OUT/$arm-dev.log" 2>&1
done

python -I - "$OUT" <<'PY'
import json, re, sys
from collections import Counter
out = sys.argv[1]
STEP = re.compile(r"(-?\d+)([+\-×÷])(-?\d+)=(-?\d+)")


def check(step):
    s = step.strip()
    for p in ("先按整数算", "先算", "x=", "y=", "2x=", "2y="):
        if s.startswith(p):
            s = s[len(p):]
            break
    m = STEP.fullmatch(s)
    if not m:
        return None
    a, op, b, c = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
    if op == "+": v = a + b
    elif op == "-": v = a - b
    elif op == "×": v = a * b
    else:
        if b == 0 or a % b: return False
        v = a // b
    return v == c


for arm in ("direct", "trace"):
    r = json.load(open(f"{out}/{arm}-dev.raw.json", encoding="utf-8-sig"))
    res = r["results"]
    correct = sum(1 for x in res if x.get("correct"))
    fmt = sum(1 for x in res if not x.get("unknown_chars") and x.get("predicted"))
    stop = sum(1 for x in res if x.get("stop_reason") == "stop")
    print(f"{arm}: answer {correct}/{len(res)}  format {fmt}/{len(res)}  stop {stop}/{len(res)}")
    if arm == "trace":
        valid = 0
        correct_if_valid = 0
        for x in res:
            gen = x.get("generated", "")
            if not gen.startswith("推导：") or "；答案：" not in gen:
                continue
            body, ans = gen[5:].rsplit("；答案：", 1)
            steps = [s for s in body.split("；") if check(s) is not None]
            if steps and all(check(s) for s in steps):
                valid += 1
                if x.get("correct"):
                    correct_if_valid += 1
        print(f"trace: valid trace {valid}/{len(res)}  answer correct when valid {correct_if_valid}/{valid if valid else 0}")
        print("trace pred:", dict(Counter(x.get("predicted") for x in res)))
PY
