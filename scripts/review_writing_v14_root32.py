"""Non-editor full current Q/body + all prior edit spans; identity/ops replay."""
import difflib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from review_writing_v8_last76 import sha, tsha, dig, rows, canon, write, CRITERIA
from review_writing_v13_10511100 import PAIR
from prompt_contract import TASK_LABELS

INPUT = Path('data/balanced-writing-v1/body-batch-v14/1201-1250-root-editor32-v1/pairs.actual32.candidate.jsonl')
EXPECTED = '229e94d411271017d54176332317d5247eb76a078365c7baca527912c390e639'
PRIOR = Path('data/balanced-writing-v1/body-batch-v14/1201-1250-root-joint-independent-v1/reviews.actual50.joint.jsonl')
PRIOR_SHA = '5f7fe0375f4f5455c2a3f3759d8f2fc88398e7b102601db5031bb77c6c62ef92'
OUT = Path('data/balanced-writing-v1/body-batch-v14/1201-1250-root32-legacy-independent-v1')

FORMAT_ONLY = {1201,1235,1249}
NOTES = {1201: ('accept', '只核一处ASCII闭引号；继承root原全文内容批准，不重复全文审。', '向前飞……”'), 1203: ('accept', '从门槛跨入院子接坐凳摸玉米，地点清楚；阳光的声音是通感。', '我从门槛跨进院子'), 1204: ('accept', '漫画橡皮跑到讲台与讲课笑话相接，是自编漫画而非真实异物事件。', '原来橡皮跑去给大家讲课了'), 1205: ('accept', '蹲在石头旁观察位置清楚，闪电与小路是各自图形联想。', '我们俩蹲在石头旁'), 1210: ('accept', '爸爸身旁与未拆封整包清楚；纸板吉他可为表演道具，歌声来自孩子。', '一包没拆封的薯片'), 1211: ('accept', '取笔、按芯、写完收笔完整；按回笔芯可包括正常按压回缩或顶芯动作，不臆定型号。', '写完作业，我把笔芯按回去'), 1212: ('accept', '牵项圈并一前一后回屋符合狗和人的角色；呼噜为声响描写。', '我们一前一后往屋里走去'), 1214: ('accept', '擦完再挂回小钩动作已补；状物习惯性介绍不强制每句同时发生。', '我再把它挂回钩子上'), 1215: ('minor', '题文成立，滚球后捡起为可成立省略；不硬判材质或运动机制。但球托量词那根宜局部改那个。', '那根圆圆的球托'), 1217: ('accept', '画纸角添花盆后收画进包、次日换角度画豆芽相接，不再误作吃掉豆芽。', '换个角度再画画它们'), 1221: ('accept', '多雨点各落形成多组相挨圆环；会讲话和跃空是明确童话想象，不作物理知识。', '一组组相互挨近的圆环'), 1222: ('accept', '开头已明确仿佛看见，后文可能和会不会为猜想；梗概给两端视角交换，不把形容误作确证台词。', '我仿佛看见'), 1223: ('accept', '递书前翻喜欢画页与梗概相合，生活联系和仿佛想象已区分；末预先翻页不误成保护书页主因。', '那个预先翻好书页的小动作'), 1224: ('accept', '未交代最后安放贝壳限定梗概，后文收藏与取舍是个人感受，未强称原结局放弃收藏。', '梗概没有交代他最后怎样安放这些贝壳'), 1225: ('accept', '同意借我的图给小禾，课后交他、展示后他交回我；纸签和日期署名字段相符。', '我同意把我的小树图借给你'), 1227: ('accept', '9月2日随家长看展是意向，收到确认后再安排；称呼小禾和8月31日相符，不冒称已获批准。', '待我们收到确认信息后，再行安排行程'), 1228: ('accept', '两张原创画稿一段故事已交指定袋，等待查看；不附无来源的袋子地点或班号。', '两张原创画稿以及一段配套的故事文字'), 1230: ('accept', '选妥物件使自己踏实的主语已清；描述两张特定纸而非厚纸吸墨必然规律。', '自己心里才踏实'), 1231: ('accept', '蜿误读饭碗的碗与重读更正有明确旁述，叙述者解释词语不必推定人物年龄或职业。', '却把“蜿”念成了饭碗的“碗”'), 1233: ('accept', '扫落菜叶拢堆待清运、货架归位合散市；晨光与长影可同在，不增无据时间矛盾。', '等着收进清洁车'), 1235: ('accept', '只核两处ASCII闭引号；继承root原全文内容批准，不重复全文审。', '那座桥……”'), 1236: ('accept', '瓶中仍有水可再喝，传回接应的二过一与精神回来的措辞相连；不据膝弯声造医学结论。', '他的精神头就一下子回来了'), 1237: ('accept', '父亲回忆我小时候，非把孩子并入过去共同童年；露湿或出水草叶是可成立场景。', '我小时候在池塘里捞到的那些'), 1240: ('accept', '母亲整理另一只空篮，与父亲手中篮区分清楚；回屋吃早餐收束。', '另一只空竹篮'), 1242: ('accept', '塔拆一半再归零件、铲放盒衔接；不舍与守收场约定可并存，回忆撞塔不封闭成所有积木永久散完。', '先把那些散落的零件一个个归位'), 1243: ('accept', '父亲反问我的爱好、自己童年与我现在相接，遥控车已放地面；木剑喜好不排斥其他零件收藏。', '其实我小时候和你现在一样'), 1244: ('accept', '纪念册本的量词修正，两页容纳不同喜好；允许以后再有新点子，不强称解决所有人的全部选择。', '这本纪念册'), 1245: ('accept', '覆霜盆栽与笃笃切菜声已清楚，门外等早餐到接包子可常规省略；脚印梅花是比喻，不据此造物理否决。', '那几盆覆着薄霜的盆栽'), 1246: ('accept', '找合照排在旁边和显眼摆照片均是移动实物照片，不再操纵照片内人物位置；慢看旧照与发现细节成立。', '得把这两人的合照也找出来'), 1247: ('accept', '朋友模仿当时自己而非叙述者，接戏与夸张唱腔符合写人题；原卡找错帽子细节未全用单报coverage。', '学着当时自己的样子嘟囔'), 1249: ('accept', '只核一处ASCII闭引号；继承root原全文内容批准，不重复全文审。', '拉链声“滋啦——”'), 1250: ('accept', '陈默刚进廊未收伞与倾斜护包相连，午间距下午课四十分钟清楚；半开窗后推大可成立省略，原卡合伞未采用单报coverage。', '离下午第一节课还有四十分钟')}


