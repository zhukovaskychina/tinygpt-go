"""Explicit finite local versions, never self-approved by their editor."""
import difflib
from datetime import datetime
from pathlib import Path
from review_writing_v13_11511200 import INPUT, EXPECTED, OUT, rows, sha, tsha, dig, canon, write
from edit_writing_v13_10511100_candidates import replace_one, full_diff

EDITS = {
1151: [('当笔杆离开纸面，那一点浓黑的墨迹便清晰地留在了木头的凹处。','毛笔横放稳了，我看见木头的凹处留着一点浓黑的墨迹。')],
1155: [('用只有前排能听到的音量提示','轻声提示'), ('“他在心里呢。”我指了指窗外。','“他在心里给大家加油呢。”我指了指窗边的林浩。')],
1156: [('承载了一下午的活力与清凉','承载了这次活动的活力与清凉')],
1162: [('下次我多放点盐罐子，你们自己调。','下次我先少放点盐，你们再按自己的口味调。'), ('‘多走两公里也值’……"','‘多走两公里也值’……”')],
1166: [('七月流火','盛夏时节')],
1169: [('三碟小菜：自家种的黄瓜、刚炸好的油条，还有一碗清汤面。','三样早点：自家种的黄瓜、刚炸好的油条，还有一碗清汤面。'), ('两个还热乎的油条','两根还热乎的油条')],
1173: [('这位置平时总被爸爸占着，离舅舅隔着两个大人。','我原来的位置离舅舅隔着两个大人，今天总算能挨着他坐了。'), ('大家的位置虽然没变，但眼神里的距离好像缩短了。','家里的人还是这些人，眼神里的距离却好像缩短了。')],
1174: [('“要不……"','“要不……”')],
1175: [('那你呢？你画的是谁？','那这个提袋子的小人呢？你觉得他是谁？'), ('我们把剩下的苹果装进袋子，决定明天早上带给王奶奶，让她尝尝我们新烤的饼干。','我们把剩下的苹果装进袋子收好，决定明天早上带着新烤的饼干去看王奶奶，让她也尝尝。')],
1177: [('我把手指轻轻按在桌沿','我把手指轻轻按在小屋的纸板边缘')],
1179: [('我点点头，拿起桌上的遥控器，那是我和表哥刚拼好的赛车模型。','我点点头，拿起桌上的遥控器，讲起我和表哥玩赛车模型的事。那是我们刚拼好的车。')],
1180: [('终于，一个小小的身影出现在视野里。','终于，那小小的身影越来越近。'), ('“呼……"','“呼……”')],
1183: [('他拿起画笔，蘸了蘸深蓝色的颜料，在画布上轻轻涂抹。','他拿来另一张画纸，蘸着深蓝色的颜料画好雨云，再把这张纸盖到原来的蓝天前。'), ('他深吸一口气，用橡皮擦小心翼翼地抹去那些雨云，原本湛蓝的天空又回来了。','他深吸一口气，小心翼翼地取下那张雨云图，原本湛蓝的天空又露了出来。')],
1186: [('如果马上接上结尾，那种余味就没了。','如果马上补一句‘故事讲完了’，那种余味就没了。')],
1192: [('我知道明天她一定会讲得很好','我相信到分享那天，她会讲得很好')],
1193: [('没有催促小马上色或续写','没有催促小满上色或续写')],
1195: [('读完这个故事，我心里像揣了只小兔子，既踏实又有点痒痒的。故事里那个小男孩做得特别棒，他亲手折好道谢的信，跑去找邮递员叔叔，还特意叮嘱要送到那位帮助过他的老爷爷手里。这些动作我都看得清清楚楚，信确实已经交出去了，这是故事里确定的事实。','读完这个故事梗概，我心里像揣了只小兔子，既踏实又有点痒痒的。我能确定的，是孩子已经把道谢信交到邮递员手上，回去仍惦记收信人会怎样读。至于信怎么折好、收信人有多大年纪，梗概没有细说，我还不能把这些想象当成事实。'),
       ('可是，故事在信离开小男孩的手之后，就停住了。它没有告诉我们老爷爷收到信时的表情，也没有写他会不会回信。','不过，梗概没有告诉我们收信人收到信时的表情，也没有写后来的回信。'),
       ('这让我忍不住开始猜想：老爷爷看到','这让我忍不住开始猜想：收信人看到'),
       ('比如老爷爷回了信，或者没回信','比如收信人回了信，或者没有回信'),
       ('我才更在意那个小男孩寄信时专注的眼神','我才更愿意想象孩子交出信时的样子'),
       ('如果我是那个老爷爷','如果我是那位收信人')],
1196: [('坚持把最想问的那个问题听完','把最想知道的那一点听完'), ('我最终选择了听完奶奶讲完那半句话才跑出去。','我最终选择了听奶奶把那半句话讲完才跑出去。'), ('孩子既尊重了故事的完整性，又守住了对朋友的承诺','孩子先和朋友约好稍后再去，再把最想知道的一点听完，没有仓促打断倾听，也没有不作说明就让朋友等')],
1199: [('给两只空碗取个题目\n\n',''), ('故事里最打动我的，是邻居并没有因为收到了点心就把它吃掉，也没有随手扔了碗。','梗概里最打动我的，是邻居没有把收到点心当成来往的结束。'), ('当邻居吃完离开后，孩子没有急着把碗藏起来，也没有把它们堆在角落，而是认真地洗净，然后一只只排好。','孩子吃完邻居送回的小饼后，把两只碗洗净，一只只排好。'), ('这个故事节奏很慢，没有激烈的冲突，只有送、吃、还、洗、排这些平淡的日常。','读着梗概中送出、还来、吃完、洗净、排好的这些日常动作，我想象故事的节奏是舒缓的。')],
}


