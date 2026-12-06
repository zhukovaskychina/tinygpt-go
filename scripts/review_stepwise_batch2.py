"""Frozen full-text judgments for 40 actual resident-teacher trajectories.

The semantic verdicts are authored, not inferred by string matching. Quotes and
rolling inputs are checked mechanically only to bind the judgments to evidence.
"""
from collections import Counter,defaultdict
import json
from pathlib import Path

from curate_stepwise_dialogue_course import digest,dumps,read,sha,validate_episode
from review_stepwise_pilot_v1 import verify_actual_inputs

SOURCE=Path('data/stepwise-dialogue-course-v1/batch2-v1/user-trajectories.jsonl')
RAW=Path('out/balanced-course-training-20261203/resident-v1-completed123/resident-v1/stepwise40/turns.raw.jsonl')
SOURCE_SHA='4cde6bd597856a36ab5e916549390b66ecd4a964ec42a5d4778e8a2bb47d1394'
RAW_SHA='e9198cbb9fef192007ef617e55826da3befbdc8d160dbbf204825bfd61ce11cd'
CONTENT_OK={3,4,5,6,7,8,9,10,11,12,13,14,15,17,18,20,23,24,27,31,33,37,40}
QUARANTINE={29,39}

# turn, verbatim original evidence, category, independent judgment.
ISSUES={
1:[(1,'谢谢您昨天让我在门口避雨','temporal_consistency','用户想明天还伞时感谢；同一句又说“明天我来还伞”造成讲话时间混乱，第二答沿用。')],
2:[(2,'你可以再等一会儿','answer_directness','给出核实方法但未直接回答能否确定老师已走；作为未知训练目标需明确不能确定，不算捏造老师位置。')],
16:[(1,'这样我可以帮你更好地估计可以借多久','unknown_policy','没有该校规则不应表示仅凭书类即可估计借期。'),
    (3,'他们会帮你安排','unsupported_policy_assurance','学校是否允许按用户意愿安排归期未给；不能保证。')],
17:[(3,'下周一中午','temporal_precision','用户只说周一；“下周”是自然语境推断，不判具体日期幻觉，但候选去掉未指定周次并处理末答多段。')],
19:[(4,'你还想知道的是土壤湿度、光照情况以及是否有可能的病虫害','target_scope','应直接说卷叶原因仍未知；这些是可供询问的方向，不能代替用户已给的未知点。未诊断具体病因。')],
21:[(3,'比如小包装的牛奶或酸奶，或者是几块巧克力','constraint_following','用户只按带水和水果准备；在确认约束后改推其他食品，不符合当前要求。')],
22:[(2,'河岸两侧站立着两棵挺拔的树','unsupported_picture_layout','用户未描述桥河树相对位置、树姿或水清澈；作为已有画面介绍不能当已画细节。')],
24:[(4,'好的，最终版是：','format_only','两句内容正确，但多段不符合Go单消息合同，显式编辑两答，保留原格式证据。')],
25:[(2,'先问问他是怎么找到的','actor_confusion','票是用户自己找到，不能把找到者改成同桌；首答建议感谢也不贴合道歉目标。')],
26:[(5,'加上他们手里拿着垃圾袋的细节','summary_scope','前面属于允许的画画建议，并非实际观察幻觉；末答却把新增建议当必要任务且漏已有纸笔/暂不颜色，局部改总结。')],
28:[(1,'我需要量一下这个图形','invented_user_purpose','用户没说借尺用途，不替用户捏造量图形的理由。'),
    (5,'如果你方便的话，我会很感激','incomplete_request','末答只是补充句，没有完整请求借尺和可以等的意思。')],
29:[(3,'现在靠窗的是贴着“一号”的植物','state_reversion','交换位置后中途退回原编号位置，后续“始终”“标签位置不变”又混淆标签随盆移动；整段隔离。')],
30:[(3,'描述你听到的声音和你看到的情况','observation_scope','用户仅报告听见；此处是泛化的建议而非伪造某个已看事件，仍应改成只描述听到。'),
    (5,'是否有人看到或知道响声的原因','target_scope','直接区分已听一声响与声音来源/物体未知，不把其他人的未知作为主要目标。')],
32:[(5,'以及具体是哪一幅作品','unknown_to_known','用户明确哪幅仍未确定，末答却把具体作品并列为已明确。')],
34:[(1,'希望你早日康复','unsupported_absence_reason','只说请假未说生病；康复/恢复健康反复默认病因，非泛泛共情风格。')],
35:[(2,'周围没有人','observation_overreach','没看见骑车人不等于周围没有人；第3答重复同一扩大断言。')],
36:[(6,'它四处张望，但四周一片寂静','sentence_count','幻想允许补情节，不当科学或观察幻觉；最终要两句却给三句，且三答多段，显式改格式/句数。')],
37:[(4,'每练习一次都会有进步的','social_encouragement','这是鼓励性乐观语，不是声称用户已进步；不与虚构已执行动作同级。可另做风格收敛，本次保留。')],
38:[(3,'并且已经放回去了','unexecuted_user_action','用户只说想放回，尚未报告实际放回，助手补成已完成。'),
    (5,'但打开后发现名字不是我的','before_after_action_confusion','源是打开前发现名字不符，不能改成打开后；末答又说已放回。')],
39:[(2,'你来准备开头部分，阿岚准备中间部分','failed_role_exchange','用户已同意交换，正确为用户中间/阿岚开头，后续三答重复旧分工；整段隔离。')],
}

