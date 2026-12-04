"""One preregistered loss-balancing correction, without changing samples/budget."""
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path('/root/autodl-tmp/units-contract-20m-balanced-20261203')
SOURCE = Path('/root/autodl-tmp/units-contract-20m-20261203')
REF = SOURCE/'out/units-contract-20m-20261203/reference'
LOG = Path('/root/runs/units-contract-20m-balanced-20261203-train.log')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def write(name, obj):
    p = ROOT/name
    t = p.with_name(p.name+'.partial')
    t.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    t.replace(p)


state = {'started_at': now(), 'deployment': False, 'status': 'running'}


def run(stage, cmd, log):
    state.update(stage=stage, updated_at=now())
    write('job-state.json', state)
    print(now(), 'stage='+stage, flush=True)
    with Path(log).open('x', encoding='utf-8') as f:
        result = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{stage} exit={result.returncode}; log={log}')


try:
    expected = json.loads((ROOT/'expected-inputs.json').read_text(encoding='utf-8'))
    actual = {p: sha(p) for p in expected}
    if actual != expected:
        raise ValueError('input SHA256 mismatch')
    for proof in ('verify-fp32', 'verify-bf16'):
        p = json.loads((ROOT/proof/'verification.json').read_text(encoding='utf-8'))
        if not p['passed'] or not p['balance_replay_loss'] or p['inputs']['trainer'] != sha(ROOT/'scripts/train_units_contract.py'):
            raise ValueError('weighted numerical proof mismatch')
    write('runtime-freeze.json', {'at': now(), 'inputs': actual, 'python_binary_sha256': sha(sys.executable),
                                'python': sys.version, 'only_change': 'capability-balanced replay row-loss weights'})
    command = [sys.executable, '-u', 'scripts/train_units_contract.py', '--tools', str(REF),
               '--init', '/root/runs/elementary-20m-runs/run1.json', '--persona', str(REF/'persona.json'),
               '--new', str(SOURCE/'data/units-contract-v2/train.jsonl'),
               '--replay', str(SOURCE/'data/units-contract-replay-v1/train.jsonl'), '--out-dir', 'train',
               '--batch', '240', '--steps', '2000', '--lr', '.0001', '--seed', '42', '--amp',
               '--balance-replay-loss', '--cpu-threads', '4', '--log-every', '25', '--save-every', '500',
               '--token-budget', '16000', '--attention-budget', '20000000']
    write('training-command.json', {'command': command, 'deployment': False})
    run('training', command, LOG)
    meta = json.loads((ROOT/'train/run.json').read_text(encoding='utf-8'))
    first = json.loads((SOURCE/'train/run.json').read_text(encoding='utf-8'))
    compared = ('selected_rows', 'unique_rows_seen', 'max_exposure', 'exposure_sha256', 'ordered_selection_sha256')
    equal = {cap: all(meta['exposure'][cap][k] == first['exposure'][cap][k] for k in compared)
             for cap in meta['exposure']}
    write('sampling-comparison.json', {'same_order_and_exposure': equal})
    if not all(equal.values()):
        raise ValueError('sample sequence changed between arms')
    stamp = datetime.fromisoformat(meta['finished_at']).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d-%H%M%S')
    filename = 'mixed-'+stamp+'-units-contract-v2-balanced-replay.json'
    selected = ROOT/'train'/filename
    (ROOT/'train/candidate.json').rename(selected)
    (ROOT/'train/candidate.json.meta.json').unlink()
    meta.update(description='19.5M explicit-mode unit conversions with capability-balanced six-skill replay loss',
                series='mixed', selected_checkpoint=str(selected), checkpoint_sha256=sha(selected))
    write('train/'+filename+'.meta.json', meta)
    write('train/run.json', meta)
    evaluation = [sys.executable, '-u', str(SOURCE/'scripts/eval_units_contract.py'), '--model', str(selected),
                  '--tools', str(REF), '--reference-evaluator', str(REF/'eval_six_abilities.py'),
                  '--persona', str(REF/'persona.json'), '--out', 'candidate-eval', '--batch-size', '32',
                  '--six-dir', str(SOURCE/'out/units-contract-20m-20261203/evaluation/six')]
    for name in ('train-sample', 'dev.numeric', 'dev.combo', 'dev.wording'):
        evaluation.extend(('--unit-data', str(SOURCE/'data/units-contract-v2'/(name+'.jsonl'))))
    run('candidate-evaluation', evaluation, ROOT/'candidate-eval.log')
    candidate = json.loads((ROOT/'candidate-eval/summary.json').read_text(encoding='utf-8'))
    baseline = json.loads((SOURCE/'baseline-six/summary.json').read_text(encoding='utf-8'))
    comparison = {cap: {'baseline': baseline['six'][cap]['gate_score'], 'candidate': v['gate_score'],
                        'delta': round(v['gate_score']-baseline['six'][cap]['gate_score'], 4)}
                  for cap, v in candidate['six'].items()}
    regressed = [cap for cap, v in comparison.items() if v['delta'] < -5]
    report = {'six': comparison, 'regressions_over_5': regressed, 'candidate': str(selected),
              'checkpoint_sha256': sha(selected), 'same_order_and_exposure': equal, 'deployment': False,
              'finished_at': now(), 'content_assessment': 'pending independent content review'}
    write('comparison.json', report)
    meta['evals'] = {'unit_development': candidate['units'], 'six_comparison': comparison,
                     'regressions_over_5': regressed, 'same_order_and_exposure': equal}
    write('train/'+filename+'.meta.json', meta)
    write('train/run.json', meta)
    shutil.copy2(LOG, ROOT/'training.log')
    state.update(status='completed-needs-review', stage='complete', finished_at=now(),
                 candidate=str(selected), checkpoint_sha256=sha(selected), regressions_over_5=regressed)
    write('job-state.json', state)
    print(now(), 'stage=complete', flush=True)
except BaseException as exc:
    state.update(status='failed', failed_at=now(), error=repr(exc))
    write('job-state.json', state)
    print(now(), 'FAILED', repr(exc), flush=True)
    raise
