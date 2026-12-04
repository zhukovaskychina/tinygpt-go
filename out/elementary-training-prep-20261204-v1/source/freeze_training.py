import json,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha,canonical
def save(path,value):
    with path.open('x',encoding='utf-8') as f:f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
m=json.loads((ROOT/'package/manifest.json').read_text());audit=json.loads((ROOT/'reports/independent-package-audit.json').read_text());baseline=json.loads((ROOT/'baseline-final/report.json').read_text());reader=json.loads((ROOT/'reader-check-v1/frozen.json').read_text());control=json.loads((ROOT/'reports/evaluator-positive-controls.json').read_text())
if not audit['required_alignment_pass'] or not baseline['measurement_complete'] or control['tools_reference_replay_full_chain']!=100 or reader['plan']!=m['plan']:raise ValueError('readiness evidence incomplete')
name=json.loads((ROOT/'init-selection.json').read_text())['selected_name']
if reader['init']['sha256']!=baseline['model_sha256']:raise ValueError('baseline/init identity mismatch')
m.update(gates_passed=True,readiness_scope='Data/code/admission readiness for one experimental student training; not model capability or delivery acceptance',baseline_report='../baseline-final/report.json',baseline_report_sha256=sha(ROOT/'baseline-final/report.json'),package_audit_sha256=sha(ROOT/'reports/independent-package-audit.json'),actual_reader_frozen_sha256=sha(ROOT/'reader-check-v1/frozen.json'),row_training_ready_field_scope='Original source-row staging flag preserved in immutable rows; admission is controlled by this package manifest, mechanical checks and actual full trainer reader, not a claim of per-row expert certification',rule_claim_scope='Foundational broad-curriculum training experiment; shortcut-prone cells are not accepted as evidence of general rule learning',formal_training_started=False,deployment=False)
save(ROOT/'package/manifest.training.json',m)
config={'manifest':'package/manifest.training.json','init':'init/'+name,'persona':'reference/persona.json','training_output':'student-training-v1','steps':512,'macro_batch':1071,'microbatch':8,'lr':.0001,'answer-aux-weight':.5,'seed':20261204,'log-every':10,'save-every':128,'deployment':False,'formal_training_started':False,'notes':['Batch is the derived source-component macro batch, not the device microbatch.','Every selected row is visited once or twice; no unbounded cycling.','Old-source fixed objective coefficient mass is 40%; raw selected old row share is 19.0784%. Neither is a realized gradient share.','No optimizer exact resume; an init is weights only with fresh Adam and finite queues.']}
save(ROOT/'training-config.json',config)
files=[]
files.extend(p for p in (ROOT/'scripts').glob('*.py'))
files.extend([ROOT/'tools/torch_gpt.py',ROOT/'reference/eval-tools/torch_gpt.py',ROOT/'reference/eval_six_abilities.py',ROOT/'reference/persona.json',ROOT/'reference/vocabulary.json',ROOT/'init-selection.json',ROOT/'training-config.json',ROOT/'package/manifest.training.json'])
files.extend(p for p in (ROOT/'evaluation').rglob('*') if p.is_file())
files.extend(p for p in (ROOT/'package').rglob('*.jsonl'))
files.extend([ROOT/'baseline-final/report.json',ROOT/'baseline-final/case-ledger.jsonl',ROOT/'baseline-six-v2/raw.jsonl',ROOT/'baseline-six-v2/summary.json',ROOT/'baseline-tools-closedloop/meta.json',ROOT/'baseline-tools-closedloop/episodes.raw.jsonl',ROOT/'baseline-answer-ce-groups/summary.json',ROOT/'baseline-answer-ce-groups/groups.raw.jsonl',ROOT/'baseline-answer-ce-groups/answer-ce.raw.jsonl',ROOT/'reports/independent-package-audit.json',ROOT/'reports/evaluator-positive-controls.json',ROOT/'reports/evaluator-parity.json'])
mapping={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in sorted(set(files))}
mapping['init/'+name]=reader['init']['sha256'];mapping['init/'+name+'.meta.json']=sha(ROOT/'init'/(name+'.meta.json'))
save(ROOT/'frozen-inputs.json',{'created_at':datetime.now().astimezone().isoformat(timespec='seconds'),'files':mapping,'deployment':False,'formal_training_started':False,'authority':'Explicit user request to finish training preparation; --train is not invoked by preparation.'})
print(canonical({'files':len(mapping),'manifest_sha256':sha(ROOT/'package/manifest.training.json'),'frozen_sha256':sha(ROOT/'frozen-inputs.json'),'steps':512,'macro_batch':1071}))
