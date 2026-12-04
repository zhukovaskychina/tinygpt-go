"""Non-editor full current Q/body + all prior edit spans; identity/ops replay."""
import difflib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from review_writing_v8_last76 import sha, tsha, dig, rows, canon, write, CRITERIA
from review_writing_v13_10511100 import PAIR
from prompt_contract import TASK_LABELS

INPUT = Path('data/balanced-writing-v1/body-batch-v13/1001-1050-root-editor25-v1/pairs.actual25.candidate.jsonl')
EXPECTED = '401cb0d3b436af23aa613f898953c0dda3b598d8ec9cd8cf7357665a0b898a43'
PRIOR = Path('data/balanced-writing-v1/body-batch-v13/1001-1050-root-joint-independent-v1/reviews.actual50.joint.jsonl')
PRIOR_SHA = '03cb55e4f08f16cecb7d1693d18ee446eed42c3f741c7b442c81048f757586ca'
OUT = Path('data/balanced-writing-v1/body-batch-v13/1001-1050-root25-legacy-independent-v1')

NOTES = {
1001: ('accept','念着再被打断、指出笑点、改铺垫后重讲，时序已接；怕黑却戴墨镜是刻意冷笑话，不当真实动物知识。','磕磕绊绊地念着'),
1002: ('accept','落叶没盖全而露砖的主谓已清楚；泥土/砖缝/落叶可在一条步道并存，秋芽可有不同树种秋梢，不硬作物理矛盾。','偶尔有几处落叶没完全盖住路面'),
1008: ('accept','妹妹明说明天补空页、今天练已画页，与结尾看第一页相符；擦改旧处仿佛填空为心理比喻，不等实际把空页画完。','今天先把已经画好的部分练熟'),
1009: ('accept','卡片正面图案与背面借还日期用途完整；引号配对已修，前铅笔画门与后蓝墨记日期可换笔，不强加同一支笔；只提书名不伪述该书情节。','今天，我把书还回去'),
1010: ('accept','删去先知卡片硌背的句子后，到睡前才发现忘记生日的叙述连贯；次日递卡、朋友同看及迟祝福完整。','直到睡前整理书包时，那方方正正的卡片才跳了出来'),
1011: ('accept','脱下同双手套—洗晾—叠好—并放清楚，清洗时间压缩可成立；补丁边缘旧和新补布可以是材料旧痕，未据此强判绝不可能。','洗净晾干后，我把这双手套拿过来'),
1017: ('accept','并肩行走对应照片肩靠近和搭背，展示时目光落照片轮廓；快门后仍看取景框可继续观察，不强判必须马上看回放。','目光温柔地扫过照片里一道道熟悉的轮廓'),
1019: ('accept','商量桌与两圆凳，实际坐圆凳、结尾画两凳一致；爸爸修台灯为虚构家务，未写具体危险接线不增职业门。','最后决定买一张轻便的小方桌和两张小圆凳'),
1020: ('accept','风的可见作用与看不见气流分开，帽沿纸旗笑脸三图对应同页；魔法相机及舞者等是童话比喻，不误认证为风真的变成物件。','都留下了风经过的踪迹'),
1021: ('accept','改绕口句、再念顺和回教室收束完整；两处引号修清，内容不因格式编辑而新增事实。','那句绕口令还在嘴里打转，却不再让人着急'),
1022: ('minor','练习与阅读需求及约时间的核心题文成立；但那是把听到的干扰接成宁静，所指需局部清楚化。不是声学硬错，不自行再改为通过。','听到的却是一阵阵干扰，那是他正在努力维持的宁静'),
1023: ('accept','敲门前包铃与给定梗概动作顺序相合，未再提前到出发前；可能吵醒为合理条件推断，不编具体对白或已醒结局。','更藏在敲门前的那一小步准备里'),
1024: ('accept','保留珍惜盒子及错过画花的不同感受，想画仍可能舍不得打开；现在假设是趁花盛开画在纸上，结尾不再称空盒，题文可成立。','趁花还盛开时，把它画在纸上了'),
1025: ('accept','新旧题、正文未变、同稿、请更新目录、称呼班刊编辑、署名小禾与8月10日均核对；删班号及润色正文暗示后字段相符。','文章正文内容保持不变，仍为同一篇稿件'),
1029: ('accept','两页原创小报、我初稿他插图、8月12日两点我家/家长在家、小舟/小禾/8月9日与先回复都保留；确认方便再定计划未冒称对方已同意。','请先回复是否方便，再一起确认这次见面的计划'),
1033: ('accept','家务中说故事，差点甩布后爸爸提醒捡布清楚；爸爸收好自己的布仍可请我处理污渍，我的布尚在，不强加两块布同时已收。','要是把抹布甩出去了，还得再捡回来呢'),
1035: ('accept','用落地晃动的实际观察替未核技术诊断，放慢再试与本次变稳衔接；未声称所有人都可凭一种腿法解决起跑。','我看见你第一步落地时晃了一下'),
1036: ('accept','挡北风侧幕与院内桌、院墙外树、院里暖意已统一；食物颜色声音及家人围桌完整，日光暖风为文学表达。','院里却暖意融融'),
1037: ('accept','临时有事取消而非客人已经全到又仅买酱油，计划/取消/遗憾/陪读清楚；便签作废后做纸飞机是收尾，不增丢弃道德门。','可是家人临时有事，聚会就取消了'),
1041: ('accept','原引号已修，成年人练原创曲反复卡住后请听意见完整；先盯谱再闭眼可顺次发生，吹与哼可有声法或交替，不做未经核实的专业否决。','偶尔停下来问我一句：“这次好点了吗？”'),
1043: ('accept','石面脚步回响替吱呀清楚；读声在水面荡涟漪是文学修辞，桥墩岸边坐人可成立，不按未知桥结构判危险或错位。','脚步落在坚实的石面上，发出轻轻的回响'),
1044: ('accept','糖罐褐色旧痕、现收红线、取出理顺放回及布签贯穿；奶奶说红糖驱寒是角色台词，未在旁白认证治疗功效，防潮防虫亦是妈妈说法，不当知识金标。','我小心翼翼地将红线重新理顺，按原来的样子卷好'),
1045: ('accept','瓶水清凉与入口冰凉衔接，湿痕由云雾而非影子留下已清；云影聚散等可以云景代称，午后到夕阳有停留时间省略，不硬判立即换时。','云雾轻轻擦过近处的栏杆，留下一道淡淡的湿痕'),
1047: ('accept','外婆歪圈自编来历、邻居鼓励和交给我完整，引号已修；温热篮子可作触觉或情感描写，无设定要求其恒冷。','你看，这一圈是我自己编的'),
1050: ('accept','赢球后安静不是输了而失落，传球默契回忆、慢折毛巾与坐看散场成立；比呐喊珍贵是叙述者感受，不当客观排斥外向表达。','我想先安静地记一会儿'),
}


