#!/usr/bin/env bash
# Local watcher: when the GPU instance is reachable again, upload the fixed
# scripts and re-arm the Stage L chain + sentinel-based autoshutdown.
#
# Note: in this sandbox ssh exits 0 even when the proxy closes the connection,
# so every check below requires a marker in stdout, never just the exit code.
set -uo pipefail

KEY="$HOME/.ssh/tinygpt_gpu_ed25519"
HOST=root@connect.cqa1.seetacloud.com
PORT=41815
REMOTE=/root/autodl-tmp/math-proof-v2-20261207
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$REPO/arm-L-when-online.log"
SSH="ssh -i $KEY -p $PORT -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=8"

echo "$(date -Iseconds) watcher started" >> "$LOG"

alive() {
  $SSH "$HOST" "echo WATCHER_ALIVE" 2>/dev/null | grep -q WATCHER_ALIVE
}

for _ in $(seq 1 600); do
  if alive; then
    echo "$(date -Iseconds) instance ONLINE" >> "$LOG"

    scp -i "$KEY" -P "$PORT" -o BatchMode=yes -o StrictHostKeyChecking=no \
      "$REPO/tools/eval_planning.py" "$REPO/scripts/stageL-only.sh" \
      "$REPO/scripts/autoshutdown-after-all.sh" "$HOST:$REMOTE/tools/" >> "$LOG" 2>&1

    upload=$($SSH "$HOST" "cd $REMOTE && chmod +x tools/stageL-only.sh tools/autoshutdown-after-all.sh && bash -n tools/stageL-only.sh && bash -n tools/autoshutdown-after-all.sh && sha256sum tools/eval_planning.py tools/stageL-only.sh tools/autoshutdown-after-all.sh && echo UPLOAD_OK" 2>/dev/null)
    if [[ "$upload" != *UPLOAD_OK* ]]; then
      echo "$(date -Iseconds) upload not confirmed, retrying in 60s" >> "$LOG"
      sleep 60
      continue
    fi
    echo "$upload" >> "$LOG"

    status=$($SSH "$HOST" "echo STATUS gpu=\$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tr -d ' ') py=\$(pgrep -f 'miniconda3/bin/python.*(torch_train|eval_|probe_)' | wc -l)" 2>/dev/null)
    gpu=$(sed -n 's/.*gpu=\([0-9]*\).*/\1/p' <<<"$status")
    py=$(sed -n 's/.*py=\([0-9]*\).*/\1/p' <<<"$status")
    if [[ "$status" != *STATUS* ]] || [ -z "$gpu" ] || [ -z "$py" ] || [ "$py" -ne 0 ] || [ "$gpu" -gt 2000 ]; then
      echo "$(date -Iseconds) GPU busy or status unreadable: ${status:-<none>}, waiting" >> "$LOG"
      sleep 60
      continue
    fi

    $SSH "$HOST" "cd $REMOTE && setsid bash tools/stageL-only.sh > /root/runs/stageL-chain.log 2>&1 < /dev/null & sleep 2; setsid bash tools/autoshutdown-after-all.sh > /root/runs/autoshutdown-run.log 2>&1 < /dev/null & sleep 3; pgrep -af 'stageL-only|autoshutdown-after-all' | grep -v pgrep" >> "$LOG" 2>&1
    echo "$(date -Iseconds) ARMED" >> "$LOG"

    sleep 30
    $SSH "$HOST" "tail -n 5 /root/runs/stageL-chain.log; echo ---; cat /root/runs/autoshutdown.log" >> "$LOG" 2>&1
    exit 0
  fi
  sleep 60
done

echo "$(date -Iseconds) gave up after 10h" >> "$LOG"
exit 1
