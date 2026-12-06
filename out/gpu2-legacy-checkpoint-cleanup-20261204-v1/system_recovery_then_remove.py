from pathlib import Path
import ast,json,base64,subprocess
root=Path(__file__).resolve().parent
inv=json.loads((root/'inventory.exact.json').read_text())
tree=ast.parse((root/'remove_verified.py').read_text())
template=next(n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='remote' for t in n.targets) and isinstance(n.value,ast.Constant))
backup=r"""from pathlib import Path
import json,tarfile,gzip,hashlib,datetime,os,stat
items=json.loads(PAYLOAD)
assert os.uname().nodename=='autodl-container-d9f4fe5ygc-2f346799'
recovery=Path('/root/gpu2-legacy-checkpoint-recovery-20261204-v1')
assert not recovery.exists()
assert os.statvfs('/root').f_bavail*os.statvfs('/root').f_frsize>sum(r['bytes'] for r in items)+1073741824
recovery.mkdir(mode=0o700)
archive=recovery/'verified-checkpoints.tar.gz'
started=datetime.datetime.now().astimezone().isoformat()
with archive.open('xb') as target,gzip.GzipFile(fileobj=target,mode='wb',compresslevel=1,mtime=0) as gz,tarfile.open(fileobj=gz,mode='w|') as tar:
 for r in items:
  p=Path(r['path']);s=p.lstat()
  assert p.resolve()==p and stat.S_ISREG(s.st_mode) and not p.is_symlink()
  assert (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(r['device'],r['inode'],r['bytes'],int(r['mtime_ns']),int(r['ctime_ns']))
  tar.add(p,arcname=r['relative'],recursive=False)
  print(json.dumps(dict(event='archived_to_system_disk',path=r['path'])),flush=True)
print('Verifying all archived members before any deletion',flush=True)
expected={r['relative']:r for r in items};seen={}
with tarfile.open(archive,'r|gz') as tar:
 for m in tar:
  assert m.isfile() and m.name in expected and m.name not in seen
  r=expected[m.name];assert m.size==r['bytes'];h=hashlib.sha256()
  with tar.extractfile(m) as f:
   for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
  assert h.hexdigest()==r['sha256'],m.name;seen[m.name]=h.hexdigest()
assert seen.keys()==expected.keys()
h=hashlib.sha256()
with archive.open('rb') as f:
 for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
backup_meta=dict(archive=str(archive),archive_bytes=archive.stat().st_size,archive_sha256=h.hexdigest(),verified_member_sha256=seen,backup_restoration_stream_verified=True,started_at=started,finished_at=datetime.datetime.now().astimezone().isoformat(),preservation_location='GPU2 system disk; user also reports GPU1 copy, GPU1 SSH unavailable')
(recovery/'recovery.manifest.json').write_text(json.dumps(backup_meta,indent=2),encoding='utf-8')
print(json.dumps(dict(event='recovery_archive_verified',archive=str(archive),archive_bytes=archive.stat().st_size,archive_sha256=h.hexdigest(),members=len(seen))),flush=True)
"""
code=(backup+template.replace('BACKUP','backup_meta')).replace('PAYLOAD',repr(json.dumps(inv['files'])))
encoded=base64.b64encode(code.encode()).decode()
cmd=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','32837','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','root@connect.cqa1.seetacloud.com','/root/miniconda3/bin/python3.12 -B -u -']
with (root/'system-recovery-and-deletion-v2.stdout.log').open('xb') as out,(root/'system-recovery-and-deletion-v2.stderr.log').open('xb') as err:
 proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
 proc.stdin.write(code.encode());proc.stdin.close()
 for line in proc.stdout:
  out.write(line);out.flush();print(line.decode().rstrip(),flush=True)
 proc.wait()
 assert proc.returncode==0,(proc.returncode,(root/'system-recovery-and-deletion-v2.stderr.log').read_text())
print('cleanup_exit_code=0',flush=True)

