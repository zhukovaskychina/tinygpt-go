"""Explicit local alternatives, all pending non-editor full-text review."""
import difflib
from datetime import datetime
from pathlib import Path
from review_writing_v13_10511100 import INPUT, EXPECTED, OUT, rows, sha, tsha, dig, canon, write

EDITS = {
1051: [('车轮刚碾过最后一道铁轨的震动', '车轮传来一阵震动')],
1053: [('撞向玻璃内壁', '撞向铜铃内壁')],
1054: [],
1055: [('它最特别的是那两只金属柄，平时紧紧扣在一起，一旦我手指一按，它们便“咔哒”一声弹开，露出宽宽的夹口。', '它最特别的是那两只可以翻起的金属柄。我把它们翻起，用手指捏近，夹口就张开了。'),
       ('再用力合上', '再松开金属柄'), ('结果它却毫发无损，反而更结实了', '结果它仍能牢牢夹住纸张，只是表面多了几道划痕'), ('折射出一道道细碎的金光', '映出一道道细碎的金光')],
1061: [('其实我知道没人真能看见，但我还是对着空气比划着，等着那个熟悉的夸奖声。', '虽然只是表演，我还是对着空气比划着，等着记忆里那个熟悉的夸奖声。')],
1063: [('接上了气', '接上了话')],
1064: [('字迹因为太用力而有些洇开', '字迹因为太用力而显得格外浓重'), ('那下次见面，我再给你讲讲那只流浪猫吧', '那下次见面，我再给你讲讲学校里的趣事吧')],
1074: [('这是我在搬走那天，用蜡笔在石路上画的。', '这是我用蜡笔在石路上画的。')],
1076: [('把镜头对准了后面的人群', '把目光转向后面的人群')],
1077: [('按照之前的口头约定，这本画册是要分给大家留作纪念的，可刚才整理时，老师只说了“资料暂存”，我竟忘了确认最终去向。', '我原以为这本画册会分给大家留作纪念，刚才整理时才听老师说明，按约它要留在活动室里。我竟把最初的安排忘了。'),
       ('如果把它分掉，这一页就永远留在这里了。', '画册留在这里，我就不能随时翻看这一页了。'),
       ('我小心翼翼地撕下那张复印件', '我小心翼翼地收好那张临摹稿'), ('我把复印件摊在餐桌上', '我把临摹稿摊在餐桌上')],
1080: [('那是上周不小心弄丢了一块，同桌默默递给我的。', '上周我不小心弄丢了自己的橡皮，同桌便默默把它递给了我。'), ('当时我没说什么，只是轻轻说了声谢谢。', '当时我没多说什么，只是轻轻说了声谢谢。')],
1082: [('墨迹还没干透', '纸上还留着刚写下的字迹'), ('在作文本上并排坐着', '在课桌前并排坐着')],
1083: [('那片刚刚退去的浅滩', '那片潮水刚刚退去的浅滩')],
1085: [('今天，门铃响了，节奏很特别。', '今天，门铃响过，一阵陌生的脚步声传到我身边，节奏很特别。')],
1086: [('我指着黑板角落的草稿纸喊道', '我指着桌角的草稿纸喊道'), ('这张歪歪扭扭围成的圆圈', '这个歪歪扭扭围成的圆圈')],
1092: [('里面躺着两副叠在一起的卡片', '里面躺着一副叠得整整齐齐的卡片'), ('那个印着绿叶图案的纸套', '那个半透明的塑料纸套')],
1093: [('当时我觉得自己唱得特别棒', '当时我觉得自己读得特别棒'), ('我跟着哼', '我跟着读')],
1094: [('《两次把门推开》\n\n', ''), ('他推开门的那一刻，心里装的只有那个空荡荡的座位，对周围的人和事都避开了目光。', '我猜，他推开门的那一刻，或许更在意找到空位，暂时没有顾上周围的人和事。'),
       ('不再急着躲进角落，而是愿意先和身边的人建立连接。', '在我看来，他似乎更愿意先和身边的人建立连接。'),
       ('向人问好，意味着他不再害怕被注视，甚至开始期待被看见。', '向人问好，让我猜想他也许比初来时放松了；至于是否还怕被注视，梗概并没有说明。')],
1095: [('故事里的小熊做纸冠时，因为急着陪朋友玩，把做好的帽子先收了起来，等到傍晚才回来修改。', '故事里的小熊把做歪的纸冠和材料先收好，去陪朋友玩，等到傍晚才回来修改。'),
       ('最让我触动的是，小熊在修补歪掉的纸冠时，特意保留了原来折叠留下的痕迹。', '最让我触动的是，小熊改过一处后，纸冠上仍留着原来的折痕。'),
       ('后来我发现，只要把车把往左微微转一点就能平衡。', '后来我想，再试的时候可以小幅调整车把方向，慢慢寻找平衡。')],
1096: [('故事里写他正急着赶路，心里盘算着怎么在朋友家玩得尽兴，可脚步刚跨过半路，脑海里却蹦出一个念头：刚才路过看门人时，好像忘了说声谢谢。', '梗概说孩子赶着参加聚会，半路想起忘向看门人道谢。我想象他一面惦记着朋友家，一面忽然记起那声没说出口的谢谢。'),
       ('之所以这么取，是因为孩子的行动里没有犹豫。他没有找借口说“下次再说”，也没有因为怕迟到而假装没看见，而是直接调转方向。', '之所以这么取，是因为孩子没有只顾着赶路，而是返回道谢后再出发。这样的选择让我感到，他很珍惜那声谢谢；至于当时犹豫了多久，梗概并没有交代。')],
1097: [('读完这个故事，我的目光一直停留在窗台那半张画上。故事里明确写着，那是“我”小时候在旧教室里画的，画着一座红屋顶的小屋，线条歪歪扭扭却充满稚气。这是铁一般的事实，因为文中提到了当时阳光的角度和同桌借给我的彩笔，这些细节让画面变得真实可信。', '读完这个故事梗概，我的目光一直停留在窗台那半张画上。能确定的线索是：孩子回到旧教室，看见窗台的半张画上留着自己画过的小屋。梗概没有提供屋顶颜色、作画时间或同桌等细节，这些不能当作已知事实。'),
       ('故事里没有直接说它被撕掉、弄丢还是被谁带走，只是淡淡地提了一句“另一半去了哪里没有交代”。', '梗概没有说明另一半是被撕掉、弄丢，还是被谁带走的。')],
1098: [('当朋友收到原画时，他会不会觉得少了点什么？', '当我只留下照片时，会不会觉得少了点什么？')],
}


