"""Stage the user's requested source snapshot, excluding data and credentials."""
import ast,collections,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
ARTIFACT=ROOT/'out/elementary-training-prep-20261204-v1'
EXT={'.go','.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.sh','.ps1','.cmd','.bat','.css'}
def git_paths(*args):return [x for x in subprocess.check_output(['git',*args,'-z'],cwd=ROOT).decode('utf-8').split('\0') if x]
selected=set()
for relative in git_paths('diff','--name-only')+git_paths('ls-files','--others','--exclude-standard'):
    p=Path(relative)
    if p.suffix in EXT or relative in ('AGENTS.md','.gitattributes') or relative.startswith('docs/') and p.suffix=='.md':selected.add(relative)
for path in (ROOT/'out').rglob('*'):
    if path.is_file() and path.suffix in EXT:selected.add(path.relative_to(ROOT).as_posix())
for relative in ['README.md','ready.json','training-config-v2.json','frozen-inputs-v2.json','package/manifest.training-v2.json','baseline-final-v2/report.json']:
    selected.add('out/elementary-training-prep-20261204-v1/'+relative)
patterns={
 'private_key':re.compile(r'-----BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY-----'),
 'service_key':re.compile(r'(?:sk-proj-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{16,}'),
 'password_assignment':re.compile(r'''(?i)(?:password|passwd|api_key|access_token|secret_key)\s*[:=]\s*['"]([^'"\r\n]{8,})['"]'''),
 'password_chinese':re.compile(r'密码[：:]\s*`?([A-Za-z0-9.+/=!_-]{12,})')}
flags=[];syntax=[];total=0
for relative in sorted(selected):
    path=ROOT/relative
    if not path.is_file():raise ValueError('nonfile stage path')
    content=path.read_bytes();total+=len(content);text=content.decode('utf-8-sig')
    if path.suffix=='.py':
        try:ast.parse(text,filename=relative)
        except SyntaxError as exc:syntax.append({'path':relative,'line':exc.lineno,'message':exc.msg})
    for name,pattern in patterns.items():
        for match in pattern.finditer(text):flags.append({'path':relative,'line':text.count('\n',0,match.start())+1,'kind':name})
report={'selected_files':len(selected),'selected_bytes':total,'source_extensions':dict(collections.Counter(Path(p).suffix for p in selected)),'credential_flags':flags,'python_syntax_errors':syntax,'data_and_weights_excluded':True}
(ARTIFACT/'reports/code-commit-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
if flags or syntax:raise SystemExit(2)
payload=b'\0'.join((':(literal)'+x).encode('utf-8') for x in sorted(selected))+b'\0'
result=subprocess.run(['git','add','-f','--pathspec-from-file=-','--pathspec-file-nul'],cwd=ROOT,input=payload,capture_output=True)
(ARTIFACT/'reports/git-add.log').write_bytes(result.stdout+result.stderr)
if result.returncode:raise SystemExit(result.returncode)
print('source_staging=complete')
