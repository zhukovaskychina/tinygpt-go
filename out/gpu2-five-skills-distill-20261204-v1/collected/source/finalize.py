"""Deterministic format/notation recheck; never changes teacher answer content."""
import argparse
from collections import Counter
import hashlib,json,re,time,traceback
from pathlib import Path
from run import Runner,adapt_wire,restore_wire,basic,check_math,dumps,execute,now,put,sha

def repair_outer_array(text):
    """Only append a missing outer closing bracket; no field/value repair."""
    value=text.rstrip()
    if not value.startswith('[') or not value.endswith('}'):raise ValueError('not an outer-array-only repair')
    parsed=json.loads(value+']')
    if not isinstance(parsed,list) or len(parsed)!=2:raise ValueError('not two complete objects')
    return value+']'

def normalize_math(text):
    # Not a student-text rewrite: normalize notation only for the numeric oracle.
    return text.replace(r'\times','×').replace(r'\cdot','×').replace(r'\div','÷').replace('$','').replace(r'\,',' ')

def validate_tool_wire(row,wire):
    remaining=list(row['expected_operations']);calls=0;seen=set();users=[]
    pending=None;last_assistant=None;preface=row['family'] in (3,4)
    for message in wire[1:]:
        role=message['role'];text=message['content']
        if role=='user':
            if pending:raise ValueError('missing tool response')
            users.append(text)
        elif role=='assistant':
            if pending:raise ValueError('assistant before real tool response')
            basic(text,'eos');last_assistant=text
            if preface and len(users)==1:
                if text.lstrip().startswith('{'):raise ValueError('premature tool')
                if row['family']==3 and not any(w in text for w in ('每本','单价','一本','价格','多少钱')):raise ValueError('missing parameter not asked')
                continue
            if text.lstrip().startswith('{'):
                call=json.loads(text)
                if call['call_id'] in seen or calls>=3:raise ValueError('call identity/count')
                result=execute(row,call,remaining);seen.add(call['call_id']);calls+=1;pending=(call,result)
        elif role=='tool':
            if not pending:raise ValueError('unrequested tool result')
            call,result=pending
            if message['tool_call_id']!=call['call_id'] or message['name']!=call['name'] or json.loads(text)!=result:raise ValueError('wrong actual tool result')
            pending=None
        else:raise ValueError('unsupported wire role')
    if users!=row['users'] or pending or remaining or not last_assistant or last_assistant.lstrip().startswith('{'):raise ValueError('incomplete visible chain')
    if row['family']==6:
        if not any(w in last_assistant for w in ('失败','不可用','无法','没能','未能','暂时','没有查到')) or re.search(r'\d+\s*元',last_assistant):raise ValueError('failure not acknowledged')
    elif row['family']==5:
        if calls or not any(w in last_assistant for w in ('归还','守约','按时','还书','约定')):raise ValueError('unnecessary tool/irrelevant final')
    else:
        money=re.findall(r'(-?\d+(?:\.\d+)?)\s*元',last_assistant)
        if not money or float(money[-1])!=row['expected']:raise ValueError('wrong final currency value')
    return calls

class Recovery:
    def __init__(self,root,state,good,bad,seen):
        self.root=root;self.state=state;self.good=good;self.bad=bad;self.seen=seen;self.counts=Counter();self.accepted={};self.failed=Counter();self.current=None;self.repair=None
    def generate(self,requests,maximum):return [self.current]
    def accept(self,row,messages,extra=None):
        extra=dict(extra or {});meta=dict(extra.get('metadata',{}));meta['mechanical_recheck']=self.repair;extra['metadata']=meta
        Runner.accept(self,row,messages,extra)
    def reject(self,row,error):Runner.reject(self,row,error)
    def progress(self,*_):pass

