"""Verify and freeze the manual root26 review and its separately reviewed follow-up."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import difflib
from review_writing_v9_root26 import SOURCE,INPUT,OUT,EXPECTED,rows,sha,tsha,dig,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

def validate_review(r):
    c=r['full_root_candidate'];s=c['source_body_raw'];b=c['body_raw']
    assert tsha(s)==c['source_body_sha256'] and tsha(b)==c['body_raw_sha256']
    assert r['root_candidate_row_sha256']==dig(c)
    assert set(r['checks'])==set(CRITERIA) and len(r['checks'])==11
    assert r['original_and_new_fulltext_read'] and r['actual_card_and_operations_read']
    assert not r['training_ready'] and not r['deployment'] and r['new_parent_count']==0
    for e in r['evidence']:assert b[e['start']:e['end']]==e['quote']
    previous=0;parts=[]
    for d in r['complete_original_to_current_character_diff']:
        assert s[d['before_start']:d['before_end']]==d['before']
        assert b[d['after_start']:d['after_end']]==d['after']
        parts.extend([s[previous:d['before_start']],d['after']]);previous=d['before_end']
    parts.append(s[previous:]);assert ''.join(parts)==b
    assert not any(t in b for t in TASK_LABELS)
    if r['decision']=='accept':assert all(v is True for v in r['checks'].values())

def replay(b,ops):
    for op in ops:
        assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count']
        b=b.replace(op['old'],op['new']);assert tsha(b)==op['after_sha256']
    return b

def main():
    assert sha(SOURCE)==EXPECTED
    review=sorted([r for p in sorted((OUT/'receipts').glob('*.jsonl')) for r in rows(p)],key=lambda r:r['sequence'])
    data=rows(SOURCE);assert len(review)==26 and {r['sequence'] for r in review}=={r['sequence'] for r in data}
    for r in review:
        validate_review(r)
        c=r['full_root_candidate'];assert replay(c['source_body_raw'],c['operations'])==c['body_raw']
    target=OUT/'reviews.actual26.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in review:f.write(canon(r)+'\n')
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_file=str(SOURCE),source_sha256=sha(SOURCE),original_input=str(INPUT),original_input_sha256=sha(INPUT),actual_original_new_fulltext_pairs_read=26,decisions=dict(Counter(r['decision'] for r in review)),reviewed_sequences=[r['sequence'] for r in review],needs_followup=[392,398],grade_counts=dict(Counter(r['source_grade'] for r in review)),genre_counts=dict(Counter(r['source_genre'] for r in review)),raw_original_characters=sum(len(r['source_body_raw']) for r in data),raw_revised_characters=sum(len(r['body_raw']) for r in data),all26_source_card_job_body_and_operation_chain_SHA_exact=True,all26_complete_current_diff_reconstructs_new=True,all26_rubrics_and_verbatim_evidence_offsets_verified=True,all26_actual_six_literal_task_markers_absent=True,source_card_all_slots_not_inferred_from_body_accept=True,source_card_adaptations_explicit=[377,380,382,387,397],scene374_explicit_root_synthetic_reconstruction_not_teacher_original=True,original18_accept_and6_quarantine_not_reviewed_here=True,this_review_created_body_edits=False,new_parent_count=0,no_GPU_or_model_load=True,not_expert_or_student_model_eval=True,query_and_final_Go_encoder_and_global_dedupe_budget_not_passed=True,training_ready=False,deployment=False)
    write(OUT/'summary.actual26.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    print(canon({'reviews':sha(target),'summary':sha(OUT/'summary.actual26.json'),'index':sha(OUT/'artifact-index.json'),'decisions':summary['decisions']}))

if __name__=='__main__':main()
