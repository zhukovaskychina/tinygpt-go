"""Submit immutable input to the existing v5 resident teacher; never starts a model."""
import argparse,hashlib,json,subprocess,tarfile,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--trajectories',required=True);p.add_argument('--input-sha',required=True);a=p.parse_args();assert re.fullmatch('[a-z0-9_]+',a.request);assert re.fullmatch('[a-f0-9]{64}',a.input_sha)
f=Path(a.trajectories);assert hashlib.sha256(f.read_bytes()).hexdigest()==a.input_sha
local=Path('out/balanced-course-training-20261203/teacher-service-v5-omp1-control')/('submit-'+a.request);local.mkdir()
archive=local/'input.tar.xz'
with tarfile.open(archive,'x:xz',preset=6) as t:t.add(f,arcname='trajectories.jsonl')
ssh=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','root@connect.cqa1.seetacloud.com','/root/miniconda3/bin/python3.12 -u -']
params=dict(id=a.request,sha=a.input_sha,archive_sha=hashlib.sha256(archive.read_bytes()).hexdigest())
remote=r"""
import json,os
from pathlib import Path
P=json.loads(PARAMETERS);b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');q=b/'teacher-queue-v5-omp1-control';os.kill(568546,0);assert not (q/'STOP').exists()
for state in ['pending','running','done','errors']:assert not (q/state/(P['id']+'.json')).exists()
assert not (q/'requests'/P['id']).exists()
d=b/'resident-v5-inputs'/P['id'];d.mkdir(parents=True,exist_ok=False);print(json.dumps(dict(upload_directory=str(d))))
""".replace('PARAMETERS',repr(json.dumps(params)))
r=subprocess.run(ssh,input=remote,text=True,encoding='utf-8',capture_output=True,check=True);d=json.loads(r.stdout)['upload_directory']
subprocess.run(['scp','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-P','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',str(archive),'root@connect.cqa1.seetacloud.com:'+d+'/input.tar.xz'],check=True)
remote=r"""
import json,hashlib,tarfile,os
from pathlib import Path
P=json.loads(PARAMETERS);b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');q=b/'teacher-queue-v5-omp1-control';d=b/'resident-v5-inputs'/P['id'];a=d/'input.tar.xz';assert hashlib.sha256(a.read_bytes()).hexdigest()==P['archive_sha']
with tarfile.open(a,'r:xz') as t:
 assert t.getnames()==['trajectories.jsonl'];t.extractall(d,filter='data')
f=d/'trajectories.jsonl';assert hashlib.sha256(f.read_bytes()).hexdigest()==P['sha'];out=b/'resident-v5-omp1-control'/(P['id']);assert not out.exists() and not Path(str(out)+'.meta.json').exists();os.kill(568546,0);assert not (q/'STOP').exists()
r=dict(id=P['id'],mode='stepwise',input_path=str(f),input_sha256=P['sha'],out_path=str(out),parameters=dict(batch=8,seed=20261204,enable_thinking=False));stage=d/'request.staged.json';stage.write_text(json.dumps(r,ensure_ascii=False)+'\n');stage.rename(q/'pending'/(P['id']+'.json'));print(json.dumps(r))
""".replace('PARAMETERS',repr(json.dumps(params)))
r=subprocess.run(ssh,input=remote,text=True,encoding='utf-8',capture_output=True,check=True);req=json.loads(r.stdout);(local/'submission.json').write_text(json.dumps(dict(request=req,source_local=str(f),archive_sha256=params['archive_sha'],new_model_load_requested=False),ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(req,ensure_ascii=False))
