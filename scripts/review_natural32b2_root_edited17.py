"""Independent full current dialogue review, explicitly not regenerated rolling."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import json,difflib
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write
from review_natural_everyday32b2_rolling import NOTES as ORIGINAL_NOTES
from prompt_contract import TASK_LABELS

BASE=Path('data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1')
INPUT=BASE/'root-editorial-failed17-v1/dialogues.actual17.edited-candidate.jsonl'
EXPECTED='bcdb7c5f32bdd442d6a2fa34f6da9cf28978aed8aa1b331f4b6008d6ded18d6e'
OUT=BASE/'root-editorial-failed17-independent-v1'
NEW_NOTES={
(2,4):'只有一条紫伞晚霞回应，无新活动和追问。',
(6,1):'仅肯定答对末题开心，未编帮助朋友或配合。',
(6,4):'愿明天一起玩是用户求拟回答的未来表达，不替执行约局。',
(7,1):'姐姐受损画纸、用户告知与商量补救清楚，非姐姐帮用户画。',
(7,2):'晚饭后拟告知而非已告，不添太急原因；不编原因是当前可给的建议，不是偷塞未来行为事实。',
(8,4):'一条短句文字陪伴，未假称在孩子身边或耳听。',
(9,6):'只给第三格一主意，举眼镜自己笑，不替写三格。',
(10,3):'同班双方可到彼此座位，不反窗边所有者。',
(10,5):'保看操场高兴与舍不得同桌，无额外暖阳/风和情绪强排序。',
(10,6):'一条两种心情，不称讨厌新座位。',
(11,6):'牌句盼下次搭、半桥未竣工，给一候选不追问。',
(13,3):'从已给门口小椅出发，未代取屋顶/颜色喜好。',
(13,4):'拟补夸具体小椅，想坐是看画感受不认纸椅真能承重。',
(13,6):'一句小椅真诚夸奖，不评论整幅最佳。',
(14,4):'树荫和揉面两想法可各一句，不擅把两个活动排成既定日程。',
(14,5):'内容给两个想法但两句仍在同一物理行，以和连接；未实际逐行展示，格式单列需跟进，不判内容错。',
(14,6):'真实保留一个换行，正是每想法一句两行，无最终替选。此文本不能悄悄flatten后声称Go newline-stop通过。',
(16,2):'只今日没见/未知看否，不捏造昨天邮寄。',
(16,3):'承认期盼和不安但朋友想法未知，不过度保证朋友只是忙。',
(16,4):'猜想与已知分开，没把自信状态变成已练成。',
(18,3):'朋友下周开花只是猜，今天新叶可记，不代认大家期待。',
(18,4):'限已见新叶/未见苞/日期未知，无未给阳光/从土探叶。',
(18,5):'一条观察多新叶未见苞，不把叶变花。',
(18,6):'保持今日观察，不把朋友预测或开花当事实。',
(20,3):'等真实分享再响应，不预设两本相同内容，没编第一同学讲什么。',
(20,5):'拟轮到时的自然开场无题名、内容虚构，不声称当下已登台。',
(20,6):'保不写书名或前位具体分享内容。',
(22,2):'有时先听与爱问可并存，不添收集素材唯一心理因果。',
(22,3):'不欲一刻说话与永远不想说区分，保有时。',
(22,4):'具体习惯而非胆小标签，词有时来自已述不是未来泄漏。',
(22,5):'两句自介保爱听/爱问/有时先听，无相对更爱或未确认动机。',
(22,6):'保两句与有时，不写永远外向。',
(27,2):'交换可由当前T1职责+T2同意直接推出，不依未来澄清偷填；我标题同桌边框正确。',
(27,8):'明确用户给同桌说的我标题你边框，标题已定；原歧义句不倒加原始错误。',
(28,7):'下午还未问更没已定，未问不改成未回复。',
(29,3):'限会记路不假全路线；补不一定所有略突兀为纠原稿的多余澄清，不是未来事实/确定超能力。',
(29,8):'一条鼓励继续读，不保证桥/结局已出现。',
(31,6):'拟今晚请哥哥听小故事，非发故事给他看，尊重没空/未答应。',
(31,8):'一句请听邀请，准备好不夸已练毕，不伪发通知。',
}

def main():
    assert sha(INPUT)==EXPECTED;data=rows(INPUT);assert len(data)==17
    sourcep=BASE/'actual-rolling-full-review-input-v1/all32.rolling-full-review.input.jsonl'
    assert sha(sourcep)=='9603fd43dabe9e80b469c64ff429a918ce07005b5c394c627f459496736c7c3b'
    sources={r['trajectory_id']:r for r in rows(sourcep)}
    priorp=BASE/'independent-rolling-review-v1/scene-reviews.actual32.jsonl'
    assert sha(priorp)=='d0f235220eba25adf230cd00465651ceb20e210e5e3eb83601e22cf0427be10c'
    prior={r['trajectory_id']:r for r in rows(priorp)}
    result=[];turns=[];now=datetime.now().astimezone().isoformat(timespec='seconds');changed=0
    for line,r in enumerate(data,1):
        n=r['scene_number'];s=sources[r['id']];m=r['messages'];old=r['original_messages']
        assert r['source_review_input_sha256']==sha(sourcep) and r['source_review_input_file']==str(sourcep)
        assert r['source_trajectory']==s['source_trajectory'] and dig(r['source_trajectory'])==r['source_trajectory_sha256']
        assert old==s['actual_candidate']['messages'] and dig(old)==r['original_messages_canonical_sha256'] and dig(m)==r['messages_canonical_sha256']
        rawp=Path(r['source_rolling_teacher_raw_file']);assert sha(rawp)==r['source_rolling_teacher_raw_sha256']==s['raw_file_sha256']
        assert r['original_independent_review_file_sha256']==sha(priorp) and prior[r['id']]['full_actual_review_input']==s
        assert len(m)==len(old)==2*len(s['source_trajectory']['users'])
        assert [x for x in m if x['role']=='user']==[x for x in old if x['role']=='user']
        work=json.loads(json.dumps(old));editmap={}
        for e in r['assistant_edits']:
            k=e['message_index'];t=e['assistant_turn'];assert k==2*t-1 and work[k]['role']=='assistant'
            assert work[k]['content']==e['before'] and tsha(e['before'])==e['before_sha256'] and tsha(e['after'])==e['after_sha256']
            work[k]['content']=e['after'];editmap[t]=e;changed+=1;assert (n,t) in NEW_NOTES
        assert work==m and sorted(editmap)==r['changed_assistant_turns']
        diff=''.join(difflib.unified_diff(json.dumps(old,ensure_ascii=False,indent=2).splitlines(True),json.dumps(m,ensure_ascii=False,indent=2).splitlines(True),fromfile='unchanged-teacher-rolling',tofile='root-editorial-dialogue'))
        assert r['full_message_diff']==diff
        reverse=json.loads(json.dumps(m))
        for e in reversed(r['assistant_edits']):reverse[e['message_index']]['content']=e['before']
        assert reverse==old
        prefix=[dict(role='system',content=s['source_trajectory']['system'])];scene=[]
        for i in range(0,len(m),2):
            t=i//2+1;u,a=m[i:i+2];assert u['role']=='user' and a['role']=='assistant' and u['content']==s['source_trajectory']['users'][t-1]
            prefix.append(u);output=a['content'];assert output and not any(v in x['content'] for v in TASK_LABELS for x in prefix+[a])
            boundary=not (n==14 and t==5)
            note=NEW_NOTES.get((n,t),ORIGINAL_NOTES[n][t-1]);quote=output if t in editmap or not boundary else output[:min(len(output),40)]
            row=dict(scene_number=n,trajectory_id=r['id'],turn=t,current_user=u['content'],current_editorial_output=output,current_output_sha256=tsha(output),current_editorial_prefix_messages=prefix.copy(),current_prefix_canonical_sha256=dig(prefix),prefix_is_not_an_actual_generated_prompt=True,model_rerun=False,substantive_content_and_latest_state_pass=True,response_boundary_pass=boundary,current_content_and_request_pass=boundary,review_note=note,evidence=[dict(quote=quote,start=0,end=len(quote))],assistant_changed=t in editmap,source_original_raw_turn_record=s['actual_turn_records'][t-1],original_observed_eos_only=s['actual_turn_records'][t-1]['finish_reason']=='eos',current_edited_observed_stop=None,no_current_inference_stop_measurement=True,training_ready=False,deployment=False)
            turns.append(row);scene.append(row);prefix.append(a)
        if n==14:
            assert '\n' in m[11]['content'] and len(m[11]['content'].splitlines())==2
            assert '\n' not in m[9]['content']
        result.append(dict(scene_number=n,trajectory_id=r['id'],decision='accept_semantics_format_followup' if n==14 else 'accept_editorial_current_dialogue',full_current_all_user_assistant_turns_read=len(scene),changed_assistant_turns=r['changed_assistant_turns'],current_substantive_all_turns_pass=True,current_response_scope_all_turns_pass=all(t['response_boundary_pass'] for t in scene),current_strict_content_and_request_pass=all(t['current_content_and_request_pass'] for t in scene),serialization_hold=n==14,serialization_note=('T5两句同物理行仍需逐行格式跟进；T6真实两行合用户请求，当前Go newline-stop不能直接承载，不flatten掩盖。' if n==14 else 'Final student Go encoding and stop contract still pending; no new stop measured.'),full_edited_candidate=r,input_candidate_file=str(INPUT),input_candidate_sha256=EXPECTED,input_candidate_line=line,input_candidate_row_sha256=dig(r),original_full_review_reference=dict(path=str(priorp),sha256=sha(priorp),row_sha256=dig(prior[r['id']])),original_raw_history_verified_unchanged=True,all_users_unchanged=True,new_edits_do_not_create_extra_original_failures=True,current_history_is_explicit_edited_not_teacher_actual_rolling=True,original_32_metrics_unchanged=True,independent_current_semantic_review_pass=True,independent_current_all_request_review_pass=n!=14,student_encoder_pass=None,new_scene_count=0,not_expert_or_student_model_eval=True,reviewed_at=now,training_ready=False,deployment=False))
    assert len(turns)==102 and changed==39 and len(NEW_NOTES)==39
    OUT.mkdir(exist_ok=False)
    for name,values in [('scene-reviews.actual17.editorial.jsonl',result),('turn-reviews.actual102.editorial.jsonl',turns)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for r in values:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,input_sha256=EXPECTED,actual_full_current_dialogues_read=17,actual_current_turns_read=102,edited_assistant_turns=39,current_substantive_accepted_scenes=17,current_all_request_accepted_scenes=16,current_substantive_accepted_turns=102,current_content_and_request_accepted_turns=101,format_followup=[dict(scene=14,turn=5,issue='two proposed lines presented as one physical line')],serialization_hold_scenes=[14],scene14_T6_two_lines_preserved=True,student_Go_encoder_pending_all17=True,not_a_new_teacher_or_student_model_eval=True,original_real_rolling_metrics_unchanged=dict(content=174,strict=169,turns=192,content_scenes=19,strict_scenes=15,scenes=32),no_model_inference_no_GPU_no_raw_changes=True,new_scene_count=0,training_ready=False,deployment=False,scene_receipts_sha256=sha(OUT/'scene-reviews.actual17.editorial.jsonl'),turn_receipts_sha256=sha(OUT/'turn-reviews.actual102.editorial.jsonl'))
    write(OUT/'summary.actual17.json',summary);print(canon(summary))

if __name__=='__main__':main()
