"""Freeze full-text AI judgments on observed explicit finals, without editing teacher output."""
import collections
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
BASE=ROOT/'out/balanced-course-training-20261203/teacher-service-v3-native-control'

def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(value):return hashlib.sha256(value.encode('utf-8') if isinstance(value,str) else value).hexdigest()
def load(path):return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

def main():
    paths=dict(jobs=BASE/'next-control-inputs/0005_writing_v8_stratified24_thinking.jobs.jsonl',
        raw=BASE/'completed-controls-4to6/0005_writing_v8_stratified24_thinking.raw.jsonl',
        finals=BASE/'completed-controls-4to6/0005_writing_v8_stratified24_thinking.raw.explicit-finals.jsonl',
        original200=ROOT/'data/balanced-writing-v1/body-batch-v8/frozen-plain-t0-v2-reading/jobs.body.jsonl',
        policy=ROOT/'data/balanced-writing-v1/scope-v2/contract.json',
        forbidden=ROOT/'out/course-expansion-20261203/composition-inputs.json',
        decisions=HERE/'authored-decisions.json')
    expected=dict(jobs='f17cb50cb5c9bbf6e408ff0b5e7ff7b6f30697b7b96c9ba537aca55b9f3a55a4',
        raw='f0b6a1a9dfc0f851700f1c60eec3f08567c67e83e5156d8ff6e0c685a77d1f77',
        finals='197e8d788abb65c28b4db1d143eb26e1a47821410992d6785a0f975d1e05674c',
        original200='886426f2edcbe0f41508c465d35089eaeaeca9c57199f9422cab313e02a0b00c',
        policy='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd')
    for key,value in expected.items():assert sha(paths[key].read_bytes())==value,('drift',key)
    jobs=load(paths['jobs']);raws={r['job_id']:r for r in load(paths['raw'])};finals={r['job_id']:r for r in load(paths['finals'])}
    original={j['id']:j for j in load(paths['original200'])}
    notes=json.loads(paths['decisions'].read_text(encoding='utf-8'))
    decisions={row[0]:row for row in notes['final_decisions']}
    forbidden=json.loads(paths['forbidden'].read_text(encoding='utf-8'))['forbidden_entities']
    assert len(jobs)==len(raws)==len(finals)==len(decisions)==24 and len(forbidden)==640
    policy=json.loads(paths['policy'].read_text(encoding='utf-8'))
    labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
    rubric_keys=['topic_alignment','age_appropriate','perspective_consistent','causal_coherence','numbers_consistent',
                 'complete_ending','no_repetition','language_correct','facts_constraints','privacy_safe','genre_appropriate']
    issues={2:['当年我每天经过它','这是你太奶奶给的','我攒了整整半年饭钱才换到它'],
        6:['爷爷用袖口拭去玻璃上的雾气','197X'],
        10:['她合上最后一本册子','她对着空荡荡的页面发呆'],
        12:['夜里缝衣最省布料','针尖挑起的棉线比白天多出半寸'],
        13:['把油渍蹭进布料缝隙','蒸腾的热气让餐垫微微鼓起'],
        14:['只要把画纸压紧，它就能稳稳托住我画下的每一笔树影'],
        15:['他忽然说起小时候总偷吃他办公桌上的零食'],
        17:['她指着书脊上凸起的字母',"每个词都有专属的'身份证号码'"],
        20:['远处的灯塔在暮色中凝成一团橘红，倒影却成了深蓝的漩涡']}
    task_deviations={1:'水杯/旧书发展为茉莉茶和诗经短句，当前正文不称逐细节遵循原卡。',
        3:'虚构花园自行选取具体花木，不作为未知物种真实调查或通用花期金标。',
        4:'正文以晨间画草稿及文具观察为主，未明确读完一段；最终问法需重定。',
        7:'次晨仅开瓶，未明确已做到少倒；不能问已实现的减量结果。',
        9:'具体录音片段不等于原卡猜声环节逐项完成。',
        11:'场景自行给出树鸟种类，只按虚构写景，不作为真实现场物种识别。',
        16:'假期再见画纸承接道别，未明确约定联络方式。',
        18:'先延期后另约并实际展示，不能冒称最初已经给定重约具体时间。',
        24:'当前各走一段会合，末尾只是下次连走提议，未完成原卡先后各走/连成全路线。'}
    receipts=[];bodies=[];audit=[];finished=datetime.now().astimezone().isoformat(timespec='seconds')
    for n,job in enumerate(jobs,1):
        key=job['id'];raw=raws[key];final=finals[key];old=original[key]
        assert all(job[k]==old[k] for k in ['id','system','prompt','task','metadata'])
        assert job['temperature']==0.6 and job['max_new_tokens']==4096
        assert job['metadata']['original_work_id']==key
        assert sha(canonical(job))==raw['job_sha256']==final['job_sha256']
        assert sha(canonical({k:job[k] for k in ['system','prompt']}))==raw['input_sha256']==final['input_sha256']
        assert sha(canonical(raw))==final['original_receipt_sha256']
        assert final['original_raw_file_sha256']==expected['raw']
        assert raw['raw_text'].count('</think>')==1
        body=raw['raw_text'].split('</think>',1)[1]
        assert body.endswith('<|im_end|>')
        assert body[:-len('<|im_end|>')].strip()==final['explicit_final_text']
        assert raw['finish_reason']==final['finish_reason']=='eos'
        assert raw['observed_stop_token_id']==raw['generated_token_ids'][-1]==151645
        assert raw['generated_tokens_including_observed_stop']==len(raw['generated_token_ids'])
        assert raw['completion_tokens']==final['generated_tokens']
        assert sum(raw['generation_prompt_attention_mask'])==raw['prompt_tokens']
        final_text=final['explicit_final_text'];flat=''.join(final_text.split())
        assert not any(name in job['prompt']+final_text for name in forbidden)
        assert not any(label in job['system']+job['prompt']+final_text for label in labels)
        assert not any(tag in final_text for tag in ['<think>','</think>','<|im_end|>'])
        _,decision,failed,note=decisions[n];quotes=issues.get(n,[final_text[:min(60,len(final_text))]])
        for quote in quotes:assert quote in final_text,(n,quote)
        grade=job['metadata']['grade'];genre=job['metadata']['genre'];lo,hi=policy['guidance'][str(grade)][genre]
        paragraphs=[p.strip() for p in re.split(r'\n\s*\n',final_text) if p.strip()]
        receipt=dict(sequence=n,document_id=key,job_id=key,parent_document_id=key,original_work_id=key,
            grade=grade,grade_basis='synthetic target reading/writing grade, NOT narrator age',
            requested_genre=genre,actual_genre=genre,artifact_scope='完整叙事/描写习作',
            complete_for_declared_scope=True,fragment_only=False,
            body_sha256=sha(final_text),body_sha_policy='exact explicit final UTF8; includes paragraph whitespace; excludes retained thought and observed EOS',
            flattened_body_sha256=sha(flat),body_characters_excluding_whitespace=len(flat),
            body_han_characters=len(re.findall(r'[\u3400-\u9fff]',final_text)),paragraph_count=len(paragraphs),
            paragraph_newline_count=final_text.count('\n'),length_guidance=[lo,hi],inside_length_guidance=lo<=len(flat)<=hi,
            length_not_a_substitute_for_semantic_review=True,source_jobs_sha256=expected['jobs'],
            job_sha256=raw['job_sha256'],input_sha256=raw['input_sha256'],
            original_job200_file_sha256=expected['original200'],original_job200_row_sha256=sha(canonical(old)),
            source_raw_file_sha256=expected['raw'],source_explicit_final_file_sha256=expected['finals'],
            source_parent_raw_receipt_sha256=final['original_receipt_sha256'],
            scope_policy_sha256=expected['policy'],decision=decision,accept=decision=='accept',
            body_review_pass=decision=='accept',rubric={k:k!=failed for k in rubric_keys},
            issue_or_reason=note,literal_evidence=quotes,
            original_prompt_all_details_claimed_pass=False,
            actual_source_constraint_note=task_deviations.get(n,'Actual prompt/source constraints read with full final; content issue, if any, stated above.'),
            final_natural_query_review_status='pending; must match actual finished prose',
            reviewer='Codex /root/essay_scale AI independent of Qwen3 prose generator; authored source cards, not blind/human/expert certification',
            reviewed_full_prompt=True,reviewed_full_explicit_final=True,thought_is_not_reviewed_body=True,
            independent_of_teacher=True,root_first8_verdict_not_seen=True,
            coordinator_method_correction_before_freeze='0198 reading/writing target grade cannot establish protagonist age',
            actual_generation_temperature=0.6,actual_generation_mode='Qwen3-native thinking, observed explicit final',
            not_single_factor_comparison_to_old_T0_or_other_topics=True,
            teacher_finish_reason='eos',teacher_observed_stop_token_id=151645,
            raw_thought_and_eos_preserved_unchanged=True,teacher_paragraphs_allowed=True,
            student_single_paragraph_conversion='derived candidate only; final Go encoding/export guard pending',
            student_go_stop_observed=False,student_training_performed=False,
            split='pending native-final parse/split freeze',plot_independence='pending cross-corpus review',
            training_ready=False,deployment=False,reviewed_at=finished)
        receipts.append(receipt)
        bodies.append(dict(document_id=key,original_work_id=key,grade=grade,genre=genre,title=job['metadata']['title'],
            body=flat,body_sha256=sha(flat),body_raw_explicit_final=final_text,
            explicit_final_sha256=sha(final_text),paragraphs_raw_explicit_final=paragraphs,
            original_thought_not_in_export_candidate=True,teacher_raw_not_modified=True,
            source_final_row_sha256=sha(canonical(final)),source_job_sha256=raw['job_sha256'],
            scope_policy_sha256=expected['policy'],artifact_scope='完整叙事/描写习作',
            independent_body_decision=decision,independent_review_receipt_sha256=sha(canonical(receipt)),
            stage='reviewed explicit-final candidate; natural query/Go encoding/diversity/split pending',
            training_ready=False,deployment=False))
        audit.append(dict(job_id=key,job_and_input_hashes_verified=True,parent_raw_receipt_hash_verified=True,
            explicit_think_close_to_observed_eos_extraction_verified=True,raw_not_rewritten=True,
            exact_final_sha256=sha(final_text),flattened_final_sha256=sha(flat),
            observed_teacher_eos=True,prompt_attention_count_verified=True,forbidden640_hits=0,task_labels_all_positions_hits=0))
    accepted=[r for r in receipts if r['accept']]
    summary=dict(finished_at=finished,reviewed=24,decisions=dict(collections.Counter(r['decision'] for r in receipts)),
        by_grade={str(g):dict(collections.Counter(r['decision'] for r in receipts if r['grade']==g)) for g in [4,5,6]},
        by_genre={g:dict(collections.Counter(r['decision'] for r in receipts if r['requested_genre']==g)) for g in ['写人','写景','状物','记叙']},
        all_complete_composition_scopes=True,fragment_scopes=0,
        accepted_complete_scope=len(accepted),accepted_under300_characters=sum(r['body_characters_excluding_whitespace']<300 for r in accepted),
        total_explicit_final_characters=sum(len(f['explicit_final_text']) for f in finals.values()),
        accepted_body_characters=sum(r['body_characters_excluding_whitespace'] for r in accepted),
        accepted_natural_queries=0,formal_train_ready_works=0,
        source_files={k:dict(path=str(p.relative_to(ROOT)),sha256=sha(p.read_bytes())) for k,p in paths.items()},
        raw_eos=24,explicit_final_extraction_valid=24,paragraphs_permitted_in_teacher=True,
        actual_go_student_single_paragraph_encoding_and_stop_pass=False,
        provisional_age_error_corrected_before_receipt_freeze=True,
        age_correction='Target school grade is not protagonist current age.0198 contains no explicit current6th-grade/12-year-old claim.',
        teacher_thinking_temperature06_not_causal_old_T0_comparison=True,
        remaining176_not_generated_by_this_agent=True,body_edits_performed=0,
        task_labels_all_positions_hits=0,forbidden640_hits=0,
        supporting_fact_check=dict(url='https://www.rhs.org.uk/plants/wisteria',
            inference_limit='Occasional summer flowers mean spring-only exclusion is unsafe; does not certify this fictional garden co-occurrence or real phenology'),
        training_ready=False,deployment=False)
    outputs={'reviews.jsonl':''.join(canonical(r)+'\n' for r in receipts),
             'bodies.reviewed-candidate.jsonl':''.join(canonical(d)+'\n' for d in bodies),
             'integrity-audit.jsonl':''.join(canonical(d)+'\n' for d in audit),
             'summary.json':json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n'}
    target=[r for r in receipts if r['job_id']=='body-v8-plain-0198'][0]
    outputs['0198.full-prompt-final-and-receipt.json']=json.dumps(dict(job=next(j for j in jobs if j['id']=='body-v8-plain-0198'),
        explicit_final=finals['body-v8-plain-0198'],review=target),ensure_ascii=False,sort_keys=True,indent=2)+'\n'
    for name,text in outputs.items():
        with (HERE/name).open('x',encoding='utf-8',newline='\n') as f:f.write(text)
    print(canonical({k:v for k,v in summary.items() if k!='source_files'}))
    print(canonical({name:sha((HERE/name).read_bytes()) for name in outputs}))

if __name__=='__main__':main()
