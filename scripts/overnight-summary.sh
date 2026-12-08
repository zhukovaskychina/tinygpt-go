#!/usr/bin/env bash
# Collect every stage result into one file and compress the stage checkpoints.
# With no argument it waits for the PL chain; with "now" it runs immediately.
set -uo pipefail

ROOT=/root/autodl-tmp/math-proof-v2-20261207
cd "$ROOT"

if [ "${1:-}" != "now" ]; then
  while pgrep -f '[s]tagePL-after-M.sh' >/dev/null; do
    sleep 60
  done
fi

OUT=/root/runs/overnight-summary.txt
{
  date -Iseconds
  echo "=== chain logs ==="
  tail -n 30 /root/runs/stageHI-chain.log 2>/dev/null
  tail -n 30 /root/runs/stageM-chain.log 2>/dev/null
  tail -n 30 /root/runs/stagePL-chain.log 2>/dev/null
  echo "=== training tails ==="
  for s in H I M P L; do
    echo "--- stage$s tail ---"
    tail -n 3 "/root/runs/math-proof-v2-stage$s.log" 2>/dev/null
  done
  echo "=== gates ==="
  for s in H I M P L; do
    echo "--- stage$s gate ---"
    cat "eval/stage$s-gate.json" 2>/dev/null
  done
  echo "=== six ability (greedy) ==="
  for s in H I M P L; do
    echo "--- stage$s ---"
    head -c 2000 "eval/stage$s-greedy.json" 2>/dev/null
    echo
  done
  echo "=== protocol probe (M) ==="
  cat eval/stageM-protocol-probe.json 2>/dev/null
  echo "=== planning probe (M, P) ==="
  cat eval/stageM-planning.json 2>/dev/null
  cat eval/stageP-planning.json 2>/dev/null
  echo "=== needle recall (L) ==="
  cat eval/stageL-needle-v1.json 2>/dev/null
  cat eval/stageL-needle-v2.json 2>/dev/null
  cat eval/stageL-needle-v3.json 2>/dev/null
  echo "=== checkpoints ==="
  ls -lh data/math-proof-stageH.tgpt data/math-proof-stageI.tgpt \
         data/math-proof-stageM.tgpt data/math-proof-stageP.tgpt \
         data/math-proof-stageL.tgpt 2>/dev/null
  sha256sum data/math-proof-stageH.tgpt data/math-proof-stageI.tgpt \
            data/math-proof-stageM.tgpt data/math-proof-stageP.tgpt \
            data/math-proof-stageL.tgpt 2>/dev/null
} > "$OUT" 2>&1

for s in H I M P L; do
  f="data/math-proof-stage$s.tgpt"
  if [ -f "$f" ] && [ ! -f "$f.xz" ]; then
    xz -c -6 "$f" > "$f.xz"
  fi
done

echo "SUMMARY_DONE $(date -Iseconds)" >> "$OUT"
