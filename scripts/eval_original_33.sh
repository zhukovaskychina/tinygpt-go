#!/usr/bin/env bash
# Evaluate the original public 33% sets with the baseline and this session's checkpoints.
set -euo pipefail
cd "$(dirname "$0")/.."

B="out/reasoning-expansion/real-bigvocab-gpu/tinygpt.exe"
P="data/persona/rabbit.json"
V2="data/reasoning-expansion/v2"
O="out/reasoning-expansion/original-33-eval"
mkdir -p "$O"

run() {
  local tag=$1 model=$2 cases=$3 training=$4 fmt=$5
  "$B" eval-reasoning -model "$model" -cases "$cases" -training "$training" \
    -persona "$P" -answer-format "$fmt" -tokens 64 -out "$O/$tag.raw.json" > "$O/$tag.log" 2>&1
}

# 1. Production baseline, canonical proof protocol.
run baseline-size-proof out/reasoning-4k.json "$V2/size-test.proof.jsonl" "$V2/size-train.proof.jsonl" proof
run baseline-info-proof out/reasoning-4k.json "$V2/information-test.proof.jsonl" "$V2/information-train.proof.jsonl" proof

# 2. Production baseline, direct protocol.
run baseline-size-direct out/reasoning-4k.json "$V2/size-test.direct.jsonl" "$V2/size-train.proof.jsonl" direct
run baseline-info-direct out/reasoning-4k.json "$V2/information-test.direct.jsonl" "$V2/information-train.proof.jsonl" direct

# 3. This session: comparison model, direct protocol.
run warm-size-direct out/reasoning-expansion/real-bigvocab-gpu/warm-realall-5k.json "$V2/size-test.direct.jsonl" "$V2/size-train.proof.jsonl" direct

# 4. This session: info-transfer model, proof protocol.
run xfer-info-proof out/reasoning-expansion/info-transfer-gpu/info-10000.json "$V2/information-test.proof.jsonl" "$V2/information-train.proof.jsonl" proof

# 5. Parallel session: in-task info 20k, direct protocol.
run peer-info20k-direct out/reasoning-expansion/real-entity-information-v1/info-warm-20000.json "$V2/information-test.direct.jsonl" "$V2/information-train.proof.jsonl" direct

python -I - "$O" <<'PY'
import json, sys
from collections import Counter, defaultdict
out = sys.argv[1]
tags = ["baseline-size-proof", "baseline-info-proof", "baseline-size-direct", "baseline-info-direct",
        "warm-size-direct", "xfer-info-proof", "peer-info20k-direct"]
for tag in tags:
    r = json.load(open(f"{out}/{tag}.raw.json", encoding="utf-8-sig"))
    res = r["results"]
    correct = sum(1 for x in res if x.get("correct"))
    parsed = sum(1 for x in res if x.get("predicted"))
    stopped = sum(1 for x in res if x.get("stop_reason") == "stop")
    by = defaultdict(lambda: [0, 0])
    for x in res:
        d = x["case"].get("difficulty") or x["case"].get("template") or "?"
        by[str(d)][1] += 1
        by[str(d)][0] += 1 if x.get("correct") else 0
    print(f"{tag:24s} {correct}/{len(res)} parsed={parsed} stop={stopped} pred={dict(Counter(x.get('predicted') for x in res))}")
PY
