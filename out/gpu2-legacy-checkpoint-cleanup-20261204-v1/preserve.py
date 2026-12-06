from pathlib import Path
import json,subprocess,base64,hashlib,tarfile,datetime,time,os
root=Path(__file__).resolve().parent
inv=json.loads((root/'inventory.exact.json').read_text())
archive=root/'verified-checkpoints-v2.tar.gz'
partial=root/'verified-checkpoints-v2.tar.gz.partial'
assert not archive.exists() and not partial.exists()
remote="""from pathlib import Path
import json,sys,gzip,tarfile,os
items=json.loads(PAYLOAD)
def checked(r):
 p=Path(r['path']);s=p.lstat()
 assert not p.is_symlink() and p.is_file() and p.resolve()==p
 assert (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(r['device'],r['inode'],r['bytes'],int(r['mtime_ns']),int(r['ctime_ns'])),str(p)
 return p
with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb',compresslevel=1,mtime=0) as gz:
 with tarfile.open(fileobj=gz,mode='w|') as tar:
  for r in items:
   p=checked(r);tar.add(p,arcname=r['relative'],recursive=False);checked(r)
"""
remote=remote.replace('PAYLOAD',repr(json.dumps(inv['files'])))
code=base64.b64encode(remote.encode()).decode()
cmd=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','32837','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','root@connect.cqa1.seetacloud.com',"/root/miniconda3/bin/python3.12 -B -c \"import base64;exec(base64.b64decode('"+code+"'))\""]
started=datetime.datetime.now().astimezone().isoformat()
print('backup_started_at='+started,flush=True)
with partial.open('xb') as out,(root/'backup-v2.stderr.log').open('xb') as err:
 proc=subprocess.Popen(cmd,stdout=out,stderr=err)
 while proc.poll() is None:
  time.sleep(10)
  print('backup_bytes='+str(partial.stat().st_size),flush=True)
 assert proc.returncode==0,(proc.returncode,(root/'backup-v2.stderr.log').read_text())
print('backup_stream_complete; verifying every restored member',flush=True)
expected={r['relative']:r for r in inv['files']}
seen={}
with tarfile.open(partial,'r|gz') as tar:
 for member in tar:
  assert member.isfile() and member.name in expected and member.name not in seen
  row=expected[member.name];assert member.size==row['bytes']
  h=hashlib.sha256()
  with tar.extractfile(member) as f:
   for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
  assert h.hexdigest()==row['sha256'],member.name
  seen[member.name]=h.hexdigest()
  print('verified='+member.name,flush=True)
assert seen.keys()==expected.keys()
h=hashlib.sha256()
with partial.open('rb') as f:
 for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
assert not archive.exists()
partial.rename(archive)
meta=dict(started_at=started,finished_at=datetime.datetime.now().astimezone().isoformat(),archive=str(archive),archive_bytes=archive.stat().st_size,archive_sha256=h.hexdigest(),verified_member_sha256=seen,source_bytes=sum(r['bytes'] for r in inv['files']),backup_restoration_stream_verified=True,source_deleted=False,gpu1_verification='SSH closed connection twice; user states backup exists; independent local verified backup created instead')
(root/'backup.verified.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(meta,ensure_ascii=False),flush=True)

