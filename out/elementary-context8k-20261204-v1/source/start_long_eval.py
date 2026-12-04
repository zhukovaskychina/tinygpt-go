import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
R='/root/autodl-tmp/elementary-context8k-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
c=connect()
try:
    with c.open_sftp() as s:s.put(str(ROOT/'scripts/eval_long_context.py'),R+'/scripts/eval_long_context.py')
    final=json.loads((ROOT/'reports/completion-audit.json').read_text())['checkpoint'];init=R+'/init/'+json.loads((ROOT/'init-selection.json').read_text())['selected_name']
    for kind,model in [('candidate',final),('init',init)]:
        args=[PY,'-u',R+'/scripts/eval_long_context.py','--model',model,'--out',R+'/long-eval-'+kind]
        code="import pathlib,subprocess,json; p=pathlib.Path(%r); f=p.open('xb'); q=subprocess.Popen(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True); print(q.pid)"%(R+'/reports/long-eval-'+kind+'.log',json.dumps(args))
        print(kind+'_pid='+run(c,[PY,'-c',code])[0],flush=True)
finally:c.close()
