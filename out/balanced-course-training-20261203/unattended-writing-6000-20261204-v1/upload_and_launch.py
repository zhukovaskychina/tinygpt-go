"""Upload one immutable payload and detach its stdlib driver, not the teacher."""
import hashlib,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
REMOTE='/root/autodl-tmp/elementary-balanced-20261203-v1'
DEST=REMOTE+'/unattended-writing-6000-20261204-v1'
HOST='root@connect.cqa1.seetacloud.com'
OPTS=['-i','C:/Users/zx187/.ssh/tinygpt_gpu_ed25519','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes']
archive=HERE/'payload.tar.xz';digest=hashlib.sha256(archive.read_bytes()).hexdigest()
subprocess.run(['scp',*OPTS,'-P','33090',str(archive),HOST+':'+DEST+'.tar.xz'],check=True)
code='''from pathlib import Path
import json,os,hashlib,tarfile,subprocess
root=Path(REMOTE);dest=Path(DEST);archive=Path(DEST+'.tar.xz')
assert hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()==EXPECTED
q=root/'teacher-queue-v5-omp1-control'
cur=json.loads((q/'service.current.json').read_text());meta=json.loads(Path(cur['meta_path']).read_text())
assert meta['session_id']=='8d438529d44442548a2a6acf528da1f5' and meta['model_load_count']==1 and meta['status']=='running'
os.kill(meta['service_pid'],0)
assert not (q/'STOP').exists()
dest.mkdir(exist_ok=False)
with tarfile.open(archive,'r:xz') as tf:tf.extractall(dest,filter='data')
py=root/'teacher-qwen35-quality-control-v1/env/bin/python'
run=subprocess.run([str(py),'-u','-B',str(dest/'frozen-code/teacher_batch_queue_driver.py'),'--plan',str(dest/'masterplan.json'),'--state',str(dest/'driver-state'),'--poll-seconds','10','--detach'],text=True,capture_output=True)
print(json.dumps(dict(payload_sha256=EXPECTED,teacher_pid=meta['service_pid'],model_instance=meta['model_instance_id'],model_load_count=meta['model_load_count'],launch_exit_code=run.returncode,stdout=run.stdout,stderr=run.stderr),ensure_ascii=False))
raise SystemExit(run.returncode)
'''.replace('REMOTE',repr(REMOTE)).replace('DEST',repr(DEST)).replace('EXPECTED',repr(digest))
r=subprocess.run(['ssh',*OPTS,'-p','33090',HOST,'/root/miniconda3/bin/python3.12 -u -'],input=code,text=True,encoding='utf8',capture_output=True)
(HERE/'launch.stdout.log').write_text(r.stdout,encoding='utf8');(HERE/'launch.stderr.log').write_text(r.stderr,encoding='utf8')
print(r.stdout);print(r.stderr);raise SystemExit(r.returncode)