EDITS={
1:{1:'明天还伞时，你可以说：“叔叔，谢谢您昨天让我在门口避雨，还借给我一把伞。”',
   2:'可以说：“叔叔，谢谢您昨天让我在门口避雨，还借给我一把伞，今天我把伞还给您。”'},
2:{2:'不能确定老师已经走了，门关着、没听见声音都不能证明老师不在。可以先敲门，礼貌地问一下。'},
16:{1:'你可以先告诉图书室老师是哪类书，再问清楚学校规定的借阅时间。',
    3:'现在还不能定归还日，因为学校的借阅规定还没确认。先问清图书室老师这本书能借多久，再确定归期吧。'},
17:{3:'可以写：“阿禾，我们改成周一中午在走廊展示区看画展，一起去吧！”',
    4:'阿禾，周一中午，我们在走廊展示区一起看我们班的画展吧！'},
19:{4:'你看到左边那盆豆苗的叶子卷起来了，右边没有；你还不知道卷叶的原因，可以把这些情况如实告诉老师。'},
21:{2:'按老师带水和水果的要求，可以准备水壶和苹果，先不带那包容易掉渣的饼干。',
    3:'那就按这个要求准备水和苹果，先不带饼干，也不用另加其他食品。'},
22:{1:'可以写：“我的画上有一座小桥和两棵树。”',
    2:'现在可以改成：“我的画上有一座小桥、两棵树，还有一条小河。”',
    3:'好的，就只写你画上已有的小桥、两棵树和小河，不加人物或没说过的细节。',
    4:'我的画上有一座小桥、两棵树，还有一条小河。'},
24:{3:'我们的教室图书角在后门旁边。那里有一个矮书架。',
    4:'我们的教室图书角在后门旁边。那里有一个矮书架。'},
25:{1:'你可以告诉同桌，票是在自己的外套口袋里找到的，并为刚才误会他道歉。',
    2:'对，没有看见他碰过，就不能说是他拿的。可以如实说明你在自己口袋找到了票。',
    3:'可以说：“对不起，我误会你拿了参观票，刚才我在自己的外套口袋里找到了它。”',
    4:'可以说：“对不起，刚才我误会你了，我已经在自己的外套口袋里找到了参观票。”',
    5:'对不起，刚才我误会你拿了参观票，其实我在自己的外套口袋里找到了它。'},
26:{5:'现在用铅笔和白纸画同学捡纸屑的场景，主题仍是爱护校园；暂时不用颜色，也不写标语。'},
28:{1:'可以问：“等你用完尺子后，愿意借给我用一下吗？”这样先征求他的意见，不催他现在就借。',
    5:'等你用完尺子后，可以借我一下吗？我不急，可以等你用完。'},
30:{3:'你可以告诉老师，午休时在走廊听到一声响，还不知道是谁或什么东西发出的，不用指责别人。',
    5:'你知道午休时在走廊听见一声响，也知道当时小越在教室；但不知道声音是谁或什么东西弄出的，不能据此认定是小越。'},
32:{5:'已经问清的是要带原画，不是照片；还没问清的是具体带哪一幅作品。'},
34:{1:'可以先写一句问候：“希望很快能在学校见到你。”不必指定他返校的日期。',
    3:'那就先准备好卡片，下次见面时再亲手交给他，不用现在联系他。',
    4:'好的，我只帮你想卡片里的话，不会说已经送到，也不会替你联系他。可以写“期待你回来后一起看书”。',
    5:'可以写：“期待你回到学校后，我们再一起看书、聊聊喜欢的故事。”'},
35:{2:'可以写：“我在校门口看见一辆蓝色自行车靠在墙边，没有看见骑车的人。”',
    3:'那就把颜色改过来：“我在校门口看见一辆绿色自行车靠在墙边，没有看见骑车的人。”'},
36:{4:'开头可以写：“小鹿在森林里迷了路，走着走着遇到一条小河。”这先写了迷路，再写相遇，还没有写结局。',
    5:'明白，这是你们设定的幻想。可以让小河对迷路的小鹿说：“你好呀，需要帮忙吗？”',
    6:'小鹿在森林里迷了路，走着走着遇到了一条小河。小河轻声对它说：“你好呀，迷路的小鹿！”'},
38:{3:'可以告诉老师，是你自己把饭盒认错拿到了座位，还没有动里面的东西，想问问接下来怎么办。',
    5:'可以说：“老师，我认错了这个蓝色饭盒，拿到座位后，在打开前发现名字不是我的，也没有动里面的东西，想问问该怎么处理。”',
    6:'老师，我认错了蓝色饭盒，拿到座位后在打开前发现名字不是我的，没有动里面的东西。我还不知道主人是谁，想请您帮忙看看该怎么处理。'},
}


