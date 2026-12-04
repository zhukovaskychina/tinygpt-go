"""Preserve completed rolling output and verify actual histories, without cleaning it."""
import argparse,pathlib,json,hashlib,subprocess,tarfile,re,collections
ap=argparse.ArgumentParser();ap.add_argument('--request',required=True);ap.add_argument('--slug',required=True);ap.add_argument('--input-sha',required=True);ap.add_argument('--review-dir',required=True);a=ap.parse_args();assert re.fullmatch('[a-z0-9_]+',a.request) and re.fullmatch('[a-z0-9-]+',a.slug) and re.fullmatch('[a-f0-9]{64}',a.input_sha)
H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();canonical=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'));read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
params=dict(request=a.request,slug=a.slug,input_sha=a.input_sha)
remote=r'''
import hashlib,json,shutil,tarfile
from pathlib import Path
P=json.loads(PARAMETERS);b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');s=b/'teacher-service-v5-omp1-control';q=b/'teacher-queue-v5-omp1-control'
r=json.loads((q/'done'/(P['request']+'.json')).read_text());assert r['mode']=='stepwise' and r['input_sha256']==P['input_sha'];raw=Path(r['out_path']);m=json.loads((raw/'run.meta.json').read_text());assert m['status']=='complete' and m['trajectories_sha256']==P['input_sha']
d=s/P['slug'];d.mkdir(exist_ok=False);shutil.copytree(raw,d/'actual');shutil.copy2(r['input_path'],d/'trajectories.jsonl');shutil.copytree(q/'requests'/P['request'],d/'request');shutil.copy2(q/'done'/(P['request']+'.json'),d/'request.json');archive=Path(str(d)+'.tar.xz')
with tarfile.open(archive,'x:xz',preset=6) as t:t.add(d,arcname=d.name)
print(json.dumps(dict(archive=str(archive),sha256=hashlib.sha256(archive.read_bytes()).hexdigest())))
'''.replace('PARAMETERS',repr(json.dumps(params)))
ssh=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','root@connect.cqa1.seetacloud.com','/root/miniconda3/bin/python3.12 -u -'];r=subprocess.run(ssh,input=remote,text=True,encoding='utf-8',capture_output=True,check=True);info=json.loads(r.stdout)
B=pathlib.Path('out/balanced-course-training-20261203/teacher-service-v5-omp1-control');archive=B/(a.slug+'.tar.xz');assert not archive.exists();subprocess.run(['scp','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-P','33090','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','root@connect.cqa1.seetacloud.com:'+info['archive'],str(archive)],check=True);assert F(archive)==info['sha256'];d=B/a.slug;assert not d.exists()
with tarfile.open(archive,'r:xz') as t:t.extractall(B,filter='data')
source=d/'trajectories.jsonl';assert F(source)==a.input_sha;ss=read(source);byid={x['id']:x for x in ss};raw=d/'actual/turns.raw.jsonl';meta=d/'actual/run.meta.json';m=json.loads(meta.read_text(encoding='utf-8'));rows=read(raw);candidates={x['id']:x for x in read(d/'actual/dialogues.candidate.jsonl')};assert set(byid)==set(candidates)
groups=collections.defaultdict(list)
for r in rows:assert r['trajectory_id'] in byid;groups[r['trajectory_id']].append(r)
reviews=[]
for x in ss:
 history=[];rs=sorted(groups[x['id']],key=lambda r:r['turn']);assert len({r['turn'] for r in rs})==len(rs)
 for turn,r in enumerate(rs,1):
  assert r['turn']==turn and H(canonical(x))==r['trajectory_sha256'];history.append(dict(role='user',content=x['users'][turn-1]));visible=[dict(role='system',content=x['system']),*history];assert visible==r['input_messages'] and H(canonical(visible))==r['input_sha256'];history.append(dict(role='assistant',content=r['raw_text']))
  if r['finish_reason']=='eos':assert r['observed_stop_token_id'] in r['effective_eos_token_ids']
 c=candidates[x['id']]
 if c['complete_trajectory']:assert c['messages']==history and len(rs)==len(x['users'])
 reviews.append(dict(trajectory_id=x['id'],source_trajectory=x,source_trajectory_sha256=H(canonical(x)),actual_candidate=c,actual_turn_records=rs,actual_prompt_chain_verified=True,history_is_real_generated_text_not_gold=True,raw_file=str(raw),raw_file_sha256=F(raw),input_source_file=str(source),input_source_file_sha256=F(source),semantic_review_pass=False,training_ready=False,deployment=False))
D=pathlib.Path(a.review_dir);D.mkdir();files={}
half=len(reviews)//2
for stem,part in [(f'all{len(reviews)}',reviews),(f'first{half}',reviews[:half]),(f'last{len(reviews)-half}',reviews[half:])]:
 p=D/(stem+'.rolling-full-review.input.jsonl');p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in part),encoding='utf-8');files[p.name]=F(p)
summary=dict(request=a.request,worlds=len(ss),requested_turns=sum(len(x['users']) for x in ss),actual_generated_turns=len(rows),finish_reasons=dict(collections.Counter(r['finish_reason'] for r in rows)),actual_prompt_chains_verified=True,model_instance=m['service']['model_instance_id'],load_count=m['service']['model_load_count'],started_at=m['started_at'],finished_at=m['finished_at'],generated_tokens=m['generated_tokens'],raw_sha256=F(raw),meta_sha256=F(meta),archive_sha256=F(archive),review_files=files,content_pass=False,training_ready=False,deployment=False)
(D/'collection.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))
