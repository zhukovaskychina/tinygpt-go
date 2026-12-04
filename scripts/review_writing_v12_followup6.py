"""Six root followups with precise non-self-approved base lineage."""
from pathlib import Path
from datetime import datetime
import difflib,json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_writing_v11_followup5 import replay
from prompt_contract import TASK_LABELS

BASE=Path('data/balanced-writing-v1/body-batch-v12')
SOURCES=[(BASE/'951-1000-root-source-followup5-v1/pairs.actual5.candidate.jsonl','9bd02b942c63e9f45bbecd6c70f9e63ca68104c91ac24a29f452ec5ae155b59d'),(BASE/'901-950-root-946-quote-followup1-v1/pairs.actual1.candidate.jsonl','4f2b98ba26f35eaccb89a409ba2986101efc7fffb0e508ce7dfbd8096149d143')]
OUT=BASE/'root-followup6-independent-v1'
NOTES={946:('闭号修复，夜中复原道晚安与开门来去连贯；声软像面包香为文学感官比喻。',['“从前啊，有一只爱做梦的小熊……”']),976:('新铅笔与添字直接对应；两审美并排保差异，不改变原前段留白/蓝意图。',['拿起铅笔，准备在旁边添上几笔说明文字']),996:('未知仅限梗概尚未交代朋友后续使用，不把已送朋友还说最终去向未知；石珠为想象，不倒置主人收藏。',['梗概没有继续交代盒子在朋友家又会怎样使用']),998:('记得挥手与实际挥手者不硬等同；具体挥臂已想象，记花不必没看门。猜两人心理为读者解释而非原文确定结论；重逢未知保持。',['一个记得车门前的挥手，另一个记得站台角落的那束花','但只记得花，不等于他没看车门或没有挥手']),999:('只说梗概未交代后事，不断言全文在此结束；当前看画直到认猫、虚拟人名/对话及快慢感受域一致。',['梗概没有继续交代他们后来的事']),1000:('花苞已见而花色香样未知，改梗概没交代，不声称原全文从未描写；故事花未开结束本为给定。',['梗概没有交代花瓣的颜色和花香'])}

def main():
    refs=[(BASE/'951-1000-comp27-root-independent-v1/reviews.actual27.joint.jsonl','e0400ecae0c3d060318312f15b8857b86b66eb58bfcd65236bb4d73236b4fad4'),(BASE/'901-950-root-editor17-independent-v1/reviews.actual17.joint.jsonl','7ca4cff5079acdec2d972f101b609c80600c9dd7847171bb8d49376fe1dae7b9')]
    prior={}
    for p,h in refs:
        assert sha(p)==h
        prior.update({r['sequence']:(p,h,r) for r in rows(p)})
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'));assert len(held)==640
    result=[];now=datetime.now().astimezone().isoformat(timespec='seconds')
    for p,h in SOURCES:
        assert sha(p)==h
        for line,r in enumerate(rows(p),1):
            n=r['sequence'];s=r['full_source_input'];pp=Path(r['prior_candidate_file']);assert sha(pp)==r['prior_candidate_file_sha256']
            pr=rows(pp)[r['prior_candidate_line']-1];assert pr['sequence']==n
            assert r.get('full_prior_root_candidate',r.get('full_prior_comprehensive_candidate'))==pr
            old=pr['body_raw'] if n==946 else pr['body_after_raw'];b=r['body_raw']
            assert old==r['prior_body_raw'] and tsha(old)==r['prior_body_raw_sha256']
            assert dig(s)==dig(pr['full_source_input'] if n==946 else pr['full_original_input'])
            assert r['parent_document_id']==s['parent_document_id']==pr['parent_document_id']
            assert r['question']==pr['question']==s['question'] and tsha(r['question'])==r['question_sha256']
            assert tsha(b)==r['body_raw_sha256'] and ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
            new,trace=replay(old,r['operations_from_prior']);assert new==b
            for op,t in zip(r['operations_from_prior'],trace):
                if 'start' in op:assert op['start']==t['start']
            # Rebuild the source original through the exact prior candidate, then root's new changes.
            baseops=pr['operations'] if n==946 else pr['editing_operations']
            previous,_=replay(s['body_raw'],baseops);assert previous==old
            diff=r['full_diff_from_prior'];labels=diff.splitlines()[:2]
            assert diff==''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile=labels[0][4:],tofile=labels[1][4:]))
            reverse=b
            for op in reversed(trace):
                a=op['start'];assert reverse[a:a+len(op['after'])]==op['after'];reverse=reverse[:a]+op['before']+reverse[a+len(op['after']):]
            assert reverse==old
            rp,rh,rr=prior[n];assert rr['parent_document_id']==r['parent_document_id'] and rr.get('raw_body_sha256',rr.get('body_raw_sha256'))==tsha(old)
            assert not any(t in b or t in r['question'] for t in TASK_LABELS)
            assert not any(t in b or t in r['question'] for t in held)
            note,quotes=NOTES[n];ev=[]
            for quote in quotes:
                a=b.index(quote);ev.append(dict(quote=quote,start=a,end=a+len(quote)))
            result.append(dict(sequence=n,parent_document_id=r['parent_document_id'],decision='accept_root_followup',source_grade=s['job']['metadata']['grade'],source_genre=s['job']['metadata']['genre'],source_scope=s['job']['metadata']['artifact_scope'],full_current_question_body_card_read=True,question_sha256=r['question_sha256'],raw_body_sha256=tsha(b),derived_body_sha256=r['derived_single_paragraph_sha256'],full_candidate=r,source_candidate_file=str(p),source_candidate_sha256=h,source_candidate_line=line,source_candidate_row_sha256=dig(r),source_input_row_sha256=dig(s),computed_new_operations=trace,prior_full_text_review=dict(path=str(rp),sha256=rh,row_sha256=dig(rr),body_sha256=tsha(old),actual_receipt=rr),reviewer_authored_prior_base=n!=946,approval_scope=('root quote-only change and full current pair non-editor review; prior root17 full base reviewed by this non-editor' if n==946 else 'only root new operations independently approved; exact base inherits root full-body-and-pair review except named followup issue, not self-approval of prior27'),observation=note,evidence=ev,independent_new_root_change_pass=True,effective_body_and_pair_review_pass_with_precise_base=True,source_card_all_details_not_inferred_from_pair_accept=True,student_Go_encoding_global_independence_split_exposure_pending=True,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=now))
    assert len(result)==6 and len({r['parent_document_id'] for r in result})==6
    OUT.mkdir(exist_ok=False);rp=OUT/'reviews.actual6.joint.jsonl'
    with rp.open('x',encoding='utf8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,current_full_pairs_read=6,root_new_followups_accept=6,sequences=[r['sequence'] for r in result],prior_editor_judges_root_new_changes_with_root_base_inherited=5,non_editor_root_quote_followup=1,all_hashes_operations_full_diff_and_evidence_verified=True,reviews_sha256=sha(rp),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual6.json',summary);print(canon(summary))

if __name__=='__main__':main()
