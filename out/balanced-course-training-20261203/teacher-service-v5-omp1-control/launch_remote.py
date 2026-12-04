
from pathlib import Path
import tarfile,json,hashlib,os,subprocess
from datetime import datetime
b=Path('/root/autodl-tmp/elementary-balanced-20261203-v1');r=b/'teacher-service-v5-omp1-control';r.mkdir()
with tarfile.open(b/'teacher-service-v5-frozen-inputs.tar.xz') as t:t.extractall(r,filter='data')
f=json.loads((r/'freeze.json').read_text());oldq=b/'teacher-queue-v4-qwen35-calibration';cur=json.loads((oldq/'service.current.json').read_text());oldmeta=json.loads(Path(cur['meta_path']).read_text());assert oldmeta['status']=='stopped' and not Path('/proc/565602').exists()
gpu=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv,noheader'],text=True);assert not gpu.strip()
(r/'prior-v4-shutdown-observed.json').write_text(json.dumps(dict(observed_at=datetime.now().astimezone().isoformat(),old_process_exists=False,gpu_compute_processes=gpu,old_service_meta=oldmeta),indent=2))
assert hashlib.sha256((Path(f['model']).parent/'verified-model.json').read_bytes()).hexdigest()==f['model_manifest_sha256']
expected=json.loads((Path(f['code_snapshot'])/'snapshot.manifest.json').read_text())['source_files_sha256']
for k,v in expected.items():assert hashlib.sha256((Path(f['code_snapshot'])/k).read_bytes()).hexdigest()==v
for request in (r/'requests').glob('*.json'):
 req=json.loads(request.read_text());assert hashlib.sha256(Path(req['input_path']).read_bytes()).hexdigest()==req['input_sha256']
env=dict(os.environ);env['OMP_NUM_THREADS']='1'
probe=subprocess.check_output([f['python'],'-c',"import torch,json,os;print(json.dumps(dict(OMP_NUM_THREADS=os.environ.get('OMP_NUM_THREADS'),num_threads=torch.get_num_threads(),num_interop_threads=torch.get_num_interop_threads(),cuda_initialized=torch.cuda.is_initialized())))"],env=env,text=True);probed=json.loads(probe);assert probed['num_threads']==1 and not probed['cuda_initialized'];(r/'cpu-environment-before-load.json').write_text(probe)
q=Path(f['queue']);assert not q.exists();(b/'resident-v5-omp1-control').mkdir()
with (r/'service.stdout.log').open('xb') as out:
 p=subprocess.Popen([f['python'],'-u',str(Path(f['code_snapshot'])/'teacher_queue_service.py'),'--model',f['model'],'--queue',str(q),'--workspace-root',str(b)],env=env,stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
(r/'launch.json').write_text(json.dumps(dict(pid=p.pid,started_at=datetime.now().astimezone().isoformat(),only_environment_override=dict(OMP_NUM_THREADS='1'),source_sha256=expected,teacher_only=True,deployment=False),indent=2));print('started pid='+str(p.pid)+' '+probe)