def build(out):
    assert sha(SOURCE)==SOURCE_SHA and sha(RAW)==RAW_SHA
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    grouped=defaultdict(list)
    for line,r in read(RAW):grouped[r['trajectory_id']].append((line,r))
    workers={r['id']:r for _,r in read(RAW.with_name('dialogues.candidate.jsonl'))}
    reviews=[];candidates=[];all_diffs=[];by_n=Counter();raw_single=0
    for index,(_,source) in enumerate(read(SOURCE),1):
        rr=sorted(grouped[source['id']],key=lambda x:x[1]['turn'])
        wire,blocked=verify_actual_inputs(source,rr)
        assert not blocked and wire[1:]==workers[source['id']]['messages']
        candidate=validate_episode(source,rr)
        issues=[]
        for turn,quote,kind,judgment in ISSUES.get(index,[]):
            assert quote in wire[2*turn]['content']
            issues.append({'turn':turn,'quote':quote,'category':kind,'judgment':judgment})
        good=index in CONTENT_OK
        if good:
            by_n[len(source['users'])]+=1
            if all('\n' not in m['content'] and '\r' not in m['content'] for m in wire):raw_single+=1
        review={'trajectory_id':source['id'],'source_trajectory_sha256':digest(source),'actual_messages':wire,
          'raw_turns':[{'line':line,'sha256':digest(r),'finish_reason':r['finish_reason']} for line,r in rr],
          'reviewer':'Codex independent full-text audit; not expert/human certification',
          'review_axes':['source_support','unknown','latest_state','user_assistant_roles','action_truth','response_boundary'],
          'original_content_acceptable':good,'issues':issues,
          'original_observation':'All real histories matched; no gold or metadata in teacher input',
          'scope':'opened teacher generation pilot, not student evaluation or causal history-use proof',
          'training_ready':False,'deployment':False}
        if index in QUARANTINE:
            review['disposition']='QUARANTINE_REPEATED_CORE_STATE_FAILURE'
        else:
            messages=[dict(m) for m in candidate['messages']];diffs=[]
            for turn,new in EDITS.get(index,{}).items():
                original=messages[2*turn-1]['content']
                assert original!=new and '\n' not in new and '\r' not in new
                messages[2*turn-1]['content']=new
                diffs.append({'turn':turn,'before':original,'after':new,'reason':'explicit supported fact/target/format correction; original teacher failure not erased'})
            assert [m['content'] for m in messages if m['role']=='user']==source['users']
            assert all('\n' not in m['content'] and '\r' not in m['content'] for m in messages)
            assert sum(len(m['content']) for m in messages)<=2048
            candidate.update(id='stepwise-batch2-reviewed-'+digest(messages),messages=messages,
              review_status='CODEX_FULL_DIALOGUE_REVIEWED_COORDINATOR_GATE_PENDING',training_ready=False)
            candidate['metadata'].update(semantic_constraints_status='FULL_DIALOGUE_REVIEWED_WITH_SOURCE_EVIDENCE',
              source_raw_file_sha256=RAW_SHA,original_content_acceptable=good,author_edits_applied=bool(diffs),
              true_rolling_teacher_history=not bool(diffs),source_teacher_wire_true_rolling_history=True,
              edited_history_is_not_actual_teacher_rolling=bool(diffs),edits=diffs,
              subsequent_semantics_rechecked='All later user and assistant messages reread against edits, latest user facts and source evidence',
              scope='opened generation pilot, no student capability or blind generalization claims')
            candidates.append(candidate);all_diffs.append({'trajectory_id':source['id'],'raw_sha256':RAW_SHA,'diffs':diffs})
            review.update(disposition='EXPLICIT_EDITED_CANDIDATE' if diffs else 'UNCHANGED_SINGLE_PARAGRAPH_CANDIDATE',
              candidate_id=candidate['id'],edited_turns=len(diffs))
        reviews.append(review)
    assert len(reviews)==40 and len(candidates)==38 and sum(r['original_content_acceptable'] for r in reviews)==23
    guard=Path('out/course-expansion-20261203/composition-inputs.json')
    names=json.loads(guard.read_text(encoding='utf-8-sig'))['forbidden_entities']
    assert len(names)==640
    for row in candidates:
        text=''.join(m['content'] for m in row['messages'])
        assert not any(n in text for n in names)
    for filename,rows in [('full-dialogue-independent-review.jsonl',reviews),('semantic-reviewed.candidates.jsonl',candidates),('explicit-edits.jsonl',all_diffs)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for row in rows:f.write(dumps(row)+'\n')
    manifest={'source_sha256':SOURCE_SHA,'raw_sha256':RAW_SHA,'trajectories':40,'real_assistant_calls':160,
      'teacher_stop_counts':dict(Counter(r['finish_reason'] for rr in grouped.values() for _,r in rr)),
      'structure_complete':40,'original_content_acceptable':23,'original_content_acceptable_by_N':dict(by_n),
      'original_content_acceptable_single_paragraph':raw_single,'explicit_reviewed_candidates':38,
      'unchanged_original_candidates':sum(not r['metadata']['author_edits_applied'] for r in candidates),
      'explicitly_edited_candidates':sum(r['metadata']['author_edits_applied'] for r in candidates),
      'edited_assistant_turns':sum(len(r['metadata']['edits']) for r in candidates),
      'quarantined_repeated_state_failure':2,'candidate_by_N':dict(Counter(r['actual_turns'] for r in candidates)),
      'global_holdout_entities_checked':640,'global_holdout_entity_hits':0,
      'training_ready':False,'deployment':False,'reviewer_scope':'Codex full-text content review; coordinator final course gate pending',
      'causality_limit':'changed system and new events, not a controlled causal comparison with pilot16',
      'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()},'script_sha256':sha(__file__)}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/stepwise-dialogue-course-v1/batch2-v1/content-review-v1'))
    build(p.parse_args().out)
