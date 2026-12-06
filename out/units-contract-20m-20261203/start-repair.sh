#!/bin/bash
set -euo pipefail
cd /root/autodl-tmp/units-contract-20m-balanced-20261203
test ! -e train
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
nohup /root/miniconda3/bin/python -u run_repair.py > /root/runs/units-contract-20m-balanced-20261203-job.log 2>&1 < /dev/null &
printf '%s\n' "$!" > job.pid
printf 'job_pid=%s\n' "$(cat job.pid)"
