"""Reproduce Codex's full-text pilot audit and explicit limited training edits.

This is an authored semantic decision record, not an automatic semantics oracle.
It binds every decision to immutable source and actual teacher records.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path

from curate_stepwise_dialogue_course import digest, dumps, read, sha, validate_episode

SOURCE=Path('data/stepwise-dialogue-course-v1/pilot-v1/user-trajectories.jsonl')
RAW=Path('out/balanced-course-training-20261203/stepwise-dialogue-pilot-v1/turns.raw.jsonl')
CANDIDATE=RAW.with_name('dialogues.candidate.jsonl')
SOURCE_SHA='3a0f58ba101cd8508ecdcd8cb5b2d56899e3837321a32ad99a14a5673aa79168'
RAW_SHA='2fe68eb95f836b800aaa0f16dcfd3061c8deb3665fa3fb7684c8ef901506d044'

# Exact excerpts are evidence from the actual assistant. Full output is also kept.
ISSUES={
 1:[(2,'先避开需要使用胶水的部分。例如：','structure/meaning_ambiguity','后面列的是剪纸/折纸/绘画，却挂在先避开的例如之后；不能仅首句对就全答通过。')],
 5:[(1,'2023年X月X日','unsupported_specific_year','用户没有提供年份，后续两答重复这个无据年份。')],
 6:[(1,'听起来你们相处得很愉快呢','subjective_style','带明确听起来的社交推测，不作为虚构具体事件/身份错误；为精简课程可删。')],
 7:[(1,'用蓝色纸剪出一些形状','resource_constraint','用户仅有纸和笔；直接剪纸建议隐含未提供剪刀，局部删去。')],
 8:[(3,'根据你之前说的，你负责擦桌子，小宁负责扫地','format_only','内容与原分工正确；多段与重复请求需显式单段精简，不冒称原格式已符合。')],
 10:[(4,'周六上午十点','latest_state_reversion','此前用户已改周日上午十点；最终回退旧星期，须保留原失败。')],
 11:[(1,'它们是深绿色的，边缘有些许黄色斑点','unsupported_observation','用户未提供颜色/斑点；后续重复且扩增颜色。'),
     (1,'具体是怎么掉下来的，我就不太记得了','unknown_changed_to_forgotten','未见掉落改成不记得，来源状态被扭曲。'),
     (3,'一片完全变黄的，看起来很干燥','unsupported_observation','用户要求只写亲眼所见后仍引入未见细节。')],
 13:[(3,'这样大家都有时间参加','unwarranted_availability_guarantee','只知有人周五没空、已改周六，未给所有人均有空；删去局部保证。')],
 15:[(1,'从教室里跑出来','unsupported_origin','用户没说从教室出来。'),
     (3,'可能是下课铃响了，所以他们去操场活动','unsupported_cause','用户明确不知道原因；把先去后铃改成可能因铃去活动，且自行指定下课铃。'),
     (6,'随后听到了下课铃声','unsupported_bell_type_and_instruction','没有确认下课铃，最后要求两句仍交一条观察句加套话。')],
 16:[(1,'已经借了一个星期了','unsupported_duration','用户没说借了一星期，后两轮沿用。'),
     (5,'今天有一页出现了破口','discovery_vs_onset','只确认今天发现，不确认今天出现；不把未知损坏时间改为已知。')],
}

# Only narrow, verifiable edits. Rows 11/15/16 need pervasive rewriting and are
# quarantined rather than silently replacing the whole teacher conversation.
REPLACEMENTS={
 1:{2:'你可以先避开需要胶水粘贴的部分，先做不需要胶水的准备，等有胶水后再继续粘贴。'},
 5:{1:'可以先在日历上写“周五归还借来的书”，再核对借书单，确认自己有没有记错。',
    2:'那就把提醒改成“周四归还借来的书”，按你刚确认的借书单来记。',
    3:'应该提醒自己周四还书，这是你核对借书单后确认的日期。'},
 6:{1:'知道了，你叫小明，你家的小狗叫豆豆。'},
 7:{1:'可以直接在蓝色纸上用黑色笔写一句给老师的祝福，再画个简单图案，不用另买材料。',
    2:'就用黑色笔在蓝色纸上写“老师，您辛苦了”，旁边画一朵小花就可以。',
    3:'你已经有蓝色纸和一支黑色笔。'},
 8:{3:'记得，你原来负责擦桌子，小宁负责扫地。'},
 10:{1:'可以写：“小雨，周六下午三点，我们在学校图书角一起看书吧！”',
     2:'可以改成：“小雨，周六下午三点，我们在学校阅览室一起看书吧！”',
     3:'那就写：“小雨，周日上午十点，我们在学校阅览室一起看书吧！”',
     4:'小雨，周日上午十点，我们在学校阅览室一起看书吧！'},
 13:{1:'可以写：“大家好，周五下午两点，我们在三年级教室交流读书故事吧！”',
     2:'可以改成：“大家好，周五下午两点，我们在学校阅览室交流读书故事吧！”',
     3:'那就改成：“大家好，周六上午九点，我们在学校阅览室交流读书故事吧！”',
     4:'好的，内容仍是交流读书故事，时间是周六上午九点，地点是学校阅览室。',
     5:'周六上午九点，我们在学校阅览室交流读书故事吧！',
     6:'周六上午九点，我们在学校阅览室交流读书故事吧！'},
}
RAW_CONTENT_OK={2,3,4,6,8}
QUARANTINE={11,15,16}
BLOCKED={9,12,14}


def verify_actual_inputs(source, records):
    wire=[{'role':'system','content':source['system']}]
    failed=False
    for turn,(_,r) in enumerate(records,1):
        if failed:raise ValueError('raw history continued after blocked output')
        assert r['turn']==turn and r['trajectory_id']==source['id'] and r['trajectory_sha256']==digest(source)
        wire.append({'role':'user','content':source['users'][turn-1]})
        assert r['input_messages']==wire and r['input_sha256']==digest(wire)
        failed=r['finish_reason']!='eos' or not r['raw_text'].strip()
        wire.append({'role':'assistant','content':r['raw_text']})
    return wire,failed


def build(out):
    assert sha(SOURCE)==SOURCE_SHA and sha(RAW)==RAW_SHA, 'audit is bound to this real pilot only'
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    records=defaultdict(list)
    for line,r in read(RAW):records[r['trajectory_id']].append((line,r))
    worker_candidates={r['id']:r for _,r in read(CANDIDATE)}
    ledger=[];reviewed=[];diffs=[];regression=[]
    for index,(_,source) in enumerate(read(SOURCE),1):
        rr=sorted(records[source['id']],key=lambda x:x[1]['turn'])
        wire,blocked=verify_actual_inputs(source,rr)
        assert worker_candidates[source['id']]['messages']==wire[1:]
        issues=[]
        for turn,quote,kind,reason in ISSUES.get(index,[]):
            assert quote in wire[2*turn]['content'], 'audit excerpt must be exact actual output'
            issues.append({'assistant_turn':turn,'quote':quote,'kind':kind,'reason':reason})
        record={'trajectory_id':source['id'],'source_trajectory_sha256':digest(source),
          'raw_turns':[{'line':line,'sha256':digest(r),'finish_reason':r['finish_reason']} for line,r in rr],
          'actual_messages':wire,'actual_attempted_turns':len(rr),'expected_turns':len(source['users']),
          'reviewer':'Codex independent full-text audit; not human/expert certification',
          'review_axes':['support','latest_correction','unknown_information','user/assistant_roles','unexecuted_actions','reply_boundary'],
          'issues':issues,'deployment':False}
        if index in BLOCKED:
            assert blocked
            record.update(original_status='BLOCKED_LENGTH',reason='实际finish_reason=length；不把截断输出当完整或继续喂后续历史。',training_ready=False)
        else:
            assert not blocked
            candidate=validate_episode(source,rr)
            record['original_status']='CONTENT_ACCEPTABLE_WITH_STYLE_FLAG' if index==6 else 'CONTENT_ACCEPTABLE' if index in RAW_CONTENT_OK else 'REQUIRES_EXPLICIT_EDIT_OR_QUARANTINE'
            if index in QUARANTINE:
                record.update(disposition='QUARANTINE_PERVASIVE_UNSUPPORTED_CONTENT',training_ready=False)
            else:
                messages=[dict(m) for m in candidate['messages']]
                this_diffs=[]
                for turn,new in REPLACEMENTS.get(index,{}).items():
                    old=messages[2*turn-1]['content']
                    assert old!=new and '\n' not in new and '\r' not in new
                    messages[2*turn-1]['content']=new
                    this_diffs.append({'assistant_turn':turn,'before':old,'after':new,
                      'reason':'explicit local support/format/style edit; original actual teacher history retained independently'})
                assert all('\r' not in m['content'] and '\n' not in m['content'] for m in messages)
                assert [m['content'] for m in messages if m['role']=='user']==source['users']
                assert sum(len(m['content']) for m in messages)<=2048
                candidate.update(id='stepwise-reviewed-'+digest(messages),messages=messages,training_ready=False,
                    review_status='CODEX_FULL_DIALOGUE_REVIEWED_COORDINATOR_GATE_PENDING')
                candidate['metadata'].update(semantic_constraints_status='FULL_DIALOGUE_REVIEWED_WITH_SOURCE_EVIDENCE',
                  author_edits_applied=bool(this_diffs),edited_history_is_not_actual_teacher_rolling=bool(this_diffs),
                  true_rolling_teacher_history=not bool(this_diffs),source_teacher_wire_true_rolling_history=True,
                  teacher_wire_messages_are_original_evidence_only=True,
                  subsequent_semantics_rechecked='All subsequent user/assistant turns reread after explicit edits; no user refers to unprovided assistant facts',
                  edits=this_diffs,source_raw_file_sha256=RAW_SHA,
                  original_content_status=record['original_status'],subjective_style_is_not_hallucination=index==6,
                  evaluation_scope='opened XiaoMing/DouDou regression; not independent generalization' if index==6 else 'opened generation pilot; not blind evaluation')
                # Per-turn assistant targets are explicit training gold. The original
                # real rolling input/output remains unmodified in teacher_wire_messages.
                record.update(disposition='REVIEWED_EDITED_CANDIDATE' if this_diffs else 'REVIEWED_ORIGINAL_SINGLE_PARAGRAPH_CANDIDATE',
                  candidate_id=candidate['id'],edited_turns=len(this_diffs),training_ready=False,
                  continuity_review='All user facts remain unchanged; subsequent references checked against edited history')
                reviewed.append(candidate)
                diffs.append({'trajectory_id':source['id'],'source_raw_file_sha256':RAW_SHA,'diffs':this_diffs})
        ledger.append(record)
        if index==6:
            regression.append({'trajectory_id':source['id'],'scope':'opened development regression only',
              'actual_input_and_output':wire,'dog_answer_correct':wire[4]['content']=='你的小狗叫豆豆。',
              'user_answer_correct':wire[6]['content']=='你叫小明。','no_gold_history_injection':True,
              'initial_social_inference':'subjective_style, not concrete-fact fabrication',
              'source_trajectory_sha256':digest(source),'raw_file_sha256':RAW_SHA})
    assert len(ledger)==16 and len(reviewed)==10
    for filename,rows in [('full-dialogue-independent-review.jsonl',ledger),('semantic-reviewed.candidates.jsonl',reviewed),
                           ('explicit-edits.jsonl',diffs),('xiaoming-doudou.actual-development.jsonl',regression)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for row in rows:f.write(dumps(row)+'\n')
    manifest={'source_sha256':SOURCE_SHA,'raw_sha256':RAW_SHA,'worker_candidate_sha256':sha(CANDIDATE),
      'trajectories':16,'actual_assistant_calls':52,'requested_assistant_calls':60,
      'complete_structure':13,'blocked_length':3,'raw_whole_dialogue_content_acceptable':5,
      'raw_content_acceptable_includes_social_style_flag':1,'raw_content_acceptable_single_paragraph':4,
      'pervasive_unsupported_quarantine':3,'explicit_reviewed_candidates':10,
      'unchanged_original_single_paragraph_candidates':3,'explicitly_edited_candidates':7,
      'candidate_by_N':dict(Counter(r['actual_turns'] for r in reviewed)),
      'original_status_counts':dict(Counter(r['original_status'] for r in ledger)),
      'semantic_review_source':'authored Codex full-text audit, not teacher annotation or automatic exact match',
      'training_ready':False,'deployment':False,'observed_student_ability':'not evaluated; teacher data generation only',
      'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()},'script_sha256':sha(__file__)}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/stepwise-dialogue-course-v1/pilot-v1/content-review-v2'))
    build(p.parse_args().out)
