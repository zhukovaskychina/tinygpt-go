
from pathlib import Path
import tarfile,json,subprocess,hashlib
from datetime import datetime
b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');r=b/'teacher-service-v4-qwen35-calibration';r.mkdir()
with tarfile.open(b/'teacher-service-v4-inputs.tar.xz') as t:t.extractall(r,filter='data')
f=json.loads((r/'freeze.json').read_text());m=b/'teacher-qwen35-quality-control-v1'
assert hashlib.sha256((m/'verified-model.json').read_bytes()).hexdigest()==f['model_manifest_sha256']
for k,v in f['inputs'].items():assert hashlib.sha256((r/'inputs'/k).read_bytes()).hexdigest()==v
s=json.loads((m/'runtime-snapshot-v2/snapshot.manifest.json').read_text());print('snapshot_manifest',s,flush=True)
before=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv,noheader'],text=True)
assert not before.strip(),before
q=Path(f['queue']);assert not q.exists();(b/'resident-v4-qwen35-calibration').mkdir()
log=r/'service.stdout.log'
with log.open('xb') as out:
 p=subprocess.Popen([f['python'],'-u',str(m/'runtime-snapshot-v2/teacher_queue_service.py'),'--model',str(m/'model'),'--queue',str(q),'--workspace-root',str(b)],stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
(r/'launch.json').write_text(json.dumps(dict(pid=p.pid,started_at=datetime.now().astimezone().isoformat(),gpu_before=before,teacher_only=True,deployment=False),indent=2))
print('started pid='+str(p.pid),flush=True)
