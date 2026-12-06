"""Fetch immutable, completed long-context diagnostics from GPU3."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / 'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect

REMOTE = '/root/autodl-tmp/elementary-context8k-20261204-v1'
client = connect()
try:
    with client.open_sftp() as sftp:
        for kind in ('candidate', 'init'):
            directory = ROOT / ('long-eval-' + kind)
            directory.mkdir(exist_ok=True)
            for name in ('summary.json', 'raw.jsonl'):
                sftp.get(REMOTE + '/' + directory.name + '/' + name,
                         str(directory / name), max_concurrent_prefetch_requests=32)
            report = json.loads((directory / 'summary.json').read_text(encoding='utf-8'))
            assert report['finished_at'] and report['deployment'] is False
            print(kind, report['finished_at'])
finally:
    client.close()
