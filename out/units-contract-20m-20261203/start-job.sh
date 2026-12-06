#!/bin/bash
set -euo pipefail
cd /root/autodl-tmp/units-contract-20m-20261203
test ! -e data/units-contract-v2
test ! -e data/units-contract-replay-v1
tar -xJf train-bundle.tar.xz
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
nohup /root/miniconda3/bin/python -u run_job.py > /root/runs/units-contract-20m-20261203-job.log 2>&1 < /dev/null &
job_pid=$!
printf '%s\n' "$job_pid" > job.pid
printf 'job_pid=%s\n' "$job_pid"
