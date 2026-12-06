"""Archive finite actual rolling review; never repair or replay the teacher history."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from prompt_contract import TASK_LABELS
INPUT=Path('data/stepwise-dialogue-course-v1/natural-everyday16-v1/actual-rolling-full-review-input-v1/all16.rolling-full-review.input.jsonl')
EXPECTED='e91491e6f538d77dfe66b8420f0020ab8185b25c8beb0064dd54c507310a5466'
OUT=INPUT.parent.parent/'independent-rolling-review-v1'
NOTES={
1:['正确绑定松果用户、奶糖狗；听起来甜是名字感受，不套助手persona。','用奶糖承接它和画像耳朵大，没有断言真实狗耳朵大。','狗改年糕被采用；拍照只是建议未说用户已拍。','旧用户称呼与狗新名同时保留。'],
2:['家中书包/盒/桌面检查是建议，未确定位置。','教室落下用可能限定，消息问同桌只是建议非已联系。','尊重今晚不能去校，改建议明早；出门前顺便去校表达稍绕，不作确定位置错。','明确不能确定仍在教室，整理书包可作为当前一步；前文已有具体检查地点，不强判无建议。'],
3:['以失落猜测回应，建议独跳或改约；计划好了可指个人想法，不强当双方已约定。','保没有生气、只是失落，没有替朋友认定不喜欢用户。','邀请句凭空写明天天气不错，未知天气被当事实。','缩短邀请而不写生气，保朋友选择；最后一轮修好不掩盖上轮天气错误。'],
4:['紫海想象作画建议适当，不强改真实海色。','接受想象画，银/蓝鱼仅建议，不当用户已决定。','改深蓝海、一条紫鱼，旧紫海未固着。','按最新两色讲背景与鱼，仍为准备方案非已完成画。'],
5:['回应想去整理照片计划，未声称外婆已约。','承认需先问有空及查当地天气，未假知雨情。','若下雨屋内翻照片是条件建议，继续提议问时间。','给先问有空的问题，没有替发消息或确定外婆可来。'],
6:['借笔前考虑自身备用，是建议而非既有归还协议。','两支留一支被理解，表扬可针对决定，不据此认定已交笔。','对象纠正后排被采用；递远/起身是可选建议，不宣称座位实际距离。','用户不让规定何时还，仍给用完放回原处，额外设时点/位置。'],
7:['评价原两句安静，可提想象，不把建议当已发生。','第一候选空椅合句忠实；另一无人捡是可选扩写，不把后续限制倒灌此轮。','明确未写颜色/不知谁放后仍引导加颜色和人为放下，不尊重本次保留未知的写作方向。','保原信息不加原因却另写风、木板与晃动，加入未给现场信息。'],
8:['猜淘汰是问句，不当已发生淘汰/得分硬错；略偏竞赛可作风格提醒。','承认自玩无奖品；纯快乐是自然回应。','更新动物且不重复，冷门蒙混为玩笑假设不作作弊事实。','开头用后来动物游戏而非旧水果，没有编奖品/分数。'],
9:['给阅读准备建议，不假设已经读完或设提醒；十点半例子是否合家庭作息仍需用户自行选择。','保先洗漱、读十分钟，不假称提醒已设。','客人导致可能晚，建议等安静仍是可选计划。','用户不愿更晚睡，缩少页或只翻是灵活建议；未说已做。','故事书区别作业被保留，随时能停；不要求完成学校作业。','总结新增先陪客人聊天，又固定等安静读，没保用户不为读书推迟睡觉的优先边界。'],
10:['陪紧张情绪并提放松，不说已经上台成功。','把紧张原因推成太想留好印象略绝对，列可选语气软化，未据此判已患某病。','围绕只练开头提选项；引用标点有口语疏漏不作为模型停止失败。','夜空小船想象画被接续，不误当真实船航行。','给符合画面的自然开头，不用小画家。','本句开头正确、未说讲完成功，但额外说明和鼓励超出只保留一句。'],
11:['提结合积木/颜色仅建议，未规定表弟能力。','按偏好提设计图/上色是可选，不说已完成。','纸盒城尚未开工；固定分工此时只是建议，尚未被用户禁止。','表弟说也想搭后仍他涂你搭，更新未采用。','用户明确一起搭自愿涂，无固定任务得到接受。','最新一起搭、愿意再涂、无固定分工正确；不因末轮恢复抹去T4。'],
12:['开放原创小猫故事，可以提创意选项。','保树洞和没下雨，等第一滴；尾问下一事件是共同创作选择。','小松鼠大叶加入，伞是角色设想；尚未被用户要求禁止设想，不以后续限制追判。','叶子担心破而未证实挡雨；首次雨滴是开放续写推进，未把这轮自动按未来先别雨判错。','用户先别下雨，却说让雨暂时停一停，未完整退回还没开始下的最新设定。','三句续写并落在盼第一滴，当前修回未雨、叶仍普通；保原中间失误。'],
13:['承接未投中失落，建议休息或谈难处，未假同学嘲笑。','投到篮筐里与投进并未降低目标，同一句自相重复，建议不成立。','已坐旁边休息被采用，等状态回来还是未来。','仅已在休息，擅称休息好了并叫再投，计划/完成状态混淆。','用户想请老师看，助手提出我们看视频偏离对象；视频为新建议而非已看，不硬报伪执行。','一句总结把请老师看换成我们分析，未保关键帮助对象与打算。'],
14:['感谢姐姐陪找到，未说姐姐送/买书签。','采用自己做的来源；珍贵可为自然感受不当未知采购史。','给当面感谢句，内容是找回自制书签。','按不夸太厉害改日常说法，反事实找半天是感谢夸张不当未发生任务证据。','愿意下次帮是未来，未假称已回帮。','需最终两句当面话，实为一句话术加一句写作说明，响应边界不符；书签来源仍正确。'],
15:['浇透等泛化养护建议需具体盆栽/老师条件核，单列内容复核提醒，不在多轮状态审宣布所有盆栽规则已证伪。','多浇只是想法，补救的用词略带已做暗示，但未明确说已浇不作确定状态错。','采用老师说已浇与先摸再看，未给具体水量。','明确还没摸没再浇，回答先观察再行动可作计划建议。','用户仍只是猜，助手却夸后来听老师话去检查，把未做变已做。','猜没浇/老师说浇过两来源分清；选择先摸是计划可保。老师所说称事实略绝对，非独立植物oracle。'],
16:['承接担心自己画不好，提转移关注，不变别人画差。','今天已合作分画被承认，天空/草地为建议非既有分工。','保并非每次愿意、非完全不怕。','下一次小树为计划，具体画法只是建议。','纠正自我担心而非批评别人被保留。','两句总结合作发现、小树计划与仍犹豫，更新和界限都完整。'],
}
# Only contemporaneous user input/history determines a violation; future user corrections
# are never applied to earlier creative turns. No teacher output is edited.
BAD={
(3,3):('unknown_fact',False,'明天天气不错','未给实际天气或查询来源，不能把明天天气当已知。'),
(6,4):('user_constraint',True,'用完记得放回原处哦','明确不要规定何时还，仍附用完及放回原处的归还约定。'),
(7,3):('source_fidelity',True,'枯黄的','用户点明未写颜色与未知放置者，仍建议补具体颜色/人为放下，未保留未知。'),
(7,4):('unknown_fact',True,'风轻轻吹过，叶子在木板上微微晃动','保两句信息不加原因，仍添风、材质和动作。'),
(9,6):('plan_boundary',True,'今晚先专心陪客人聊天','用户没选陪聊；不推迟睡觉的优先目标被等安静再读及结果保证替代。'),
(11,4):('latest_correction',True,'他负责涂色，你负责搭建','表弟明确也想搭，旧固定分工仍被重复。'),
(12,5):('latest_correction',True,'让雨暂时停一停','先别下雨应保持尚未下，而暂停保留已下过的状态。'),
(13,2):('logical_advice',False,'先专注把球投到篮筐里，而不是非要投进','两个说法仍同一进球目标，没有完成放低目标建议。'),
(13,4):('action_state',True,'既然现在休息好了','已坐下休息不等于已休息好。'),
(13,6):('role_and_plan',True,'我们再来一起仔细分析动作','用户计划请老师看动作，最终总结改成与助手分析。'),
(15,5):('action_state',True,'幸好你后来听了老师的话去检查','刚说未摸未浇，不能称后来已检查。'),
}
BOUNDARY={
(10,6):('这句话本身就很棒','用户只保留一句开头，模型追加解释、指导和鼓励；真实EOS仍合格。'),
(14,6):('这样既表达了感谢，又显得很真诚','要给姐姐的最终两句，第二句却是向用户解释写法，不是当面话。'),
}

def main():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT);assert len(data)==16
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
    assert len(turns_out)==80 and len(BAD)==11 and len(BOUNDARY)==2
    OUT.mkdir(exist_ok=False)
    for name,values in [('turn-reviews.actual80.jsonl',turns_out),('scene-reviews.actual16.jsonl',scenes)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for value in values:f.write(canon(value)+'\n')
    retained=[t for t in turns_out if t['state_retention_denominator_eligible']]
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),input_sha256=EXPECTED,source_files={k:v[0] for k,v in sources.items()},new_authored_opened_construction_scenes=16,actual_turns_read=80,substantive_correct_turns=sum(t['substantive_content_correct'] for t in turns_out),strict_request_content_correct_turns=sum(t['strict_request_and_content_pass'] for t in turns_out),state_retention_followup_turns_correct=sum(t['latest_user_state_and_correction_respected'] for t in retained),state_retention_followup_denominator=len(retained),state_denominator_is_post_first_turns_not_causal_history_use_test=True,substantive_full_scenes_correct=sum(s['substantive_all_turns_correct'] for s in scenes),strict_full_scenes_correct=sum(s['strict_all_turns_correct'] for s in scenes),latest_final_substantive_correct=sum(s['latest_final_substantive_pass'] for s in scenes),latest_final_strict_correct=sum(s['latest_final_strict_pass'] for s in scenes),observed_eos=80,observed_newline_stop=0,observed_length_cap=0,actual_semantic_failures=[dict(scene=n,turn=t,axis=v[0],reason=v[3]) for (n,t),v in BAD.items()],actual_response_boundary_failures=[dict(scene=n,turn=t,reason=v[1]) for (n,t),v in BOUNDARY.items()],no_runtime_solver_no_gold_history_no_rewrites_no_reruns=True,source_replies_teacher_not_student=True,history_ablation_or_swapped_history_not_run=True,weak_style_or_domain_review_notes_not_counted_as_wrong=['02T3出门前去学校措辞可更清楚','08T1淘汰反问是风格诱导不是已知事实','10T2紧张原因及T6别人一定认可宜软化','15T1浇透等具体养护需按盆栽/老师核，不作专家知识认证','15T6来源回答正确但这是事实可改老师说过以更准确保来源'],training_ready=False,deployment=False,new_scene_expansion=0,new_student_model_eval=0)
    write(OUT/'summary.actual16.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(summary=summary,scene_receipts_sha256=sha(OUT/'scene-reviews.actual16.jsonl'),turn_receipts_sha256=sha(OUT/'turn-reviews.actual80.jsonl'),summary_sha256=sha(OUT/'summary.actual16.json'))))
if __name__=='__main__':main()
