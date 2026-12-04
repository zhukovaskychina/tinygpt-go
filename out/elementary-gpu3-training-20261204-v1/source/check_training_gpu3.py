import json
from datetime import datetime
from gpu3_io import ROOT,REMOTE,connect,run
PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
code="""import json,pathlib,subprocess,os
p=pathlib.Path(%r); out=p/'student-training-v1'; log=p/'reports/student-training-v1.log'
pid=int((p/'reports/student-training-v1.pid').read_text()); alive=pathlib.Path('/proc/'+str(pid)).exists()
meta=json.loads((out/'run.meta.json').read_text()) if (out/'run.meta.json').exists() else {}
progress=[json.loads(s) for s in (out/'progress.jsonl').read_text().splitlines()] if (out/'progress.jsonl').exists() else []
view=lambda r:{k:r.get(k) for k in ('step','loss','elapsed','gradient_norm','timestamp')}
report={'pid':pid,'alive':alive,'log_tail':log.read_text().splitlines()[-7:],'run_meta':{k:meta.get(k) for k in ('status','started_at','finished_at','stopped_at','steps','params','final_loss','error')},'progress_rows':len(progress),'first_progress':view(progress[0]) if progress else None,'latest_progress':view(progress[-1]) if progress else None,'gpu':subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu','--format=csv,noheader']).decode(),'checkpoints':[f.name for f in out.glob('mixed-*.json')]+[f.name for f in out.glob('course.step*.json')]}
print(json.dumps(report,allow_nan=False))
"""%REMOTE
c=connect()
try:report=json.loads(run(c,[PY,'-c',code])[0])
finally:c.close()
report['observed_at']=datetime.now().astimezone().isoformat(timespec='seconds')
with (ROOT/'reports/health-snapshots.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(report,ensure_ascii=False,allow_nan=False)+'\n')
(ROOT/'reports/latest-health.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
