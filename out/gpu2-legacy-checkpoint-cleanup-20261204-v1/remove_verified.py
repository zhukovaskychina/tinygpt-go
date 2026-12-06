from pathlib import Path
import json,subprocess,base64,hashlib,datetime
root=Path(__file__).resolve().parent
inv=json.loads((root/'inventory.exact.json').read_text())
bk=json.loads((root/'backup.verified.json').read_text())
assert bk['backup_restoration_stream_verified'] is True
assert bk['verified_member_sha256']=={r['relative']:r['sha256'] for r in inv['files']}
archive=Path(bk['archive']);assert archive.is_file() and archive.stat().st_size==bk['archive_bytes']
h=hashlib.sha256()
with archive.open('rb') as f:
 for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
assert h.hexdigest()==bk['archive_sha256']
remote=r"""from pathlib import Path
import os,json,hashlib,datetime,stat
items=json.loads(PAYLOAD);base=Path('/root/autodl-tmp')
assert os.uname().nodename=='autodl-container-d9f4fe5ygc-2f346799'
scope=['archive/ckpts','direction-course','direction-course-big','direction-dag-big','anchored-S-plus-small-triad-only-20261202-v1','anchored-K1000-recovered-research-weight-20261202-v1','G-margin-256-research-archive-20261202-v1','G-twohop-answer-change-margin-20261202-v1','anchored-role-repair-S-20261202-v1','anchored-single-weight-graph-144-20261202-v1','char-tools-continuation-20261202-v2']
roots=[base/x for x in scope];targets={r['path'] for r in items}
def checked(r):
 p=Path(r['path']);assert p.is_absolute() and p.resolve()==p and not p.is_symlink()
 assert any(p.is_relative_to(d) for d in roots) and str(p.relative_to(base))==r['relative']
 s=p.lstat();assert stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_nlink==1
 assert (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(r['device'],r['inode'],r['bytes'],int(r['mtime_ns']),int(r['ctime_ns'])),str(p)
 return p
def retained():
 rows=[]
 for d in roots:
  if d.exists():
   for p in sorted(d.rglob('*')):
    if p.is_file() and str(p) not in targets:
     s=p.lstat();rows.append((str(p),s.st_ino,s.st_size,str(s.st_mtime_ns),str(s.st_ctime_ns)))
 return rows
def holders():
 found=[]
 for proc in Path('/proc').iterdir():
  if not proc.name.isdecimal():continue
  try:
   cmd=(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
   if any(t in cmd for t in targets):found.append((proc.name,'cmdline'))
   for fd in (proc/'fd').iterdir():
    try:
     v=os.readlink(fd)
     if v in targets:found.append((proc.name,str(fd)))
    except FileNotFoundError:pass
   maps=(proc/'maps').read_text(errors='replace')
   if any(t in maps for t in targets):found.append((proc.name,'maps'))
  except (FileNotFoundError,ProcessLookupError):pass
 return found
task=base/'gpu2-natural-dialogue-6000-20261204-v1/progress.json'
before_task=json.loads(task.read_text());assert before_task['status']=='running' and Path('/proc/'+str(before_task['pid'])).exists()
survivors=retained()
for r in items:
 p=checked(r);h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
 assert h.hexdigest()==r['sha256'],str(p);checked(r)
assert not holders(),holders()
receipt_dir=base/'gpu2-legacy-checkpoint-cleanup-20261204-v1';receipt_dir.mkdir(exist_ok=False)
receipt=receipt_dir/'deletion.receipt.jsonl'
free_before=os.statvfs(base).f_bavail*os.statvfs(base).f_frsize
with receipt.open('x') as log:
 def record(x):
  text=json.dumps(x,ensure_ascii=False);log.write(text+'\n');log.flush();os.fsync(log.fileno());print(text,flush=True)
 record(dict(event='started',time=datetime.datetime.now().astimezone().isoformat(),free_before_bytes=free_before,checkpoint_count=len(items),local_verified_backup=BACKUP))
 for r in items:
  p=checked(r);p.unlink();assert not p.exists()
  record(dict(event='deleted',path=r['path'],bytes=r['bytes'],sha256=r['sha256'],time=datetime.datetime.now().astimezone().isoformat()))
 assert retained()==survivors,'retained sibling changed'
 after_task=json.loads(task.read_text());assert after_task['pid']==before_task['pid'] and Path('/proc/'+str(after_task['pid'])).exists()
 summary=dict(event='finished',finished_at=datetime.datetime.now().astimezone().isoformat(),deleted_count=len(items),deleted_bytes=sum(r['bytes'] for r in items),free_before_bytes=free_before,free_after_bytes=os.statvfs(base).f_bavail*os.statvfs(base).f_frsize,retained_sibling_files_verified=len(survivors),active_task_pid=after_task['pid'],active_task_status=after_task['status'],active_task_progress_before=before_task.get('input_dialogues_completed'),active_task_progress_after=after_task.get('input_dialogues_completed'),receipt=str(receipt))
 record(summary)
"""
remote=remote.replace('PAYLOAD',repr(json.dumps(inv['files']))).replace('BACKUP',repr(dict(archive=bk['archive'],sha256=bk['archive_sha256'],all_members_sha256_verified=True)))
code=base64.b64encode(remote.encode()).decode()
cmd=['ssh','-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-p','32837','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','root@connect.cqa1.seetacloud.com',"/root/miniconda3/bin/python3.12 -B -u -c \"import base64;exec(base64.b64decode('"+code+"'))\""]
with (root/'deletion.stdout.jsonl').open('xb') as out,(root/'deletion.stderr.log').open('xb') as err:
 proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
 for line in proc.stdout:
  out.write(line);out.flush();print(line.decode().rstrip(),flush=True)
 proc.wait()
 assert proc.returncode==0,(proc.returncode,(root/'deletion.stderr.log').read_text())
print('deletion_exit_code=0',flush=True)

