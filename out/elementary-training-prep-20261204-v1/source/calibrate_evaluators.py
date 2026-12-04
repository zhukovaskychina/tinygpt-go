import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import eval_planning_tools as tools
from eval_tools_inputschema import bind
from validate_rule_expansion import validate_row
from course_row_contract import canonical,sha
tools.bind_schema=bind
passed=0;failures=[]
for line in (ROOT/'evaluation/tools.closedloop.opened100.jsonl').open(encoding='utf-8'):
    row=json.loads(line);outputs=iter(m['content'] for m in row['wire_messages'] if m['role']=='assistant')
    def generate(request):return {'text':next(outputs),'stop_reason':'newline'}
    result=tools.run_episode(row,generate,lambda x:list(x),'')
    passed+=bool(result['metrics']['full_chain'])
    if not result['metrics']['full_chain']:failures.append({'id':row['id'],'metrics':result['metrics'],'violations':result['violations']})
rules=[json.loads(s) for s in (ROOT/'evaluation/reasoning.opened-groups102.jsonl').read_text(encoding='utf-8').splitlines()]
for row in rules:validate_row(row)
report={'scope':'grader positive controls only, not student generation','tools_reference_replay_full_chain':passed,'tool_reference_rows':100,'tool_failures':failures,'rule_reference_validator_pass':len(rules),'student_updates':0}
(ROOT/'reports/evaluator-positive-controls.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(canonical(report))
if failures:raise SystemExit(1)
