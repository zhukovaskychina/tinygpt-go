"""Archive the explicitly full-read 601..650 original question/body reviews."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES
from prompt_contract import TASK_LABELS
INPUT=Path('data/balanced-writing-v1/body-batch-v11/601-700-paired-review-input-v1/first50.paired-review.input.jsonl')
EXPECTED='8f00f0a65c9d324c528a4d8ffa593f2c90f869e222cb44653e7f558a30d16a8f'
OUT=Path('data/balanced-writing-v1/body-batch-v11/601-650-comprehensive-joint-independent-v1')
PAIR_CRITERIA=('natural_unlabelled_question','topic_title_supported','genre_purpose_scope_supported','given_fields_and_status_match','reading_material_and_roles_match','no_missing_required_input_or_false_premise')

def prepare():
    assert sha(INPUT)==EXPECTED; data=rows(INPUT)
    assert [r['sequence'] for r in data]==list(range(601,651))
    caches={}; source_hashes={}
    held=rows_held=__import__('json').loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'))
    assert len(held)==640
    for r in data:
        for kind,key in [('jobs','id'),('raw','job_id')]:
            p=Path(r['source_'+kind+'_file']); expected=r['source_'+kind+'_file_sha256']
            if str(p) not in caches:
                assert sha(p)==expected; caches[str(p)]={v[key]:v for v in rows(p)};source_hashes[str(p)]=expected
            assert source_hashes[str(p)]==expected
        assert caches[r['source_jobs_file']][r['job']['id']]==r['job']
        assert caches[r['source_raw_file']][r['job']['id']]==r['raw']
        assert dig(r['job'])==r['raw']['job_sha256'] and r['body_raw']==r['raw']['raw_text']
        assert tsha(r['body_raw'])==r['body_raw_sha256']==r['raw_body_sha256']
        assert ''.join(r['body_raw'].splitlines())==r['derived_single_paragraph_body']
        assert tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert tsha(r['question'])==r['question_sha256']
        assert r['proposed_messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        qp=Path(r['source_question_file'])
        if str(qp) not in caches:
            assert sha(qp)==r['source_question_file_sha256'];caches[str(qp)]={v['parent_document_id']:v for v in rows(qp)};source_hashes[str(qp)]=sha(qp)
        assert caches[str(qp)][r['parent_document_id']]==r['full_proposed_question_record']
        assert r['question']==r['full_proposed_question_record']['final_question']
        assert r['parent_document_id']==r['job']['metadata']['original_work_id']
        assert not any(t in r['question'] or t in r['body_raw'] for t in TASK_LABELS)
        assert not any(n in r['question'] or n in r['body_raw'] for n in held)
        assert r['raw']['finish_reason']=='eos' and r['raw']['observed_stop_token_id'] in r['raw']['effective_eos_token_ids']
        assert r['raw']['completion_tokens']<r['job']['max_new_tokens']
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_path=str(INPUT),input_sha256=EXPECTED,source_hashes=source_hashes,rows=50,all_job_raw_question_parent_messages_and_body_SHA_exact=True,all50_observed_teacher_EOS_not_cap=True,held640_zero_hits=True,six_labels_zero=True,raw_whitespace_preserved=True,teacher_stop_is_not_quality_approval=True,training_ready=False,deployment=False))

def save(notes):
    assert sha(INPUT)==EXPECTED; source={r['sequence']:r for r in rows(INPUT)}; result=[]
    assert [n[0] for n in notes]==list(range(601,651))
    for seq,decision,observation,quotes,issues,card_note,pair_issues in notes:
        r=source[seq];m=r['job']['metadata'];b=r['body_raw'];checks={k:True for k in CRITERIA};pair={k:True for k in PAIR_CRITERIA}
        assert decision in ['accept','minor','rewrite_quarantine']
        for k,v in issues.items():checks[CODES[k]]=None if v.startswith('UNVERIFIED:') else False
        for k,v in pair_issues.items():assert k in pair;pair[k]=False
        if decision=='accept':assert all(v is True for v in checks.values()) and all(pair.values())
        evidence=[]
        for q in quotes:
            a=b.find(q);assert a>=0,(seq,q);evidence.append(dict(quote=q,start=a,end=a+len(q)))
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],job_id=r['job']['id'],title=m['title'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],actual_scope=m['artifact_scope'],reflection_approach=m['reflection_approach'],decision=decision,body_review=dict(decision=decision,checks=checks,issues={CODES[k]:v for k,v in issues.items()},observation=observation,evidence=evidence,source_card_coverage_note=card_note),query_body_review=dict(decision='accepted' if all(pair.values()) else 'minor',checks=pair,issues=pair_issues,question_edited=False,question_quote=r['question'],question_sha256=r['question_sha256'],body_sha256=tsha(b),derived_body_sha256=r['derived_single_paragraph_sha256'],body_minor_is_not_automatically_question_fault=True),full_original_input=r,source_input_row_sha256=dig(r),source_input_sha256=EXPECTED,actual_full_card_job_question_and_body_read=True,body_author='Qwen teacher',query_author=r['full_proposed_question_record']['query_author'],reviewer_is_neither_original_author=True,body_edited=False,grade_is_reading_target_not_actor_age=True,no_expert_certification=True,not_student_model_evaluation=True,student_codec_gate=None,body_review_pass=decision=='accept',query_review_pass=all(pair.values()),training_ready=False,deployment=False,new_parent_count=0,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    p=OUT/'reviews.actual50.joint.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in result:f.write(canon(r)+'\n')
    print(canon(dict(rows=50,decisions=dict(Counter(r['decision'] for r in result)),review_sha256=sha(p))))

if __name__=='__main__':prepare()
