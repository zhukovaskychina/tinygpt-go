import json,sys,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
archive=ROOT/'context8k-package.tar.xz'
if not archive.exists():
    with tarfile.open(archive,'w:xz',preset=6) as t:
        for folder in ['scripts','tools','reference','long-course-v2','package']:t.add(ROOT/folder,arcname=folder)
c=connect()
try:
    with c.open_sftp() as s:s.put(str(archive),REMOTE+'/'+archive.name)
    run(c,['tar','-xJf',REMOTE+'/'+archive.name,'-C',REMOTE])
    with c.open_sftp() as s:s.put(str(ROOT/'scripts/test_context8k_runtime.py'),REMOTE+'/scripts/test_context8k_runtime.py')
    commands=[
      [PY,'-m','unittest','discover','-s',REMOTE+'/scripts','-p','test_context8k_runtime.py','-v'],
      [PY,'-u',REMOTE+'/scripts/probe_context8k.py'],
      [PY,'-u',REMOTE+'/scripts/train_context8k.py','--manifest',REMOTE+'/package/manifest.candidate.json','--init',REMOTE+'/init/'+json.loads((ROOT/'init-selection.json').read_text())['selected_name'],'--persona',REMOTE+'/reference/persona.json','--out',REMOTE+'/reader-check','--steps','512','--microbatch','16','--max-microbatch-attention','67108864','--lr','0.0001','--answer-aux-weight','0.5','--seed','20261204','--log-every','10','--save-every','128','--plan-only']]
    for i,command in enumerate(commands):
        a,b,n=run(c,command,check=False);(ROOT/'reports'/f'gpu-verify-{i}.log').write_text(a+b,encoding='utf-8')
        print('verification='+str(i)+' exit='+str(n)+'\n'+(a+b)[-1200:],flush=True)
        if n:raise RuntimeError('GPU verification failed')
    with c.open_sftp() as s:
        for relative in ['reports/context8k-numerical-probe.json','reader-check/frozen.json','reader-check.coverage-preflight.json','init/'+json.loads((ROOT/'init-selection.json').read_text())['selected_name']+'.meta.json']:
            local=ROOT/relative;local.parent.mkdir(parents=True,exist_ok=True);s.get(REMOTE+'/'+relative,str(local),max_concurrent_prefetch_requests=32)
finally:c.close()
