from pathlib import Path
import urllib.request,json,hashlib,datetime,importlib.util
from modelscope.hub.api import HubApi
b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1/source-smoltalk-everyday-v1');b.mkdir(exist_ok=False)
expected={'everyday.parquet':'8c7ccee012ec1486a673d2a09970d6263ea3abe34e4f3fa788f30febb30957e4'}
(b/'expected.json').write_text(json.dumps({'repository':'opencsg/smoltalk-chinese','provider':'ModelScope publisher namespace opencsg','hf_primary_sha256':expected,'hf_reference':'https://huggingface.co/datasets/opencsg/smoltalk-chinese/blob/main/everyday.parquet','teacher_or_student_inference':False,'training_ready':False,'deployment':False},indent=2))
meta={'started_at':datetime.datetime.now().astimezone().isoformat(),'status':'starting','files':[]}
try:
 for name in ['README.md','opencsg模型社区许可协议.pdf','everyday.parquet']:
  print('fetching='+name,flush=True);u=HubApi().get_dataset_file_url(name,'smoltalk-chinese','opencsg',revision='master');dest=b/(name+'.part');count=0
  with urllib.request.urlopen(u,timeout=30) as r, dest.open('xb') as f:
   headers=dict(r.headers);host=r.url.split('/')[2]
   while True:
    chunk=r.read(1048576)
    if not chunk:break
    f.write(chunk);count+=len(chunk)
    if count%4194304==0:print('downloaded='+str(count),flush=True)
  h=hashlib.sha256(dest.read_bytes()).hexdigest()
  if name in expected:assert h==expected[name],'primary SHA mismatch'
  dest.rename(b/name);meta['files'].append({'name':name,'bytes':count,'sha256':h,'resolved_host':host,'http_headers':headers,'matches_hf_primary_sha256':h==expected[name] if name in expected else None});print('verified='+name+' sha='+h,flush=True)
 meta['status']='complete';meta['pyarrow_available']=importlib.util.find_spec('pyarrow') is not None
except BaseException as e:meta['status']='failed';meta['error']=repr(e);raise
finally:
 meta['finished_at']=datetime.datetime.now().astimezone().isoformat();(b/'fetch.meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2));print('finished_at='+meta['finished_at'],flush=True)
