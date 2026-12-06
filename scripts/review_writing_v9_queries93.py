"""Receipt helper for explicitly read query/prose pairs; never approve by pattern."""
from pathlib import Path
from datetime import datetime
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
SOURCE=Path('data/balanced-writing-v1/body-batch-v9/natural-query93-candidate-v1/pairs.actual93.candidate.jsonl')
REGISTRY=Path('data/balanced-writing-v1/body-batch-v9/body-content-reviewed93-v3/parents.actual93.content-reviewed.jsonl')
OUT=Path('data/balanced-writing-v1/body-batch-v9/natural-query93-independent-v1')
EXPECTED='5d4e9a56598ebe15866ed7627fae314e8d29df613d1ecefc069a79d260f8a563'

def prepare():
    assert sha(SOURCE)==EXPECTED
    data=rows(SOURCE);registry={r['parent_document_id']:r for r in rows(REGISTRY)}
    assert len(data)==len(registry)==93
    for r in data:
        assert r['source_registry_sha256']==sha(REGISTRY)
        for key in ['query','body','body_raw']:assert tsha(r[key])==r[key+'_sha256']
        s=registry[r['parent_document_id']]
        assert r['body']==s['derived_single_paragraph_body'] and r['body_raw']==s['body_raw']
        assert r['body']==''.join(x.strip() for x in r['body_raw'].splitlines() if x.strip())
        from prompt_contract import TASK_LABELS
        for x in TASK_LABELS:assert all(x not in r[k] for k in ['query','body','body_raw'])
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=sha(SOURCE),registry=str(REGISTRY),registry_sha256=sha(REGISTRY),rows=93,query_and_raw_and_body_hash_bindings=True,all93_registry_body_exact=True,all93_literal_task_markers_absent=True,independent_query_review_pending=True,training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(SOURCE)==EXPECTED;data=rows(SOURCE);output=[]
    for i,decision,observation,query_quote,body_quote,body_concern in notes:
        assert decision in ['accept','minor','reject'];r=data[i-1]
        assert query_quote in r['query'] and body_quote in r['body_raw']
        output.append(dict(input_line=i,parent_document_id=r['parent_document_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],query_decision=decision,query_alignment_pass=decision=='accept',observation=observation,evidence=dict(query_quote=query_quote,body_quote=body_quote),prior_body_quality_concern=body_concern,body_quality_recertified=False,full_original_pair=r,full_pair_sha256=dig(r),source_file_sha256=EXPECTED,actual_full_query_and_body_read=True,review_identity='independent AI agent; not query author or original body editor; not expert certification/student eval',reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'),query_edited=False,body_edited=False,new_parent_count=0,go_final_encoder_verified=False,training_ready=False,deployment=False))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,rows=len(output),decisions={d:sum(r['query_decision']==d for r in output) for d in ['accept','minor','reject']},body_concerns=sum(bool(r['prior_body_quality_concern']) for r in output))))

if __name__=='__main__':prepare()
