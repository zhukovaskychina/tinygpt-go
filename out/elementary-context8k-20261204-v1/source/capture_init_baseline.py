import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';OLD='/root/autodl-tmp/elementary-training-prep-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
name=json.loads((ROOT/'init-selection.json').read_text())['selected_name']
args=[PY,'-u',OLD+'/scripts/eval_units_contract.py','--model',REMOTE+'/init/'+name,'--tools',OLD+'/reference/eval-tools','--reference-evaluator',OLD+'/reference/eval_six_abilities.py','--persona',OLD+'/reference/persona.json','--six-dir',OLD+'/evaluation/retention','--out',REMOTE+'/baseline-init-six','--batch-size','8','--task-labels','strip']
code="import pathlib,subprocess,json; p=pathlib.Path(%r); f=p.open('xb'); q=subprocess.Popen(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True); print(q.pid)"%(REMOTE+'/reports/baseline-init-six.log',json.dumps(args))
c=connect()
try:print('baseline_pid='+run(c,[PY,'-c',code])[0],flush=True)
finally:c.close()
