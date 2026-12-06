"""Collect one immutable completed resident request; no model load or GPU action."""
import argparse
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--request',required=True)
p.add_argument('--slug',required=True)
p.add_argument('--input-sha',required=True)
p.add_argument('--review-dir',required=True)
p.add_argument('--sequence-start',type=int,required=True)
a=p.parse_args()
assert re.fullmatch(r'[a-z0-9_]+',a.request)
assert re.fullmatch(r'[a-z0-9-]+',a.slug)
assert re.fullmatch(r'[a-f0-9]{64}',a.input_sha)
sha=lambda b:hashlib.sha256(b).hexdigest()
params=dict(request=a.request,slug=a.slug,input_sha=a.input_sha)
remote=r'''
import hashlib,json,shutil,tarfile
from pathlib import Path
P=json.loads(PARAMETERS)
b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');s=b/'teacher-service-v5-omp1-control';q=b/'teacher-queue-v5-omp1-control'
r=json.loads((q/'done'/f"{P['request']}.json").read_text());assert r['input_sha256']==P['input_sha']
raw=Path(r['out_path']);meta=Path(str(raw)+'.meta.json');m=json.loads(meta.read_text())
assert m['status']=='complete' and m['jobs_sha256']==P['input_sha']
d=s/P['slug'];d.mkdir(exist_ok=False)
for f in (raw,meta):shutil.copy2(f,d/f.name)
shutil.copy2(r['input_path'],d/'jobs.jsonl');shutil.copytree(q/'requests'/P['request'],d/'request');shutil.copy2(q/'done'/f"{P['request']}.json",d/'request.json')
archive=Path(str(d)+'.tar.xz')
with tarfile.open(archive,'x:xz',preset=6) as t:t.add(d,arcname=d.name)
print(json.dumps(dict(archive=str(archive),sha256=hashlib.sha256(archive.read_bytes()).hexdigest())))
'''.replace('PARAMETERS',repr(json.dumps(params)))
ssh=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','root@connect.cqa1.seetacloud.com','/root/miniconda3/bin/python3.12 -u -']
r=subprocess.run(ssh,input=remote,text=True,encoding='utf-8',capture_output=True,check=True)
info=json.loads(r.stdout)
base=Path('out/balanced-course-training-20261203/teacher-service-v5-omp1-control')
archive=base/(a.slug+'.tar.xz');assert not archive.exists()
subprocess.run(['scp','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-P','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','root@connect.cqa1.seetacloud.com:'+info['archive'],str(archive)],check=True)
assert sha(archive.read_bytes())==info['sha256']
d=base/a.slug;assert not d.exists()
with tarfile.open(archive,'r:xz') as t:t.extractall(base,filter='data')
j=d/'jobs.jsonl';raw=d/(a.request+'.raw.jsonl');meta=Path(str(raw)+'.meta.json')
assert sha(j.read_bytes())==a.input_sha
jobs={x['id']:x for x in map(json.loads,j.read_text(encoding='utf-8').splitlines())}
raws=list(map(json.loads,raw.read_text(encoding='utf-8').splitlines()));m=json.loads(meta.read_text(encoding='utf-8'))
assert len(jobs)==len(raws)==m['completed']==m['jobs']
assert len({x['job_id'] for x in raws})==len(raws)
out=Path(a.review_dir);out.mkdir(exist_ok=False);rows=[]
for seq,r in enumerate(raws,a.sequence_start):
    job=jobs[r['job_id']]
    assert r['job_sha256']==sha(json.dumps(job,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
    assert r['finish_reason']=='eos' and r['observed_stop_token_id'] in r['effective_eos_token_ids']
    body=r['raw_text']
    rows.append(dict(sequence=seq,job=job,raw=r,body_raw=body,body_raw_sha256=sha(body.encode()),source_raw_file=str(raw),source_raw_file_sha256=sha(raw.read_bytes()),source_jobs_file=str(j),source_jobs_file_sha256=a.input_sha,training_ready=False))
assert len(rows)%2==0
files={}
for name,part in [('all'+str(len(rows)),rows),('first'+str(len(rows)//2),rows[:len(rows)//2]),('last'+str(len(rows)//2),rows[len(rows)//2:])]:
    f=out/(name+'.full-review.input.jsonl')
    with f.open('x',encoding='utf-8',newline='\n') as h:
        for row in part:h.write(json.dumps(row,ensure_ascii=False)+'\n')
    files[f.name]=sha(f.read_bytes())
summary=dict(request=a.request,rows=len(rows),input_sha256=a.input_sha,raw_sha256=sha(raw.read_bytes()),meta_sha256=sha(meta.read_bytes()),archive_sha256=info['sha256'],review_files=files,model_instance=m['service']['model_instance_id'],load_count=m['service']['model_load_count'],started_at=m['started_at'],finished_at=m['finished_at'],generated_tokens=m['generated_tokens'],all_observed_eos=True,content_review_pass=False,training_ready=False,deployment=False)
(out/'collection.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
