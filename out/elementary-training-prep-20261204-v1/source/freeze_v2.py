import json,sys
from datetime import datetime
from gpu_io import ROOT,REMOTE,PY,connect,put,run,get,launch
sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha
def save(path,x):
    with path.open('x',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
m=json.loads((ROOT/'package/manifest.training.json').read_text());m.update(baseline_report='../baseline-final-v2/report.json',baseline_report_sha256=sha(ROOT/'baseline-final-v2/report.json'),supersedes='manifest.training.json; tool case provenance corrected, scores and training messages unchanged')
save(ROOT/'package/manifest.training-v2.json',m)
config=json.loads((ROOT/'training-config.json').read_text());config['manifest']='package/manifest.training-v2.json';save(ROOT/'training-config-v2.json',config)
frozen=json.loads((ROOT/'frozen-inputs.json').read_text());frozen['created_at']=datetime.now().astimezone().isoformat(timespec='seconds');frozen['supersedes']='frozen-inputs.json; use v2 only'
changed=['scripts/run_frozen_experiment.py','scripts/evaluate_candidate.py','baseline-final-v2/report.json','baseline-final-v2/case-ledger.jsonl','package/manifest.training-v2.json','training-config-v2.json']
for relative in changed:frozen['files'][relative]=sha(ROOT/relative)
save(ROOT/'frozen-inputs-v2.json',frozen)
c=connect()
try:
    for relative in changed+['frozen-inputs-v2.json']:put(c,relative)
    # Verify the final manifest against the completed actual reader's sources.
    code="import json,pathlib; p=pathlib.Path(%r); a=json.loads((p/'package/manifest.training-v2.json').read_text()); b=json.loads((p/'reader-check-final/frozen.json').read_text()); assert a['plan']==b['plan']; assert a['gate_semantic_content_characters']==b['content_budget']['gate_semantic_content_characters']; assert all(a['pools'][k]['sha256']==v['sha256'] and a['pools'][k]['rows']==v['rows'] for k,v in b['sources'].items()); print('actual_reader_final_manifest_source_identity=passed')"%REMOTE
    print(run(c,[PY,'-c',code])[0],flush=True)
    print(run(c,[PY,'-u',REMOTE+'/scripts/run_frozen_experiment.py'])[0],flush=True)
    for relative in ['reader-check-final/frozen.json','reports/final-preflight.json']:get(c,relative)
    report={'started_at':frozen['created_at'],'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'status':'passed','formal_student_updates':0,'deployment':False,'full_actual_trainer_reader':'reader-check-final/frozen.json; exact source SHA/count/plan/content identity checked against final v2 manifest','frozen_input_preflight_exit_code':0,'manifest_sha256':sha(ROOT/'package/manifest.training-v2.json'),'frozen_inputs_sha256':sha(ROOT/'frozen-inputs-v2.json')}
    save(ROOT/'reports/final-preflight-v2.json',report);put(c,'reports/final-preflight-v2.json')
    print(json.dumps(report),flush=True)
finally:c.close()
