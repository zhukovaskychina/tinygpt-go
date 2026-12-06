"""Stage frozen data and run the actual reader, without optimizer execution."""
import hashlib,json,lzma,shlex,tarfile,time
from pathlib import Path
from gpu_io import ROOT,REMOTE,PY,connect,run,put,get,launch
archive=ROOT/'package-upload.tar.xz'
if archive.exists():raise FileExistsError(archive)
print('archive_started',flush=True)
with tarfile.open(archive,'w:xz',preset=6) as tar:
    # Exclude the temporary construction database; preserve all held data.
    for name in ('train','opened-dev','sealed','manifest.json','group-assignment.jsonl'):
        tar.add(ROOT/'package'/name,arcname='package/'+name)
print('archive_bytes='+str(archive.stat().st_size),flush=True)
c=connect()
try:
    put(c,'package-upload.tar.xz')
    run(c,['tar','-xJf',REMOTE+'/package-upload.tar.xz','-C',REMOTE])
    for relative in ('scripts/train_source_components.py','scripts/test_source_components.py'):put(c,relative)
    selection=json.loads((ROOT/'init-selection.json').read_text());name=selection['selected_name']
    plan=[PY,'-u',REMOTE+'/scripts/train_source_components.py','--manifest',REMOTE+'/package/manifest.json','--init',REMOTE+'/init/'+name,'--persona',REMOTE+'/reference/persona.json','--out',REMOTE+'/reader-check-v1','--steps','512','--microbatch','8','--lr','0.0001','--answer-aux-weight','0.5','--seed','20261204','--log-every','10','--save-every','128','--plan-only']
    print('reader_pid='+launch(c,plan,'reader-check-v1'),flush=True)
    code="import lzma,pathlib,shutil; p=pathlib.Path(%r); q=p.with_suffix(p.suffix+'.xz'); f=q.open('xb'); z=lzma.LZMAFile(f,'w',preset=6); src=p.open('rb'); shutil.copyfileobj(src,z); z.close(); f.close(); print(q.stat().st_size)"%(REMOTE+'/init/'+name)
    print('init_archive='+run(c,[PY,'-c',code])[0],flush=True)
    get(c,'init/'+name+'.xz')
    destination=ROOT/'init'/name
    if destination.exists():raise FileExistsError(destination)
    with lzma.open(ROOT/'init'/(name+'.xz'),'rb') as src,destination.open('xb') as target:
        import shutil;shutil.copyfileobj(src,target)
    with destination.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
    if actual!='0d2e629ae3574dc5cf91284db1ec61a7eaa20d48407ad77934f0cdcdef15970a':raise ValueError('downloaded initialization SHA mismatch')
    print('initialization_local_sha256='+actual,flush=True)
finally:c.close()
