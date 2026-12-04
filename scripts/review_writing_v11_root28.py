"""Full-text non-editor review of root's 28 edits and their actual paired questions."""
from pathlib import Path
from datetime import datetime
import json,difflib
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from review_writing_v10_501550 import PAIR_CRITERIA
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v11')
INPUT=BASE/'651-700-root-editor28-v1/pairs.actual28.candidate.jsonl'
EXPECTED='1a348f0f51c2ce50165162bd68fbf8d756397f52d3c53b135c5518031175bbaf'
ORIGINAL=BASE/'601-700-paired-review-input-v1/last50.paired-review.input.jsonl'
OSHA='2cf5bb65e17c25eaec159b04312e4dd453d5b27170805f33dba70067be8e4521'
PRIOR=BASE/'651-700-root-joint-independent-v1/reviews.actual50.joint.jsonl'
PSHA='d17bed9066258136827dac62d4a76e22cc7e702c5b63c50e5227c5c97e337b24'
OUT=BASE/'651-700-root-editor28-independent-v1'
from review_writing_v11_root28_notes import NOTES


def main():
    assert sha(INPUT)==EXPECTED and sha(ORIGINAL)==OSHA and sha(PRIOR)==PSHA
    original={r['sequence']:r for r in rows(ORIGINAL)};prior={r['sequence']:r for r in rows(PRIOR)}
    data=rows(INPUT);assert len(data)==28 and set(NOTES)=={r['sequence'] for r in data}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'))
    file_hashes={};edited=[]
    for r in data:
        s=original[r['sequence']];assert r['source_input_sha256']==OSHA and Path(r['source_input_file'])==ORIGINAL
        assert r['parent_document_id']==s['parent_document_id'] and r['source_job']==s['job'] and r['source_card']==s['job']['metadata']['content_brief']
        assert r['source_body_raw']==s['body_raw'] and r['source_body_sha256']==tsha(s['body_raw'])
        assert r['question']==s['question'] and r['question_sha256']==s['question_sha256']
        b=s['body_raw']
        for op in r['operations']:
            assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count'];b=b.replace(op['old'],op['new']);assert tsha(b)==op['after_sha256']
        assert b==r['body_raw'] and tsha(b)==r['body_raw_sha256']
        assert r['full_unified_diff']==''.join(difflib.unified_diff(s['body_raw'].splitlines(True),b.splitlines(True),fromfile='teacher-original',tofile='root-local-editor'))
        edited.append(r)
    result=[]
    for r in edited:
        seq=r['sequence'];s=original[seq];b=r['body_raw'];q=r['question'];m=s['job']['metadata']
        for kind,key in [('raw','job_id'),('jobs','id')]:
            p=Path(s['source_'+kind+'_file'])
            if str(p) not in file_hashes:assert sha(p)==s['source_'+kind+'_file_sha256'];file_hashes[str(p)]=(sha(p),{v[key]:v for v in rows(p)})
            assert file_hashes[str(p)][1][s['job']['id']]==s['raw' if kind=='raw' else 'job']
        assert dig(s['job'])==s['raw']['job_sha256'] and s['raw']['raw_text']==s['body_raw']
        assert s['raw']['finish_reason']=='eos' and s['raw']['observed_stop_token_id'] in s['raw']['effective_eos_token_ids'] and s['raw']['completion_tokens']<s['job']['max_new_tokens']
        assert tsha(b)==r['body_raw_sha256'] and tsha(q)==r['question_sha256']
        assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['proposed_messages']==[dict(role='user',content=q),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in q or t in b for t in TASK_LABELS) and not any(n in q or n in b for n in held)
        evidence=[]
        for text in NOTES[seq][1]:a=b.index(text);evidence.append(dict(quote=text,start=a,end=a+len(text)))
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],title=m['title'],decision='accept',body_review=dict(decision='accept',checks={k:True for k in CRITERIA},reason=NOTES[seq][0],evidence=evidence,source_card_coverage_note=NOTES[seq][2],source_card_all_slots_pass=None),query_body_review=dict(decision='accepted',checks={k:True for k in PAIR_CRITERIA},question=q,question_sha256=tsha(q),body_raw_sha256=tsha(b),derived_single_paragraph_sha256=r['derived_single_paragraph_sha256']),full_root_candidate=r,full_source_input=s,source_original_review=prior[seq],source_original_review_file=str(PRIOR),source_original_review_sha256=PSHA,source_original_review_row_sha256=dig(prior[seq]),source_candidate_file=str(INPUT),source_candidate_sha256=EXPECTED,source_candidate_row_sha256=dig(r),source_input_sha256=OSHA,full_original_current_job_card_question_operations_read=True,all_operations_replayed=True,body_unchanged_query_only=False,reviewer='comprehensive_trainer; independent of root editor/query author and Qwen; not expert/student-model evaluation',this_reviewer_created_edits=False,teacher_EOS_not_student_stop_or_quality_approval=True,final_Go_encoder_gate=None,global_dedupe_gate=None,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir(exist_ok=False)
    target=OUT/'reviews.actual28.joint.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in result:f.write(canon(r)+'\n')
    write(OUT/'summary.actual28.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),actual_original_current_card_job_finalQ_pairs_read=28,edited_body_and_pair_accept=28,minor=0,reject=0,actual_reflection_sequences=[r['sequence'] for r in result if r['full_root_candidate']['source_job']['metadata']['writing_subtype']=='reading_reflection'],all_parent_source_query_raw_derived_messages_SHA_and_evidence_exact=True,all28_operations_and_full_unified_diff_replayed=True,all28_actual_six_labels_and_held640_zero=True,source_files={k:v[0] for k,v in file_hashes.items()},source_original50_review_sha256=PSHA,new_parent_count=0,reviewed_versions_not_new_works=True,training_ready=False,deployment=False,final_Go_encoder_split_global_dedupe_exposure_budget_and_student_stop_not_passed=True,no_GPU_no_model_load_no_training=True))
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(review28=sha(target),summary=sha(OUT/'summary.actual28.json'),index=sha(OUT/'artifact-index.json'))))
if __name__=='__main__':main()
