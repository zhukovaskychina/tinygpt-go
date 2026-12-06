"""Bind four independently read root followups; never self-approve prior prose."""
from pathlib import Path
from datetime import datetime
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_writing_v11_followup5 import replay
from prompt_contract import TASK_LABELS

BASE=Path('data/balanced-writing-v1/body-batch-v12')
SOURCES=[(BASE/'small-followups3-v1/pairs.actual3.candidate.jsonl','1efb6c80493ae64118f212e42904affaafa4e6e4e56f1ca3b71116a40820c761'),(BASE/'851-900-root-source-followup1-v1/pairs.actual1.candidate.jsonl','94a483e767ccbe1fc1b27260dd2873cd00e6b6c6a1abcc50163c45fb62e0b180')]
OUT=BASE/'root-followup4-independent-v1'
NOTES={824:('每次少一点贴香皂磨耗观察，我手/皂放回盒保持；短写话完整目的不升长文。',['每次搓完，它都会少一点','再把香皂轻轻放回盒子里']),837:('领处在教室后走廊，离开领用处消除由教室走出的场景跳转；已领后旁整理、紧袖小码一致。三年级角色不等于四年级阅读目标错误。',['我站在一旁整理袋子','离开领用处时']),853:('新题写一本书与书架观察、孩子帮画成册精确匹配；只独审root新Q，既有正文继承root非编辑者全文accept。',['我也好想写一本书呀','现在，您也有自己的书啦']),899:('删未给没有争吵的事件否定，只保共同画全景/留角/改建；偏好留下与理解另一心愿可并存。生活联想允许手工处理省略，不新增封闭物理门。',['但当我读到他们先一起画下了全城的全景图','如果轮到我，我还是更想先多保留一阵子'])}

def main():
    refs=[(BASE/'801-850-root-editor26-independent-v1/reviews.actual26.joint.jsonl','124a700f0bc3085804156670ed5484b588817c230f3dcd5bf065a56fb0a0cb68'),(BASE/'851-900-comp29-root-independent-v1/reviews.actual29.joint.jsonl','72299b210846a562f56ed9d5cd8b703580f9187df29391e695f4274d2e26f7cb')]
    priorreviews={}
    for p,h in refs:
        assert sha(p)==h
        priorreviews.update({r['sequence']:(p,h,r) for r in rows(p)})
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'));assert len(held)==640
    result=[];now=datetime.now().astimezone().isoformat(timespec='seconds')
    for p,h in SOURCES:
        assert sha(p)==h
        for line,r in enumerate(rows(p),1):
            n=r['sequence'];s=r['full_source_input'];b=r['body_raw'];pp=Path(r['prior_candidate_file'])
            assert sha(pp)==r['prior_candidate_file_sha256']
            pr=rows(pp)[r['prior_candidate_line']-1];assert pr['sequence']==n
            old=pr['body_raw'] if n<850 else pr['body_after_raw']
            embedded=r.get('full_prior_root_candidate',r.get('full_prior_comprehensive_candidate'));assert embedded==pr
            assert dig(s)==dig(pr['full_source_input'] if n<850 else pr['full_original_input'])
            assert s['parent_document_id']==r['parent_document_id']
            assert tsha(b)==r['body_raw_sha256'] and tsha(r['question'])==r['question_sha256']
            assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
            qold=r.get('question_before',pr['question']);q,qo=replay(qold,r.get('question_operations',[]));assert q==r['question']
            if n==853:
                assert b==old and r['body_unchanged_from_prior'] is True
                trace=[]
            else:
                assert old==r['prior_body_raw'] and tsha(old)==r['prior_body_raw_sha256']
                new,trace=replay(old,r['operations_from_prior']);assert new==b
                labels=('root prior candidate','root followup') if n<850 else ('comprehensive29','root source-bound followup1')
                # The source carries its own diff labels; validate all diff content as well as mutations.
                diff=r['full_diff_from_prior'];actual=''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile=diff.splitlines()[0][4:],tofile=diff.splitlines()[1][4:]))
                assert diff==actual
                if n<850:
                    new,allops=replay(r['body_before_raw'],r['operations']);assert new==b
                    assert r['body_before_raw']==s['body_raw']
            rp,rh,rr=priorreviews[n]
            assert rr['parent_document_id']==r['parent_document_id']
            assert rr.get('raw_body_sha256',rr.get('body_raw_sha256'))==tsha(old)
            if n==853:assert rr['body_decision']=='accept'
            assert not any(t in b or t in r['question'] for t in TASK_LABELS)
            assert not any(t in b or t in r['question'] for t in held)
            note,quotes=NOTES[n];ev=[]
            for quote in quotes:
                a=b.index(quote);ev.append(dict(quote=quote,start=a,end=a+len(quote)))
            result.append(dict(sequence=n,parent_document_id=r['parent_document_id'],decision='accept',question_body_pair_decision='accepted',source_grade=s['job']['metadata']['grade'],source_genre=s['job']['metadata']['genre'],source_scope=s['job']['metadata']['artifact_scope'],full_current_question_body_card_read=True,full_candidate=r,source_candidate_file=str(p),source_candidate_sha256=h,source_candidate_line=line,source_candidate_row_sha256=dig(r),source_input_row_sha256=dig(s),question_sha256=r['question_sha256'],raw_body_sha256=tsha(b),derived_body_sha256=r['derived_single_paragraph_sha256'],computed_new_body_operations=trace,computed_question_operations=qo,prior_full_text_review=dict(path=str(rp),sha256=rh,row_sha256=dig(rr),body_sha256=tsha(old),actual_receipt=rr),reviewer_authored_prior_base=n>=850,approval_scope=('nonauthor full current root body and pair' if n<850 else 'only root new question; exact unchanged body inherits root full-body accept' if n==853 else 'only root new deletion independently approved; unchanged prior base inherits root full-text minor except this exact issue, not self-approved'),observation=note,evidence=ev,source_card_all_details_pass=None,source_card_not_inferred_from_open_pair_accept=True,independent_new_change_review_pass=True,effective_body_review_pass_with_precise_inherited_base=True,query_review_pass=True,student_codec_global_independence_split_exposure_pending=True,reviewed_at=now,new_parent_count=0,training_ready=False,deployment=False))
    assert [r['sequence'] for r in result]==[824,837,853,899]
    OUT.mkdir(exist_ok=False);rp=OUT/'reviews.actual4.joint.jsonl'
    with rp.open('x',encoding='utf8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_full_current_pairs_read=4,followup_accept=4,sequences=[r['sequence'] for r in result],nonauthor_current_body_pair=2,new_question_only_with_root_body_accept=1,new_root_deletion_only_with_root_prior_base_review=1,source_hash_operations_diff_quotes_verified=True,reviews_sha256=sha(rp),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual4.json',summary);print(canon(summary))

if __name__=='__main__':main()
