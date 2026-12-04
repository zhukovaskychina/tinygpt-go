"""Independent root followup2 + root followup3-v2; never approve own prior prose."""
from pathlib import Path
from datetime import datetime
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v11')
SOURCES=[(BASE/'701-750-root-followup2-v1/pairs.actual2.candidate.jsonl','d665790ccce84ce098f4147b9e0520bd4bdfe0d9fbae6676fae25fa286bf2bf7'),(BASE/'751-800-root-followup3-v2/pairs.actual3.candidate.jsonl','d176980662ac9fce2b0a2c9b9a46d4025602f1e652fcc7f86a92d1cae8fab348')]
OUT=BASE/'root-followup5-independent-v1'
NOTES={
736:('桌旁排队所见位置已清楚，准备借书/轮到我/坐下看保留，完整新题文接受。',['靠窗的长桌旁，几个同学正排着队']),
742:('现在明确小明是同伴、飞盘是物；轻重量/回抛/收好保持，完整新题文接受，不作新体育技术认证。',['明天还要和小明一起玩飞盘呢']),
760:('已给跑去看雪人/先捡手套再跟上为梗概，拍雪/笑声明标想象；生活片段伤者与另施助同学分明，不把故事孩子混成现实朋友。',['这些是我读到这个动作时想到的画面','另一位同学立刻停下来']),
796:('原核心是两愿望与开学各讲发现，石标本/食谱明确补想，末迷路反事实也归补想；远行偏好与理解学做饭可共存。想象域内不强令每句重复声明。',['梗概只说各讲新的发现','如果我补想的小杰没有那次迷路','这些补想没有固定答案']),
799:('起跑前发令未响、同伴已喊保留；身体细节改想象，去未给平时领先；未知留比赛后续，作者停顿改我感受，题文相符。',['我想象那个站在起跑线的孩子','同伴已经喊过他的名字','故事没有急着给出结局，让我觉得']),
}

def replay(text,ops):
    trace=[]
    for op in ops:
        assert text.count(op['before'])==1
        a=text.index(op['before']);old=tsha(text);text=text[:a]+op['after']+text[a+len(op['before']):]
        trace.append(dict(before=op['before'],after=op['after'],start=a,before_sha256=old,after_sha256=tsha(text)))
    return text,trace

def main():
    prior20path=BASE/'701-750-root-editor20-independent-v1/reviews.actual20.joint.jsonl'
    assert sha(prior20path)=='1d4bb1efcb9d2d5352a1864fa4a4f533daa7b8c2e4dd705dc708031f1f1675cf'
    prior20={r['sequence']:r for r in rows(prior20path)}
    base25review=BASE/'751-800-comp25-root-independent-v1/reviews.actual25.joint.jsonl'
    assert sha(base25review)=='f6c3b5e80ef00ddfe0f09848d3d98aa51607f3b3e4176878177d8547320ddd55'
    root25={r['sequence']:r for r in rows(base25review)}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf-8'));assert len(held)==640
    now=datetime.now().astimezone().isoformat(timespec='seconds');result=[]
    for p,h in SOURCES:
        assert sha(p)==h
        for line,r in enumerate(rows(p),1):
            seq=r['sequence'];s=r['full_source_input'];b=r['body_raw'];old=r['prior_body_raw'];pp=Path(r['prior_candidate_file'])
            assert sha(pp)==r['prior_candidate_file_sha256']
            pr=next(x for x in rows(pp) if x['sequence']==seq)
            priorbody=pr['body_raw'] if seq<750 else pr['body_after_raw']
            assert old==priorbody and tsha(old)==r['prior_body_raw_sha256']
            assert dig(s)==dig(pr['full_source_input'] if seq<750 else pr['full_original_input'])
            assert s['question']==r['question'] and tsha(r['question'])==r['question_sha256']
            assert s['parent_document_id']==r['parent_document_id'] and tsha(b)==r['body_raw_sha256']
            assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
            new,ops=replay(old,r['operations_from_prior']);assert new==b
            if seq<750:
                assert r['full_prior_root_candidate']==pr
                original,allops=replay(r['body_before_raw'],r['operations']);assert original==b
                assert r['original_to_current_full_diff']==''.join(difflib.unified_diff(r['body_before_raw'].splitlines(True),b.splitlines(True),fromfile='teacher original',tofile='root final followup2'))
                priorref={'path':str(prior20path),'sha256':sha(prior20path),'row_sha256':dig(prior20[seq]),'scope':'prior root20 full text minor; new two corrections now full pair reread'}
            else:
                assert r['full_prior_comprehensive_candidate']==pr
                label='root followup3 v2' if seq==760 else 'root followup3'
                assert r['full_diff_from_prior']==''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile='comprehensive editor25',tofile=label))
                if 'prior_root_v1_candidate_file' in r:
                    vp=Path(r['prior_root_v1_candidate_file']);assert sha(vp)==r['prior_root_v1_candidate_file_sha256']
                    vr=next(x for x in rows(vp) if x['sequence']==seq)
                    if seq==760:
                        assert vr['body_raw']==r['root_v1_body_raw'] and tsha(vr['body_raw'])==r['root_v1_body_raw_sha256']
                        v2,_=replay(vr['body_raw'],r['root_v1_to_v2_operations']);assert v2==b
                    else:
                        assert vr['body_raw']==b
                priorref={'path':str(base25review),'sha256':sha(base25review),'row_sha256':dig(root25[seq]),'scope':'root independently read full prior25, approved unchanged base except listed followup points; reviewer authored prior base, only root new changes independently judged'}
            assert not any(t in b or t in r['question'] for t in TASK_LABELS)
            assert not any(n in b or n in r['question'] for n in held)
            note,quotes=NOTES[seq];e=[]
            for q in quotes:
                a=b.index(q);e.append(dict(quote=q,start=a,end=a+len(q)))
            result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],decision='accept',question_body_pair_decision='accepted',source_grade=s['job']['metadata']['grade'],source_genre=s['job']['metadata']['genre'],source_scope=s['job']['metadata']['artifact_scope'],full_current_question_card_and_body_read=True,full_candidate=r,source_candidate_file=str(p),source_candidate_file_sha256=h,source_candidate_line=line,source_candidate_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],computed_prior_to_current_operations=ops,prior_full_text_review=priorref,reviewer_authored_prior_base=seq>750,approval_scope='non-author full current pair for root2; for root3 non-author root followups with root prior full-text base review inherited, not self-approval of prior25',body_checks={k:True for k in CRITERIA},observation=note,evidence=e,source_card_all_details_pass=None,source_card_all_details_not_inferred_from_pair_accept=True,body_review_pass=True,query_review_pass=True,independent_editorial_review_pass=True,reviewed_at=now,student_codec_stop_split_global_independence_exposure_pending=True,new_parent_count=0,training_ready=False,deployment=False))
    assert len(result)==5;OUT.mkdir(exist_ok=False);rp=OUT/'reviews.actual5.joint.jsonl'
    with rp.open('x',encoding='utf-8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_full_current_pairs_read=5,sequences=[r['sequence'] for r in result],current_followup_accept=5,root2_non_editor_full_text=2,root3_prior_editor_judges_root_new_changes_not_own_base=3,all_source_SHA_prior_chain_operations_diff_and_literal_evidence_verified=True,reviews_sha256=sha(rp),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual5.json',summary);print(canon(summary))

if __name__=='__main__':main()
