"""Bind manually authored CPU content verdicts to the frozen science100 source.

This script checks identity and writes receipts; it does not infer semantic verdicts.
All outputs are new files and remain training_ready/deployment false.
"""
import copy
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1'
SOURCE = ROOT / 'data/knowledge-course-v4/train.jsonl'
INDEX = OUT / 'sample.actual100.source-index-v2.jsonl'
NOTES = OUT / 'review-notes.author-v1.txt'
SOURCE_SHA = '9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32'
INDEX_SHA = '25d37f8876483c5577dc98e1531ffc3cf09f64d21be2ed1b13173ae07190145e'
TAGS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode('utf-8')).hexdigest()


def write_json(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def write_jsonl(path, rows):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(canonical(row) + '\n')


# These are observations from actually read official pages or their visible index
# excerpts. A failed full-PDF open is deliberately not called a full retrieval.
REFERENCES = {
    'stomata': dict(url='https://www.saps.org.uk/teaching-resources/resources/299/measuring-stomatal-density/',
                    title='SAPS: Measuring Stomatal Density', access='official teaching text visible in search result',
                    support='观察气孔需显微镜，所需倍率随叶片材料及气孔大小变化；不证明每种放大镜绝不可能。'),
    'leaf_climate': dict(url='https://www.unsw.edu.au/newsroom/news/2023/06/ai-reveals-hidden-traits-about-our-planets-flora-to-help-save-species',
                         title='UNSW: authors report leaf-size research', access='research institution account of its own study, visible search excerpt',
                         support='研究说明物种内叶大小还有气候以外因素；没有据此宣称源A已证伪，也未证实C唯一正确。'),
    'moonlight': dict(url='https://science.nasa.gov/moon/moonlight/', title='NASA: Moonlight',
                      access='official page opened; core reflected-light fact is ordinary elementary knowledge',
                      support='月球可见月光与自行发光的光源概念应区分；不否认月面可见亮度。'),
    'clay': dict(url='https://www.slsa.sa.gov.au/a-clay-tablet-from-mesopotamia',
                 title='State Library of South Australia: A clay tablet from Mesopotamia', access='full official collection page opened; relevant lines 124–127 read',
                 support='馆藏实物说明芦苇或木棍笔在湿泥板压印；支持木枝类工具选项，不声称只有树枝。'),
    'wolong': dict(url='https://www.forestry.gov.cn/u/cms/www/202508/15141418xy8p.pdf',
                   title='四川卧龙国家级自然保护区管理局官方预算/职责文件', access='official indexed PDF excerpt read; direct PDF open returned tool error',
                   support='机构职责明确保护大熊猫等珍稀野生动植物及高山森林生态系统；未声称完整PDF已下载核验。'),
    'moon_surface': dict(url='https://science.nasa.gov/moon/facts/', title='NASA: Moon Facts',
                         access='official page opened and Surface section retrieved via find; lines 388–393 read',
                         support='月面有撞击坑，月壤含粉尘与岩石碎屑，支持33及49。'),
    'flame': dict(url='https://chemedu.ecnu.edu.cn/CN/Y2017/V39/I6',
                  title='王宝权：酒精灯火焰温度再探究，化学教学2017年第6期',
                  access='publisher issue-page research abstract visible in search result',
                  support='实验比较的温度序列中焰心最低，不支持焰心最高；不据此扩展精确温度或所有燃料参数。'),
    'thermometer': dict(url='https://www.nhs.uk/baby/health/how-to-take-your-babys-temperature/',
                        title='NHS: How to take your baby’s temperature', access='full official page opened; lines 28–38 read',
                        support='按厂家说明保持测量足够时间后读显示值；支持测量状态和型号条件有意义，不能据此把原题一概翻成错误。'),
    'egg_disc': dict(url='https://ask.ifas.ufl.edu/publication/vm262',
                     title='University of Florida IFAS: Common Consumer Misconceptions about Eggs (VM262)',
                     access='university extension authors’ publication section visible in search result; direct open returned tool error',
                     support='蛋黄白点为胚盘，未受精蛋也有，受精后才有发育胚；原题未给受精条件、选项缺准确结构名。'),
    'change5': dict(url='https://www.cnsa.gov.cn/n6758823/n6758838/c6810872/content.html',
                    title='国家航天局：嫦娥五号探测器圆满完成我国首次地外天体采样返回任务',
                    access='mission agency’s contemporaneous official announcement visible in search result',
                    support='2020年12月17日返回器成功着陆；与题干给定日期一致。'),
    'edison': dict(url='https://www.archives.gov/milestone-documents/thomas-edisons-patent-application-for-the-light-bulb',
                   title='US National Archives: Thomas Edison’s Patent Application for the Light Bulb (1880)',
                   access='official original patent collection and transcript opened; lines 31–56 read',
                   support='原专利是改进已有电灯，不是世界第一盏电灯；可识别源预期B但不能批准错误前提。'),
    'vitamins': dict(url='https://medlineplus.gov/ency/article/002399.htm', title='NIH/NLM MedlinePlus: Vitamins',
                     access='official medical encyclopedia page opened; lines 47–73 read',
                     support='维生素是正常细胞功能、生长发育所需，缺乏会导致健康问题；不涉及个人诊疗或剂量。'),
    'anaerobic': dict(url='https://astrobiology.nasa.gov/ask-an-astrobiologist/?linkId=185509293',
                      title='NASA Astrobiology: Ask an Astrobiologist — Life as we don’t know it',
                      access='official expert FAQ opened and anaerobic paragraph retrieved; lines 113–119 read',
                      support='地球上有不需氧气的厌氧生命，氧气不能无条件作为所有生命存在的必要条件。'),
    'sandbar': dict(url='https://www.usgs.gov/publications/sandbar-deposition-caused-high-flow-experiments-colorado-river-downstream-glen-canyon',
                    title='USGS/Paul E. Grams 2019: Sandbar deposition caused by high-flow experiments',
                    access='authoring research agency’s own publication abstract opened; lines 6–8 read',
                    support='河道悬浮搬运的沙在低流速回流区沉积成沙洲，直接反驳与河水搬运无关。'),
    'eclipse': dict(url='https://science.nasa.gov/eclipses/types/', title='NASA: Types of Solar Eclipses',
                    access='official page opened and relevant section retrieved; lines 244–267 read',
                    support='日环食呈暗小圆盘置于明亮大圆盘中的亮环，偏食为月牙状；仅支持所给圆形/球形模型解释，不把二维影像当唯一三维证明。'),
    'butterfly': dict(url='https://repository.si.edu/bitstream/handle/10088/23656/SMC_77_Snodgrass_1926_8_1-80.pdf',
                      title='R. E. Snodgrass: Morphology of Insect Sense Organs, Smithsonian Miscellaneous Collections 77(8), 1926',
                      access='primary morphology paper’s page 43 indexed excerpt read',
                      support='鳞片为变态毛，论文另讨论鳞翅目翅鳞；不把鼻子或耳朵当实际结构。'),
    'concave': dict(url='https://ceshi.gdut.edu.cn/event/PDF/jiaoxuekejian/tskc3.pdf',
                    title='广东工业大学：漫谈测试技术教学课件',
                    access='university’s own teaching PDF indexed page14 excerpt read',
                    support='普通近视镜凹透镜对实物成正立缩小虚像，作为物理器材属性核验，不给配镜建议。'),
    'microscopy_limit': dict(url='https://naturalhistory.si.edu/sites/default/files/media/file/video-transcript-butterfly-adaptations-how-they-come-their-colors.pdf',
                             title='Smithsonian NMNH: Butterfly Adaptations — How They Come by Their Colors, transcript',
                             access='official expert demonstration transcript indexed page7 excerpt read',
                             support='科学家说明光学显微镜有物理分辨能力限制，需更换工具探查更细结构；不为题干未知对象编造名字或形状。'),
}


def main():
    assert sha(SOURCE.read_bytes()) == SOURCE_SHA
    assert sha(INDEX.read_bytes()) == INDEX_SHA
    source_lines = SOURCE.read_bytes().splitlines()
    source_rows = [json.loads(line) for line in source_lines]
    assert len(source_rows) == 5445
    index = [json.loads(line) for line in INDEX.read_text(encoding='utf-8').splitlines()]
    notes = []
    for line in NOTES.read_text(encoding='utf-8').splitlines():
        n, decision, expected, issue, reason, refs = line.split('|')
        notes.append(dict(n=int(n), decision=decision, expected=None if expected == '?' else int(expected),
                          issue=issue, reason=reason, references=[x for x in refs.split(',') if x and x != 'prior47']))
    assert [x['n'] for x in notes] == list(range(1, 101))
    assert len(index) == 100
    forbidden_path = ROOT / 'data/balanced-writing-v1/plan/forbidden_entities.json'
    forbidden = json.loads(forbidden_path.read_text(encoding='utf-8'))
    receipts, selected, corrected, holds = [], [], [], []
    for binding, note in zip(index, notes):
        position = binding['sample_position']
        row = binding['full_source_row']
        line_number = binding['source_line_one_based']
        assert row == source_rows[line_number - 1]
        assert sha(canonical(row)) == binding['source_row_canonical_sha256']
        assert row['split'] == 'train' and row['category'] == 'csq_science'
        assert row['id'] == binding['source_question_id']
        assert 0 <= row['gold_index'] < len(row['source_options'])
        assert row['gold_option_text'] == row['source_options'][row['gold_index']]
        assert len(row['messages']) == 2
        assert [x['role'] for x in row['messages']] == ['user', 'assistant']
        text = ''.join(x['content'] for x in row['messages'])
        assert not any(tag in text for tag in TAGS)
        assert '\r' not in text
        assert '\n' not in text
        assert not any(name in text for name in forbidden)
        prior = binding['prior_exact47_review_evidence']
        if prior:
            for evidence in prior:
                assert sha((ROOT / evidence['file']).read_bytes()) == evidence['file_sha256']
            assert position in (1, 4, 5)
        if note['decision'] == 'accept_original':
            assert note['expected'] == row['gold_index']
        elif note['decision'] == 'propose_answer_correction':
            assert note['expected'] != row['gold_index']
        else:
            assert note['decision'] == 'hold' and note['expected'] is None
        reference_rows = [dict(reference_id=key, **REFERENCES[key]) for key in note['references']]
        proof = dict(source_file=str(SOURCE.relative_to(ROOT)).replace('\\', '/'), source_file_sha256=SOURCE_SHA,
                     source_line_one_based=line_number, source_line_utf8_sha256=sha(source_lines[line_number - 1]),
                     source_row_canonical_sha256=sha(canonical(row)),
                     source_messages_sha256=sha(canonical(row['messages'])),
                     source_question_sha256=sha(row['source_question']),
                     source_options_sha256=sha(canonical(row['source_options'])))
        receipt = dict(review_id=f'knowledge-cpu100-{position:03}', sample_position=position,
                       source_question_id=row['id'], source_document_id=row['document_id'], source_binding=proof,
                       grade=row['grade'], subject=row['science_subject'], topic=row['topic'], source_split='train',
                       source_question=row['source_question'], source_options=row['source_options'],
                       source_messages=row['messages'], source_gold_index=row['gold_index'],
                       source_gold_option_text=row['gold_option_text'], original_answer_quote=row['messages'][1]['content'],
                       decision=note['decision'], issue_code=note['issue'], independent_reason=note['reason'],
                       proposed_expected_index=note['expected'],
                       proposed_expected_option_text=None if note['expected'] is None else row['source_options'][note['expected']],
                       supporting_question_quote=row['source_question'], external_references=reference_rows,
                       prior_exact47_review_evidence=prior,
                       review_identity='AI independent of CSQ source author; actual question/options/visible source answer read; not human expert certification',
                       source_answer_visible_to_reviewer=True, blind_review=False, blind_holdout=False,
                       full_question_and_all_options_read=True, source_explanation_not_used_as_truth_evidence=True,
                       inherits_prior_content_review=bool(prior), counts_as_first_open_content_review=not bool(prior),
                       author_note_sha256=sha(NOTES.read_bytes()), missing_referenced_image_detected=False,
                       selected_source_question_or_options_changed=False, final_course_approval=False,
                       answer_editor_cannot_self_approve_new_answer=True,
                       correction_non_author_review_pass=False if note['decision'] == 'propose_answer_correction' else None,
                       training_ready=False, deployment=False)
        if position == 1:
            receipt['source_category_alignment_note'] = 'Source G1地球与宇宙科学; actual sugar dissolution is matter science. Keep source metadata and do not claim this supplies real G1 astronomy coverage.'
        if position == 53:
            receipt['nonblocking_source_wording_minor'] = '种子是采用了存在语病；未改题，含义和C绑定仍可理解。'
        receipts.append(receipt)
        candidate = dict(id=row['id'], messages=copy.deepcopy(row['messages']), grade=row['grade'],
                         source_subject=row['science_subject'], source_split='train', source_document_id=row['document_id'],
                         source_binding=proof, original_full_source_row=row,
                         review_id=receipt['review_id'], review_receipt_canonical_sha256=sha(canonical(receipt)),
                         source_content_review_identity=receipt['review_identity'],
                         originally_opened_train=True, independent_generalization_or_blind_test=False,
                         question_and_options_unchanged=True, final_adapter_codec_split_exposure_pending=True,
                         training_ready=False, deployment=False)
        if note['decision'] == 'accept_original':
            candidate['version_kind'] = 'unchanged_source_original_content_selectable_candidate'
            candidate['new_answer_authored'] = False
            selected.append(candidate)
        elif note['decision'] == 'propose_answer_correction':
            assert row['question_type'] == '判断题'
            candidate['messages'][1]['content'] = '错误。' if note['expected'] == 1 else '正确。'
            candidate.update(version_kind='answer_only_correction_pending_non_author_review',
                             new_answer_authored=True, source_gold_index=row['gold_index'], new_gold_index=note['expected'],
                             original_answer=row['messages'][1]['content'], new_answer=candidate['messages'][1]['content'],
                             original_messages_sha256=proof['source_messages_sha256'],
                             new_messages_sha256=sha(canonical(candidate['messages'])),
                             operations=[dict(role='assistant', message_index=1, before=row['messages'][1]['content'],
                                              after=candidate['messages'][1]['content'], reason=note['reason'])],
                             external_references=reference_rows, non_author_answer_review_required=True,
                             non_author_answer_review_pass=False)
            corrected.append(candidate)
        else:
            holds.append(receipt)
    paths = {'reviews.actual100.independent-content.jsonl': receipts,
             'originals.actual78.content-selectable-candidate.jsonl': selected,
             'answer-corrections.actual2.pending-independent-review.jsonl': corrected,
             'holds.actual20.excluded.jsonl': holds}
    assert (len(receipts), len(selected), len(corrected), len(holds)) == (100, 78, 2, 20)
    for name, rows in paths.items():
        write_jsonl(OUT / name, rows)
    write_json(OUT / 'external-references.actual-used.json', REFERENCES)
    inventory = [{'path': str(path.relative_to(ROOT)).replace('\\', '/'), 'sha256': sha(path.read_bytes())}
                 for path in (SOURCE, ROOT / 'data/knowledge-course-v4/manifest.json', INDEX, NOTES,
                              ROOT / 'data/science-review-pilot-v1/independent-review-v2/reviews.actual47.jsonl',
                              forbidden_path, Path(__file__))]
    write_json(OUT / 'content-source-file-inventory.json', inventory)
    summary = dict(finished_at=datetime.now().astimezone().isoformat(), source_sha256=SOURCE_SHA,
                   current_sample_index_sha256=INDEX_SHA, total_population=5445, sample_unique_source_questions=100,
                   deterministic_seed=20261204, sampling='grade×subject coverage stratification, not proportional prevalence sample',
                   decisions=dict(Counter(x['decision'] for x in receipts)),
                   source_grades=dict(Counter(str(x['grade']) for x in receipts)),
                   source_subjects=dict(Counter(x['subject'] for x in receipts)),
                   selectable_original_grades=dict(Counter(str(x['grade']) for x in selected)),
                   selectable_original_subjects=dict(Counter(x['source_subject'] for x in selected)),
                   exclusion_codes=dict(Counter(x['issue_code'] for x in holds)),
                   prior_exact47_overlap_count=3, prior_exact47_sample_positions=[1, 4, 5],
                   new_first_open_content_reviews=97, reread_and_exact_prior_inherited=3,
                   explicit_missing_referenced_images=0, condition_or_observation_holds_not_relabeled_missing_images=True,
                   answer_corrections_pending_non_author_review=2, source_question_edits=0, source_option_edits=0,
                   population_not_sampled_this_batch=5345, quality_rate_not_extrapolatable_to_5445=True,
                   human_expert_certification=False, source_answers_visible_to_reviewer=True,
                   source_thought_not_truth_evidence=True, old5529_teacher_prompt_thought_leak_claim=False,
                   actual_input_six_tag_occurrences=0, actual_input_crlf_occurrences=0,
                   actual_input_640_name_overlap=0, max_original_content_chars=max(sum(len(m['content']) for m in r['messages']) for r in selected),
                   original_content_chars=sum(len(m['content']) for r in selected for m in r['messages']),
                   final_adapter_codec_and_exposure_not_approved=True, student_training_started=False,
                   teacher_calls=0, training_ready=False, deployment=False,
                   artifacts={name: dict(rows=len(rows), sha256=sha((OUT / name).read_bytes())) for name, rows in paths.items()})
    write_json(OUT / 'content-review.manifest.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
