"""Independent output invariants; unsupported semantic scopes remain explicit."""
import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import checked_messages,digest,restore_wire,sha,validate_wire
from course_quality_rules import analyze
from validate_rule_expansion import exact,text_math

run=ROOT/'full-pass-v4';export=run/'export';manifest=json.loads((export/'manifest.json').read_text(encoding='utf-8'))
source=REPO/'out/course-budget-fill-20261204-v1/export-expanded';original_tools={}
for line in (source/'tools.new.jsonl').open(encoding='utf-8'):
    original=json.loads(line);original_tools[original['id']]=original
checked=collections.Counter();coverage=collections.Counter();not_idempotent=[]
pending={json.loads(line)['candidate']['source_document_id'] for line in (run/'quarantine.jsonl').open(encoding='utf-8')}
for filename,item in manifest['files'].items():
    path=export/filename
    if sha(path)!=item['sha256']:raise ValueError('candidate SHA')
    for line in path.open(encoding='utf-8'):
        row=json.loads(line);checked_messages(row['messages']);cap=row['capability'];checked[cap]+=1
        if row['id']!=cap+':'+digest(row['messages']):raise ValueError('message identity')
        if row['source_document_id'] in pending:raise ValueError('quarantined parent reentered')
        if row['training_ready'] or row['deployment'] or row['split']!='unassigned':raise ValueError('quality promotion')
        for span in row.get('answer_spans',[]):
            text=row['messages'][span['message_index']]['content'];a,b=span['start'],span['end']
            if not 0<=a<b<=len(text):raise ValueError('span boundary')
            if row.get('answer') and text[a:b]!=row['answer']:raise ValueError('span gold')
        if cap=='tools':
            wire=row['wire_messages'];validate_wire(wire)
            original_id=row.get('metadata',{}).get('mechanical_repair',{}).get('original_id',row['id'])
            if wire[1:]!=original_tools[original_id]['wire_messages'][1:]:raise ValueError('tool call/result/user changed')
            if restore_wire(row['messages'],row['metadata']['adapter_map'])!=wire:raise ValueError('carrier loss')
            if any('inputSchema' not in t or 'parameters' in t for t in json.loads(wire[0]['content'])['tools']):raise ValueError('mixed tool schema')
        if cap=='math':
            try:d=text_math(row['messages'][0]['content'])
            except (ValueError,SyntaxError,ZeroDivisionError):coverage['math_unscored']+=1
            else:
                output=row['messages'][-1]['content'];answer=output.split('答案：')[-1].rstrip('。')
                if d['kind']=='arithmetic':
                    if exact(answer)!=d['value']:raise ValueError('math final')
                    if '列出每一步' in row['messages'][0]['content']:
                        for step in output.split('；')[:-1]:
                            a,b=step.split('=')
                            if exact(a)!=exact(b):raise ValueError('math false equation')
                elif answer!=str(d['value']):raise ValueError('relation/remainder')
                coverage['math_checked']+=1
        # Reapplying rules must not edit accepted rows or flag them for isolation.
        result=analyze(row)
        if result['changed'] or result['quarantine']:not_idempotent.append({'id':row['id'],'findings':result['findings']})
    print('postcheck_pool='+cap+' rows='+str(checked[cap]),flush=True)
if not_idempotent:raise ValueError('not idempotent: '+json.dumps(not_idempotent[:3],ensure_ascii=False))
result={'checked_rows':dict(checked),'total':sum(checked.values()),'math':dict(coverage),'tool_call_result_user_messages_preserved':True,'parent_quarantine_reentry':0,'rule_second_pass_new_changes':0,'rule_second_pass_new_quarantines':0,'boundaries_ids_answer_spans':True,'manifest_sha256':sha(export/'manifest.json'),'code_sha256':sha(__file__),'student_training_started':False}
(ROOT/'postcheck.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,ensure_ascii=False),flush=True)