def replace_one(text, before, after):
    assert text.count(before) == 1, before
    start = text.index(before)
    changed = text[:start] + after + text[start + len(before):]
    return changed, dict(before=before, after=after, start_in_previous_text=start,
                         end_in_previous_text=start + len(before), before_sha256=tsha(text), after_sha256=tsha(changed))


def full_diff(before, after):
    return [dict(tag=tag, before_start=a, before_end=z, after_start=j, after_end=k, before=before[a:z], after=after[j:k])
            for tag, a, z, j, k in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if tag != 'equal']


def main():
    assert sha(INPUT) == EXPECTED
    source = {r['sequence']: r for r in rows(INPUT)}
    receipt_path = OUT / 'reviews.actual50.joint.jsonl'
    reviews = {r['sequence']: r for r in rows(receipt_path)}
    assert set(EDITS) == {s for s, r in reviews.items() if r['decision'] == 'minor'}
    dest = OUT / 'local-editor22-v1'
    assert not dest.exists()
    output = []
    for seq, changes in sorted(EDITS.items()):
        original = source[seq]; m = original['job']['metadata']
        old = original['body_raw']; body = old; operations = []
        for before, after in changes:
            body, operation = replace_one(body, before, after)
            operations.append(dict(field='body_raw', reason=reviews[seq]['body_review']['observation'], **operation))
        question = original['question']; qops = []
        if seq == 1054:
            question, operation = replace_one(question, '《架上的装饰小葫芦》', '《书桌上的装饰小葫芦》')
            qops.append(dict(field='question', reason='当前正文实际物品在书桌软布上；只校清题名，不声称从未上过架。', **operation))
        # Reverse every actual operation before producing an output artifact.
        backward = body
        for op in reversed(operations):
            assert tsha(backward) == op['after_sha256']
            a = op['start_in_previous_text']; after = op['after']
            assert backward[a:a + len(after)] == after
            backward = backward[:a] + op['before'] + backward[a + len(after):]
            assert tsha(backward) == op['before_sha256']
        assert backward == old
        backward_q = question
        for op in reversed(qops):
            a = op['start_in_previous_text']
            assert backward_q[a:a + len(op['after'])] == op['after']
            backward_q = backward_q[:a] + op['before'] + backward_q[a + len(op['after']):]
        assert backward_q == original['question']
        derived = ''.join(body.splitlines())
        output.append(dict(sequence=seq, parent_document_id=original['parent_document_id'], source_grade=m['grade'],
                           source_genre=m['genre'], source_scope=m['artifact_scope'], source_title=m['title'],
                           actual_genre=reviews[seq]['actual_genre'], actual_scope=reviews[seq]['actual_scope'],
                           full_original_input=original, source_input_sha256=EXPECTED, source_input_row_sha256=dig(original),
                           source_review_file=str(receipt_path), source_review_file_sha256=sha(receipt_path), source_review_row_sha256=dig(reviews[seq]),
                           body_before_raw=old, source_body_raw_sha256=tsha(old), body_after_raw=body, body_after_raw_sha256=tsha(body),
                           question_before=original['question'], question=question, question_sha256=tsha(question), question_unchanged=not qops,
                           question_title_change=None if not qops else dict(before=m['title'], after='书桌上的装饰小葫芦', original_card_unchanged=True),
                           derived_single_paragraph_body=derived, derived_single_paragraph_sha256=tsha(derived),
                           proposed_messages=[dict(role='user', content=question), dict(role='assistant', content=derived)],
                           editing_operations=operations, question_editing_operations=qops,
                           complete_character_diff=full_diff(old, body), complete_question_diff=full_diff(original['question'], question),
                           full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True), body.splitlines(True), fromfile='original-raw', tofile='local-editor22-v1')),
                           original_source_EOS_preserved_not_edited_gold_generation=original['raw'],
                           edit_kind='explicit local synthetic candidate; scope evidence repair is substantive, not falsely called mere punctuation' if seq in (1077,1094,1095,1096,1097,1098) else 'explicit local synthetic clarity/wording or query candidate',
                           original_review_decision='minor', editor='Codex /root/legacy_review AI',
                           original_teacher_history_unmodified=True, independent_editor_approval=None,
                           independent_full_body_and_question_review_required=True, body_review_pass=False, query_review_pass=False,
                           student_codec_verified=False, new_parent_count=0, training_ready=False, deployment=False))
    dest.mkdir()
    p = dest / 'pairs.actual22.candidate.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in output:
            stream.write(canon(row) + '\n')
    write(dest / 'manifest.json', dict(finished_at=datetime.now().astimezone().isoformat(), input_sha256=EXPECTED,
                                      source_review_sha256=sha(receipt_path), candidate_sha256=sha(p), rows=22,
                                      body_modified=21, query_only_modified=1, all_operations_reverse_replayed=True,
                                      source_grade_scope_parent_preserved=True, question_title_only_modified_sequences=[1054],
                                      independent_non_editor_fulltext_review_pending=True, new_parents=0, training_ready=False, deployment=False))
    print(canon(dict(path=str(p), rows=len(output), sha256=sha(p))))


if __name__ == '__main__':
    main()
