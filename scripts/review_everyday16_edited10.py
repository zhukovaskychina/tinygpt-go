"""Freeze non-author full-text editorial dialogue reviews, never model evaluation."""
import copy
import datetime
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path('data/stepwise-dialogue-course-v1/natural-everyday16-v1')
SOURCE = BASE / 'root-editorial-failed10-v1/dialogues.actual10.edited-candidate.jsonl'
OUT = BASE / 'root-editorial-failed10-independent-v1'
TAGS = ['【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】']
# These are manual judgments after full source/current dialogue and each edit were read.
NOTES = {
    3: ['只据当前想共玩未成提出可能失落，未写已约定；新建议可选。', '用户明确不生气而失落，回应这种感受；建议练花样不是用户已做。', '邀请以有空/愿活动为条件，无未给天气，未催。', '只给更短邀请，未说用户生气，无解释尾巴。'],
    6: ['借出前看备用是建议，不写已借；条件检查笔尖也未假执行。', '两支留一借一为安排，不提前写已交付。', '接受后排纠正；位置不方便仅可能和建议，未回称同桌。', '只给借笔话，留一支有本轮前来源，不替规定何时归还。'],
    7: ['此时尚未限制扩写，树叶说话/想象离开者明确是可选创作建议，非声称现场有人。', '合并两原句，不添没人来捡的新状态。', '本轮后保颜色和放置者未知，不变成建议强添具体颜色。', '仅叶落长椅与椅上无人，无风/材质/原因。'],
    9: ['十点半/五页是举例建议，无未来用户计划当已知。', '按新洗漱/十分钟安排，未设置提醒。', '此时未提出不延迟睡觉，等安静阅读为建议非已选。', '新不晚睡目标后可缩小阅读量，不称用户已读。', '故事书放松不是作业，随时停/无需赶进度；可更明确优先睡觉，但未断言已读或必延迟。', '只两句，洗漱后方便才读，晚则留明天，不编陪客人已选或已读完。'],
    10: ['一般安慰/建议，不写已经上台。', '不替确定紧张动机和他人想法；先短开头为本轮新建议，非引用未来用户消息。', '自然问画内容，是完成开头所需信息，尚不提前知夜空/船。', '用户给想象画后才写夜空小船，允许文学内容非现实航行。', '新开头不称小画家；问用户风格是自然可选互动。', '只实际一句开头，未追加指导/成功/观众评价。'],
    11: ['合并爱好是建议，不声称已经玩过。', '纸图或给积木涂色均可选；没把喜欢当唯一能力。', '尚未最新纠正时举例分工可接受，不写已完成；比赛式结语略偏合作风格但非硬错。', '本轮最新表弟想搭后改为共同搭，涂色待商量。', '双方自由安排，无固定角色或已搭好状态。', '当前共同搭/涂色自由，未退回表弟只会涂色。'],
    12: ['故事开放提问可拟人，没设唯一动机。', '新增干草/爪子属允许创作，仍在等第一滴；询问下一步非宣已雨。', '叶作伞是松鼠的话/小猫心想，尚无客观验证，下雨仍提问。', '用户此时只说未试，向下一滴推进是开放续写；不能以未来T5要求反扣本轮。', '用户新要求先不下雨，显式撤回前雨滴段，恢复未雨与未试，合法共同编故事修稿。', '三句，假装闻潮湿非实际雨证，蚂蚁等为可扩细节，最后等第一滴而未试叶伞。'],
    13: ['承认失落，休息/聊天可选，不假观众嘲笑。', '保自己想中而非别人笑，不把投进与投到筐里伪成两目标。', '已坐下不是已恢复，等状态回来是条件新建议。', '不保证进球，允许继续坐着休息，不写已休息好。', '按用户心平后请老师，看动作对象未偷换成助手或视频。', '只一句，心平→请老师，未改成助手带分析或保证进步。'],
    14: ['用户已说找到，适当表达温暖与建议，不写购买。', '书签自制的最新来源保留；有意义是自然情感推测不是另造赠物。', '当面句保自制/姐姐帮找，虽有解释但此时未仅最终两句。', '按平常语气给感谢，不写姐姐送礼。', '用户愿将来帮找才加愿望，未写已报答。', '两句均可对姐姐直接说：已陪找与未来愿帮，不添写法说明。'],
    15: ['只问照顾安排，不给未知品种通用浇透目标。', '猜昨日未浇不能确定，建议先确认，不称已经补救。', '昨日已浇明确标老师告诉，按其步骤再看，不把助手当现场目击者。', '明确还没摸/没再浇，观察为后续步骤。', '原猜想不是亲眼见，不写已去检查。', '猜/老师告知分开，当前未摸未再浇保留，未升级成已验证植物事实。'],
}


