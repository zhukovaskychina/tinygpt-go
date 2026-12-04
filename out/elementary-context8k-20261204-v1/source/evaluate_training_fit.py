"""Frozen 100-row-per-pool fit diagnostic; never a generalization test."""
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO / 'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect, run

REMOTE = '/root/autodl-tmp/elementary-context8k-20261204-v1'
OLD = '/root/autodl-tmp/elementary-training-prep-20261204-v1'
PYTHON = '/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
manifest_path = ROOT / 'package/manifest.training.json'
manifest = json.loads(manifest_path.read_text())
directory = ROOT / 'training-fit-cases'
directory.mkdir(exist_ok=False)
ledger = {}
for cap, pool in [('math', 'math.old'), ('reasoning', 'reasoning.old'),
                  ('chat', 'dialogue.old'), ('essay', 'essay.old'),
                  ('tools', 'tools.old'), ('cot', 'cot.old')]:
    source = (manifest_path.parent / manifest['pools'][pool]['path']).resolve()
    data = source.read_bytes()
    assert hashlib.sha256(data).hexdigest() == manifest['pools'][pool]['sha256']
    lines = data.decode('utf-8').splitlines()
    indices = sorted(random.Random('training-fit-v1:' + pool).sample(range(len(lines)), 100))
    target = directory / (cap + '.generalization.jsonl')
    target.write_text(''.join(lines[i] + '\n' for i in indices), encoding='utf-8')
    ledger[cap] = {'pool': pool, 'source_sha256': manifest['pools'][pool]['sha256'],
                   'source_lines_one_based': [i + 1 for i in indices],
                   'sample_sha256': hashlib.sha256(target.read_bytes()).hexdigest()}
(directory / 'manifest.json').write_text(json.dumps({'scope': 'already trained rows, exact-reference fit diagnostic only',
    'selection': ledger, 'deployment': False}, indent=2) + '\n')
client = connect()
try:
    run(client, ['mkdir', REMOTE + '/training-fit-cases'])
    with client.open_sftp() as sftp:
        for path in directory.iterdir():
            sftp.put(str(path), REMOTE + '/training-fit-cases/' + path.name)
    model = json.loads((ROOT / 'reports/completion-audit.json').read_text())['checkpoint']
    command = [PYTHON, '-u', OLD + '/scripts/eval_units_contract.py', '--model', model,
               '--tools', OLD + '/reference/eval-tools', '--reference-evaluator', OLD + '/reference/eval_six_abilities.py',
               '--persona', OLD + '/reference/persona.json', '--six-dir', REMOTE + '/training-fit-cases',
               '--out', REMOTE + '/training-fit-v1', '--batch-size', '32', '--task-labels', 'strip']
    code = ('import subprocess,pathlib,json; f=pathlib.Path(%r).open("x"); '
            'subprocess.run(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,check=True)') % (
                REMOTE + '/reports/training-fit-v1.log', json.dumps(command))
    run(client, [PYTHON, '-c', code])
    with client.open_sftp() as sftp:
        local = ROOT / 'training-fit-v1'
        local.mkdir(exist_ok=False)
        for name in ('summary.json', 'raw.jsonl'):
            sftp.get(REMOTE + '/training-fit-v1/' + name, str(local / name), max_concurrent_prefetch_requests=32)
    print('training-fit diagnostics completed; zero student updates')
finally:
    client.close()
