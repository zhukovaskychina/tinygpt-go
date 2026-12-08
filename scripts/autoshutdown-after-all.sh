#!/usr/bin/env bash
# Power off the AutoDL instance after every queued task has finished.
#
# Shutdown requires all of:
#   1. /root/runs/chain-sequence.done exists (written by the chain only after
#      the overnight summary is complete), and is newer than the .armed marker;
#   2. no chain script, training/eval process, or checkpoint xz running;
#   3. the same state observed on two consecutive polls (5 minutes apart).
# A hard deadline (06:00 local) forces shutdown even if a stage is stuck.
#
# Usage: autoshutdown-after-all.sh [--dry-run]
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
LOG=/root/runs/autoshutdown.log
DEADLINE=$(date -d "$(date +%Y-%m-%d) 06:00:00" +%s)
[ "$(date +%s)" -gt "$DEADLINE" ] && DEADLINE=$(date -d "tomorrow 06:00:00" +%s)
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

cd "$ROOT" || exit 1
echo "autoshutdown started $(date -Iseconds) dry=$DRY deadline=$(date -d @"$DEADLINE" -Iseconds)" >> "$LOG"

count() { pgrep -f "$1" 2>/dev/null | wc -l | tr -d ' '; }

stable=0
while true; do
  chains=$(count '(stage(HI-restart|M-after-chain|PL-after-M|L-only)|copy-stage)')
  trains=$(count 'miniconda3/bin/python.*(torch_train|eval_six_abilities|eval_planning|eval_mcp_format_probe|probe_needle|probe_math_facts|probe_json_fc|six_ability_gate|tgpt_weights)')
  xzs=$(count '[x]z -c -6 data/math-proof-stage')
  summary_done=$(grep -c SUMMARY_DONE /root/runs/overnight-summary.txt 2>/dev/null || true)
  [ -z "$summary_done" ] && summary_done=0

  sentinel=0
  if [ -f /root/runs/chain-sequence.done ] && [ -f /root/runs/chain-sequence.armed ]; then
    if [ /root/runs/chain-sequence.done -nt /root/runs/chain-sequence.armed ]; then
      sentinel=1
    fi
  fi
  now=$(date +%s)

  if [ "$sentinel" -eq 1 ] && [ "$chains" -eq 0 ] && [ "$trains" -eq 0 ] \
     && [ "$xzs" -eq 0 ] && [ "$summary_done" -ge 1 ]; then
    stable=$((stable + 1))
    if [ "$stable" -ge 2 ]; then
      echo "ALL_DONE $(date -Iseconds) chains=$chains trains=$trains xz=$xzs summary=$summary_done sentinel=$sentinel" >> "$LOG"
      sync
      if [ "$DRY" -eq 1 ]; then
        echo "DRY_RUN would shutdown now" >> "$LOG"
        exit 0
      fi
      shutdown -h now || poweroff
      exit 0
    fi
    echo "ALL_DONE_PENDING_CONFIRM $(date -Iseconds) poll=$stable" >> "$LOG"
  else
    stable=0
  fi

  if [ "$now" -ge "$DEADLINE" ]; then
    echo "DEADLINE_REACHED $(date -Iseconds) chains=$chains trains=$trains xz=$xzs summary=$summary_done sentinel=$sentinel" >> "$LOG"
    sync
    if [ "$DRY" -eq 1 ]; then
      echo "DRY_RUN deadline would shutdown" >> "$LOG"
      exit 0
    fi
    shutdown -h now || poweroff
    exit 0
  fi

  sleep 300
done
