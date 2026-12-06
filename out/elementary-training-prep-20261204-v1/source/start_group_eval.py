import json
from gpu_io import ROOT,REMOTE,PY,connect,put,get,launch,run
c=connect()
try:
    for rel in ('evaluation/reasoning.opened-groups102.jsonl','scripts/score_baseline_oracles.py','scripts/eval_answer_ce_groups.py','scripts/validate_rule_expansion.py'):
        put(c,rel)
    name=json.loads((ROOT/'init-selection.json').read_text())['selected_name']
    print('groups_pid='+launch(c,[PY,'-u',REMOTE+'/scripts/eval_answer_ce_groups.py','--model',REMOTE+'/init/'+name,'--out',REMOTE+'/baseline-answer-ce-groups'],'baseline-answer-ce-groups'),flush=True)
    for rel in ('baseline-tools-closedloop/meta.json','baseline-tools-closedloop/episodes.raw.jsonl'):get(c,rel)
    print(run(c,['tail','-n','2',REMOTE+'/reports/baseline-content-teacher.log'])[0])
finally:c.close()
