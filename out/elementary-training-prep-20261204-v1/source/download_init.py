import hashlib,json,lzma,shutil,time
from gpu_io import ROOT,REMOTE,connect
name=json.loads((ROOT/'init-selection.json').read_text())['selected_name'];c=connect();last=[0]
def progress(done,total):
    if time.monotonic()-last[0]>5 or done==total:print(f'download_bytes={done}/{total}',flush=True);last[0]=time.monotonic()
try:
    target=ROOT/'init'/(name+'.download-v2.xz')
    if target.exists():raise FileExistsError(target)
    with c.open_sftp() as s:s.get(REMOTE+'/init/'+name+'.xz',str(target),callback=progress,max_concurrent_prefetch_requests=32)
finally:c.close()
out=ROOT/'init'/name
with lzma.open(target,'rb') as src,out.open('xb') as dst:shutil.copyfileobj(src,dst)
with out.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
if actual!='0d2e629ae3574dc5cf91284db1ec61a7eaa20d48407ad77934f0cdcdef15970a':raise ValueError('initialization hash mismatch')
print('local_init_sha256='+actual,flush=True)
