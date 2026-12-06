"""Verify actual rolling teacher histories; never infer semantic success from structure."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re

TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(dumps(v).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
    with Path(p).open(encoding='utf-8-sig') as f:
        for number,line in enumerate(f,1):
            if line.strip():yield number,json.loads(line)


def validate_episode(source,records):
    records=sorted(records,key=lambda p:p[1]['turn']);n=len(source['users']);messages=[{'role':'system','content':source['system']}];provenance=[];flags=[];seen=set()
    for line,r in records:
        turn=r['turn']
        if turn in seen:raise ValueError('duplicate raw trajectory turn')
        seen.add(turn)
        if type(turn)!=int or turn!=len(provenance)+1 or turn>n:raise ValueError('turn order/gap')
        if r.get('trajectory_id')!=source['id'] or r.get('trajectory_sha256')!=digest(source):raise ValueError('trajectory source/hash mismatch')
        messages.append({'role':'user','content':source['users'][turn-1]})
        if r.get('input_sha256')!=digest(messages):raise ValueError('actual rolling input hash differs; gold/edited/lost history forbidden')
        if 'input_messages' in r and r['input_messages']!=messages:raise ValueError('actual input messages differ from reconstructed real history')
        if r.get('finish_reason') not in ('eos','stop','eos_token'):raise ValueError('teacher response not complete; no truncation acceptance')
        text=r.get('raw_text')
        if not isinstance(text,str) or not text.strip():raise ValueError('empty assistant body')
        if any(tag in text for tag in TAGS):raise ValueError('task label anywhere in assistant body')
        if '\n' in text or '\r' in text:flags.append({'turn':turn,'flag':'multiline_requires_explicit_final_curation_no_silent_flatten'})
        if re.search(r'^(?:孩子|学习伙伴|助手|assistant)[：:]',text):flags.append({'turn':turn,'flag':'double_role_prefix_requires_explicit_edit'})
        if re.search(r'已经(?:发送|预约|购买|办理|设置好)|我(?:刚才)?(?:去|找了|借到)|\[链接\]',text):flags.append({'turn':turn,'flag':'possible_unexecuted_physical_action_review_required'})
        messages.append({'role':'assistant','content':text})
        provenance.append({'turn':turn,'raw_line':line,'raw_sha256':digest(r),'input_sha256':r['input_sha256'],'finish_reason':r['finish_reason'],
                           'prompt_tokens':r.get('prompt_tokens'),'completion_tokens':r.get('completion_tokens'),'elapsed_seconds':r.get('elapsed_seconds')})
    if len(provenance)!=n:raise ValueError(f'incomplete trajectory {len(provenance)}/{n}')
    if any(tag in m['content'] for m in messages for tag in TAGS):raise ValueError('task tag in actual full history')
    contracts=source['metadata']['turn_contracts']
    for c in contracts:
        for evidence in c['evidence']:
            h=evidence['user_turn']
            if not 1<=h<c['turn'] or evidence['quote'] not in source['users'][h-1]:raise ValueError('author evidence not grounded in earlier user source')
    return {'id':'stepwise-actual-'+digest(messages),'trajectory_id':source['id'],'trajectory_sha256':digest(source),
      'scene_id':source['metadata']['scene_id'],'source_document_id':source['metadata']['source_document_id'],'fact_id':source['metadata']['fact_id'],
      'split':'opened-pilot','capability':'chat','subject':'language_dialogue','category':'synthetic-stepwise-dialogue',
      'messages':messages[1:],'teacher_wire_messages':messages,'teacher_turn_provenance':provenance,'actual_turns':n,
      'metadata':{'source_trajectory':source['metadata'],'synthetic':True,'true_rolling_teacher_history':True,
        'author_expected_constraints_are_not_model_evidence':True,'source_evidence_status':'earlier_user_quotes_verified',
        'semantic_constraints_status':'UNREVIEWED_REQUIRES_INDEPENDENT_FULL_DIALOGUE_AUDIT','review_flags':flags},
      'review_status':'STRUCTURE_COMPLETE_PENDING_SEMANTIC_HISTORY_AND_STOP_AUDIT','training_ready':False,'deployment':False}


def curate(source_path,raw_path,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);sources={r['id']:r for _,r in read(source_path)};grouped=defaultdict(list);unknown=[]
    for line,r in read(raw_path):
        if r.get('trajectory_id') not in sources:unknown.append({'raw_line':line,'trajectory_id':r.get('trajectory_id'),'raw_sha256':digest(r)});continue
        grouped[r['trajectory_id']].append((line,r))
    counts=Counter();by_n=Counter();flags=Counter();ledger=[];accepted=[]
    for identifier,source in sources.items():
        record={'trajectory_id':identifier,'trajectory_sha256':digest(source),'expected_turns':len(source['users'])}
        try:
            candidate=validate_episode(source,grouped[identifier]);accepted.append(candidate);counts['complete_structure_pending_content']+=1;by_n[str(candidate['actual_turns'])]+=1
            for flag in candidate['metadata']['review_flags']:flags[flag['flag']]+=1
            record.update(status='COMPLETE_STRUCTURE_PENDING_CONTENT',candidate_id=candidate['id'],review_flags=candidate['metadata']['review_flags'])
        except (ValueError,KeyError,TypeError) as e:counts['rejected_or_incomplete']+=1;record.update(status='REJECTED_OR_INCOMPLETE',reason=str(e))
        ledger.append(record)
    for filename,values in [('complete-pending-review.jsonl',accepted),('validation-ledger.jsonl',ledger),('unknown-raw-rows.jsonl',unknown)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for r in values:f.write(dumps(r)+'\n')
    manifest={'schema':'stepwise-dialogue-actual-curation-v1','source_sha256':sha(source_path),'raw_sha256':sha(raw_path),'counts':dict(counts),
      'complete_by_N':dict(by_n),'review_flags':dict(flags),'unknown_raw_rows':len(unknown),'training_ready':False,'deployment':False,
      'actual_model_semantics_passed':0,'content_status':'not assessed by this structural rolling-history validator',
      'code_sha256':sha(__file__),'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(manifest));return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('data/stepwise-dialogue-course-v1/pilot-v1/user-trajectories.jsonl'));p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();curate(a.source,a.raw,a.out)
