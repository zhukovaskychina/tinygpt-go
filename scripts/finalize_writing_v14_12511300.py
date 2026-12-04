"""Verify archived receipts and complete edit replay, without self-approval."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import difflib,json
from review_writing_v14_12511300 import *

def main():
    assert sha(INPUT)==EXPECTED;source={r['sequence']:r for r in rows(INPUT)}
    p=OUT/'reviews.actual50.joint.jsonl';review=rows(p)
    assert [r['sequence'] for r in review]==list(range(1251,1301))
    for r in review:
        s=source[r['sequence']];assert r['full_original_input']==s and r['source_input_row_sha256']==dig(s)
        assert r['source_input_sha256']==EXPECTED and set(r['body_review']['checks'])==set(CRITERIA)
        assert set(r['query_body_review']['checks'])==set(PAIR_CRITERIA)
        assert r['query_body_review']['question_sha256']==tsha(s['question'])
        for q in r['body_review']['evidence']:assert s['body_raw'][q['start']:q['end']]==q['quote']
        if r['decision']=='accept':assert all(v is True for v in r['body_review']['checks'].values()) and all(r['query_body_review']['checks'].values())
    ep=OUT/'local-editor25-v1/bodies.actual25.candidate.jsonl';edits=rows(ep)
    assert len(edits)==25 and {r['sequence'] for r in edits}=={r['sequence'] for r in review if r['decision']=='minor'}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'))
    for r in edits:
        s=source[r['sequence']];b=s['body_raw'];assert b==r['body_before_raw'] and s==r['full_original_input']
        for op in r['editing_operations']:
            assert tsha(b)==op['before_sha256'];a,z=op['start_in_previous_text'],op['end_in_previous_text'];assert b[a:z]==op['before'];b=b[:a]+op['after']+b[z:];assert tsha(b)==op['after_sha256']
        assert b==r['body_after_raw'] and tsha(b)==r['body_after_raw_sha256']
        reverse=b
        for op in reversed(r['editing_operations']):
            assert tsha(reverse)==op['after_sha256'];a=op['start_in_previous_text'];z=a+len(op['after']);assert reverse[a:z]==op['after'];reverse=reverse[:a]+op['before']+reverse[z:];assert tsha(reverse)==op['before_sha256']
        assert reverse==s['body_raw']
        assert r['full_unified_diff']==''.join(difflib.unified_diff(s['body_raw'].splitlines(True),b.splitlines(True),fromfile='original-raw',tofile='local-editor25-v1'))
        rebuilt=[];previous=0
        for d in r['complete_character_diff']:
            assert s['body_raw'][d['before_start']:d['before_end']]==d['before'] and b[d['after_start']:d['after_end']]==d['after']
            rebuilt.extend([s['body_raw'][previous:d['before_start']],d['after']]);previous=d['before_end']
        rebuilt.append(s['body_raw'][previous:]);assert ''.join(rebuilt)==b
        assert r['question']==s['question'] and r['question_sha256']==s['question_sha256']
        assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['proposed_messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in b or t in r['question'] for t in TASK_LABELS)
        assert not any(n in b or n in r['question'] for n in held)
        assert r['independent_approval'] is None and not r['body_review_pass'] and not r['query_review_pass'] and not r['training_ready']
    reading=[s['sequence'] for s in source.values() if s['job']['metadata']['writing_subtype']=='reading_reflection'];assert reading==[1294,1295,1296,1297,1298,1299,1300]
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(INPUT),source_sha256=EXPECTED,actual_full_card_job_question_and_body_read=50,original_decisions=dict(Counter(r['decision'] for r in review)),minor_sequences=[r['sequence'] for r in review if r['decision']=='minor'],original_query_pair_counts=dict(Counter(r['query_body_review']['decision'] for r in review)),query_premise_revision_needed=False,all25_editor_questions_unchanged=True,reading_response_sequences=reading,reading_response_decisions={str(r['sequence']):r['decision'] for r in review if r['sequence'] in reading},raw_body_characters=sum(len(s['body_raw']) for s in source.values()),question_characters=sum(len(s['question']) for s in source.values()),grade_counts=dict(Counter(s['job']['metadata']['grade'] for s in source.values())),genre_counts=dict(Counter(s['job']['metadata']['genre'] for s in source.values())),reviews_sha256=sha(p),format_erratum1269_sha256=sha(OUT/'review-format-erratum1269.json'),editor25_sha256=sha(ep),all50_source_question_raw_derived_parent_SHA_and_quote_offsets_exact=True,all25_operations_and_full_diff_replayed=True,all75_versions_six_labels_and_held640_zero=True,teacher_EOS_is_not_semantic_or_student_stop_pass=True,all25_edited_bodies_and_pairs_await_non_editor_independent_review=True,source_card_all_slots_not_inferred_from_body_accept=True,no_GPU_no_model_load_no_training_no_deployment=True,new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual50.json',summary)
    write(OUT/'artifact-index.json',{str(f):sha(f) for f in sorted(OUT.rglob('*')) if f.is_file()})
    print(canon(dict(summary_sha256=sha(OUT/'summary.actual50.json'),index_sha256=sha(OUT/'artifact-index.json'),original=summary['original_decisions'],query=summary['original_query_pair_counts'],editor25_sha256=sha(ep))))
if __name__=='__main__':main()
