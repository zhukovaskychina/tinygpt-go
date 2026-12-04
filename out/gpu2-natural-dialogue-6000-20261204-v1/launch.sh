#!/usr/bin/env bash
set -eu
RUN=/root/autodl-tmp/gpu2-natural-dialogue-6000-20261204-v1
BASE=/root/autodl-tmp/elementary-balanced-20261203-v1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
exec "$BASE/teacher-qwen35-quality-control-v1/env/bin/python" -u "$RUN/source/natural.py" --root "$RUN" --model "$BASE/teacher-qwen35-quality-control-v1/model" --batch 64
