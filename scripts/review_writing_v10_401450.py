"""Archive finite full-text original reviews for v10 sequence 401..450."""
from pathlib import Path
from datetime import datetime
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES
INPUT=Path('data/balanced-writing-v1/body-batch-v10/401-500-full-review-input-v1/first50.full-review.input.jsonl')
OUT=Path('data/balanced-writing-v1/body-batch-v10/401-450-comprehensive-independent-v1')
EXPECTED='cac7a8e99c1f2e17551fe19e3f8b0ea1f0840cf7154b7972b782f97768005e44'

def prepare():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT)
    assert [r['sequence'] for r in data]==list(range(401,451))
    jobs={};raws={}
    for r in data:
        for kind,cache,key in [('jobs',jobs,'id'),('raw',raws,'job_id')]:
            p=Path(r['source_'+kind+'_file']);assert sha(p)==r['source_'+kind+'_file_sha256']
            if str(p) not in cache:cache[str(p)]={x[key]:x for x in rows(p)}
        assert jobs[r['source_jobs_file']][r['job']['id']]==r['job']
        assert raws[r['source_raw_file']][r['job']['id']]==r['raw']
        assert dig(r['job'])==r['raw']['job_sha256'] and r['body_raw']==r['raw']['raw_text']
        assert tsha(r['body_raw'])==r['body_raw_sha256']
        assert r['raw']['finish_reason']=='eos' and r['raw']['observed_stop_token_id'] in r['raw']['effective_eos_token_ids']
        assert r['raw']['completion_tokens']<r['job']['max_new_tokens']
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_file=str(INPUT),input_sha256=sha(INPUT),rows=50,sequences=[401,450],source_files={r[k]:r[k+'_sha256'] for r in data for k in ['source_jobs_file','source_raw_file']},all50_job_raw_body_bindings_exact=True,all50_observed_EOS_not_cap=True,EOS_is_not_semantic_approval=True,no_model_loading=True,training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(INPUT)==EXPECTED;data={r['sequence']:r for r in rows(INPUT)};output=[]
    for seq,decision,scope,observation,quotes,issues,card_note in notes:
        assert decision in ['accept','minor','rewrite_quarantine'];r=data[seq];b=r['body_raw'];m=r['job']['metadata']
        evidence=[]
        for q in quotes:
            p=b.find(q);assert p>=0,(seq,q)
            evidence.append(dict(quote=q,start=p,end=p+len(q)))
        checks={k:True for k in CRITERIA}
        for k,v in issues.items():checks[CODES[k]]=None if v.startswith('UNVERIFIED:') else False
        if decision=='accept':assert all(checks.values())
        output.append(dict(sequence=seq,job_id=r['job']['id'],parent_document_id=m['original_work_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],actual_scope=scope,title=m['title'],decision=decision,observation=observation,checks=checks,issues={CODES[k]:v for k,v in issues.items()},source_card_coverage_note=card_note,evidence=evidence,actual_full_job_card_and_raw_body_read=True,full_original_input=r,source_input_row_sha256=dig(r),source_file_sha256=EXPECTED,body_raw_sha256=tsha(b),source_grade_not_protagonist_age=True,long_form_certification=False,review_identity='independent AI agent original prose reviewer; not teacher/editor or expert certification/student evaluation',body_edited=False,student_codec_gate=None,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,actual_read=len(output),decisions={d:sum(r['decision']==d for r in output) for d in ['accept','minor','rewrite_quarantine']})))

if __name__=='__main__':prepare()
