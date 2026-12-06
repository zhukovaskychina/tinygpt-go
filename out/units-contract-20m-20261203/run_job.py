"""Single bounded, frozen training job. Orchestration only; no auto retry."""
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path('/root/autodl-tmp/units-contract-20m-20261203')
REF = ROOT/'out/units-contract-20m-20261203/reference'
EVAL = ROOT/'out/units-contract-20m-20261203/evaluation'
PY = sys.executable
LOG = Path('/root/runs/units-contract-20m-20261203-train.log')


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


STATE = {'started_at': now(), 'deployment': False, 'status': 'checking'}


def stage(name):
    STATE.update(stage=name, updated_at=now())
    write('job-state.json', STATE)
    print(now(), 'stage='+name, flush=True)


def run(name, args, logfile):
    stage(name)
    with Path(logfile).open('x', encoding='utf-8') as log:
        result = subprocess.run(args, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{name} exit={result.returncode}; log={logfile}')


def evaluation(model, output, six=False):
    command = [PY, '-u', 'scripts/eval_units_contract.py', '--model', str(model), '--tools', str(REF),
               '--reference-evaluator', str(REF/'eval_six_abilities.py'), '--persona', str(REF/'persona.json'),
               '--out', output, '--batch-size', '32']
    for name in ('train-sample', 'dev.numeric', 'dev.combo', 'dev.wording'):
        command.extend(('--unit-data', 'data/units-contract-v2/'+name+'.jsonl'))
    if six:
        command.extend(('--six-dir', str(EVAL/'six')))
    return command


try:
    stage('freeze-check')
    expected = json.loads((ROOT/'expected-inputs.json').read_text(encoding='utf-8'))
    actual = {path: sha(ROOT/path) if not Path(path).is_absolute() else sha(path) for path in expected}
    mismatches = [p for p in expected if expected[p] != actual[p]]
    if mismatches:
        raise ValueError(f'input SHA256 mismatch: {mismatches}')
    init = Path('/root/runs/elementary-20m-runs/run1.json')
    if sha(init) != 'd3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e':
        raise ValueError('init changed')
    write('runtime-freeze.json', {'at': now(), 'inputs': actual, 'init_sha256': sha(init),
                                'python_binary_sha256': sha(PY), 'python': sys.version,
                                'unit_manifest': sha(ROOT/'data/units-contract-v2/manifest.json'),
                                'replay_manifest': sha(ROOT/'data/units-contract-replay-v1/manifest.json')})
    # Existing baseline-six completed independently on identical frozen six samples.
    baseline = json.loads((ROOT/'baseline-six/summary.json').read_text(encoding='utf-8'))
    if baseline['model_sha256'] != sha(init):
        raise ValueError('baseline identity changed')
    run('baseline-units', evaluation(init, 'baseline-units'), ROOT/'baseline-units.log')
    command = [PY, '-u', 'scripts/train_units_contract.py', '--tools', str(REF), '--init', str(init),
               '--persona', str(REF/'persona.json'), '--new', 'data/units-contract-v2/train.jsonl',
               '--replay', 'data/units-contract-replay-v1/train.jsonl', '--out-dir', 'train',
               '--batch', '240', '--steps', '2000', '--lr', '0.0001', '--seed', '42', '--amp',
               '--cpu-threads', '4', '--log-every', '25', '--save-every', '500',
               '--token-budget', '16000', '--attention-budget', '20000000']
    write('training-command.json', {'command': command, 'deployment': False,
                                   'unit_epochs': 1.0, 'replay_fraction': .4,
                                   'unique_content_tokens': 40215137})
    run('training', command, LOG)
    stage('name-candidate')
    meta = json.loads((ROOT/'train/run.json').read_text(encoding='utf-8'))
    stamp = datetime.fromisoformat(meta['finished_at']).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d-%H%M%S')
    filename = 'mixed-'+stamp+'-units-contract-v2-replay.json'
    selected = ROOT/'train'/filename
    (ROOT/'train/candidate.json').rename(selected)
    meta.update(description='19.5M run1 continued on explicit-mode integer unit conversions and six-capability replay',
                series='mixed', deployment=False, selected_checkpoint=str(selected),
                checkpoint_sha256=sha(selected))
    (ROOT/'train/candidate.json.meta.json').unlink()
    write('train/'+filename+'.meta.json', meta)
    write('train/run.json', meta)
    run('candidate-evaluation', evaluation(selected, 'candidate-eval', six=True), ROOT/'candidate-eval.log')
    candidate = json.loads((ROOT/'candidate-eval/summary.json').read_text(encoding='utf-8'))
    comparison = {cap: {'baseline': baseline['six'][cap]['gate_score'],
                        'candidate': value['gate_score'],
                        'delta': round(value['gate_score']-baseline['six'][cap]['gate_score'], 4)}
                  for cap, value in candidate['six'].items()}
    regressions = [cap for cap, value in comparison.items() if value['delta'] < -5]
    report = {'six': comparison, 'regressions_over_5': regressions,
              'candidate': str(selected), 'checkpoint_sha256': sha(selected),
              'deployment': False, 'finished_at': now(),
              'content_assessment': 'pending independent full-output review; chat/essay proxies are not semantic proof'}
    write('comparison.json', report)
    meta['evals'] = {'unit_development': candidate['units'], 'six_comparison': comparison,
                     'regressions_over_5': regressions}
    write('train/'+filename+'.meta.json', meta)
    write('train/run.json', meta)
    shutil.copy2(LOG, ROOT/'training.log')
    STATE.update(status='completed-needs-review', finished_at=now(), candidate=str(selected),
                 checkpoint_sha256=sha(selected), regressions_over_5=regressions)
    stage('complete')
except BaseException as exc:
    STATE.update(status='failed', failed_at=now(), error=repr(exc))
    write('job-state.json', STATE)
    print(now(), 'FAILED', repr(exc), flush=True)
    raise