def finalize(root):
    state=json.loads((root/'progress.json').read_text())
    original=[json.loads(x) for x in (root/'outputs/candidates.jsonl').read_text(encoding='utf-8').splitlines()]
    raw=[json.loads(x) for x in (root/'outputs/raw-generations.jsonl').read_text(encoding='utf-8').splitlines()]
    directory=root/'finalized';directory.mkdir(exist_ok=False)
    seen={hashlib.sha256(dumps(r['messages']).encode()).hexdigest() for r in original}
    ids={r['id'] for r in original};raw_by_id={};by_prefix={}
    for r in raw:
        raw_by_id[r['id']]=r;prefix=r['id'].split(':')[0];by_prefix.setdefault(prefix,[]).append(r)
    with (directory/'recovered.jsonl').open('x',encoding='utf-8') as good,(directory/'still-rejected.jsonl').open('x',encoding='utf-8') as bad:
        recovery=Recovery(root,state,good,bad,seen)
        rows={k:[json.loads(x) for x in (root/'inputs'/f'{k}.jsonl').read_text(encoding='utf-8').splitlines()] for k in ('reading','cot','tools')}
        for row in rows['reading']:
            if row['id']+'-q1' in ids or row['id']+'-q2' in ids:continue
            r=raw_by_id.get(row['id'])
            if not r:continue
            try:
                basic(r['raw_text'],r['finish_reason']);repaired=repair_outer_array(r['raw_text'])
                recovery.current={**r,'raw_text':repaired};recovery.repair={'kind':'append_missing_outer_array_bracket_only','raw_generation_id':r['id'],'answer_field_values_changed':False}
                Runner.reading(recovery,[row])
            except Exception as e:recovery.reject(row,e)
        for row in rows['cot']:
            if row['id'] in ids:continue
            r=raw_by_id.get(row['id'])
            if not r:continue
            try:
                basic(r['raw_text'],r['finish_reason']);check_math(row,normalize_math(r['raw_text']))
                recovery.repair={'kind':'latex_arithmetic_notation_oracle_support','student_text_changed':False}
                recovery.accept(row,[{'role':'user','content':row['question']},{'role':'assistant','content':r['raw_text']}])
            except Exception as e:recovery.reject(row,e)
        for row in rows['tools']:
            if row['id'] in ids:continue
            records=by_prefix.get(row['id'],[])
            if not records:continue
            try:
                for r in records:basic(r['raw_text'],r['finish_reason'])
                last=records[-1];wire=[*last['input_messages'],{'role':'assistant','content':last['raw_text']}]
                calls=validate_tool_wire(row,wire);messages,mapping=adapt_wire(wire)
                if restore_wire(messages,mapping)!=wire:raise ValueError('lossy tool recovery')
                recovery.repair={'kind':'final_currency_value_after_full_real_chain_recheck','student_text_changed':False}
                recovery.accept(row,messages,{'wire_messages':wire,'metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':mapping,'offline_simulation':True,'tool_execution_checked':True,'actual_tool_calls':calls}})
            except Exception as e:recovery.reject(row,e)
    recovered=[json.loads(x) for x in (directory/'recovered.jsonl').read_text(encoding='utf-8').splitlines()]
    all_rows=original+recovered
    with (directory/'candidates.jsonl').open('x',encoding='utf-8') as f:
        for r in all_rows:f.write(dumps(r)+'\n')
    report={'finished_at':now(),'status':'complete','generation_status':state['status'],'original_candidate_rows':len(original),'recovered_rows':len(recovered),'candidate_rows':len(all_rows),'counts':dict(Counter(r['capability'] for r in all_rows)),'recovered_counts':recovery.accepted,'input_manifest_sha256':sha(root/'input-manifest.json'),'raw_generations_sha256':sha(root/'outputs/raw-generations.jsonl'),'finalizer_sha256':sha(__file__),'candidate_sha256':sha(directory/'candidates.jsonl'),'quality_status':'teacher-distilled-not-independently-content-audited','student_training_started':False,'deployment':False,'training_ready':False,'final_student_encoding_checked':False,'global_parent_split_checked':False}
    put(directory/'manifest.json',report);print(dumps(report),flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);a=parser.parse_args();root=a.root
    print('finalizer_wait_started_at='+now(),flush=True)
    while True:
        state=json.loads((root/'progress.json').read_text())
        if state['status'] in ('complete','failed','stopped'):break
        print('waiting_for_generation at='+now()+' phase='+str(state.get('phase')),flush=True);time.sleep(30)
    if state['status']!='complete':raise RuntimeError('generation did not complete; preserve partial outputs for diagnosis')
    finalize(root)
if __name__=='__main__':main()
