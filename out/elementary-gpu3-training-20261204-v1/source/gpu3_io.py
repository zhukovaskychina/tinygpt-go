"""GPU3 transport. Credentials are never written to source or logs."""
import json,shlex
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
PREP=REPO/'out/elementary-training-prep-20261204-v1'
REMOTE='/root/autodl-tmp/elementary-training-prep-20261204-v1'
def connect(password=None):
    c=paramiko.SSHClient();c.load_system_host_keys();c.set_missing_host_key_policy(paramiko.RejectPolicy())
    options=dict(hostname='connect.cqa1.seetacloud.com',port=41815,username='root',allow_agent=False,look_for_keys=False,timeout=20,banner_timeout=20,auth_timeout=20)
    if password is None:options['key_filename']=str(Path.home()/'.ssh/tinygpt_gpu_ed25519')
    else:options['password']=password
    c.connect(**options);return c
def run(c,args,check=True):
    _,out,err=c.exec_command(' '.join(shlex.quote(str(x)) for x in args));a=out.read().decode();b=err.read().decode();code=out.channel.recv_exit_status()
    if code and check:raise RuntimeError(f'remote command failed exit={code}: {a}\n{b}')
    return a,b,code
