import hashlib,json
from datetime import datetime
from gpu3_io import ROOT,PREP,REMOTE,connect,run
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
record={'requested_at':now(),'machine':3,'ssh_port':41815,'remote_root':REMOTE,'deployment':False,'status':'preflight','user_notified_before_start':True}
def save():(ROOT/'reports/training-launch.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
c=connect();save()
try:
    probe="import torch,json,sys; assert torch.cuda.is_available(); t=torch.tensor([1.,2.],device='cuda'); z=(t*t).sum(); torch.cuda.synchronize(); assert z.item()==5.; print(json.dumps({'python':sys.executable,'torch':torch.__version__,'cuda':torch.version.cuda,'device':torch.cuda.get_device_name(0),'total_memory_bytes':torch.cuda.get_device_properties(0).total_memory,'cuda_arithmetic_check':True}))"
    record['environment']=json.loads(run(c,[PY,'-c',probe])[0]);print(json.dumps(record['environment']),flush=True)
    checks=run(c,[PY,'-u',REMOTE+'/scripts/run_frozen_experiment.py'])[0]
    (ROOT/'reports/frozen-preflight.log').write_text(checks,encoding='utf-8')
    if 'frozen_preflight=passed' not in checks:raise ValueError('frozen preflight confirmation missing')
    print(checks,flush=True)
    expected=json.loads((PREP/'ready.json').read_text(encoding='utf-8'))
    code="import pathlib,hashlib,json; p=pathlib.Path(%r); print(json.dumps({'launcher':hashlib.sha256((p/'launch-training.sh').read_bytes()).hexdigest(),'init':hashlib.sha256((p/%r).read_bytes()).hexdigest(),'output_exists':(p/'student-training-v1').exists(),'log_exists':(p/'reports/student-training-v1.log').exists()}))"%(REMOTE,json.loads((PREP/'training-config-v2.json').read_text())['init'])
    identities=json.loads(run(c,[PY,'-c',code])[0]);record['identities']=identities
    if identities['launcher']!=expected['launch_script_sha256'] or identities['init']!=expected['local_init_sha256']:raise ValueError('launcher or initialization identity changed')
    if identities['output_exists'] or identities['log_exists']:raise FileExistsError('training output or log already exists; refusing duplicate launch')
    record['preflight_finished_at']=now();save()
    output=run(c,['sh',REMOTE+'/launch-training.sh'])[0]
    record.update(status='launched',launched_at=now(),launch_output=output,log_path=REMOTE+'/reports/student-training-v1.log',output_directory=REMOTE+'/student-training-v1')
    print(output,flush=True);save()
except BaseException as exc:record.update(status='failed',failed_at=now(),error=str(exc));save();raise
finally:c.close()
