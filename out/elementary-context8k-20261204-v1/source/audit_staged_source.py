"""Check the staged snapshot without rewriting frozen line endings or artifacts."""
import ast
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
paths = subprocess.check_output(['git', 'diff', '--cached', '--name-only', '-z'], cwd=ROOT).decode().split('\0')
paths = [p for p in paths if p]
payload = ''.join(':' + p + '\n' for p in paths).encode()
result = subprocess.run(['git', 'cat-file', '--batch'], cwd=ROOT, input=payload, capture_output=True, check=True).stdout
offset = total = 0
flags = []
patterns = [re.compile(r'-----BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY-----'),
            re.compile(r'(?:sk-proj-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{16,}'),
            re.compile(r'''(?i)(?:password|passwd|api_key|access_token|secret_key)\s*[:=]\s*['"]([^'"\r\n]{8,})['"]''')]
for path in paths:
    end = result.index(b'\n', offset)
    header = result[offset:end].split()
    assert header[1] == b'blob', (path, header)
    size = int(header[2])
    data = result[end + 1:end + 1 + size]
    offset = end + 2 + size
    assert size < 2_000_000 and '.secrets/' not in path and not path.endswith(('.xz', '.u8', '.jsonl', '.pyc'))
    assert '/candidate/' not in path or path.endswith('.meta.json')
    text = data.decode('utf-8-sig')
    if path.endswith('.py'):
        ast.parse(text, filename=path)
    if path.endswith('.json'):
        json.loads(text)
    for pattern in patterns:
        if pattern.search(text):
            flags.append(path)
    total += size
assert not flags, 'Potential credentials in staged paths: ' + repr(flags)
subprocess.run(['git', '-c', 'core.whitespace=cr-at-eol', 'diff', '--cached', '--check'], cwd=ROOT, check=True)
print(json.dumps({'staged_files': len(paths), 'bytes': total, 'credential_flags': flags,
                  'python_syntax': 'passed', 'json_parse': 'passed',
                  'frozen_CRLF_preserved': True, 'weights_and_raw_data_excluded': True}))
