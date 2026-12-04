import json,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
code="""import json,pathlib,subprocess
p=pathlib.Path(%r); o=p/'student-training-v1'; f=o/'run.meta.json'; m=json.loads(f.read_text()) if f.exists() else {}; f=o/'progress.jsonl'; rows=[json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []
slim=lambda r:{k:r.get(k) for k in ['step','loss','elapsed','timestamp','gradient_norm']}
print(json.dumps({'pid':int((p/'reports/student-training-v1.pid').read_text()),'meta':{k:m.get(k) for k in ['status','steps','params','started_at','finished_at','stopped_at','error']},'first_progress':slim(rows[0]) if rows else None,'latest_progress':slim(rows[-1]) if rows else None,'log_tail':(p/'reports/student-training-v1.log').read_text().splitlines()[-5:],'gpu':subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,utilization.gpu','--format=csv,noheader']).decode()}))
"""%REMOTE
c=connect()
try:r=json.loads(run(c,[PY,'-c',code])[0])
finally:c.close()
r['observed_at']=datetime.now().astimezone().isoformat()
(ROOT/'reports/latest-health.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
with (ROOT/'reports/health.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
print(json.dumps(r,ensure_ascii=False))
