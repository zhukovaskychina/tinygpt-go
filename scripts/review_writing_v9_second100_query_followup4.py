"""Independent full-text pairing read for four root-authored query-only follow-ups."""
from datetime import datetime
from pathlib import Path
import review_writing_v9_second100_query93 as q
SOURCE=q.BASE/'second100-natural-query-followup4-v2/pairs.actual4.candidate.jsonl'
OUT=q.BASE/'second100-natural-query-followup4-independent-v1'
EXPECTED='dbf00f19c31b606385b4f3ff296962bddbe14749d4685242859bd67068846bce'
OLD_SOURCE=q.SOURCE;OLD_SHA=q.EXPECTED
NOTES=[
[103,'accepted','再次完整读新题与正文：家人已约定分工是明确给定事实，周日九点到草坪仍以提议表达，雨天取消与早餐确认不互相替代，落款日期一致。',[['question','家人已约定爸爸带水'],['body','我提议在星期日上午九点'],['body','我们约定好各自的任务']],{}],
[119,'accepted','题名改轻拍气球的游戏，正文拍起、避柜、移杯再轮流玩到收箱均符合，已无主动放回地上的未满足前提；没有要求必须一直保满气。',[['body','又轻轻拍向空中'],['body','最后，我们把气球塞进那个空纸箱里。']],{}],
[122,'accepted','新题用拆开礼物包装，爸爸剪下小花、取书翻题字、夹花留念的全文相符。拆开不再误限为用手撕，轻重是情感比喻。',[['body','他拿起剪刀，沿着花边小心翼翼地剪下。'],['body','我把小花夹进第一页']],{}],
[168,'accepted','新题明确客厅，与对客厅墙排练、地毯中央转身和弟弟回沙发吻合。临时小观众可指弟弟与玩偶，幻想代玩偶评价是儿童扮演，不强作真玩具说话机制。',[['body','对着客厅那面空荡荡的墙壁'],['body','自己坐回沙发']],{}],
]

def main():
    assert q.sha(SOURCE)==EXPECTED and q.sha(OLD_SOURCE)==OLD_SHA and q.sha(q.REGISTRY)==q.REGSHA
    previous={r['sequence']:r for r in q.rows(OLD_SOURCE)};data=q.rows(SOURCE)
    assert len(data)==4 and {r['sequence'] for r in data}=={103,119,122,168}
    for r in data:
        p=previous[r['sequence']]
        assert r['parent_document_id']==p['parent_document_id'] and r['original_work_id']==p['original_work_id']
        for k in ['body_raw','body_raw_sha256','derived_single_paragraph_body','derived_single_paragraph_sha256','grade','genre','artifact_scope','source_card_brief','selected_version','content_approval_receipt','source_job_sha256']:
            assert r[k]==p[k],(r['sequence'],k)
        assert r['prior_question']==p['question'] and r['prior_question_sha256']==q.tsha(p['question'])
        assert r['prior_candidate_file_sha256']==OLD_SHA and r['source_registry_sha256']==q.REGSHA
        assert r['question_sha256']==q.tsha(r['question']) and r['body_raw_sha256']==q.tsha(r['body_raw'])
        assert r['messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in m['content'] for m in r['messages'] for t in q.TASK_LABELS)
    OUT.mkdir(exist_ok=False)
    q.SOURCE=SOURCE;q.OUT=OUT;q.EXPECTED=EXPECTED
    q.save('read-actual4',NOTES)
    review=q.rows(OUT/'receipts/read-actual4.jsonl');target=OUT/'reviews.actual4.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in review:f.write(q.canon(r)+'\n')
    q.write(OUT/'summary.actual4.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=EXPECTED,prior_source_sha256=OLD_SHA,source_registry_sha256=q.REGSHA,actual_full_question_and_body_pairs_read=4,decisions={'accepted':4},sequences=[103,119,122,168],all4_raw_and_derived_bodies_identical_to_prior=True,all4_question_body_message_SHA_and_prior_question_bindings_exact=True,all4_verbatim_evidence_offsets_and_six_labels_verified=True,old93_89A4minor_receipts_preserved=True,replace_same4_query_versions_not_new_parents=True,this_review_authored_no_queries_or_bodies=True,body_recertification_or_expert_or_student_model_eval=False,final_Go_encoder_global_dedupe_split_budget_not_passed=True,new_parent_count=0,training_ready=False,deployment=False))
    q.write(OUT/'artifact-index.json',{str(p):q.sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    print(q.canon({p.name:q.sha(p) for p in OUT.iterdir() if p.is_file()}))
if __name__=='__main__':main()
