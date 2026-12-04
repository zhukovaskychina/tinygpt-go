import pathlib,urllib.request,hashlib,json,time,datetime
out=pathlib.Path('data/course-expansion-sources-v1/belle-context-v3');out.mkdir(parents=True,exist_ok=False)
revision='dc32eb8955e10ae1cd4189a50a566ef8f8254a65';base='https://huggingface.co/datasets/BelleGroup/multiturn_chat_0.8M/resolve/'+revision+'/'
meta={'started_at':datetime.datetime.now().astimezone().isoformat(),'revision':revision,'source_url':base+'multiturn_chat_0.8M.json?download=true','status':'downloading','expected_bytes':990032546,'expected_sha256':'45cd6505d320e6ecb09801ffdb7103809c6ab41fed26e2d514d30469614ea2cc','training_ready':False,'deployment':False,'source_scope':'historical upstream raw source for new bounded context-aware curation, not semantic approval'}
mp=out/'download.meta.json'
def write():mp.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
write();start=time.monotonic();digest=hashlib.sha256();size=0;last=0
try:
 with urllib.request.urlopen(meta['source_url'],timeout=45) as resp,(out/'source.jsonl.part').open('xb') as f:
  while True:
   chunk=resp.read(4*1024*1024)
   if not chunk:break
   size+=len(chunk)
   if size>meta['expected_bytes']:raise ValueError('unexpected source size')
   digest.update(chunk);f.write(chunk)
   if size-last>=64*1024*1024:print('download_bytes='+str(size)+' elapsed='+str(round(time.monotonic()-start,1))+'s',flush=True);last=size
 assert size==meta['expected_bytes'] and digest.hexdigest()==meta['expected_sha256'],'source hash/size mismatch'
 (out/'source.jsonl.part').rename(out/'source.jsonl')
 with urllib.request.urlopen(base+'README.md',timeout=30) as resp:readme=resp.read()
 (out/'UPSTREAM-README.md').write_bytes(readme)
 meta.update(status='verified-source-only',sha256=digest.hexdigest(),bytes=size,upstream_readme_sha256=hashlib.sha256(readme).hexdigest(),finished_at=datetime.datetime.now().astimezone().isoformat(),elapsed_seconds=time.monotonic()-start)
except BaseException as exc:
 meta.update(status='failed',error=type(exc).__name__+': '+str(exc),finished_at=datetime.datetime.now().astimezone().isoformat(),bytes=size);write();raise
write();print('finished_at='+meta['finished_at']+' status='+meta['status'],flush=True)
