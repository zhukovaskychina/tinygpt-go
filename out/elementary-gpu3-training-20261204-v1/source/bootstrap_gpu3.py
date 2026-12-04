import base64,hashlib,json,os
from pathlib import Path
from gpu3_io import ROOT,REMOTE,connect,run
password=os.environ.pop('TINYGPT_GPU3_PASSWORD')
c=connect(password);del password
try:
    fingerprint='SHA256:'+base64.b64encode(hashlib.sha256(c.get_transport().get_remote_server_key().asbytes()).digest()).decode().rstrip('=')
    public=(Path.home()/'.ssh/tinygpt_gpu_ed25519.pub').read_bytes().strip()
    with c.open_sftp() as s:
        try:s.stat('/root/.ssh')
        except FileNotFoundError:s.mkdir('/root/.ssh')
        s.chmod('/root/.ssh',0o700)
        try:
            with s.open('/root/.ssh/authorized_keys','rb') as stream:old=stream.read()
        except FileNotFoundError:old=b''
        if public not in old.splitlines():
            with s.open('/root/.ssh/authorized_keys','ab') as stream:stream.write((b'' if not old or old.endswith(b'\n') else b'\n')+public+b'\n')
        s.chmod('/root/.ssh/authorized_keys',0o600)
finally:c.close()
c=connect()
try:
    code="""import pathlib,json,subprocess,sys,shutil,socket
base=pathlib.Path(%r)
paths=[str(base),str(base/'frozen-inputs-v2.json'),'/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python','/root/miniconda3/bin/python']
report={'hostname':socket.gethostname(),'paths':{p:pathlib.Path(p).exists() for p in paths},'python':sys.executable,'disk_bytes':shutil.disk_usage('/root/autodl-tmp')._asdict(),'gpu':subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.total,memory.used,utilization.gpu,uuid','--format=csv,noheader']).decode(),'relevant_processes':[s for s in subprocess.check_output(['ps','-eo','pid,etime,args']).decode().splitlines() if any(x in s for x in ['train_source_components.py','torch_train.py','teacher_course_worker.py']) and 'python3 -c' not in s]}
print(json.dumps(report))
"""%REMOTE
    probe=run(c,['sh','-c','command -v python; command -v python3; ls -ld /root/miniconda3/bin/python /root/miniconda3/bin/python3 /opt/conda/bin/python /usr/bin/python3 /root/autodl-tmp 2>/dev/null'],check=False)
    print(json.dumps({'bootstrap_host_fingerprint':fingerprint,'public_key_login_verified':True,'python_path_probe':probe[0]}),flush=True)
    candidates=['/root/miniconda3/bin/python','/opt/conda/bin/python','/usr/bin/python3']
    for candidate in candidates:
        a,b,status=run(c,[candidate,'-c',code],check=False)
        if status==0:report=json.loads(a);break
    else:raise RuntimeError('No Python interpreter at expected paths; see path probe')
    report['ssh_host_key_fingerprint']=fingerprint;report['public_key_login_verified']=True
    (ROOT/'reports/machine-probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True)
finally:c.close()