def sha(v):
    return hashlib.sha256(v if isinstance(v, bytes) else v.encode('utf-8')).hexdigest()


def canon(v):
    return sha(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def load(path, expected=None):
    if expected:
        assert sha(path.read_bytes()) == expected
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]


def main():
    rows = load(SOURCE, '352969c99f0368509c873ff26bf0a64f89b2c30d3f11fdaac701163d45b21052')
    original_input = BASE / 'actual-rolling-full-review-input-v1/all16.rolling-full-review.input.jsonl'
    inputs = load(original_input, 'e91491e6f538d77dfe66b8420f0020ab8185b25c8beb0064dd54c507310a5466')
    raw_path = Path('out/balanced-course-training-20261203/teacher-service-v5-omp1-control/natural-everyday16-rolling-completed-evidence-v1/actual/turns.raw.jsonl')
    raw = load(raw_path, '177b88cc88d6326af572dd8b61d353f67a68948146216c0b6d300df392d53c4d')
    prior = BASE / 'independent-rolling-review-v1/scene-reviews.actual16.jsonl'
    old_reviews = load(prior, 'aaed690be6a9c0b7a60be91ea427670647d18fd78ee07ceec8b48102084fa7dd')
    erratum = BASE / 'independent-rolling-review-erratum-v2/errata.actual1.jsonl'
    errata = load(erratum, 'ec7ac37b09e054928a317de76150f6088b5a157f7f51747230618a82ba7dcf78')
    assert len(rows) == len(NOTES) == 10
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    scene_reviews, turn_reviews = [], []
    edits = 0
    for line, row in enumerate(rows, 1):
        scene = row['scene_number']
        original = row['original_messages']
        current = row['messages']
        trajectory = row['source_trajectory']
        assert canon(trajectory) == row['source_trajectory_sha256']
        assert canon(original) == row['original_messages_canonical_sha256']
        assert canon(current) == row['messages_canonical_sha256']
        assert len(original) == len(current) == len(NOTES[scene]) * 2
        wrapper = next(x for x in inputs if x['trajectory_id'] == row['id'])
        assert wrapper['source_trajectory'] == trajectory
        assert wrapper['actual_candidate']['messages'] == original
        assert [x['content'] for x in original if x['role'] == 'user'] == trajectory['users']
        assert [x for x in original if x['role'] == 'user'] == [x for x in current if x['role'] == 'user']
        assert all(x['role'] == ('user' if i % 2 == 0 else 'assistant') for i, x in enumerate(current))
        replay = copy.deepcopy(original)
        for edit in row['assistant_edits']:
            mi = edit['message_index']
            assert mi == edit['assistant_turn'] * 2 - 1
            assert replay[mi]['role'] == 'assistant' and replay[mi]['content'] == edit['before']
            assert sha(edit['before']) == edit['before_sha256'] and sha(edit['after']) == edit['after_sha256']
            replay[mi]['content'] = edit['after']
        assert replay == current
        assert row['full_message_diff'] == ''.join(difflib.unified_diff(json.dumps(original, ensure_ascii=False, indent=2).splitlines(keepends=True), json.dumps(current, ensure_ascii=False, indent=2).splitlines(keepends=True), fromfile='unchanged-teacher-rolling', tofile='root-editorial-dialogue'))
        changed = [i // 2 + 1 for i in range(1, len(current), 2) if current[i] != original[i]]
        assert changed == row['changed_assistant_turns'] == [x['assistant_turn'] for x in row['assistant_edits']]
        edits += len(changed)
        assert row['final_edited_history_not_regenerated_by_teacher'] is True
        original_review = next(x for x in old_reviews if x['trajectory_id'] == row['id'])
        current_failed_turns = original_review['failed_substantive_turns'] + ([5] if scene == 13 else [])
        for turn, note in enumerate(NOTES[scene], 1):
            mi = turn * 2 - 1
            actual = next(x for x in raw if x['trajectory_id'] == row['id'] and x['turn'] == turn)
            old_context = [{'role': 'system', 'content': trajectory['system']}] + original[:mi]
            edited_context = [{'role': 'system', 'content': trajectory['system']}] + current[:mi]
            assert actual['input_messages'] == old_context
            assert actual['input_sha256'] == canon(old_context)
            assert actual['raw_text'] == original[mi]['content']
            assert actual['finish_reason'] == 'eos' and actual['observed_stop_token_id'] in actual['effective_eos_token_ids']
            assert not any(tag in m['content'] for tag in TAGS for m in edited_context + [current[mi]])
            turn_reviews.append({'scene_number': scene, 'trajectory_id': row['id'], 'turn': turn,
                                 'source_candidate_line': line, 'source_candidate_row_sha256': canon(row),
                                 'current_user': current[mi - 1]['content'], 'original_reply': original[mi]['content'],
                                 'current_reply': current[mi]['content'], 'reply_changed': turn in changed,
                                 'current_reply_sha256': sha(current[mi]['content']), 'review_note': note,
                                 'manual_current_content_and_latest_state_and_request_boundary_accepted': True,
                                 'future_user_information_not_used_as_current_known_fact': True,
                                 'original_actual_context_sha256': actual['input_sha256'],
                                 'current_editorial_context_sha256': canon(edited_context),
                                 'current_editorial_context_was_not_submitted_to_teacher': True,
                                 'original_observed_eos': True, 'edited_decoder_stop_pass': None,
                                 'training_ready': False, 'deployment': False})
        scene_reviews.append({'scene_number': scene, 'trajectory_id': row['id'], 'reviewed_at': now,
                              'reviewer': 'comprehensive_trainer AI, non-author; full original/current54 turns read, not expert/blind/student evaluation',
                              'source_candidate_file': str(SOURCE), 'source_candidate_file_sha256': sha(SOURCE.read_bytes()),
                              'source_candidate_line': line, 'source_candidate_canonical_row_sha256': canon(row),
                              'full_original_and_edited_source_candidate': row, 'all_user_turns_unchanged': True,
                              'all_edit_turn_hashes_and_full_message_diff_replayed': True,
                              'all_original_real_prompt_chains_verified': True,
                              'new_edited_history_not_real_rolling': True, 'current_editorial_whole_scene_content_accepted': True,
                              'current_editorial_latest_state_and_role_and_request_boundary_accepted': True,
                              'independent_current_source_v2_failed_substantive_turns': sorted(current_failed_turns),
                              'v2_erratum_file': str(erratum), 'v2_erratum_file_sha256': sha(erratum.read_bytes()),
                              'v2_erratum_applies_to_original_13T5_only_not_raw_rewrite': scene == 13,
                              'turn_notes': NOTES[scene], 'original_observed_eos_turns': len(NOTES[scene]),
                              'edited_history_decoder_stop_and_Go_codec_pass': None,
                              'final_split_global_dedup_and_exposure_pass': None,
                              'new_scene_count': 0, 'training_ready': False, 'deployment': False})
    assert edits == 26 and len(turn_reviews) == 54
    OUT.mkdir(exist_ok=False)
    for name, content in [('scene-reviews.actual10.edited.jsonl', scene_reviews), ('turn-reviews.actual54.edited.jsonl', turn_reviews)]:
        (OUT / name).write_text(''.join(json.dumps(x, ensure_ascii=False, sort_keys=True) + '\n' for x in content), encoding='utf-8')
    summary = {'finished_at': now, 'actual_original_and_current_dialogues_read': 10,
               'actual_original_and_current_turn_pairs_read': 54, 'reply_edits_replayed': 26,
               'current_editorial_content_request_and_state_scene_accept': 10,
               'current_editorial_content_request_and_state_turn_accept': 54,
               'original_actual_teacher_eos_observed': 54, 'edited_decoder_stop_pass': None,
               'this_is_editorial_quality_review_not_new_rolling_or_student_success': True,
               'original_v2_80_turn_metrics_unchanged_by_editorial_acceptance': True,
               'original_v2_substantive_correct_turns': 68, 'original_v2_strict_correct_turns': 66,
               'source_original_failure_count_not_equal26_edits': True, 'new_scene_count': 0,
               'training_ready': False, 'deployment': False,
               'files': {p.name: sha(p.read_bytes()) for p in OUT.iterdir()}}
    (OUT / 'summary.actual10.edited.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
