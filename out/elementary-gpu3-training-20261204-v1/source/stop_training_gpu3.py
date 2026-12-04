from gpu3_io import ROOT,REMOTE,connect,run
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
code="""import pathlib,os,signal,json,datetime
p=pathlib.Path(%r); pid=int((p/'reports/student-training-v1.pid').read_text())
command=pathlib.Path('/proc/'+str(pid)+'/cmdline').read_bytes().replace(bytes([0]),b' ').decode()
assert str(p)+'/scripts/train_source_components.py' in command
os.kill(pid,signal.SIGTERM)
print(json.dumps({'signal':'SIGTERM','pid':pid,'requested_at':datetime.datetime.now().astimezone().isoformat(),'command':command}))
"""%REMOTE
c=connect()
try:
    output=run(c,[PY,'-c',code])[0]
    (ROOT/'reports/stop-request.json').write_text(output,encoding='utf-8');print(output,flush=True)
finally:c.close()
