"""Archive the explicitly full-read 1251..1300 original question/body reviews."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES
from prompt_contract import TASK_LABELS
INPUT=Path('data/balanced-writing-v1/body-batch-v14/1201-1300-paired-review-input-v1/last50.paired-review.input.jsonl')
EXPECTED='a17419c85eb5479dd1b1d8d43a01d2e337c3c80336242261d06232b4f89e687f'
OUT=Path('data/balanced-writing-v1/body-batch-v14/1251-1300-comprehensive-joint-independent-v1')
PAIR_CRITERIA=('natural_unlabelled_question','topic_title_supported','genre_purpose_scope_supported','given_fields_and_status_match','reading_material_and_roles_match','no_missing_required_input_or_false_premise')

def prepare():
    assert sha(INPUT)==EXPECTED; data=rows(INPUT)
    assert [r['sequence'] for r in data]==list(range(1251,1301))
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
    assert [n[0] for n in notes]==list(range(1251,1301))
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
    for name in ['notes.first10.draft.json','notes.second10.draft.json','notes.third10.draft.json','notes.fourth10.draft.json','notes.last10.draft.json']:
        n.update({int(k):v for k,v in json.loads((OUT/name).read_text(encoding='utf8')).items()})
    dimensions={1251:['language'],1256:['state'],1262:['role','format'],1266:['language','state'],1267:['detail'],1268:['role'],1269:['cause'],1270:['language'],1272:['state','cause'],1273:['language','state'],1274:['format','state','language'],1275:['language','state'],1276:['fact'],1277:['state','cause'],1280:['language','cause'],1283:['role','format'],1285:['role'],1287:['language'],1288:['role'],1294:['fact','cause'],1295:['fact'],1296:['format','fact','cause'],1297:['format','fact'],1299:['language','fact','cause'],1300:['state','fact']}
    explicit_material={1294:'reading_material_and_roles_match',1295:'reading_material_and_roles_match',1296:'given_fields_and_status_match',1297:'reading_material_and_roles_match',1299:'reading_material_and_roles_match',1300:'given_fields_and_status_match'}
    cardnotes={1252:'源从客厅看改出门观察，开放题可接受，source卡全槽未认证。',1253:'源初搭伴改此前常一起干活，开放题不限定初次。',1262:'源围巾求教改孩子参与学习，为当前创作适配；局部只修鸟教人的方向和引号，不强复原全部源卡。',1267:'候选补本次具体下单确认，不从原片段未写就宣称绝无确认；这是关键沟通目标的清楚化。',1269:'源两事一个共同细节未实现，当前开放题仍讲停下重听；候选只修跑完后摔/摔后续跑的转述，不重造两件事共同点。',1271:'源熊改第一人称孩子，不冒原卡全部实现。',1276:'真实书情节未核，不宣布该书一定无此故事；候选改明确自编书，不作实际名著知识oracle。',1286:'源问清作者改好像小雅，文字不确定仍保留，不以开放Q通过认证全卡。',1287:'源先同意后写改写后赞同，非文书审批任务，不新增先许可伦理门。',1288:'本次只修同店主人称，未核烤糖葫芦不变新食品门。',1290:'梦行/醒仍夜/卡均实现，末新愿望不是已实际白天行动；不把本次只梦泛化终生禁止。',1293:'源先雨归路后晴窗改屋中先晴再小雨，为开放童话适配，不宣源顺序全过。'}
    result=[]
    for seq in range(1251,1301):
        decision,note,quote=n[seq]
        issues={k:('UNVERIFIED: '+note if seq==1276 and k=='fact' else note) for k in dimensions.get(seq,[])}
        pair={explicit_material[seq]:note} if seq in explicit_material else {}
        result.append((seq,decision,note,[quote],issues,cardnotes.get(seq,'已全文对照实际brief/job与最终Q；开放题接受不等源卡全部细节认证。'),pair))
    return result

if __name__=='__main__':
    prepare()
    save(manual_notes())