def main():
    assert not OUT.exists()
    assert sha(INPUT) == EXPECTED and sha(PRIOR) == PRIOR_SHA
    candidates = rows(INPUT); prior = {r['sequence']: (i, r) for i, r in enumerate(rows(PRIOR), 1)}
    assert len(candidates) == 25 and [r['sequence'] for r in candidates] == list(NOTES)
    heldpath = Path('data/balanced-writing-v1/plan/forbidden_entities.json')
    held = json.loads(heldpath.read_text(encoding='utf8'))
    caches, inventory, result = {}, {}, []
    cards_path = Path('data/balanced-writing-v1/body-batch-v13/1001-1100-frozen-v1/cards.actual100.jsonl')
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
        diff = ''.join(difflib.unified_diff(old.splitlines(True), current.splitlines(True), fromfile='teacher original', tofile='root editorial17'))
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
        checks = {key: True for key in CRITERIA}
        if decision == 'minor': checks['natural_language'] = False
        a = current.find(quote); assert a >= 0, (seq, quote)
        result.append(dict(sequence=seq, parent_document_id=row['parent_document_id'], decision=decision,
                           source_grade=meta['grade'], source_genre=meta['genre'], source_scope=meta['artifact_scope'],
                           actual_genre='读后感范例' if meta['reflection_approach'] else meta['genre'],
                           body_checks=checks, query_body_checks={key: True for key in PAIR},
                           observation=observation, evidence=[dict(quote=quote, start=a, end=a + len(quote))],
                           suggested_precise_local_replacement=None if seq != 1022 else dict(before='楼下的人离琴稍远，听到的却是一阵阵干扰，那是他正在努力维持的宁静。', after='楼下的人离琴稍远，听到的却是一阵阵干扰；他盼望的，是一段不被打断的宁静。', not_applied=True),
                           candidate_file=str(INPUT), candidate_file_sha256=EXPECTED, candidate_line=line,
                           candidate_row_canonical_sha256=dig(row), full_current_candidate=row,
                           prior_root_review_reference=dict(file=str(PRIOR), sha256=PRIOR_SHA, line=prior_line, row_canonical_sha256=dig(old_review)),
                           source_input_row_canonical_sha256=dig(original), original_body_sha256=tsha(old), current_body_sha256=tsha(current),
                           question_sha256=row['question_sha256'], operations_forward_and_reverse_replayed=True,
                           staged_operation_SHA_receipts=operation_replay, complete_diff_verified=True,
                           diff_header_stale_label_only='root editorial17 header retained by frozen root25 source; contents exactly replayed, not17 new works',
                           actual_full_current_Q_body_and_all_prior_edit_spans_read=True,
                           unchanged_original_spans_not_reprinted_as_separate_second_read=True,
                           reviewer='Codex /root/legacy_review AI non-editor; not human/expert/blind approval',
                           reviewer_did_not_edit_this_candidate=True, teacher_self_review_not_used=True,
                           source_card_all_slots_proven=None, current_body_content_review_pass=decision == 'accept', query_review_pass=True,
                           student_codec_and_stop_gate=None, new_parent_count=0, training_ready=False, deployment=False,
                           reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir()
    p = OUT / 'reviews.actual25.nonauthor-joint.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in result: stream.write(canon(row) + '\n')
    write(OUT / 'mechanical-source-binding.json', dict(candidate_sha256=EXPECTED, prior_root_review_sha256=PRIOR_SHA,
                                                     source_files=inventory, held640_file_sha256=sha(heldpath),
                                                     all_source_parent_card_job_raw_original_current_and_Q_bound=True,
                                                     all25_operations_forward_reverse_and_complete_diff_exact=True,
                                                     six_labels_CR_and_held640_zero=True, no_candidate_modified=True,
                                                     source_teacher_EOS_not_edited_candidate_generation=True,
                                                     training_ready=False, deployment=False))
    summary = dict(finished_at=datetime.now().astimezone().isoformat(), current_fulltext_count=25,
                   decisions=dict(Counter(r['decision'] for r in result)), source_candidate_sha256=EXPECTED,
                   receipt_sha256=sha(p), edited_by_this_reviewer=0, new_parents=0, teacher_calls=0,
                   training_ready=False, deployment=False)
    write(OUT / 'summary.json', summary); print(canon(summary))


if __name__ == '__main__': main()
