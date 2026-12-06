"""Three full-text query-only followups, with unchanged-body approval bindings."""
from pathlib import Path
from datetime import datetime
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_writing_v10_501550 import PAIR_CRITERIA
from prompt_contract import TASK_LABELS
INPUT=Path('data/balanced-writing-v1/natural-query-followup3-crossbatch-v1/pairs.actual3.candidate.jsonl')
EXPECTED='bd42e6a0a067567e6ff657d1a1d7612f34f10d1c4b299ae42d289a1413880035'
OUT=Path('data/balanced-writing-v1/natural-query-followup3-crossbatch-independent-v1')
NOTES={
247:('新题从未出现的旧围裙改成细心收拾材料；全文归类可用纸、轻问漏带作品及等待大家收完，支持细心与保育照顾。不是另改正文后自批，正文仍引用root对本编辑版本的精确批准。',['把能用的材料分门别类','看着大家把剩下的废料也收拾干净']),
259:('新题肯听理由、补清谜面由承认线索少、听盘子理由、加刻度指针和以后听理由支持；不再要求正文承认第二谜底已经正确，也不把开放谜语当全局唯一解。',['刚才的线索确实太少了','看来以后出题，得多听听别人的理由，看看自己的线索有没有说清楚']),
433:('新题沿城墙步道不再限制人在墙脚；全文近看石缝草、越垛口远望、转角高处扶栏，位置与写景目标一致。正文逐字未改，旧原稿接受收据只作正文身份引用。',['我们沿着古城墙的步道慢慢走','站在转角的高处，眼前的景色忽然开阔起来']),
}

def main():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT);assert [r['sequence'] for r in data]==[247,259,433]
    output=[];bindings=[]
    for r in data:
        seq=r['sequence'];b=r['body_raw'];q=r['question'];prior=Path(r['source_prior_candidate_file'])
        assert sha(prior)==r['source_prior_candidate_file_sha256']
        old=next(v for v in rows(prior) if v['parent_document_id']==r['parent_document_id'])
        assert old['body_raw']==b and old['body_raw_sha256']==r['body_raw_sha256']==tsha(b)
        assert old['derived_single_paragraph_body']==r['derived_single_paragraph_body']==''.join(b.splitlines())
        assert old['derived_single_paragraph_sha256']==r['derived_single_paragraph_sha256']==tsha(r['derived_single_paragraph_body'])
        assert old['question']==r['prior_question'] and tsha(old['question'])==r['prior_question_sha256']
        assert tsha(q)==r['question_sha256'] and r['messages']==[dict(role='user',content=q),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in q or t in b for t in TASK_LABELS)
        if seq in [247,259]:
            cp=Path(r['content_approval_receipt']);assert sha(cp)==r['content_approval_receipt_sha256']
            rr=rows(cp)[r['content_approval_receipt_line']-1];assert dig(rr)==r['content_approval_receipt_row_sha256']
            assert rr['sequence']==seq and rr['parent_document_id']==r['parent_document_id']
            approved=rr['body_raw'] if seq==247 else rr['full_root_candidate']['body_raw']
            assert approved==b and rr['decision'] in ['accept','accept_edited_body_candidate']
            binding=dict(path=str(cp),sha256=sha(cp),line=r['content_approval_receipt_line'],row_sha256=dig(rr))
        else:
            cp=Path('data/balanced-writing-v1/body-batch-v10/401-450-comprehensive-independent-v1/reviews.actual50.jsonl')
            assert sha(cp)=='c0d89516d7affd26ba40c4cf960d1d1ca3a0ca0c4314619f711a37f4f52266d2'
            rr=next(v for v in rows(cp) if v['sequence']==433);assert rr['decision']=='accept' and rr['full_original_input']['body_raw']==b
            binding=dict(path=str(cp),sha256=sha(cp),line=33,row_sha256=dig(rr))
        evidence=[]
        for text in NOTES[seq][1]:
            a=b.index(text);evidence.append(dict(quote=text,start=a,end=a+len(text)))
        output.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],decision='accepted',checks={k:True for k in PAIR_CRITERIA},reason=NOTES[seq][0],evidence=evidence,question=q,question_sha256=tsha(q),prior_question_sha256=r['prior_question_sha256'],body_raw_sha256=tsha(b),derived_single_paragraph_sha256=r['derived_single_paragraph_sha256'],full_original_candidate=r,source_file_sha256=EXPECTED,source_row_sha256=dig(r),prior_body_approval_binding=binding,new_body_semantic_verdict=None,body_unchanged_verified=True,full_question_body_actually_read=True,reviewer='comprehensive_trainer; independent of root query author; not expert or student-model evaluation',body_author_editor_247_not_reapproved=True,query_review_pass=True,body_edit_created=False,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
        bindings.append(dict(sequence=seq,**binding))
    OUT.mkdir(exist_ok=False);p=OUT/'reviews.actual3.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    write(OUT/'summary.actual3.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),input=str(INPUT),input_sha256=EXPECTED,actual_full_pairs_read=3,accepted=3,minor=0,reject=0,body_unchanged_all3=True,prior_body_approvals=bindings,raw_derived_question_and_parent_SHA_exact=True,all_evidence_offsets_exact=True,six_markers_zero=True,review_sha256=sha(p),does_not_add3_works_to_prior_91_or97=True,formal_Go_encoder_split_dedupe_exposure_budget_and_student_stop_not_passed=True,new_parent_count=0,training_ready=False,deployment=False))
    write(OUT/'artifact-index.json',{str(f):sha(f) for f in sorted(OUT.iterdir()) if f.is_file()})
    print(canon(dict(reviews=sha(p),summary=sha(OUT/'summary.actual3.json'),index=sha(OUT/'artifact-index.json'))))
if __name__=='__main__':main()
