#!/usr/bin/env bash
# Math proof v2: two-stage SFT from the v11 checkpoint.
# A: proof rows + 40% old-ability replay.
# B: direct rows + 10% proof + 40% replay.
set -euo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
INIT=/root/autodl-tmp/p0-pilot-20261206-dpo-v10/data/p0-pilot-run11.json
MIX=/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl
PERSONA=/root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json
EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval
TOOLS=$ROOT/tools
DATA=$ROOT/data
EVAL=$ROOT/eval
OUT_A=$DATA/math-proof-stageA.json
OUT_B=$DATA/math-proof-stageB.json
LOG_A=/root/runs/math-proof-v2-stageA.log
LOG_B=/root/runs/math-proof-v2-stageB.log
STAGE_A=$DATA/stageA.train.jsonl
STAGE_B=$DATA/stageB.train.jsonl

mkdir -p /root/runs "$DATA" "$EVAL"

case "${1:-}" in
  mix)
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/proof.train.jsonl" --direct "$DATA/direct.train.jsonl" \
      --replay "$MIX" --stage A --out "$STAGE_A" --seed 20261207
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/proof.train.jsonl" --direct "$DATA/direct.train.jsonl" \
      --replay "$MIX" --stage B --out "$STAGE_B" --seed 20261207
    head -n 2000 "$STAGE_A" > "$DATA/smoke.jsonl"
    wc -l "$STAGE_A" "$STAGE_B" "$DATA/smoke.jsonl"
    ;;
  smoke)
    /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$INIT" --data "$DATA/smoke.jsonl" --out "$DATA/smoke-stageA.json" \
      --persona "$PERSONA" --steps 20 --batch 8 --lr 5e-5 --seed 20261207 \
      --log-every 1 --save-every 1000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows
    ;;
  stageA)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$INIT" --data "$STAGE_A" --out "$OUT_A" \
      --persona "$PERSONA" --steps 3050 --batch 256 --lr 5e-5 --seed 20261207 \
      --log-every 100 --save-every 3000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      > "$LOG_A" 2>&1 &
    echo "pid=$! log=$LOG_A"
    ;;
  evalA)
    /root/miniconda3/bin/python -u "$TOOLS/diagnose_math_tools.py" \
      --model "$OUT_A" --tools "$TOOLS" --persona "$PERSONA" --parse-answer \
      --math-train /root/autodl-tmp/p0-aligned-20261206/v1/math.train.jsonl \
      --math-dev   /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl \
      --tools-train /root/autodl-tmp/p0-aligned-20261206/v1/tools.train.jsonl \
      --tools-dev   /root/autodl-tmp/p0-aligned-20261206/v1/tools.dev.jsonl \
      --math-tokens 320 --device cuda --out "$EVAL/stageA-diag.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$OUT_A" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda --sets math,reasoning,chat,tools,cot \
      --out "$EVAL/stageA-greedy.json"
    ;;
  stageB)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$OUT_A" --data "$STAGE_B" --out "$OUT_B" \
      --persona "$PERSONA" --steps 3650 --batch 256 --lr 3e-5 --seed 20261207 \
      --log-every 100 --save-every 4000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      > "$LOG_B" 2>&1 &
    echo "pid=$! log=$LOG_B"
    ;;
  evalB)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$OUT_B" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageB-greedy.pred.jsonl" \
      --out "$EVAL/stageB-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$OUT_B" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageB-best.pred.jsonl" \
      --out "$EVAL/stageB-best.json"
    /root/miniconda3/bin/python -u "$TOOLS/diagnose_math_tools.py" \
      --model "$OUT_B" --tools "$TOOLS" --persona "$PERSONA" \
      --math-train /root/autodl-tmp/p0-aligned-20261206/v1/math.train.jsonl \
      --math-dev   /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl \
      --tools-train /root/autodl-tmp/p0-aligned-20261206/v1/tools.train.jsonl \
      --tools-dev   /root/autodl-tmp/p0-aligned-20261206/v1/tools.dev.jsonl \
      --device cuda --out "$EVAL/stageB-diag.json"
    ;;
  upcycle)
    /root/miniconda3/bin/python -u "$TOOLS/upcycle_depth.py"       --init "$OUT_B" --out "$DATA/math-proof-depth18.json" --layers 18       --tools "$TOOLS" --persona "$PERSONA"
    ;;
  mixD)
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py"       --proof "$DATA/proof.train.jsonl" --direct "$DATA/direct.train.jsonl"       --replay "$MIX" --stage D --out "$DATA/stageD.train.jsonl" --seed 20261207
    ;;
  stageD)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py"       --init "$DATA/math-proof-depth18.json" --data "$DATA/stageD.train.jsonl"       --out "$DATA/math-proof-stageD.json"       --persona "$PERSONA" --steps 3050 --batch 256 --lr 3e-5 --seed 20261207       --log-every 100 --save-every 3000 --max-seq 8192 --device cuda       --answer-aux-weight 0.5 --sampler rows       > /root/runs/math-proof-v2-stageD.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageD.log"
    ;;
  evalD)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py"       --model "$DATA/math-proof-stageD.json" --data-dir "$EVAL_DIR" --persona "$PERSONA"       --tools "$TOOLS" --device cuda       --sets math,reasoning,chat,chat_mt,essay,tools,cot       --dump-pred "$EVAL/stageD-greedy.pred.jsonl" --out "$EVAL/stageD-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py"       --model "$DATA/math-proof-stageD.json" --data-dir "$EVAL_DIR" --persona "$PERSONA"       --tools "$TOOLS" --device cuda       --sets math,reasoning,chat,chat_mt,essay,tools,cot       --repetition-penalty 1.3 --no-repeat-ngram 4       --dump-pred "$EVAL/stageD-best.pred.jsonl" --out "$EVAL/stageD-best.json"
    /root/miniconda3/bin/python -u "$TOOLS/diagnose_math_tools.py"       --model "$DATA/math-proof-stageD.json" --tools "$TOOLS" --persona "$PERSONA"       --math-train /root/autodl-tmp/p0-aligned-20261206/v1/math.train.jsonl       --math-dev   /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl       --tools-train /root/autodl-tmp/p0-aligned-20261206/v1/tools.train.jsonl       --tools-dev   /root/autodl-tmp/p0-aligned-20261206/v1/tools.dev.jsonl       --device cuda --out "$EVAL/stageD-diag.json"
    ;;
  stageE)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py"       --init "$DATA/add-large-depth18.json" --data "$DATA/stageE.train.jsonl"       --out "$DATA/math-proof-stageE.json"       --persona "$PERSONA" --steps 3620 --batch 128 --lr 4e-5 --seed 20261207       --log-every 100 --save-every 3000 --max-seq 8192 --device cuda       --answer-aux-weight 0.5 --sampler rows       > /root/runs/math-proof-v2-stageE.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageE.log"
    ;;
  stageF)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py"       --init "$DATA/math-proof-stageE.json" --data "$DATA/stageF.train.jsonl"       --out "$DATA/math-proof-stageF.json"       --persona "$PERSONA" --steps 3800 --batch 128 --lr 3e-5 --seed 20261207       --log-every 100 --save-every 3000 --max-seq 8192 --device cuda       --answer-aux-weight 0.5 --sampler rows       --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay       --essay-punct-weight 3 --essay-eos-weight 4       > /root/runs/math-proof-v2-stageF.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageF.log"
    ;;
  evalF)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py"       --model "$DATA/math-proof-stageF.json" --data-dir "$EVAL_DIR" --persona "$PERSONA"       --tools "$TOOLS" --device cuda       --sets math,reasoning,chat,chat_mt,essay,tools,cot       --dump-pred "$EVAL/stageF-greedy.pred.jsonl" --out "$EVAL/stageF-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py"       --model "$DATA/math-proof-stageF.json" --data-dir "$EVAL_DIR" --persona "$PERSONA"       --tools "$TOOLS" --device cuda       --sets math,reasoning,chat,chat_mt,essay,tools,cot       --repetition-penalty 1.3 --no-repeat-ngram 4       --dump-pred "$EVAL/stageF-best.pred.jsonl" --out "$EVAL/stageF-best.json"
    /root/miniconda3/bin/python -u "$TOOLS/diagnose_math_tools.py"       --model "$DATA/math-proof-stageF.json" --tools "$TOOLS" --persona "$PERSONA"       --math-train /root/autodl-tmp/p0-aligned-20261206/v1/math.train.jsonl       --math-dev   /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl       --tools-train /root/autodl-tmp/p0-aligned-20261206/v1/tools.train.jsonl       --tools-dev   /root/autodl-tmp/p0-aligned-20261206/v1/tools.dev.jsonl       --device cuda --out "$EVAL/stageF-diag.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" --candidate "$EVAL/stageF-greedy.json" --json-out "$EVAL/stageF-gate.json" || true
    ;;
  mixG)
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/extra/proof.train.jsonl" --direct "$DATA/extra/direct.train.jsonl" \
      --replay "$MIX" --stage G --out "$DATA/stageG.train.jsonl" --seed 20261209
    wc -l "$DATA/stageG.train.jsonl"
    ;;
  stageG)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageF.json" --data "$DATA/stageG.train.jsonl" \
      --out "$DATA/math-proof-stageG.json" \
      --persona "$PERSONA" --steps 3600 --batch 128 --lr 2e-5 --seed 20261209 \
      --log-every 100 --save-every 3000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 3 --essay-eos-weight 4 \
      > /root/runs/math-proof-v2-stageG.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageG.log"
    ;;
  evalG)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageG.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageG-greedy.pred.jsonl" --out "$EVAL/stageG-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageG.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageG-best.pred.jsonl" --out "$EVAL/stageG-best.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageG-greedy.json" --json-out "$EVAL/stageG-gate.json" || true
    ;;
  packG)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageG.json data/math-proof-stageG.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageG.tgpt data/math-proof-stageG.json
    sha256sum data/math-proof-stageG.tgpt
    ls -lh data/math-proof-stageG.tgpt
    ;;
  mixH)
    cat "$DATA/tools-copy/tools.train.jsonl" "$DATA/tools-json/tools.train.jsonl" \
        "$DATA/fc/tools.train.jsonl" > "$DATA/tools-all.train.jsonl"
    rm -f "$DATA/stageH.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/tools-all.train.jsonl" --direct "$DATA/tools-all.train.jsonl" \
      --replay "$MIX" --stage H --out "$DATA/stageH.train.jsonl" --seed 20261210 \
      --extra-proof "$DATA/extra/proof.train.jsonl" --extra-rows 30000 \
      --facts "$DATA/math-facts/facts.train.jsonl"
    wc -l "$DATA/stageH.train.jsonl"
    ;;
  stageH)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageG.json" --data "$DATA/stageH.train.jsonl" \
      --out "$DATA/math-proof-stageH.json" \
      --persona "$PERSONA" --steps 2100 --batch 128 --lr 2e-5 --seed 20261210 \
      --log-every 50 --save-every 1000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 3 --essay-eos-weight 4 \
      > /root/runs/math-proof-v2-stageH.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageH.log"
    ;;
  evalH)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageH.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageH-greedy.pred.jsonl" --out "$EVAL/stageH-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageH.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageH-best.pred.jsonl" --out "$EVAL/stageH-best.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_json_fc.py" \
      --model "$DATA/math-proof-stageH.json" --persona "$PERSONA" --tools "$TOOLS" \
      --out "$EVAL/stageH-json-fc.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_math_facts.py" \
      --model "$DATA/math-proof-stageH.json" --persona "$PERSONA" --tools "$TOOLS" \
      --out "$EVAL/stageH-facts.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageH-greedy.json" --json-out "$EVAL/stageH-gate.json" || true
    ;;
  packH)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageH.json data/math-proof-stageH.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageH.tgpt data/math-proof-stageH.json
    sha256sum data/math-proof-stageH.tgpt
    ls -lh data/math-proof-stageH.tgpt
    ;;
  mixI)
    rm -f "$DATA/stageI.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/extra-v2/proof.train.jsonl" --direct "$DATA/extra-v2/direct.train.jsonl" \
      --replay "$MIX" --stage I --out "$DATA/stageI.train.jsonl" --seed 20261213 \
      --facts "$DATA/math-facts/facts.train.jsonl"
    wc -l "$DATA/stageI.train.jsonl"
    ;;
  upcycle24)
    /root/miniconda3/bin/python -u "$TOOLS/upcycle_depth.py" \
      --init "$DATA/math-proof-stageH.json" --out "$DATA/math-proof-stageH-depth24.json" \
      --layers 24 --tools "$TOOLS" --persona "$PERSONA"
    ;;
  stageI)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageH-depth24.json" --data "$DATA/stageI.train.jsonl" \
      --out "$DATA/math-proof-stageI.json" \
      --persona "$PERSONA" --steps 1120 --batch 128 --lr 2e-5 --seed 20261213 \
      --log-every 50 --save-every 1000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 3 --essay-eos-weight 4 \
      > /root/runs/math-proof-v2-stageI.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageI.log"
    ;;
  evalI)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageI.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageI-greedy.pred.jsonl" --out "$EVAL/stageI-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageI.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageI-best.pred.jsonl" --out "$EVAL/stageI-best.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_math_facts.py" \
      --model "$DATA/math-proof-stageI.json" --persona "$PERSONA" --tools "$TOOLS" \
      --out "$EVAL/stageI-facts.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_proof_family.py" \
      --model "$DATA/math-proof-stageI.json" \
      --data /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl \
      --category p0-math-geometry-large --persona "$PERSONA" --tools "$TOOLS" --limit 100 \
      > "$EVAL/stageI-geometry.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_proof_family.py" \
      --model "$DATA/math-proof-stageI.json" \
      --data /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl \
      --category p0-math-parallelogram-large --persona "$PERSONA" --tools "$TOOLS" --limit 100 \
      > "$EVAL/stageI-parallelogram.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageI-greedy.json" --json-out "$EVAL/stageI-gate.json" || true
    ;;
  packI)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageI.json data/math-proof-stageI.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageI.tgpt data/math-proof-stageI.json
    sha256sum data/math-proof-stageI.tgpt
    ls -lh data/math-proof-stageI.tgpt
    ;;
  mixL)
    cat "$DATA/long-context-v1/train/long-context.train.jsonl" \
        "$DATA/long-context-v2/train/long-context-v2.train.jsonl" \
        "$DATA/long-context-v3/long-context-v3.train.jsonl" > "$DATA/long-context-all.train.jsonl"
    rm -f "$DATA/stageL.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/long-context-all.train.jsonl" \
      --extra-proof "$DATA/planning-train-v1/planning.train.jsonl" --extra-rows 3000 \
      --replay "$MIX" --stage L --out "$DATA/stageL.train.jsonl" --seed 20261219
    wc -l "$DATA/stageL.train.jsonl"
    ;;
  stageL)
    # Blocking run with a fallback: if the 24-layer (Stage I) init fails, e.g.
    # OOM at 8k sequences, retry once from the 18-layer Stage H weight.
    LOGL=/root/runs/math-proof-v2-stageL.log
    : > "$LOGL"
    run_l() {
      echo "stageL init=$1 started=$(date -Iseconds)" >> "$LOGL"
      # ALiBi forces SDPA onto the math backend, which keeps (B,heads,T,T)
      # scores for every layer: batch 2 already OOM'd at 8k (77.9/83.1 GiB).
      # Gradient checkpointing recomputes block activations instead; smoke on
      # 7.3k-mean rows peaked at 49.6 GiB for batch 4 (~3.5 s/step).
      PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
      /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
        --init "$1" --data "$DATA/stageL.train.jsonl" \
        --out "$DATA/math-proof-stageL.json" \
        --persona "$PERSONA" --steps 8000 --batch 4 --lr 1.5e-5 --seed 20261219 \
        --log-every 25 --save-every 500 --max-seq 8192 --device cuda \
        --answer-aux-weight 0.5 --sampler rows --alibi --grad-checkpointing \
        --attention-budget 4e8 \
        --repeat-unlikelihood-weight 0.15 --repeat-window 64 --repeat-categories essay \
        --essay-punct-weight 4 --essay-eos-weight 6 >> "$LOGL" 2>&1
    }
    INIT_L=$DATA/math-proof-stageP.json
    [ -f "$INIT_L" ] || INIT_L=$DATA/math-proof-stageJ.json
    [ -f "$INIT_L" ] || INIT_L=$DATA/math-proof-stageI.json
    [ -f "$INIT_L" ] || INIT_L=$DATA/math-proof-stageH.json
    # set -euo pipefail: an OOM would abort the script before the fallback, so
    # both attempts are explicitly allowed to fail.
    run_l "$INIT_L" || true
    if ! grep -q 'finished_at=' "$LOGL"; then
      echo "L_FALLBACK_H $(date -Iseconds)" >> "$LOGL"
      rm -f "$DATA/math-proof-stageL.json"
      run_l "$DATA/math-proof-stageH.json" || true
    fi
    ;;
  evalL)
    /root/miniconda3/bin/python -u "$TOOLS/probe_needle.py" \
      --model "$DATA/math-proof-stageL.json" \
      --probe "$DATA/long-context-v1/probe/long-context.probe.jsonl" \
      --persona "$PERSONA" --tools "$TOOLS" --out "$EVAL/stageL-needle-v1.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_needle.py" \
      --model "$DATA/math-proof-stageL.json" \
      --probe "$DATA/long-context-v2/probe/long-context-v2.probe.jsonl" \
      --persona "$PERSONA" --tools "$TOOLS" --out "$EVAL/stageL-needle-v2.json"
    /root/miniconda3/bin/python -u "$TOOLS/probe_needle.py" \
      --model "$DATA/math-proof-stageL.json" \
      --probe "$DATA/long-context-v3/probe/long-context-v3.probe.jsonl" \
      --persona "$PERSONA" --tools "$TOOLS" --out "$EVAL/stageL-needle-v3.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageL.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageL-greedy.pred.jsonl" --out "$EVAL/stageL-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageL.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageL-best.pred.jsonl" --out "$EVAL/stageL-best.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageL-greedy.json" --json-out "$EVAL/stageL-gate.json" || true
    ;;
  packL)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageL.json data/math-proof-stageL.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageL.tgpt data/math-proof-stageL.json
    sha256sum data/math-proof-stageL.tgpt
    ls -lh data/math-proof-stageL.tgpt
    ;;
  mixJ)
    rm -f "$DATA/stageJ.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/essay-public/essay.public.train.jsonl" \
      --direct "$DATA/essay-titled/essay.train.jsonl" \
      --replay "$MIX" --stage J --out "$DATA/stageJ.train.jsonl" --seed 20261214 \
      --essay-rows 24000
    wc -l "$DATA/stageJ.train.jsonl"
    ;;
  stageJ)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageI.json" --data "$DATA/stageJ.train.jsonl" \
      --out "$DATA/math-proof-stageJ.json" \
      --persona "$PERSONA" --steps 1400 --batch 128 --lr 2e-5 --seed 20261214 \
      --log-every 50 --save-every 1000 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.15 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 4 --essay-eos-weight 6 \
      > /root/runs/math-proof-v2-stageJ.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageJ.log"
    ;;
  evalJ)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageJ.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageJ-greedy.pred.jsonl" --out "$EVAL/stageJ-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageJ.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --repetition-penalty 1.3 --no-repeat-ngram 4 \
      --dump-pred "$EVAL/stageJ-best.pred.jsonl" --out "$EVAL/stageJ-best.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageJ-greedy.json" --json-out "$EVAL/stageJ-gate.json" || true
    ;;
  packJ)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageJ.json data/math-proof-stageJ.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageJ.tgpt data/math-proof-stageJ.json
    sha256sum data/math-proof-stageJ.tgpt
    ls -lh data/math-proof-stageJ.tgpt
    ;;
  mixP)
    rm -f "$DATA/stageP.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/planning-train-v1/planning.train.jsonl" \
      --replay "$MIX" --stage P --out "$DATA/stageP.train.jsonl" --seed 20261225
    wc -l "$DATA/stageP.train.jsonl"
    ;;
  stageP)
    /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageM.json" --data "$DATA/stageP.train.jsonl" \
      --out "$DATA/math-proof-stageP.json" \
      --persona "$PERSONA" --steps 600 --batch 128 --lr 2e-5 --seed 20261225 \
      --log-every 50 --save-every 300 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 3 --essay-eos-weight 4 \
      > /root/runs/math-proof-v2-stageP.log 2>&1
    ;;
  evalP)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageP.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageP-greedy.pred.jsonl" --out "$EVAL/stageP-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_planning.py" \
      --model "$DATA/math-proof-stageP.json" --persona "$PERSONA" \
      --probe "$DATA/planning-v1/planning.probe.jsonl" \
      --out "$EVAL/stageP-planning.json"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageP-greedy.json" --json-out "$EVAL/stageP-gate.json" || true
    ;;
  packP)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageP.json data/math-proof-stageP.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageP.tgpt data/math-proof-stageP.json
    sha256sum data/math-proof-stageP.tgpt
    ls -lh data/math-proof-stageP.tgpt
    ;;
  mixM)
    rm -f "$DATA/stageM.train.jsonl"
    /root/miniconda3/bin/python -u "$TOOLS/build_stage_mix.py" \
      --proof "$DATA/mcp-v2/train/tools.train.jsonl" \
      --direct "$DATA/format-v2/train/format.train.jsonl" \
      --replay "$MIX" --stage M --out "$DATA/stageM.train.jsonl" --seed 20261214
    wc -l "$DATA/stageM.train.jsonl"
    ;;
  stageM)
    nohup /root/miniconda3/bin/python -u "$TOOLS/torch_train.py" \
      --init "$DATA/math-proof-stageH.json" --data "$DATA/stageM.train.jsonl" \
      --out "$DATA/math-proof-stageM.json" \
      --persona "$PERSONA" --steps 1200 --batch 128 --lr 2e-5 --seed 20261214 \
      --log-every 50 --save-every 500 --max-seq 8192 --device cuda \
      --answer-aux-weight 0.5 --sampler rows \
      --repeat-unlikelihood-weight 0.1 --repeat-window 64 --repeat-categories essay \
      --essay-punct-weight 3 --essay-eos-weight 4 \
      > /root/runs/math-proof-v2-stageM.log 2>&1 &
    echo "pid=$! log=/root/runs/math-proof-v2-stageM.log"
    ;;
  evalM)
    /root/miniconda3/bin/python -u "$TOOLS/eval_six_abilities.py" \
      --model "$DATA/math-proof-stageM.json" --data-dir "$EVAL_DIR" --persona "$PERSONA" \
      --tools "$TOOLS" --device cuda \
      --sets math,reasoning,chat,chat_mt,essay,tools,cot \
      --dump-pred "$EVAL/stageM-greedy.pred.jsonl" --out "$EVAL/stageM-greedy.json"
    /root/miniconda3/bin/python -u "$TOOLS/eval_mcp_format_probe.py" \
      --model "$DATA/math-proof-stageM.json" --persona "$PERSONA" --tools "$TOOLS" \
      --mcp "$DATA/mcp-v2/probe/tools.probe.jsonl" \
      --format "$DATA/format-v2/probe/format.probe.jsonl" \
      --out "$EVAL/stageM-protocol-probe.json" || echo "PROTOCOL_PROBE_FAILED"
    /root/miniconda3/bin/python -u "$TOOLS/eval_planning.py" \
      --model "$DATA/math-proof-stageM.json" --persona "$PERSONA" \
      --probe "$DATA/planning-v1/planning.probe.jsonl" \
      --out "$EVAL/stageM-planning.json" || echo "PLANNING_PROBE_FAILED"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageM-greedy.json" --json-out "$EVAL/stageM-gate.json" || true
    ;;
  evalMprobes)
    /root/miniconda3/bin/python -u "$TOOLS/eval_mcp_format_probe.py" \
      --model "$DATA/math-proof-stageM.json" --persona "$PERSONA" --tools "$TOOLS" \
      --mcp "$DATA/mcp-v2/probe/tools.probe.jsonl" \
      --format "$DATA/format-v2/probe/format.probe.jsonl" \
      --out "$EVAL/stageM-protocol-probe.json" || echo "PROTOCOL_PROBE_FAILED"
    /root/miniconda3/bin/python -u "$TOOLS/eval_planning.py" \
      --model "$DATA/math-proof-stageM.json" --persona "$PERSONA" \
      --probe "$DATA/planning-v1/planning.probe.jsonl" \
      --out "$EVAL/stageM-planning.json" || echo "PLANNING_PROBE_FAILED"
    /root/miniconda3/bin/python -I "$TOOLS/six_ability_gate.py" \
      --candidate "$EVAL/stageM-greedy.json" --json-out "$EVAL/stageM-gate.json" || true
    ;;
  packM)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert \
      data/math-proof-stageM.json data/math-proof-stageM.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify \
      data/math-proof-stageM.tgpt data/math-proof-stageM.json
    sha256sum data/math-proof-stageM.tgpt
    ls -lh data/math-proof-stageM.tgpt
    ;;
  packF)
    cd "$ROOT"
    /root/miniconda3/bin/python -I tools/tgpt_weights.py convert       data/math-proof-stageF.json data/math-proof-stageF.tgpt --dtype f32
    /root/miniconda3/bin/python -I tools/tgpt_weights.py verify       data/math-proof-stageF.tgpt data/math-proof-stageF.json
    sha256sum data/math-proof-stageF.tgpt
    ls -lh data/math-proof-stageF.tgpt
    ;;
  chain)
    bash "$0" evalA
    bash "$0" stageB
    while pgrep -f 'python -u.*math-proof-stageB.json' >/dev/null; do sleep 30; done
    bash "$0" evalB
    echo CHAIN_DONE
    ;;
  *)
    echo "usage: $0 mix|smoke|stageA|evalA|stageB|evalB|upcycle|mixD|stageD|evalD|stageE|stageF|evalF|packF|chain" >&2
    exit 2
    ;;
esac
