"""Review root's new 602/646 changes, not self-certify the prior editor version."""
from pathlib import Path
from datetime import datetime
import difflib
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_writing_v10_501550 import PAIR_CRITERIA
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v11')
INPUT=BASE/'601-650-root-followup2-v1/pairs.actual2.candidate.jsonl'
EXPECTED='45529193e17e58ec59dc040d7e2d176a4d26e205def03c7ce28113004bdab9b0'
PRIOR=BASE/'601-650-edits12-root-independent-v1/reviews.actual12.joint.jsonl'
PSHA='8ab307e1fdb721f7ee27cd7f0737b105a2a1f7e88769fabf01640fa8c946e47b'
OUT=BASE/'601-650-root-followup2-independent-v1'
NOTES={602:('改为各小组共同记录一种声音或一种颜色，题中每组一个记录的安排清楚；十分钟后分组交流、请老师考虑与署名日期未变，未新增班号姓名。','各小组可以共同记录一种听到的声音，或者一种看到的颜色'),646:('卡上如果以后不能再上课保留前文可能不再来的不确定；尾句仍仅已写卡托转交，未称代课老师已收到，遗憾后补做行动与题文一致。','如果以后不能再上您的课，我还是想对您说声谢谢')}
def main():
    assert sha(INPUT)==EXPECTED and sha(PRIOR)==PSHA;data=rows(INPUT);assert [r['sequence'] for r in data]==[602,646]
    prior=rows(PRIOR);records=[]
    for r in data:
        seq=r['sequence'];p=Path(r['prior_candidate_file']);assert sha(p)==r['prior_candidate_file_sha256'];old=rows(p)[r['prior_candidate_line']-1]
        assert old['sequence']==seq and old['parent_document_id']==r['parent_document_id']
        assert old['body_after_raw']==r['source_body_raw'] and tsha(r['source_body_raw'])==r['source_body_sha256']
        assert old['body_before_raw']==r['original_teacher_body'] and tsha(r['original_teacher_body'])==r['original_teacher_body_sha256']
        assert old['question']==r['question'] and old['question_sha256']==r['question_sha256']==tsha(r['question'])
        a=next(v for v in prior if v['sequence']==seq);assert a['decision']=='minor' and a['body_raw_sha256']==r['source_body_sha256']
        b=r['source_body_raw']
        for op in r['operations']:
            assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count'];b=b.replace(op['old'],op['new']);assert tsha(b)==op['after_sha256']
        assert b==r['body_raw'] and tsha(b)==r['body_raw_sha256']
        assert r['full_unified_diff']==''.join(difflib.unified_diff(r['source_body_raw'].splitlines(True),b.splitlines(True),fromfile='comprehensive-editor-v1',tofile='root-followup-v1'))
        assert r['full_original_teacher_to_current_diff']==''.join(difflib.unified_diff(r['original_teacher_body'].splitlines(True),b.splitlines(True),fromfile='teacher-original',tofile='root-followup-v1'))
        assert r['source_job']==old['full_original_input']['job'] and r['source_card']==r['source_job']['metadata']['content_brief']
        assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['proposed_messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in b or t in r['question'] for t in TASK_LABELS)
        text=NOTES[seq][1];start=b.index(text)
        records.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=old['source_grade'],source_genre=old['source_genre'],source_scope=old['source_scope'],decision='accept',approval_scope='root-authored followup changes and current question/body coherence; surrounding prior editorial version uses root actual full-text review evidence',root_new_changes_accepted=True,query_body_review=dict(decision='accepted',checks={k:True for k in PAIR_CRITERIA}),reason=NOTES[seq][0],evidence=[dict(quote=text,start=start,end=start+len(text))],actual_full_current_prior_original_body_job_card_question_and_root_operations_read=True,all_root_operations_and_two_full_diffs_verified=True,full_root_candidate=r,source_candidate_file_sha256=EXPECTED,source_candidate_row_sha256=dig(r),prior_candidate_file_sha256=sha(p),prior_candidate_line=r['prior_candidate_line'],prior_candidate_row_sha256=dig(old),prior_root_fulltext_review=a,prior_root_fulltext_review_file_sha256=PSHA,prior_root_fulltext_review_line=prior.index(a)+1,prior_root_fulltext_review_row_sha256=dig(a),own_prior_edit_content_not_recertified=True,source_grade_scope_parent_unchanged=True,question_sha256=r['question_sha256'],body_raw_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],reviewer='comprehensive_trainer; not author of root followup changes; editor of earlier candidate explicitly disclosed',this_review_created_edits=False,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir(exist_ok=False);target=OUT/'reviews.actual2.joint.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in records:f.write(canon(r)+'\n')
    write(OUT/'summary.actual2.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),actual_full_current_pairs_read=2,root_new_changes_accepted=2,minor=0,reject=0,full_original_to_current_and_prior_to_current_diffs_exact=True,all_parent_body_query_derived_ops_and_prior_review_SHA_exact=True,own_prior12_not_newly_self_approved=True,reviews_sha256=sha(target),new_parent_count=0,training_ready=False,deployment=False))
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(reviews=sha(target),summary=sha(OUT/'summary.actual2.json'))))
if __name__=='__main__':main()
