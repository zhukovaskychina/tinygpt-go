#!/usr/bin/env bash
# L0 行政区实体小课程：plain / marked 各训一次。只在 GPU/独立环境运行。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python}"
if ! command -v "$PYTHON" >/dev/null 2>&1 && [ -x /root/miniconda3/bin/python ]; then
  PYTHON=/root/miniconda3/bin/python
fi
STYLES="${STYLES:-plain marked}"
STEPS="${STEPS:-2000}"
BATCH="${BATCH:-128}"
LR="${LR:-0.0003}"
SEED="${SEED:-42}"
INIT_TGPT="${INIT_TGPT:-weights/tinygpt-base-v2-f64.tgpt}"
DATA_ROOT="${DATA_ROOT:-data/l0-admin-entities/v1}"
RUN_ROOT="${RUN_ROOT:-out/l0-admin-entities}"
MANIFEST="${MANIFEST:-$DATA_ROOT/manifest.json}"
EXPECTED_MANIFEST="${EXPECTED_MANIFEST:-6299f0dc8c3a6d343ed0f57ad367d6477947ba5915a597c505750edca6a30b8c}"
DTYPE="${DTYPE:-f32}"

command -v "$PYTHON" >/dev/null 2>&1 || { echo "missing python: $PYTHON" >&2; exit 1; }
[ -f "$INIT_TGPT" ] || { echo "missing init: $INIT_TGPT" >&2; exit 1; }
[ -f "$MANIFEST" ] || { echo "missing manifest: $MANIFEST" >&2; exit 1; }
got="$(sha256sum "$MANIFEST" | awk '{print $1}')"
[ "$got" = "$EXPECTED_MANIFEST" ] || { echo "manifest sha mismatch: $got" >&2; exit 1; }

mkdir -p out
INIT_JSON="$ROOT/out/init-admin.json"
if [ ! -f "$INIT_JSON" ]; then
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
fi

nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader 2>/dev/null || true

for style in $STYLES; do
  DATA="$ROOT/$DATA_ROOT/$style/train-all.jsonl"
  RUN="$ROOT/$RUN_ROOT/$style"
  [ -f "$DATA" ] || { echo "missing data: $DATA" >&2; exit 1; }
  if [ -e "$RUN" ]; then
    echo "refusing to overwrite existing run: $RUN" >&2
    exit 1
  fi
  mkdir -p "$RUN"
  LOG="$RUN/train.log"
  OUT_JSON="$RUN/model.json"
  OUT_TGPT="$RUN/model.tgpt"
  echo "style=$style data=$DATA steps=$STEPS batch=$BATCH lr=$LR seed=$SEED" | tee "$LOG"

  "$PYTHON" -u tools/torch_train.py \
    --init "$INIT_JSON" \
    --data "$DATA" \
    --out "$OUT_JSON" \
    --persona data/persona/rabbit.json \
    --steps "$STEPS" --batch "$BATCH" --lr "$LR" --seed "$SEED" \
    --max-seq 768 --log-every 100 --save-every 500 --device cuda \
    2>&1 | tee -a "$LOG"

  "$PYTHON" -I tools/tgpt_weights.py convert "$OUT_JSON" "$OUT_TGPT" --dtype "$DTYPE" | tee -a "$LOG"
  echo "saved_json=$OUT_JSON"
  echo "saved_tgpt=$OUT_TGPT"
  sha256sum "$OUT_JSON" "$OUT_TGPT" "$LOG" | tee -a "$LOG"
done
