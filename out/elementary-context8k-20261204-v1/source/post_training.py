"""Verify committed coverage and launch frozen evaluations after training."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';OLD='/root/autodl-tmp/elementary-training-prep-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
code="""import json,pathlib,hashlib,collections
p=pathlib.Path(%r); o=p/'student-training-v1'; m=json.loads((o/'run.meta.json').read_text()); done=json.loads((o/'completed.json').read_text()); manifest=json.loads((p/'package/manifest.training.json').read_text())
assert m['status']=='finished' and m['steps']==512 and m['finished_at']; checkpoint=o/done['checkpoint']
with checkpoint.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
assert actual==done['sha256']; meta=json.loads(pathlib.Path(str(checkpoint)+'.meta.json').read_text()); ledger=o/meta['exposure_directory']; rows=visits=prior_visits=0; detail={}
for key,desc in manifest['pools'].items():
    current=(ledger/(key+'.exposure.u8')).read_bytes(); cumulative=(ledger/(key+'.cumulative-exposure.u8')).read_bytes(); prior=manifest.get('prior_exposures',{}).get(key); before=(p/'package'/prior['path']).read_bytes() if prior else bytes(desc['rows'])
    assert len(current)==len(cumulative)==len(before)==desc['rows']; assert min(current)>=1 and max(cumulative)<=2
    assert all(a+b==c for a,b,c in zip(current,before,cumulative)); rows+=len(current);visits+=sum(current);prior_visits+=sum(before)
    detail[key]={'rows':len(current),'visits':sum(current),'current_distribution':dict(collections.Counter(current)),'cumulative_distribution':dict(collections.Counter(cumulative))}
report={'status':'passed','checkpoint':str(checkpoint),'checkpoint_sha256':actual,'steps':m['steps'],'started_at':m['started_at'],'finished_at':m['finished_at'],'final_loss':m['final_loss'],'actual_parameters':m['student_budget']['actual_student_parameters'],'train_rows':rows,'visited_unique_rows':rows,'new_visits':visits,'prior_visits':prior_visits,'cumulative_visits':visits+prior_visits,'cumulative_max':2,'per_component':detail,'deployment':False}
(p/'reports/completion-audit.json').write_text(json.dumps(report,indent=2)+'\\n');print(json.dumps(report))
"""%REMOTE
c=connect()
try:
    result=json.loads(run(c,[PY,'-c',code])[0]);(ROOT/'reports/completion-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='per_component'}),flush=True)
    for relative in ['student-training-v1/completed.json','student-training-v1/run.meta.json','reports/baseline-init-six.log','baseline-init-six/summary.json','baseline-init-six/raw.jsonl']:
        local=ROOT/relative;local.parent.mkdir(parents=True,exist_ok=True)
        with c.open_sftp() as s:s.get(REMOTE+'/'+relative,str(local),max_concurrent_prefetch_requests=32)
    with c.open_sftp() as s:s.get(result['checkpoint']+'.meta.json',str(ROOT/'reports/final-checkpoint.meta.json'),max_concurrent_prefetch_requests=32)
    args=[PY,'-u',OLD+'/scripts/evaluate_candidate.py','--model',result['checkpoint'],'--out',REMOTE+'/post-eval-v1']
    launch="import pathlib,subprocess,json; p=pathlib.Path(%r); f=p.open('xb'); q=subprocess.Popen(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True); print(q.pid)"%(REMOTE+'/reports/post-eval-v1.log',json.dumps(args))
    print('eval_pid='+run(c,[PY,'-c',launch])[0],flush=True)
finally:c.close()
