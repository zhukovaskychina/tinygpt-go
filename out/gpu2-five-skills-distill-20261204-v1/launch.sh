#!/usr/bin/env bash
set -eu
RUN=/root/autodl-tmp/gpu2-five-skills-distill-20261204-v1
BASE=/root/autodl-tmp/elementary-balanced-20261203-v1
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export PYTHONDONTWRITEBYTECODE=1
exec "$BASE/teacher-qwen35-quality-control-v1/env/bin/python" -u "$RUN/source/run.py" --root "$RUN" --model "$BASE/teacher-qwen35-quality-control-v1/model" --batch 64
