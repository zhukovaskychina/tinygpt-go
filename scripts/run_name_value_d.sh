#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
sha256sum --check --strict package.sha256
export PYTHONDONTWRITEBYTECODE=1
if [[ "${1:-}" == start ]]; then
    [[ ! -e out && ! -e train.log && ! -e train.pid && ! -e draws.json && ! -e verified.json ]]
    mkdir launch.claim
    set -o noclobber
    nohup /root/miniconda3/bin/python -u launch_name_value_d.py >train.log 2>&1 </dev/null &
    printf '%s\n' "$!" > train.pid
    printf 'D pid=%s log=%s/train.log\n' "$!" "$PWD"
else
    case "${1:-}" in
        --verify-only|--verify-result|--print-command) exec /root/miniconda3/bin/python -u launch_name_value_d.py "$1";;
        *) echo 'use start, --verify-only, --print-command or --verify-result' >&2; exit 2;;
    esac
fi
