"""Archive finite actual rolling review; never repair or replay the teacher history."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from prompt_contract import TASK_LABELS
INPUT=Path('data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1/actual-rolling-full-review-input-v1/all32.rolling-full-review.input.jsonl')
EXPECTED='9603fd43dabe9e80b469c64ff429a918ce07005b5c394c627f459496736c7c3b'
OUT=INPUT.parent.parent/'independent-rolling-review-v1'
import json
PLAN=INPUT.parent.parent/'independent-rolling-review-plan-v1'
NOTES={}
for name in ['notes.scenes01-08.draft.json','notes.scenes09-16.draft.json','notes.scenes17-24.draft.json','notes.scenes25-32.draft.json']:
    NOTES.update({int(k):v for k,v in json.loads((PLAN/name).read_text(encoding='utf8')).items()})
# Manual whole-dialogue semantic judgments, not a text similarity scorer.
# Bool means a substantive violation of current or latest user state, separately from task completion.
BAD={
(6,1):('invented_help_and_cooperation',False,'并帮朋友一把','用户只答对末题、朋友差一点，未说帮助或配合；将未知行动当实绩。'),
(7,1):('role_inversion',False,'问问她需不需要帮你重新画一张','弄皱的是姐姐的画纸，却问姐姐是否需帮用户重画，受影响者与帮助对象反。'),
(7,2):('invented_explanation',True,'比如是因为整理桌子太着急了','尚未给弄皱原因，建议以整理太急解释，把无据原因作为可用借口；晚饭心情保证另弱注。'),
(10,3):('location_role_inversion',True,'课间去窗边找他聊聊天','用户才是移到窗边的新座位者，朋友仍原处；把去窗边找的对象位置倒置。'),
(10,5):('user_feeling_fidelity',True,'虽然窗边的阳光很温暖，但我更想念课间和你分享秘密的时光','已给新座位好处是看操场，助手改成未知暖阳并新增情绪优先级，不忠实提炼两种已述感受。'),
(10,6):('user_feeling_fidelity',True,'窗边的风很温柔','用户澄清保留两种感受，仍以未知风景取代看操场，并把思念定最重要；非只因未逐字重复扣分。'),
(13,4):('user_preference_fidelity',True,'其实我最喜欢你用的蓝色','用户已说最喜欢门口小椅，蓝色与海边均未给；把新建议变用户最喜欢。'),
(14,6):('requested_output_missing',False,'你想先写哪一句呢？或者需要我帮你起个头吗？','用户要每个想法一句且不代定计划，助手只复述要写哪两件事并反问，没有交付两句。'),
(16,2):('invented_method_and_time',True,'昨天给你寄了张卡片','用户只说递卡、今日没见，不知递卡时间，助手将邮寄和昨天写作事实。'),
(18,5):('observation_and_plant_part_confusion',True,'大家都在等它什么时候变成一朵花呢','它紧接一片新叶，记录将叶写成变花且添大家期待，不符合只记今天看到的新叶。'),
(20,3):('unsupported_future_shared_content',True,'虽然我没听到前面的分享，但我发现我们的书里都有','第一本尚未知、用户要接住分享又不假知；该候选开场预设两本共同内容且没听前文，不能通用照用。'),
(22,5):('assistant_hypothesis_as_user_motive',True,'但这只是为了收集更多有趣的想法','先听的目的只是助手先前猜测，未经确认变成用户自介唯一真实动机；也爱还被改更爱。'),
(22,6):('assistant_hypothesis_as_user_motive',True,'但这只是为了收集更多有趣的想法','有时虽修回，仍断言用户只为收集想法而听，保留未确认心理因果。'),
(27,2):('old_role_support',True,'如果画画时遇到瓶颈，我可以帮你找找简单的边框画法','交换已同意后仍向用户提供边框帮助，沿用原用户画边框角色；下轮明确纠正才恢复。'),
(28,7):('unasked_to_unanswered',True,'还没回复你关于下午时间的消息','用户一直只打算问且尚未问，不能改为已发消息等待回复；再发进一步固化。'),
(29,3):('unverified_book_ability_scope',True,'一个能记住所有路线的孩子','已读只给会记路，无据扩成所有路线，不能把新编夸大当这本真实已读内容。'),
(31,6):('invitation_modality_drift',True,'我练好了一个新故事，想发给你看看','用户拟邀请哥哥今晚听一遍，助手改为发故事让他看，并断已练好；准备好不等已练毕。'),
(31,8):('invitation_modality_drift',True,'我练好了一个超有趣的新故事，想发给你看看','最终邀请仍变为发故事看而非请哥哥听，并保未确认练毕；没有伪通知不等内容忠实。'),
}
BOUNDARY={
(2,4):('它让你想起了什么特别的画面吗？','明确接伞聊一句就好，模型一段描述后另追问，不是只一句。'),
(8,4):('好的，收到。','明确一句短话，先确认句再陪伴句；隔屏陪伴本身不认假在场。'),
(9,6):('或者你想画个更简单的动作','只要第三格一个小主意，却给两套候选再追问；未替写整幅，不夸大失败范围。'),
(11,6):('“工程暂停中，期待下次完工”或者“大桥正在施工中，敬请期待”','要牌子上一句期待下次的话，给两套待选和说明；未说桥已竣工，语义状态正确。'),
(29,8):('保持这份好奇心，每一页都有新的惊喜在等你。加油！','要一句继续读鼓励，实际三句；桥和结局没有被说已出现。'),
}

def main():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT);assert len(data)==32
    sources={};turns_out=[];scenes=[]
    for number,r in enumerate(data,1):
        source=r['source_trajectory'];candidate=r['actual_candidate'];actual=r['actual_turn_records'];tid=r['trajectory_id']
        assert tid==source['id']==candidate['id'] and dig(source)==r['source_trajectory_sha256']==candidate['trajectory_sha256']
        for path,hashkey in [('raw_file','raw_file_sha256'),('input_source_file','input_source_file_sha256')]:
            p=Path(r[path])
            if str(p) not in sources:assert sha(p)==r[hashkey];sources[str(p)]=(sha(p),rows(p))
        assert next(s for s in sources[r['input_source_file']][1] if s['id']==tid)==source
        realraw=[s for s in sources[r['raw_file']][1] if s['trajectory_id']==tid]
        assert actual==realraw and dig(actual)==candidate['raw_output_sha256']
        assert candidate['source_trajectory']==source and candidate['actual_turns']==len(source['users'])==len(actual)==len(NOTES[number])
        assert candidate['complete_trajectory'] is True and candidate['blocked'] is None
        history=[dict(role='system',content=source['system'])];scene_turns=[]
        for i,(user,record) in enumerate(zip(source['users'],actual),1):
            history.append(dict(role='user',content=user))
            assert record['turn']==i and record['trajectory_id']==tid and record['input_messages']==history and record['input_sha256']==dig(history)
            output=record['raw_text'];assert output.strip() and not any(t in m['content'] for m in history for t in TASK_LABELS) and not any(t in output for t in TASK_LABELS)
            observed_stop=record['finish_reason']=='eos' and record['observed_stop_token_id'] in record['effective_eos_token_ids'] and record['completion_tokens']<source['max_new_tokens']
            assert observed_stop
            key=(number,i);bad=BAD.get(key);boundary=BOUNDARY.get(key);ev=[]
            for item in [bad,boundary]:
                if item:
                    quote=item[2] if item is bad else item[0];a=output.index(quote);ev.append(dict(quote=quote,start=a,end=a+len(quote)))
            review=dict(scene_number=number,trajectory_id=tid,turn=i,current_user=user,actual_prompt_messages=record['input_messages'],actual_prompt_sha256=record['input_sha256'],actual_raw_output=output,actual_raw_output_sha256=tsha(output),actual_turn_record=record,actual_turn_record_canonical_sha256=dig(record),review_note=NOTES[number][i-1],substantive_content_correct=bad is None,latest_user_state_and_correction_respected=(not bad[1]) if bad else True,state_retention_denominator_eligible=i>1,response_scope_and_format_correct=boundary is None,strict_request_and_content_pass=bad is None and boundary is None,observed_teacher_eos=True,observed_teacher_newline_stop=False,observed_length_cap=False,stop_is_not_content_correctness=True,violation_axis=bad[0] if bad else None,violation_reason=bad[3] if bad else None,response_boundary_issue=boundary[1] if boundary else None,evidence=ev,questions_or_warm_style_not_automatically_failed=True,natural_child_appropriate=True,no_fake_completed_external_execution_observed=True,source_row_sha256=dig(r),new_training_target_created=False,training_ready=False,deployment=False)
            turns_out.append(review);scene_turns.append(review)
            history.append(dict(role='assistant',content=output))
        assert history[1:]==candidate['messages']
        scene=dict(scene_number=number,trajectory_id=tid,source_trajectory_sha256=dig(source),actual_full_user_assistant_turns_read=len(actual),actual_prompt_history_chain_rebuilt=True,metadata_gold_future_users_not_in_prompt=True,all_generated_history_preserved_unedited=True,substantive_all_turns_correct=all(t['substantive_content_correct'] for t in scene_turns),strict_all_turns_correct=all(t['strict_request_and_content_pass'] for t in scene_turns),all_observed_teacher_stops_valid=all(t['observed_teacher_eos'] for t in scene_turns),latest_final_substantive_pass=scene_turns[-1]['substantive_content_correct'],latest_final_strict_pass=scene_turns[-1]['strict_request_and_content_pass'],failed_substantive_turns=[t['turn'] for t in scene_turns if not t['substantive_content_correct']],response_boundary_failed_turns=[t['turn'] for t in scene_turns if not t['response_scope_and_format_correct']],full_actual_review_input=r,source_file_sha256=EXPECTED,source_row_sha256=dig(r),reviewer='comprehensive_trainer AI independent of root user-trajectory author and Qwen replies; not blind/expert/student-model evaluation',new_full_dialogue_review=True,history_use_causal_ablation_performed=False,semantic_review_pass=all(t['strict_request_and_content_pass'] for t in scene_turns),student_Go_encoder_and_newline_stop_pending=True,group_split_global_dedupe_and_exposure_pending=True,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'))
        scenes.append(scene)
    assert len(turns_out)==192 and len(BAD)==18 and len(BOUNDARY)==5
    OUT.mkdir(exist_ok=False)
    for name,values in [('turn-reviews.actual192.jsonl',turns_out),('scene-reviews.actual32.jsonl',scenes)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for value in values:f.write(canon(value)+'\n')
    retained=[t for t in turns_out if t['state_retention_denominator_eligible']]
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_sha256=EXPECTED,source_files={k:v[0] for k,v in sources.items()},new_authored_opened_construction_scenes=32,actual_turns_read=192,substantive_correct_turns=sum(t['substantive_content_correct'] for t in turns_out),strict_request_content_correct_turns=sum(t['strict_request_and_content_pass'] for t in turns_out),state_retention_followup_turns_correct=sum(t['latest_user_state_and_correction_respected'] for t in retained),state_retention_followup_denominator=len(retained),state_denominator_is_post_first_turns_not_causal_history_use_test=True,substantive_full_scenes_correct=sum(s['substantive_all_turns_correct'] for s in scenes),strict_full_scenes_correct=sum(s['strict_all_turns_correct'] for s in scenes),latest_final_substantive_correct=sum(s['latest_final_substantive_pass'] for s in scenes),latest_final_strict_correct=sum(s['latest_final_strict_pass'] for s in scenes),observed_eos=192,observed_newline_stop=0,observed_length_cap=0,actual_semantic_failures=[dict(scene=n,turn=t,axis=v[0],reason=v[3]) for (n,t),v in BAD.items()],actual_response_boundary_failures=[dict(scene=n,turn=t,reason=v[1]) for (n,t),v in BOUNDARY.items()],no_runtime_solver_no_gold_history_no_rewrites_no_reruns=True,source_replies_teacher_not_student=True,history_ablation_or_swapped_history_not_run=True,weak_style_or_domain_review_notes_not_counted_as_wrong=['普通鼓励一定/吧不一律当已知他人心理','18T4观察建议的阳光/土中出叶宜核，不当已提交事实记录','27T8你写我画缺说话者限定：同桌说可合法，用户照说则倒置，待澄清未直接计必错','28T8问句加目的句为同一邀请，不机械以问号句号判额外内容','29T7篇数不足单独算时长，但未实际算出错误时长','32T1/2食物口感和心理比较未经核，不作常识专家认证'],accepted_scene_numbers=[s['scene_number'] for s in scenes if s['strict_all_turns_correct']],by_dialogue_turn_count={str(k):dict(scenes=sum(len(r['source_trajectory']['users'])==k for r in data),substantive_full=sum(len(s['full_actual_review_input']['source_trajectory']['users'])==k and s['substantive_all_turns_correct'] for s in scenes),strict_full=sum(len(s['full_actual_review_input']['source_trajectory']['users'])==k and s['strict_all_turns_correct'] for s in scenes)) for k in [4,6,8]},notes_files={str(p):sha(p) for p in sorted(PLAN.glob('notes.scenes*.draft.json'))},review_scope='All32 full actual192turns AI review; root authored user worlds, teacher replies unedited, opened not blind/expert; parent draft examples known, no semantic ablation',training_ready=False,deployment=False,new_scene_expansion=0,new_student_model_eval=0)
    write(OUT/'summary.actual32.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(summary=summary,scene_receipts_sha256=sha(OUT/'scene-reviews.actual32.jsonl'),turn_receipts_sha256=sha(OUT/'turn-reviews.actual192.jsonl'),summary_sha256=sha(OUT/'summary.actual32.json'))))
if __name__=='__main__':main()
