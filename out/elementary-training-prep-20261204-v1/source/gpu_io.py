"""Task-scoped SSH helpers. Known host and existing public key only."""
import json,os,shlex,sys
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parents[1]
REMOTE='/root/autodl-tmp/elementary-training-prep-20261204-v1'
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
TEACHER='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/model'
def connect():
    c=paramiko.SSHClient();c.load_system_host_keys();c.set_missing_host_key_policy(paramiko.RejectPolicy())
    c.connect('connect.cqa1.seetacloud.com',port=32837,username='root',key_filename=str(Path.home()/'.ssh/tinygpt_gpu_ed25519'),allow_agent=False,look_for_keys=False,timeout=30)
    return c
def run(c,args,check=True):
    _,out,err=c.exec_command(' '.join(shlex.quote(str(x)) for x in args));a=out.read().decode();b=err.read().decode();code=out.channel.recv_exit_status()
    if check and code:raise RuntimeError(f'remote exit={code}: {a}\n{b}')
    return a,b,code
def put(c,relative):
    remote=REMOTE+'/'+relative
    run(c,['mkdir','-p',str(Path(remote).parent).replace('\\','/')])
    with c.open_sftp() as s:s.put(str(ROOT/relative),remote)
def get(c,relative):
    (ROOT/relative).parent.mkdir(parents=True,exist_ok=True)
    with c.open_sftp() as s:s.get(REMOTE+'/'+relative,str(ROOT/relative),max_concurrent_prefetch_requests=32)
def launch(c,args,stem,env=None):
    # New fixed logs; refuse accidental replacement of a previous run.
    code="import os,pathlib,subprocess,json; a=json.loads(%r); p=pathlib.Path(%r); p.parent.mkdir(parents=True,exist_ok=True); f=p.open('xb'); e=os.environ.copy(); e.update(json.loads(%r)); q=subprocess.Popen(a,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,env=e); print(q.pid)"%(json.dumps(list(map(str,args))),REMOTE+'/reports/'+stem+'.log',json.dumps(env or {}))
    return run(c,[PY,'-c',code])[0].strip()
