"""Run zero-update tool and CE controls for the immutable 8K initialization."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / 'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect, run

REMOTE = '/root/autodl-tmp/elementary-context8k-20261204-v1'
OLD = '/root/autodl-tmp/elementary-training-prep-20261204-v1'
PYTHON = '/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
model = REMOTE + '/init/' + json.loads((ROOT / 'init-selection.json').read_text())['selected_name']
commands = [
    [PYTHON, '-u', OLD + '/scripts/eval_tools_inputschema.py', '--model', model,
     '--data', OLD + '/evaluation/tools.closedloop.opened100.jsonl',
     '--persona', OLD + '/reference/persona.json', '--out', REMOTE + '/warm-controls/tools',
     '--tools-dir', OLD + '/tools', '--device', 'cuda', '--limit', '100', '--tokens', '192'],
    [PYTHON, '-u', OLD + '/scripts/eval_answer_ce_groups.py', '--model', model,
     '--out', REMOTE + '/warm-controls/answer-ce-groups'],
]
client = connect()
try:
    for index, command in enumerate(commands):
        code = ('import subprocess,pathlib,json; p=pathlib.Path(%r); p.parent.mkdir(exist_ok=True); '
                'f=p.open("x"); subprocess.run(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,check=True)') % (
                    REMOTE + '/reports/warm-control-' + str(index) + '.log', json.dumps(command))
        run(client, [PYTHON, '-c', code])
    with client.open_sftp() as sftp:
        for relative in ('tools/meta.json', 'tools/episodes.raw.jsonl',
                         'answer-ce-groups/summary.json', 'answer-ce-groups/groups.raw.jsonl',
                         'answer-ce-groups/answer-ce.raw.jsonl'):
            local = ROOT / 'warm-controls' / relative
            local.parent.mkdir(parents=True, exist_ok=True)
            sftp.get(REMOTE + '/warm-controls/' + relative, str(local), max_concurrent_prefetch_requests=32)
    print('warm controls completed; student updates=0')
finally:
    client.close()
