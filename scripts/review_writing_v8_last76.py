"""Archive explicitly read new prose verdicts; preserve raw jobs and drafts."""
from pathlib import Path
import json
import hashlib
from datetime import datetime

INPUT=Path('data/balanced-writing-v1/body-batch-v8/qwen35-omp1-152-review-input-v1/last76.full-review.input.jsonl')
OUT=Path('data/balanced-writing-v1/body-batch-v8/qwen35-omp1-last76-independent-v1')
EXPECTED='228bbe33b502837b35fc1e1205a4ce8e525772aa17017065085c759ec70a8c28'
CRITERIA=('pure_body_contract','topic_genre_and_scope','speaker_roles','object_and_spatial_state','causal_time_order','real_mechanism_or_facts','concrete_focused_details','natural_language','no_repeated_padding','complete_purpose_and_ending','child_appropriate')
CODES=dict(format='pure_body_contract',task='topic_genre_and_scope',role='speaker_roles',state='object_and_spatial_state',cause='causal_time_order',fact='real_mechanism_or_facts',detail='concrete_focused_details',language='natural_language',repeat='no_repeated_padding',complete='complete_purpose_and_ending',age='child_appropriate')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tsha(s):return hashlib.sha256(s.encode()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def dig(v):return tsha(canon(v))
def rows(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
def write(path,v):
    with path.open('x',encoding='utf8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')

def prepare():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT);assert len(data)==76 and [r['sequence'] for r in data]==list(range(77,153))
    jobs={};raws={}
    for r in data:
        for kind,cache,key in [('jobs',jobs,'id'),('raw',raws,'job_id')]:
            source=Path(r['source_'+kind+'_file']);assert sha(source)==r['source_'+kind+'_file_sha256']
            if str(source) not in cache:cache[str(source)]={x[key]:x for x in rows(source)}
        assert jobs[r['source_jobs_file']][r['job']['id']]==r['job'] and raws[r['source_raw_file']][r['job']['id']]==r['raw']
        assert dig(r['job'])==r['raw']['job_sha256'] and r['body_raw']==r['raw']['raw_text'] and tsha(r['body_raw'])==r['body_raw_sha256']
        assert r['raw']['finish_reason']=='eos' and r['raw']['observed_stop_token_id'] in r['raw']['effective_eos_token_ids']
        assert r['raw']['completion_tokens']<r['job']['max_new_tokens']
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_sha256=sha(INPUT),rows=76,source_files={r[k]:r[k+'_sha256'] for r in data for k in ['source_jobs_file','source_raw_file']},all76_job_raw_body_SHA_exact=True,all76_observed_stop_receipts_consistent=True,raw_paragraphs_preserved=True,teacher_stop_is_not_content_quality=True,no_model_loading=True,training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(INPUT)==EXPECTED;data={r['sequence']:r for r in rows(INPUT)};records=[]
    for i,decision,scope,observation,quotes,issues in notes:
        assert decision in ('accept','minor','rewrite_quarantine');r=data[i];m=r['job']['metadata'];evidence=[]
        for q in quotes:
            pos=r['body_raw'].find(q)
            if pos<0:raise ValueError(f'{i} quote not in body: {q}')
            evidence.append(dict(quote=q,start=pos,end=pos+len(q)))
        checks={k:True for k in CRITERIA}
        for k,reason in issues.items():checks[CODES[k]]=None if reason.startswith('UNVERIFIED:') else False
        if decision=='accept':assert all(v is True for v in checks.values())
        records.append(dict(sequence=i,job_id=r['job']['id'],parent_document_id=m['original_work_id'],source_grade=m['grade'],grade_basis='writing/reading target, not protagonist age; no grade lowering by word count',source_genre=m['genre'],title=m['title'],actual_purpose_scope=scope,decision=decision,observation=observation,checks=checks,issues={CODES[k]:v for k,v in issues.items()},evidence=evidence,raw_body_characters=len(r['body_raw']),content_characters_excluding_newlines=len(r['body_raw'].replace('\n','')),paragraph_count_advisory=True,raw_body_sha256=r['body_raw_sha256'],full_original_input_record=r,full_original_input_record_sha256=dig(r),reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'),review_identity='independent AI agent full job/body review; not draft author, human/expert certification or student model evaluation',raw_body_edited=False,teacher_stop_receipt_review='eos observed and cap not hit; separate from semantic result',student_codec_and_stop_pass=None,training_ready=False,deployment=False))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in records:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,actual_fulltext_read=len(records),decisions={d:sum(r['decision']==d for r in records) for d in ['accept','minor','rewrite_quarantine']})))

if __name__=='__main__':prepare()
