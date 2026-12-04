"""Freeze original 50 review and verify explicit 13 edits without approving them."""
from collections import Counter
from datetime import datetime
import difflib
from review_writing_v10_401450 import rows,INPUT,OUT,EXPECTED,sha,tsha,dig,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

def main():
    assert sha(INPUT)==EXPECTED;source={r['sequence']:r for r in rows(INPUT)}
    review=sorted([r for p in (OUT/'receipts').glob('*.jsonl') for r in rows(p)],key=lambda r:r['sequence'])
    assert len(review)==50 and [r['sequence'] for r in review]==list(range(401,451))
    for r in review:
        s=source[r['sequence']];b=s['body_raw'];assert r['full_original_input']==s and r['source_input_row_sha256']==dig(s)
        assert r['source_file_sha256']==EXPECTED and r['body_raw_sha256']==tsha(b)
        assert r['actual_full_job_card_and_raw_body_read'] and set(r['checks'])==set(CRITERIA)
        for q in r['evidence']:assert b[q['start']:q['end']]==q['quote']
        assert not any(t in b for t in TASK_LABELS)
        if r['decision']=='accept':assert all(v is True for v in r['checks'].values())
    p=OUT/'local-editor13-v1/bodies.actual13.candidate.jsonl';edits=rows(p)
    assert len(edits)==13 and {r['sequence'] for r in edits}=={r['sequence'] for r in review if r['decision']=='minor'}
    for r in edits:
        s=source[r['sequence']];b=s['body_raw'];assert b==r['body_before_raw']
        for op in r['editing_operations']:
            assert tsha(b)==op['before_sha256'];a,z=op['start_in_previous_text'],op['end_in_previous_text']
            assert b[a:z]==op['before'];b=b[:a]+op['after']+b[z:];assert tsha(b)==op['after_sha256']
        assert b==r['body_after_raw'] and tsha(b)==r['body_after_raw_sha256']
        assert r['full_unified_diff']==''.join(difflib.unified_diff(s['body_raw'].splitlines(True),b.splitlines(True),fromfile='original-raw',tofile='local-editor-v1'))
        rebuilt=[];previous=0
        for d in r['complete_character_diff']:
            assert s['body_raw'][d['before_start']:d['before_end']]==d['before']
            assert b[d['after_start']:d['after_end']]==d['after']
            rebuilt.extend([s['body_raw'][previous:d['before_start']],d['after']]);previous=d['before_end']
        rebuilt.append(s['body_raw'][previous:]);assert ''.join(rebuilt)==b
        assert not any(t in b for t in TASK_LABELS)
        assert r['independent_approval'] is None and r['body_review_pass'] is False and r['training_ready'] is False
    target=OUT/'reviews.actual50.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in review:f.write(canon(r)+'\n')
    write(OUT/'fact-check-primary-references.json',dict(checked_at=datetime.now().astimezone().isoformat(timespec='seconds'),references=[dict(sequence=441,url='https://zhejiang.chinatax.gov.cn/art/2021/6/16/art_17846_507181.html',source='永康税务局对当地木杆秤工匠的现场报道',page_lines_actually_read=[9,13],supports='拨秤砣、提秤杆的操作观察，非原文砝码在盘及指针模式'),dict(sequence=442,url='https://www.casb.org.cn/CN/10.11924/j.issn.1000-6850.casb2020-0332',source='张家口市农业科学院等原始35品种农艺性状研究，2021',page_lines_actually_read=[101,113],supports='甘蓝叶球、短缩茎的实测性状；不将叶球当挂藤果实')],unverified429_porous_water_absorption_claim_removed_not_certified=True,no_new_food_or_medical_regulatory_gate=True))
    reading=[r['sequence'] for r in source.values() if '阅读感受示范稿编辑' in r['job']['system']]
    assert reading==[426,427]
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(INPUT),source_sha256=EXPECTED,actual_original_full_card_job_and_body_read=50,decisions=dict(Counter(r['decision'] for r in review)),minor_sequences=[r['sequence'] for r in review if r['decision']=='minor'],quarantine_sequences=[r['sequence'] for r in review if r['decision']=='rewrite_quarantine'],raw_body_characters=sum(len(r['body_raw']) for r in source.values()),grade_counts=dict(Counter(r['job']['metadata']['grade'] for r in source.values())),genre_counts=dict(Counter(r['job']['metadata']['genre'] for r in source.values())),actual_reading_response_sequences=reading,reading_responses_real_reader_and_story_action_evidence_read=True,v10_reasonable_fictional_names_allowed=True,held640_checked_no_hits=True,EOS_and_input_bindings_not_content_approval=True,all50_rubrics_quote_offsets_source_SHA_exact=True,all50_raw_and13_edited_actual_six_labels_absent=True,all13_original_to_current_ops_SHA_and_diff_exact=True,edited_versions_independent_semantic_approval=None,editor13_file_sha256=sha(p),no_self_approval_of_edits=True,source_card_all_slots_not_inferred_from_body_accept=True,final_Go_encoder_global_dedupe_split_and_budget_not_passed=True,no_GPU_or_model_load=True,not_expert_or_student_model_eval=True,new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual50.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    print(canon({'reviews':sha(target),'summary':sha(OUT/'summary.actual50.json'),'index':sha(OUT/'artifact-index.json'),'editor13':sha(p),'decisions':summary['decisions']}))
if __name__=='__main__':main()
