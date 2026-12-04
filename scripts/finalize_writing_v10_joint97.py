"""Verify and freeze the actual 97 pairing reads and 17 independent prose reads."""
from collections import Counter
from datetime import datetime
from review_writing_v10_joint97 import *

def main():
    assert sha(SOURCE)==EXPECTED and sha(EDITS)==EDIT_SHA
    data={r['sequence']:r for r in rows(SOURCE)};edited={r['sequence']:r for r in rows(EDITS)}
    review=sorted([r for p in (OUT/'receipts').glob('*.jsonl') for r in rows(p)],key=lambda r:r['sequence'])
    assert len(review)==97 and len({r['sequence'] for r in review})==97 and {r['sequence'] for r in review}==set(data)
    independent=[];own_edited=[]
    for r in review:
        p=data[r['sequence']];assert r['full_actual_pair']==p and r['source_pair_row_sha256']==dig(p)
        assert r['source_file_sha256']==EXPECTED and r['question_sha256']==tsha(p['question']) and r['raw_body_sha256']==tsha(p['body_raw'])
        assert r['question_and_entire_actual_body_read'] and set(r['pairing_checks'])==set(PAIR_CHECKS)
        assert r['training_ready'] is False and r['deployment'] is False and r['new_parent_count']==0
        for e in r['evidence']:
            text=p['question'] if e['scope']=='question' else p['body_raw'];assert text[e['start']:e['end']]==e['quote']
        assert not any(t in m['content'] for m in p['messages'] for t in TASK_LABELS)
        b=r['body_review']
        if r['sequence'] in edited:
            assert b['full_root_candidate']==edited[r['sequence']] and b['source_candidate_row_sha256']==dig(edited[r['sequence']])
            assert b['source_file_sha256']==EDIT_SHA and b['full_original_and_new_card_ops_read'] and b['reviewer_is_not_editor']
            assert set(b['checks'])==set(CRITERIA)
            for e in b['evidence']:assert p['body_raw'][e['start']:e['end']]==e['quote']
            if b['decision']=='accept':assert all(v is True for v in b['checks'].values())
            independent.append(r)
        else:
            assert b['decision']=='prior_independent_approval_only' and b['new_body_semantic_verdict'] is None
            path=Path(b['prior_approval_file']);assert sha(path)==b['prior_approval_file_sha256']
            prior=rows(path)[b['prior_approval_line']-1];assert dig(prior)==b['prior_approval_row_sha256']
            if b['body_reviewer_is_this_body_editor']:
                assert b['prior_approval_file_sha256']=='5375015f3c0dc725595bd7d3789b171dae47862bb026742b44a3f17d3e7520b9'
                own_edited.append(r['sequence'])
        if r['decision']=='accepted':assert all(r['pairing_checks'].values()) and b['decision'] in ['accept','prior_independent_approval_only']
    assert len(independent)==17 and len(own_edited)==13
    for name,rs in [('reviews.actual97.joint.jsonl',review),('reviews.edited17.joint.jsonl',independent)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for r in rs:f.write(canon(r)+'\n')
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=EXPECTED,edited17_source_sha256=EDIT_SHA,actual_full_question_and_body_pairs_read=97,decisions=dict(Counter(r['decision'] for r in review)),needs_query_revision=[r['sequence'] for r in review if r['pairing_issues']],new_independent_original_revised_card_ops_body_reviews=17,body17_decisions=dict(Counter(r['body_review']['decision'] for r in independent)),existing80_body_approvals_only=True,own13_edits_not_self_approved=own_edited,own13_content_receipt_sha256='5375015f3c0dc725595bd7d3789b171dae47862bb026742b44a3f17d3e7520b9',raw_body_characters=sum(len(r['body_raw']) for r in data.values()),question_characters=sum(len(r['question']) for r in data.values()),reading_reflection_sequences=[r['sequence'] for r in data.values() if r['writing_subtype']=='reading_reflection'],reading_reflection_count=sum(r['writing_subtype']=='reading_reflection' for r in data.values()),application_documents=[r['sequence'] for r in data.values() if r['genre']=='应用文'],all97_parent_question_raw_derived_and_message_SHA_exact=True,all17_original_current_ops_and_unified_diff_SHA_exact=True,all97_and17_verbatim_evidence_offsets_and_rubrics_verified=True,held640_and_actual_six_task_labels_zero=True,three_original_quarantined_parents_not_read_or_reintroduced=True,no_query_or_body_edits_created=True,new_parent_count=0,AI_fulltext_review_not_expert_or_student_model_eval=True,source_card_all_slots_not_inferred_from_content_accept=True,final_Go_encoder_global_dedupe_split_budget_student_stop_not_passed=True,no_GPU_or_model_load=True,training_ready=False,deployment=False)
    write(OUT/'summary.actual97.joint.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    print(canon({k:sha(OUT/k) for k in ['reviews.actual97.joint.jsonl','reviews.edited17.joint.jsonl','summary.actual97.joint.json','artifact-index.json']}))
if __name__=='__main__':main()
