#!/bin/bash
set -euo pipefail
cd /root/autodl-tmp/units-contract-20m-20261203
test -f train/mixed-2026-12-03-161701-units-contract-v2-replay.json
test ! -e candidate-checkpoint.json.xz
nohup xz -T2 -c -6 train/mixed-2026-12-03-161701-units-contract-v2-replay.json > candidate-checkpoint.json.xz 2> checkpoint-compression.log < /dev/null &
printf 'compression_pid=%s\n' "$!"
