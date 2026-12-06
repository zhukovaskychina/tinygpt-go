"""Read-only checkpoint hash and public Go CLI parity smoke check."""
import hashlib
import json
from pathlib import Path
import subprocess
import time

root = Path(__file__).resolve().parent
model = root/'candidate/mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json'
expected_sha = 'aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b'
h = hashlib.sha256()
with model.open('rb') as f:
    for b in iter(lambda: f.read(1024*1024), b''):
        h.update(b)
assert h.hexdigest() == expected_sha, 'downloaded checkpoint SHA256 mismatch'
meta = json.loads(model.with_name(model.name+'.meta.json').read_text(encoding='utf-8'))
assert meta['checkpoint_sha256'] == expected_sha and meta['deployment'] is False
cases = json.loads((root/'parity-cases.json').read_text(encoding='utf-8'))
raw = [json.loads(s) for s in (root/'gpu-balanced/candidate-eval/raw.jsonl').read_text(encoding='utf-8').splitlines()]
byq = {r['question']: r for r in raw if r['dataset'] == 'dev.numeric.jsonl'}
persona = json.loads((root/'reference/persona.json').read_text(encoding='utf-8'))
binary = root/'tinygpt-unit-verify.exe'
command = [str(binary), 'chat', '-model', str(model), '-persona', str(root/'reference/persona.json'),
           '-tokens', '128', '-greedy']
stdin = cases[0]['question']+'\n/reset\n'+cases[1]['question']+'\n/exit\n'
print('checkpoint SHA256 verified; loading once in native Go for two frozen greedy cases', flush=True)
started = time.monotonic()
process = subprocess.run(command, input=stdin, encoding='utf-8', stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, timeout=240)
label = persona['name']+'：'
outputs = [line.split(label, 1)[1] for line in process.stdout.splitlines() if label in line]
assert process.returncode == 0, process.stderr
assert len(outputs) == len(cases), process.stdout
rows = []
for case, actual in zip(cases, outputs):
    expected = byq[case['question']]['text']
    rows.append({'question': case['question'], 'gold': case['messages'][-1]['content'],
                 'torch': expected, 'go': actual, 'matches_torch': actual == expected,
                 'matches_gold': actual == case['messages'][-1]['content']})
report = {'checkpoint_sha256': expected_sha, 'deployment': False, 'go_exit': process.returncode,
          'elapsed_seconds': time.monotonic()-started, 'cases': rows,
          'go_binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
          'stdout': process.stdout, 'stderr': process.stderr,
          'passed': all(row['matches_torch'] for row in rows),
          'scope': 'two preregistered greedy parity cases; not a capability acceptance test'}
(root/'go-parity.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k not in ('stdout', 'stderr')}, ensure_ascii=False), flush=True)
assert report['passed'], 'Go/Torch output differs; see go-parity.json'
