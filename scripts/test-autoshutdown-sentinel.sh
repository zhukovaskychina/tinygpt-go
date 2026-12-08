#!/usr/bin/env bash
# Local dry-run test of autoshutdown-after-all.sh's sentinel logic.
# Rewrites the hard-coded remote paths into a temp tree, stubs `sleep`, and
# checks three cases: fresh sentinel -> shutdown, stale sentinel -> no shutdown,
# missing sentinel -> no shutdown.
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

RUNS="$TMP/runs"
ROOTDIR="$TMP/repo"
mkdir -p "$RUNS" "$ROOTDIR" "$TMP/bin"

printf '#!/bin/sh\nexit 0\n' > "$TMP/bin/sleep"
chmod +x "$TMP/bin/sleep"
export PATH="$TMP/bin:$PATH"

run_case() {
  local name="$1"
  sed -e "s#/root/autodl-tmp/math-proof-v2-20261207#$ROOTDIR#g" \
      -e "s#/root/runs#$RUNS#g" \
      "$REPO/scripts/autoshutdown-after-all.sh" > "$TMP/auto.sh"
  ( cd "$ROOTDIR" && timeout 10 bash "$TMP/auto.sh" --dry-run >/dev/null 2>&1 )
  local rc=$?
  if grep -q 'ALL_DONE' "$RUNS/autoshutdown.log" 2>/dev/null; then
    echo "$name: FIRED rc=$rc"
  else
    echo "$name: no_shutdown rc=$rc"
  fi
  rm -f "$RUNS/autoshutdown.log" "$RUNS/overnight-summary.txt" "$RUNS/chain-sequence.armed" "$RUNS/chain-sequence.done"
}

# Case 1: sentinel fresh (done newer than armed) + summary -> should fire.
echo "armed" > "$RUNS/chain-sequence.armed"
sleep 1
echo "done" > "$RUNS/chain-sequence.done"
echo "SUMMARY_DONE x" > "$RUNS/overnight-summary.txt"
run_case fresh_sentinel

# Case 2: sentinel stale (done older than armed) -> must not fire.
echo "done" > "$RUNS/chain-sequence.done"
sleep 1
echo "armed" > "$RUNS/chain-sequence.armed"
echo "SUMMARY_DONE x" > "$RUNS/overnight-summary.txt"
run_case stale_sentinel

# Case 3: no sentinel, only summary (the 20:32 incident) -> must not fire.
echo "SUMMARY_DONE x" > "$RUNS/overnight-summary.txt"
run_case no_sentinel