def main():
    assert not OUT.exists()
    assert sha(INPUT) == EXPECTED and sha(PRIOR) == PRIOR_SHA
    candidates = rows(INPUT); prior = {r['sequence']: (i, r) for i, r in enumerate(rows(PRIOR), 1)}
    assert len(candidates) == 32 and [r['sequence'] for r in candidates] == list(NOTES)
    heldpath = Path('data/balanced-writing-v1/plan/forbidden_entities.json')
    held = json.loads(heldpath.read_text(encoding='utf8'))
    caches, inventory, result = {}, {}, []
    cards_path = Path('data/balanced-writing-v1/body-batch-v14/1201-1300-frozen-v1/cards.actual100.jsonl')
    cards = {r['id']: r for r in rows(cards_path)}
    inventory[str(cards_path)] = sha(cards_path)
    for line, row in enumerate(candidates, 1):
        original = row['full_source_input']; meta = original['job']['metadata']; seq = row['sequence']
        old = row['body_before_raw']; current = row['body_raw']
        assert old == original['body_raw'] and tsha(old) == row['body_before_raw_sha256']
        assert tsha(current) == row['body_raw_sha256']
        sp = Path(row['source_file'])
        if str(sp) not in caches:
            assert sha(sp) == row['source_sha256']; inventory[str(sp)] = sha(sp)
            caches[str(sp)] = {x['sequence']: x for x in rows(sp)}
        assert caches[str(sp)][seq] == original
        prior_line, old_review = prior[seq]
        assert old_review['full_original_input'] == original
        assert old_review['body_raw'] == old
        staged, operation_replay = old, []
        for op in row['operations']:
            a = op['start']; before = op['before']; after = op['after']
            assert staged[a:a + len(before)] == before
            previous_sha = tsha(staged)
            staged = staged[:a] + after + staged[a + len(before):]
            operation_replay.append(dict(**op, before_sha256=previous_sha, after_sha256=tsha(staged)))
        assert staged == current
        backward = current
        for op in reversed(row['operations']):
            a = op['start']; before = op['before']; after = op['after']
            assert backward[a:a + len(after)] == after
            backward = backward[:a] + before + backward[a + len(after):]
        assert backward == old
        diff = ''.join(difflib.unified_diff(old.splitlines(True), current.splitlines(True), fromfile='teacher original', tofile='root editorial current'))
        assert diff == row['original_to_current_full_diff']
        assert row['question'] == original['question'] and tsha(row['question']) == row['question_sha256']
        assert ''.join(current.splitlines()) == row['derived_single_paragraph_body']
        assert tsha(row['derived_single_paragraph_body']) == row['derived_single_paragraph_sha256']
        assert not any(tag in current + row['question'] for tag in TASK_LABELS)
        assert not any(name in current + row['question'] for name in held)
        assert '\r' not in current + row['question']
        for kind, key in [('jobs','id'), ('raw','job_id'), ('question','parent_document_id')]:
            path = Path(original['source_' + kind + '_file'])
            if str(path) not in caches:
                assert sha(path) == original['source_' + kind + '_file_sha256']
                inventory[str(path)] = sha(path); caches[str(path)] = {x[key]: x for x in rows(path)}
            identifier = row['parent_document_id'] if kind == 'question' else original['job']['id']
            wanted = original['full_proposed_question_record'] if kind == 'question' else original['job'] if kind == 'jobs' else original['raw']
            assert caches[str(path)][identifier] == wanted
        assert dig(original['job']) == original['raw']['job_sha256']
        assert original['raw']['raw_text'] == old
        assert dig(cards[meta['source_card_id']]) == meta['source_card_sha256']
        decision, observation, quote = NOTES[seq]
        if seq in FORMAT_ONLY:
            assert old_review['decision'] == 'minor' and old_review['actual_entire_body_question_card_read']
            for op in row['operations']:
                assert op['before'].replace(chr(34), '”') == op['after']
                assert len(op['before']) == len(op['after'])
                assert sum(a != b for a,b in zip(op['before'],op['after'])) == 1
        checks = {key: True for key in CRITERIA}
        if decision == 'minor': checks['natural_language'] = False
        a = current.find(quote); assert a >= 0, (seq, quote)
        result.append(dict(sequence=seq, parent_document_id=row['parent_document_id'], decision=decision,
                           source_grade=meta['grade'], source_genre=meta['genre'], source_scope=meta['artifact_scope'],
                           actual_genre='读后感范例' if meta['reflection_approach'] else meta['genre'],
                           body_checks=checks, query_body_checks={key: True for key in PAIR},
                           observation=observation, evidence=[dict(quote=quote, start=a, end=a + len(quote))],
                           suggested_precise_local_replacement=None if seq != 1215 else dict(before='那根圆圆的球托', after='那个圆圆的球托', not_applied=True),
                           candidate_file=str(INPUT), candidate_file_sha256=EXPECTED, candidate_line=line,
                           candidate_row_canonical_sha256=dig(row), full_current_candidate=row,
                           prior_root_review_reference=dict(file=str(PRIOR), sha256=PRIOR_SHA, line=prior_line, row_canonical_sha256=dig(old_review)),
                           source_input_row_canonical_sha256=dig(original), original_body_sha256=tsha(old), current_body_sha256=tsha(current),
                           question_sha256=row['question_sha256'], operations_forward_and_reverse_replayed=True,
                           staged_operation_SHA_receipts=operation_replay, complete_diff_verified=True,
                           diff_header_verified='root editorial current',
                           source_card_coverage_note={1247:'原卡找错帽子未明确写出；当前说话像讲小戏的写人Q成立',1250:'原卡合好伞改为刚进廊未收伞；当前雨天借伞窗口写景Q成立'}.get(seq),
                           format_only_semantics_inherited_from_root=seq in FORMAT_ONLY,
                           new_fulltext_read_count=0 if seq in FORMAT_ONLY else 1,
                           actual_full_current_Q_body_and_all_prior_edit_spans_read=seq not in FORMAT_ONLY,
                           unchanged_original_spans_not_reprinted_as_separate_second_read=True,
                           reviewer='Codex /root/legacy_review AI non-editor; not human/expert/blind approval',
                           reviewer_did_not_edit_this_candidate=True, teacher_self_review_not_used=True,
                           source_card_all_slots_proven=None, current_body_content_review_pass=decision == 'accept', query_review_pass=True,
                           student_codec_and_stop_gate=None, new_parent_count=0, training_ready=False, deployment=False,
                           reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir()
    p = OUT / 'reviews.actual32.nonauthor-joint.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in result: stream.write(canon(row) + '\n')
    write(OUT / 'mechanical-source-binding.json', dict(candidate_sha256=EXPECTED, prior_root_review_sha256=PRIOR_SHA,
                                                     source_files=inventory, held640_file_sha256=sha(heldpath),
                                                     all_source_parent_card_job_raw_original_current_and_Q_bound=True,
                                                     all32_operations_forward_reverse_and_complete_diff_exact=True,
                                                     six_labels_CR_and_held640_zero=True, no_candidate_modified=True,
                                                     source_teacher_EOS_not_edited_candidate_generation=True,
                                                     training_ready=False, deployment=False))
    summary = dict(finished_at=datetime.now().astimezone().isoformat(), current_version_count=32, current_fulltext_count=29, pure_quote_only_inherited_count=3, pure_quote_changed_characters=4,
                   decisions=dict(Counter(r['decision'] for r in result)), source_candidate_sha256=EXPECTED,
                   receipt_sha256=sha(p), edited_by_this_reviewer=0, new_parents=0, teacher_calls=0,
                   training_ready=False, deployment=False)
    write(OUT / 'summary.json', summary); print(canon(summary))


if __name__ == '__main__': main()