def main():
    assert sha(INPUT) == EXPECTED
    original_rows = {r['sequence']: r for r in rows(INPUT)}
    receipt_path = OUT / 'reviews.actual50.joint.jsonl'
    reviews = {r['sequence']: r for r in rows(receipt_path)}
    assert set(EDITS) == {seq for seq, r in reviews.items() if r['decision'] == 'minor'}
    dest = OUT / 'local-editor19-v1'; assert not dest.exists()
    output = []
    for seq, changes in sorted(EDITS.items()):
        original = original_rows[seq]; meta = original['job']['metadata']; old = original['body_raw']; current = old; operations = []
        for before, after in changes:
            current, op = replace_one(current, before, after)
            operations.append(dict(field='body_raw', reason=reviews[seq]['body_review']['observation'], **op))
        backward = current
        for op in reversed(operations):
            assert tsha(backward) == op['after_sha256']
            a = op['start_in_previous_text']; after = op['after']; assert backward[a:a + len(after)] == after
            backward = backward[:a] + op['before'] + backward[a + len(after):]
            assert tsha(backward) == op['before_sha256']
        assert backward == old
        derived = ''.join(current.splitlines())
        row = dict(sequence=seq, parent_document_id=original['parent_document_id'], source_grade=meta['grade'], source_genre=meta['genre'],
                    source_scope=meta['artifact_scope'], source_title=meta['title'], actual_genre=reviews[seq]['actual_genre'],
                    full_original_input=original, source_input_sha256=EXPECTED, source_input_row_sha256=dig(original),
                    source_review_file=str(receipt_path), source_review_file_sha256=sha(receipt_path), source_review_row_sha256=dig(reviews[seq]),
                    body_before_raw=old, source_body_raw_sha256=tsha(old), body_after_raw=current, body_after_raw_sha256=tsha(current),
                    question=original['question'], question_sha256=original['question_sha256'], question_unchanged=True,
                    derived_single_paragraph_body=derived, derived_single_paragraph_sha256=tsha(derived),
                    proposed_messages=[dict(role='user', content=original['question']), dict(role='assistant', content=derived)],
                    editing_operations=operations, complete_character_diff=full_diff(old, current),
                    full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True), current.splitlines(True), fromfile='teacher-original', tofile='local-editor19-v1')),
                    original_teacher_history_unmodified=True, source_EOS_not_edited_candidate_generation=original['raw'],
                    edit_kind='explicit synthetic local source-evidence/temporal clarification' if seq in (1195,1196,1199) else 'explicit synthetic local wording/continuity/format clarification',
                    editor='Codex /root/legacy_review AI', independent_editor_approval=None,
                    independent_full_body_and_question_review_required=True, body_review_pass=False, query_review_pass=False,
                    student_codec_verified=False, new_parent_count=0, training_ready=False, deployment=False)
        if seq == 1166:
            row['external_reference'] = dict(url='https://dict.revised.moe.edu.tw/dictView.jsp?ID=63374&la=0&powerMode=0',
                                             title='教育部重編國語辭典修訂本：流火', actually_opened_and_read=True,
                                             support='流火指心星西沉，后借农历七月；以盛夏直述避开把词直接解为酷热的歧义，不断言该时节不可能仍热。')
        output.append(row)
    assert len(output) == 19
    dest.mkdir()
    p = dest / 'pairs.actual19.candidate.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in output: stream.write(canon(row) + '\n')
    write(dest / 'manifest.json', dict(finished_at=datetime.now().astimezone().isoformat(), input_sha256=EXPECTED,
                                      original_review_sha256=sha(receipt_path), candidate_sha256=sha(p), rows=19,
                                      questions_changed=0, source_grade_scope_parent_preserved=True,
                                      full_operations_forward_reverse_and_diff_exact=True, independent_non_editor_review_pending=True,
                                      new_parents=0, teacher_calls=0, training_ready=False, deployment=False))
    print(canon(dict(path=str(p), rows=19, sha256=sha(p))))


if __name__ == '__main__': main()
