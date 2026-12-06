import hashlib,json,lzma,shutil,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
result=json.loads((ROOT/'reports/completion-audit.json').read_text());remote=result['checkpoint'];dest=ROOT/'candidate';dest.mkdir(exist_ok=True);filename=Path(remote).name
c=connect();last=[0]
def progress(done,total):
    if time.monotonic()-last[0]>10 or done==total:print(f'download_bytes={done}/{total}',flush=True);last[0]=time.monotonic()
try:
    code="import pathlib,lzma,shutil; p=pathlib.Path(%r); q=pathlib.Path(str(p)+'.xz'); f=q.open('xb'); z=lzma.LZMAFile(f,'w',preset=6); s=p.open('rb'); shutil.copyfileobj(s,z); z.close(); f.close(); print(q.stat().st_size)"%remote
    print('compressed_bytes='+run(c,[PY,'-c',code])[0],flush=True)
    with c.open_sftp() as s:
        s.get(remote+'.xz',str(dest/(filename+'.xz')),callback=progress,max_concurrent_prefetch_requests=32)
        s.get(remote+'.meta.json',str(dest/(filename+'.meta.json')),max_concurrent_prefetch_requests=32)
finally:c.close()
with lzma.open(dest/(filename+'.xz'),'rb') as src,(dest/filename).open('xb') as out:shutil.copyfileobj(src,out)
with (dest/filename).open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
if actual!=result['checkpoint_sha256']:raise ValueError('downloaded checkpoint SHA mismatch')
print('local_checkpoint_sha256='+actual,flush=True)
