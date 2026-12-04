"""Traceable independent review helper for root-authored fourth-batch local prose revisions."""
from pathlib import Path
from datetime import datetime
import difflib
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES
SOURCE=Path('data/balanced-writing-v1/body-batch-v9/351-400-root-editor-v1/edits.actual26.candidate.jsonl')
INPUT=Path('data/balanced-writing-v1/body-batch-v9/301-400-full-review-input-v1/last50.full-review.input.jsonl')
OUT=Path('data/balanced-writing-v1/body-batch-v9/351-400-root-editor26-independent-v1')
EXPECTED='1a84756c63d9b873e152fe4a1f87788b73df035c221d9ca6b2723f91001cbb5c'

def prepare():
    assert sha(SOURCE)==EXPECTED
    data=rows(SOURCE);inputs={r['sequence']:r for r in rows(INPUT)}
    assert len(data)==26 and len({r['sequence'] for r in data})==26
    for r in data:
        i=inputs[r['sequence']];m=i['job']['metadata']
        assert r['source_input_sha256']==sha(INPUT)
        assert r['parent_document_id']==m['original_work_id']
        assert r['source_card']==m['content_brief'] and r['grade']==m['grade'] and r['genre']==m['genre']
        assert r['source_body_raw']==i['body_raw'] and tsha(r['source_body_raw'])==r['source_body_sha256']
        assert dig(i['job'])==i['raw']['job_sha256'] and i['body_raw']==i['raw']['raw_text']
        for f in ['source_raw_file','source_jobs_file']:assert sha(Path(i[f]))==i[f+'_sha256']
        b=r['source_body_raw']
        for op in r['operations']:
            assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count']
            b=b.replace(op['old'],op['new'])
            assert tsha(b)==op['after_sha256']
        assert b==r['body_raw'] and tsha(b)==r['body_raw_sha256']
        assert r['independent_review_pass'] is False and r['new_independent_work_count']==0
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=sha(SOURCE),original_last50_input_sha256=sha(INPUT),rows=26,all26_source_card_job_body_and_operation_chain_SHA_exact=True,editor='root AI',independent_reviewer='comprehensive_trainer',training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(SOURCE)==EXPECTED;data={r['sequence']:r for r in rows(SOURCE)};inputs={r['sequence']:r for r in rows(INPUT)};output=[]
    for seq,decision,observation,quotes,issues,card_note in notes:
        assert decision in ['accept','minor','quarantine'];r=data[seq];b=r['body_raw'];ev=[]
        for q in quotes:
            i=b.find(q);assert i>=0,(seq,q);ev.append(dict(quote=q,start=i,end=i+len(q)))
        checks={k:True for k in CRITERIA}
        for k,v in issues.items():checks[CODES[k]]=None if v.startswith('UNVERIFIED:') else False
        if decision=='accept':assert all(checks.values())
        s=r['source_body_raw'];diff=[dict(tag=t,before_start=i,before_end=j,after_start=k,after_end=l,before=s[i:j],after=b[k:l]) for t,i,j,k,l in difflib.SequenceMatcher(None,s,b,autojunk=False).get_opcodes() if t!='equal']
        output.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],title=r['title'],decision=decision,observation=observation,checks=checks,issues={CODES[k]:v for k,v in issues.items()},evidence=ev,source_card_coverage_note=card_note,full_source_job=inputs[seq]['job'],full_root_candidate=r,root_candidate_row_sha256=dig(r),source_file_sha256=EXPECTED,complete_original_to_current_character_diff=diff,original_and_new_fulltext_read=True,actual_card_and_operations_read=True,not_author_or_editor_of_this_revision=True,this_review_created_edits=False,new_parent_count=0,body_accept_not_student_or_expert_certification=True,query_gate=None,student_final_encoder_gate=None,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,fulltext_pairs_read=len(output),decisions={d:sum(r['decision']==d for r in output) for d in ['accept','minor','quarantine']})))

if __name__=='__main__':prepare()
