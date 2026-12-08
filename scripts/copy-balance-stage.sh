#!/usr/bin/env bash
# Formal token-balanced copy stage (v2 recipe) from the clean Stage P base.
#
# - mix: full frozen replay corpus + 25-30% copy characters (built and validated
#   before training; manifest freezes SHA256s);
# - train in 15k-step chunks so the six-ability gate and held-out copy probes
#   run between chunks; stop as soon as every acceptance line is met;
# - no autoshutdown sentinel: this run is supervised.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT" || exit 1
PY=/root/miniconda3/bin/python
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
BASE=data/math-proof-stageP.json
MIX=data/copy-balance-v1/train/balanced-copy.train.jsonl
MANIFEST=data/copy-balance-v1/manifest.json
COPYV1=data/copy-v1
SELECT=data/select-copy-v1
CHUNK_STEPS=15000
CHUNKS=5

say() { echo "[$(date -Iseconds)] $*"; }

say "COPY_BALANCE_START base=$BASE"
say "gpu: $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

# 1. Build the token-balanced mix once.
if [ ! -f "$MIX" ]; then
  $PY -u tools/build_balanced_copy_mix.py \
    --replay /root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl \
    --select-copy "$SELECT/train/select-copy.train.jsonl" \
    --copy-v1 "$COPYV1/train/copy.train.jsonl" \
    --out "$MIX" --manifest "$MANIFEST" --seed 20261230 \
    || { say COPY_BALANCE_BUILD_FAILED; exit 1; }
fi
say "mix ready: $(cat "$MANIFEST" | tr -d '\n' | head -c 400)"

# 2. Full-encoder validation gate.
$PY -u tools/validate_copy_balance.py --data "$MIX" --model "$BASE" \
  --persona "$PERSONA" --tools tools --max-seq 4096 \
  --out eval/copybal-validate.json \
  || { say COPY_BALANCE_VALIDATE_FAILED; exit 1; }
say "validation ok"

# 3. Baseline copy probes on the base checkpoint.
if [ ! -f eval/copybal-base-copy.json ]; then
  $PY -u tools/eval_copy_probe.py --model "$BASE" --persona "$PERSONA" \
    --probe "$COPYV1/probe/copy.probe.jsonl" --out eval/copybal-base-copy.json \
    || say BASE_COPY_PROBE_FAILED
fi
if [ ! -f eval/copybal-base-select.json ]; then
  $PY -u tools/eval_copy_probe.py --model "$BASE" --persona "$PERSONA" \
    --probe "$SELECT/probe/select-copy.probe.jsonl" --out eval/copybal-base-select.json \
    || say BASE_SELECT_PROBE_FAILED
fi
say "baseline probes done"

# 4. Chunked training with gate + held-out probes between chunks.
INIT=$BASE
FINAL=""
ACCEPTED=""
for chunk in $(seq 1 "$CHUNKS"); do
  OUT=data/copybal-chunk${chunk}.json
  if [ ! -f "$OUT" ]; then
    say "chunk $chunk train init=$INIT steps=$CHUNK_STEPS"
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    $PY -u tools/torch_train.py --init "$INIT" --data "$MIX" --out "$OUT" \
      --persona "$PERSONA" --steps "$CHUNK_STEPS" --batch 8 --lr 5e-5 \
      --seed $((20261230 + chunk)) --log-every 200 --save-every 3000 \
      --max-seq 4096 --device cuda --answer-aux-weight 0.5 \
      --sampler rows --alibi \
      || { say "CHUNK_${chunk}_TRAIN_FAILED"; break; }
  fi
  if [ ! -f "$OUT" ]; then
    say "CHUNK_${chunk}_NO_CHECKPOINT"
    break
  fi
  FINAL=$OUT
  say "chunk $chunk training finished"

  $PY -u tools/eval_copy_probe.py --model "$OUT" --persona "$PERSONA" \
    --probe "$COPYV1/probe/copy.probe.jsonl" \
    --out eval/copybal-chunk${chunk}-copy.json || say "CHUNK_${chunk}_COPY_EVAL_FAILED"
  $PY -u tools/eval_copy_probe.py --model "$OUT" --persona "$PERSONA" \
    --probe "$SELECT/probe/select-copy.probe.jsonl" \
    --out eval/copybal-chunk${chunk}-select.json || say "CHUNK_${chunk}_SELECT_EVAL_FAILED"
  $PY -u tools/eval_six_abilities.py --model "$OUT" --data-dir "$EVAL_DIR" \
    --persona "$PERSONA" --tools tools --device cuda \
    --sets math,reasoning,chat,chat_mt,essay,tools,cot \
    --dump-pred eval/copybal-chunk${chunk}.pred.jsonl \
    --out eval/copybal-chunk${chunk}-greedy.json || say "CHUNK_${chunk}_GREEDY_FAILED"
  $PY -u tools/six_ability_gate.py --candidate eval/copybal-chunk${chunk}-greedy.json \
    --max-drop 5 --json-out eval/copybal-chunk${chunk}-gate.json || true

  if [ -f eval/copybal-chunk${chunk}-copy.json ] \
     && [ -f eval/copybal-chunk${chunk}-select.json ] \
     && [ -f eval/copybal-chunk${chunk}-gate.json ]; then
    if $PY tools/check_copy_acceptance.py \
      --copy eval/copybal-chunk${chunk}-copy.json \
      --select eval/copybal-chunk${chunk}-select.json \
      --gate eval/copybal-chunk${chunk}-gate.json \
      --prev-gate eval/stageP-gate.json \
      --json-out eval/copybal-chunk${chunk}-accept.json; then
      ACCEPTED=$chunk
      say "COPY_BALANCE_ACCEPTED chunk=$chunk checkpoint=$OUT"
      break
    fi
  fi
  INIT=$OUT
done

# 5. Best-decoding six-ability report on the final checkpoint.
if [ -n "$FINAL" ] && [ -f "$FINAL" ]; then
  $PY -u tools/eval_six_abilities.py --model "$FINAL" --data-dir "$EVAL_DIR" \
    --persona "$PERSONA" --tools tools --device cuda \
    --sets math,reasoning,chat,chat_mt,essay,tools,cot \
    --repetition-penalty 1.3 --no-repeat-ngram 4 \
    --dump-pred eval/copybal-best.pred.jsonl --out eval/copybal-best.json \
    || say COPY_BALANCE_BEST_FAILED
fi

say "COPY_BALANCE_STAGE_DONE final=$FINAL accepted=${ACCEPTED:-none}"
