#!/usr/bin/env bash
# L0 copy-expand 的 GPU 训练入口。只在 GPU/独立环境运行；本机不跑训练。
#
# 用法（在仓库根目录）：
#   bash scripts/train-l0-copy-expand-gpu.sh
#   STEPS=10000 BATCH=128 LR=0.0003 bash scripts/train-l0-copy-expand-gpu.sh
#
# 输出：
#   out/l0-copy-expand/train.log
#   out/l0-copy-expand/l0-copy-expand.json
#   out/l0-copy-expand/l0-copy-expand.tgpt
#   out/l0-copy-expand/l0-copy-expand.json.stepNNNN.json（每 2000 步）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python}"
# AutoDL 的非交互 SSH 往往没有 conda 在 PATH；有就自动回退。
if ! command -v "$PYTHON" >/dev/null 2>&1 && [ -x /root/miniconda3/bin/python ]; then
  PYTHON=/root/miniconda3/bin/python
fi
RUN="${RUN:-out/l0-copy-expand}"
DATA="${DATA:-data/l0-copy-expand/v1/train-all.jsonl}"
INIT_TGPT="${INIT_TGPT:-weights/tinygpt-base-v2-f64.tgpt}"
MANIFEST="${MANIFEST:-data/l0-copy-expand/v1/manifest.json}"
EXPECTED_MANIFEST="c8e6dfca26c00595b3d3ce4e44e7f73be6eb5f807b00218687305cec096784ab"
STEPS="${STEPS:-10000}"
BATCH="${BATCH:-128}"
LR="${LR:-0.0003}"
SEED="${SEED:-42}"
DTYPE="${DTYPE:-f32}"

command -v "$PYTHON" >/dev/null 2>&1 || { echo "missing python: $PYTHON" >&2; exit 1; }
[ -f "$DATA" ] || { echo "missing data: $DATA" >&2; exit 1; }
[ -f "$INIT_TGPT" ] || { echo "missing init: $INIT_TGPT" >&2; exit 1; }
[ -f "$MANIFEST" ] || { echo "missing manifest: $MANIFEST" >&2; exit 1; }
if [ -e "$RUN" ]; then
  echo "refusing to overwrite existing run: $RUN" >&2
  exit 1
fi
got="$(sha256sum "$MANIFEST" | awk '{print $1}')"
[ "$got" = "$EXPECTED_MANIFEST" ] || {
  echo "manifest sha mismatch: got $got want $EXPECTED_MANIFEST" >&2
  exit 1
}

mkdir -p "$RUN"
LOG="$RUN/train.log"
INIT_JSON="$RUN/init.json"
OUT_JSON="$RUN/l0-copy-expand.json"
OUT_TGPT="$RUN/l0-copy-expand.tgpt"

nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || true
echo "run=$RUN data=$DATA init=$INIT_TGPT steps=$STEPS batch=$BATCH lr=$LR seed=$SEED" | tee "$LOG"

# torch_train.py 只读 JSON init；从 .tgpt 生成一份等价 JSON（f64 .tgpt 逐位保留）。
"$PYTHON" -I - "$INIT_TGPT" "$INIT_JSON" <<'PY'
import json
import sys

sys.path.insert(0, "tools")
import tgpt_weights

header, weights = tgpt_weights.read(sys.argv[1])
payload = {
    "version": header["model_version"],
    "config": header["config"],
    "vocabulary": header["vocabulary"],
    "weights": list(weights),
}
with open(sys.argv[2], "w", encoding="utf-8") as fh:
    json.dump(payload, fh)
print(f"init_json={sys.argv[2]} params={len(weights)} dtype={header['dtype']}")
PY

"$PYTHON" -u tools/torch_train.py \
  --init "$INIT_JSON" \
  --data "$DATA" \
  --out "$OUT_JSON" \
  --persona data/persona/rabbit.json \
  --steps "$STEPS" --batch "$BATCH" --lr "$LR" --seed "$SEED" \
  --max-seq 768 --log-every 100 --save-every 2000 --device cuda \
  2>&1 | tee -a "$LOG"

"$PYTHON" -I tools/tgpt_weights.py convert "$OUT_JSON" "$OUT_TGPT" --dtype "$DTYPE" | tee -a "$LOG"

echo "saved_json=$OUT_JSON"
echo "saved_tgpt=$OUT_TGPT"
sha256sum "$OUT_JSON" "$OUT_TGPT" "$LOG" | tee -a "$LOG"
