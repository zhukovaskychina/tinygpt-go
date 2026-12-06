import json,os,shlex,sys,time
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parents[1]
REMOTE='/root/autodl-tmp/elementary-training-prep-20261204-v1'
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
client=paramiko.SSHClient();client.load_system_host_keys();client.set_missing_host_key_policy(paramiko.RejectPolicy())
client.connect('connect.cqa1.seetacloud.com',port=32837,username='root',key_filename=str(Path.home()/'.ssh/tinygpt_gpu_ed25519'),allow_agent=False,look_for_keys=False,timeout=30)
sftp=client.open_sftp()
def run(args):
    command=' '.join(shlex.quote(str(x)) for x in args)
    _,out,err=client.exec_command(command,timeout=600);stdout=out.read().decode();stderr=err.read().decode();code=out.channel.recv_exit_status()
    print(stdout,flush=True)
    if stderr:print(stderr,file=sys.stderr,flush=True)
    if code:raise RuntimeError('remote exit '+str(code))
try:
    try:sftp.mkdir(REMOTE+'/source')
    except OSError:pass
    for rel in ['source/gpu_verify.py','scripts/train_source_components.py','scripts/test_source_components.py','init-selection.json']:
        sftp.put(str(ROOT/rel),REMOTE+'/'+rel)
    run([PY,'-u',REMOTE+'/source/gpu_verify.py'])
    sftp.get(REMOTE+'/reports/evaluator-parity.json',str(ROOT/'reports/evaluator-parity.json'))
    run([PY,'-m','unittest','discover','-s',REMOTE+'/scripts','-p','test_*course*.py','-v'])
finally:sftp.close();client.close()
