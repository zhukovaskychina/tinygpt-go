#!/bin/sh
set -eu
TASK_ROOT=/root/autodl-tmp/elementary-training-prep-20261204-v1
TASK_PY=/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python
TASK_LOG="$TASK_ROOT/reports/student-training-v1.log"
test ! -e "$TASK_ROOT/student-training-v1"
test ! -e "$TASK_LOG"
nohup "$TASK_PY" -u "$TASK_ROOT/scripts/run_frozen_experiment.py" --train > "$TASK_LOG" 2>&1 < /dev/null &
TASK_PID=$!
printf '%s\n' "$TASK_PID" > "$TASK_ROOT/reports/student-training-v1.pid"
TASK_TRIES=0
while [ "$TASK_TRIES" -lt 30 ]; do
    if [ -s "$TASK_LOG" ]; then
        head -n 1 "$TASK_LOG"
        printf 'pid=%s log=%s\n' "$TASK_PID" "$TASK_LOG"
        exit 0
    fi
    if ! kill -0 "$TASK_PID" 2>/dev/null; then cat "$TASK_LOG"; exit 1; fi
    TASK_TRIES=$((TASK_TRIES + 1))
    sleep 1
done
printf 'No first log within 30 seconds; inspect %s and pid %s\n' "$TASK_LOG" "$TASK_PID" >&2
exit 1
