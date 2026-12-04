#!/bin/bash
set -euo pipefail
cd /root/autodl-tmp/units-contract-20m-balanced-20261203
test -f train/mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json
test ! -e candidate-checkpoint.json.xz
nohup xz -T4 -c -6 train/mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json > candidate-checkpoint.json.xz 2> checkpoint-compression.log < /dev/null &
printf 'compression_pid=%s\n' "$!"
