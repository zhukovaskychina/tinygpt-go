#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
sha256sum --strict --check package.sha256
export PYTHONDONTWRITEBYTECODE=1
exec /root/miniconda3/bin/python -u ./launch_name_attention_b.py "$@"
