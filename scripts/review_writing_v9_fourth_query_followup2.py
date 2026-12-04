"""Two query-only followups, explicitly read against the unchanged full bodies."""
from pathlib import Path
from datetime import datetime
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_writing_v9_fourth100_query93 import CHECKS
from prompt_contract import TASK_LABELS
INPUT=Path('data/balanced-writing-v1/body-batch-v9/fourth100-natural-query-followup2-v1/pairs.actual2.candidate.jsonl')
EXPECTED='372b9b0f66d865db9dd201f73beed72a1a22c85d0355793b80a61c0b2928377b'
PRIOR=Path('data/balanced-writing-v1/body-batch-v9/fourth100-natural-query93-independent-v1/reviews.actual93.jsonl')
PSHA='a8bb0da83f6d66893bac867e903b9f446951cbb779bceee41173a6861f3efc9d'
OUT=INPUT.parent.parent/'fourth100-natural-query-followup2-independent-v1'
NOTES={322:('题名明确整理包装纸，全文卷包装纸、哼自编调、教我拍节奏和整理彩带均支持，不再借花店场景推成已经实际整理花。','姐姐把散在桌边的包装纸卷得整整齐齐'),400:('题名想向明天借一小时是愿望，不预设成功；全文请求、被拒、放弃挪时间而改今日小步明日继续，状态与幻想故事一致。','它不再挣扎着去挪动时间')}
def main():
    assert sha(INPUT)==EXPECTED and sha(PRIOR)==PSHA;data=rows(INPUT);assert [r['sequence'] for r in data]==[322,400]
    previous={r['sequence']:r for r in rows(PRIOR)};out=[]
    for r in data:
        seq=r['sequence'];a=previous[seq];old=a['full_actual_pair'];p=Path(r['source_prior_candidate_file']);assert sha(p)==r['source_prior_candidate_file_sha256']
        assert next(v for v in rows(p) if v['sequence']==seq)==old
        assert old['body_raw']==r['body_raw'] and old['body_raw_sha256']==r['body_raw_sha256']==tsha(r['body_raw'])
        assert old['parent_document_id']==r['parent_document_id'] and all(old[k]==r[k] for k in ['grade','genre','artifact_scope'])
        assert old['question']==r['prior_question'] and tsha(old['question'])==r['prior_question_sha256']
        assert tsha(r['question'])==r['question_sha256'] and ''.join(r['body_raw'].splitlines())==r['derived_single_paragraph_body']
        assert tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in m['content'] for t in TASK_LABELS for m in r['messages'])
        bp=PRIOR.parent/'prior-body-approval-bindings.json';binding=next(v for v in __import__('json').loads(bp.read_text(encoding='utf8'))['approvals'] if v['sequence']==seq)
        ap=Path(binding['approval_file']);assert sha(ap)==binding['approval_sha256'];approved=rows(ap)[binding['approval_line']-1];assert dig(approved)==binding['approval_row_sha256']
        body=approved.get('body_raw',approved.get('full_root_candidate',{}).get('body_raw'));assert body==r['body_raw']
        quote=NOTES[seq][1];i=r['body_raw'].index(quote)
        out.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],decision='accepted',checks={k:True for k in CHECKS},reason=NOTES[seq][0],evidence=[dict(scope='body',quote=quote,start=i,end=i+len(quote))],actual_entire_question_and_body_read=True,question_sha256=r['question_sha256'],prior_question_sha256=r['prior_question_sha256'],body_raw_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],full_actual_pair=r,source_file_sha256=EXPECTED,source_row_sha256=dig(r),prior_review_file_sha256=PSHA,prior_review_row_sha256=dig(a),body_approval_binding=binding,body_unchanged=True,new_body_semantic_verdict=None,reviewer='comprehensive_trainer; independent of root query author, not expert or student model eval',this_reviewer_edited_nothing=True,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir(exist_ok=False);target=OUT/'reviews.actual2.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in out:f.write(canon(r)+'\n')
    write(OUT/'summary.actual2.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_file_sha256=EXPECTED,actual_full_pairs_read=2,accepted=2,minor=0,reject=0,all_parent_query_raw_derived_and_prior_approval_SHA_exact=True,body_unchanged=True,body_certification_not_reissued=True,final_Go_encoder_split_dedupe_exposure_budget_student_stop_not_passed=True,reviews_sha256=sha(target),new_parent_count=0,training_ready=False,deployment=False))
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(reviews=sha(target),summary=sha(OUT/'summary.actual2.json'),index=sha(OUT/'artifact-index.json'))))
if __name__=='__main__':main()
