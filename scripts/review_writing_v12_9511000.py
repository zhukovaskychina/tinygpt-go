"""Archive the explicitly full-read 951..1000 original question/body reviews."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES
from prompt_contract import TASK_LABELS
INPUT=Path('data/balanced-writing-v1/body-batch-v12/901-1000-paired-review-input-v1/last50.paired-review.input.jsonl')
EXPECTED='12500554733da2322705deec7f0f41de67e54c1dec30fabb9ec300e84c360a54'
OUT=Path('data/balanced-writing-v1/body-batch-v12/951-1000-comprehensive-joint-independent-v1')
PAIR_CRITERIA=('natural_unlabelled_question','topic_title_supported','genre_purpose_scope_supported','given_fields_and_status_match','reading_material_and_roles_match','no_missing_required_input_or_false_premise')

def prepare():
    assert sha(INPUT)==EXPECTED; data=rows(INPUT)
    assert [r['sequence'] for r in data]==list(range(951,1001))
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
    assert OUT.exists() and not (OUT/'input-binding.json').exists()
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_path=str(INPUT),input_sha256=EXPECTED,source_hashes=source_hashes,rows=50,all_job_raw_question_parent_messages_and_body_SHA_exact=True,all50_observed_teacher_EOS_not_cap=True,held640_zero_hits=True,six_labels_zero=True,raw_whitespace_preserved=True,teacher_stop_is_not_quality_approval=True,training_ready=False,deployment=False))

def save(notes):
    assert sha(INPUT)==EXPECTED; source={r['sequence']:r for r in rows(INPUT)}; result=[]
    assert [n[0] for n in notes]==list(range(951,1001))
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

def manual_notes():
    import json
    n={}
    for name in ['notes.first20.draft.json','notes.second20.draft.json','notes.last10.draft.json']:
        n.update({int(k):v for k,v in json.loads((OUT/name).read_text(encoding='utf8')).items()})
    dimensions={952:['role'],953:['fact'],955:['format','cause'],956:['state','task','complete'],957:['task','language'],958:['fact','cause'],959:['role'],960:['state'],961:['fact'],965:['role','language'],967:['language','state'],972:['cause','format'],973:['cause'],976:['state'],977:['fact'],978:['language'],980:['language'],981:['format','cause','fact'],983:['state'],985:['format'],990:['format'],991:['language','state'],994:['fact','state'],995:['role','cause'],996:['role','state'],998:['format'],999:['state','fact'],1000:['task','state']}
    explicit_material={956:'given_fields_and_status_match',961:'reading_material_and_roles_match',995:'reading_material_and_roles_match',996:'reading_material_and_roles_match',999:'reading_material_and_roles_match',1000:'given_fields_and_status_match'}
    cardnotes={951:'源卡每伙伴各说/夜风送回，当前主要小鸟说/晨风送回；开放童话可接受，源卡逐细节覆盖false。',979:'源换纸示范/动物尾巴未原样实现，当前为双人画图共同演绎。开放写人题可A，不认证执行性玩法规则或源卡全覆盖。',988:'源观察后回来补画未实现，当前即时补想并存；开放童话题可A，非源卡全覆盖。',992:'我未另命名，阿明可就是我；不凭未指明人物独立性构造倒置错误。',997:'月季与专注眼神为同核心的文学展开，不冒称源梗概逐字已有。'}
    result=[]
    for seq in range(951,1001):
        decision,note,quote=n[seq]
        decision='rewrite_quarantine' if decision=='quarantine' else decision
        issues={k:('UNVERIFIED: '+note if seq==953 and k=='fact' else note) for k in dimensions.get(seq,[])}
        pair={explicit_material[seq]:note} if seq in explicit_material else {}
        result.append((seq,decision,note,[quote],issues,cardnotes.get(seq,'已实际对照card/job与最终Q；正文内容或开放题匹配接受不等卡全部细节证明。'),pair))
    return result

if __name__=='__main__':
    prepare()
    save(manual_notes())
