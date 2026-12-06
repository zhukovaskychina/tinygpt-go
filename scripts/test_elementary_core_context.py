import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_elementary_core_context import build_course, build_row, file_sha, scan_evaluation_name_pool
from validate_elementary_core_context import validate as validate_source, validate_directory


def validate(row):
    return validate_source(row, check_bindings='id' in row)


def dialogue(family, turns):
    return {
        'schema': 'tinygpt-course-row-v1', 'category': family,
        'format': 'dialogue' if family in ('state', 'copy') else 'proof',
        'messages': [
            {'role': 'user' if i % 2 == 0 else 'assistant', 'content': text}
            for i, text in enumerate(turns)
        ],
    }


class ContextTests(unittest.TestCase):
    def test_views_share_world_and_fact(self):
        for family in ('location', 'tracking'):
            for index in range(24):
                direct = build_row(family, index, 'train', 'direct')
                proof = build_row(family, index, 'train', 'proof')
                self.assertEqual(direct['source_document_id'], proof['source_document_id'])
                self.assertEqual(direct['fact_id'], proof['fact_id'])
                checked_direct, checked_proof = validate(direct), validate(proof)
                for key in ('answer', 'world_key', 'fact_key', 'names'):
                    self.assertEqual(checked_direct[key], checked_proof[key])

    def test_location_category_balance_and_answer_position(self):
        rows = [validate(build_row('location', i, 'train', 'direct')) for i in range(60)]
        self.assertEqual({answer: sum(r['answer'] == answer for r in rows)
                          for answer in ('是', '否', '无法确定')}, {'是': 20, '否': 20, '无法确定': 20})
        self.assertGreaterEqual(len({r['level'] for r in rows}), 3)

    def test_location_reference_must_be_about_the_queried_person(self):
        turns = [
            '每个人只能在一个地方。李安在书房。王月在书房。李安在书房吗？请说明依据，再给答案。',
            '依据：李安在书房；答案：是。',
        ]
        self.assertEqual(validate(dialogue('location', turns))['answer'], '是')
        turns[-1] = '依据：王月在书房；答案：是。'
        with self.assertRaises(ValueError):
            validate(dialogue('location', turns))

    def test_tracking_rejects_invented_pickup_wrong_owner_and_postdrop_move(self):
        question = ('起初，李安在书房。起初，王月在书房。起初，白球在书房。'
                    '李安拿起白球。李安走到操场。李安放下白球。李安走到公园。'
                    '白球现在在哪里？请说明依据，再给答案。')
        proof = '依据：起初，白球在书房；李安拿起白球；李安走到操场；李安放下白球；答案：操场。'
        self.assertEqual(validate(dialogue('tracking', [question, proof]))['answer'], '操场')
        for wrong_question, wrong_proof in (
            (question.replace('李安放下白球', '王月放下白球'), proof),
            (question, proof.replace('答案：操场', '答案：公园')),
            (question, proof.replace('拿起白球', '拿起灰球')),
            (question, proof.replace('李安放下白球；答案', '李安放下白球；李安走到公园；答案')),
        ):
            with self.assertRaises(ValueError):
                validate(dialogue('tracking', [wrong_question, wrong_proof]))

    def test_state_rejects_old_value_correction_removal_role_mix_and_leading_zero_loss(self):
        turns = [
            '我叫李安。我的编号是00120。', '好，我记下了。',
            '更正一下，我的编号是00340。', '好，按你说的更新了。',
            '我的编号现在是多少？', '你的编号是00340。',
            '更正前我的编号是多少？', '你之前报的编号是00120。',
            '我叫什么名字？', '你叫李安。',
        ]
        self.assertEqual(validate(dialogue('state', turns))['answer'], '李安')
        for changed in (
            [*turns[:5], '你之前报的编号是00340。', *turns[6:]],
            [*turns[:5], '你之前的编号是00120。', *turns[6:]],
            [*turns[:3], '好，我记下了。', *turns[4:]],
            [*turns[:4], '我的编号现在是多少？', '你的编号是340。', *turns[6:]],
            [*turns[:-1], '我叫李安。'],
            [*turns[:2], *turns[4:]],
            [*turns[4:]],
        ):
            with self.assertRaises(ValueError):
                validate(dialogue('state', changed))

    def test_copy_rejects_loss_of_leading_zero_and_distractor_substitution(self):
        turns = ['屏幕上显示的是00120，纸条上记的是00210。请把屏幕上的内容原样抄下来。', '00120']
        self.assertEqual(validate(dialogue('copy', turns))['answer'], '00120')
        for wrong in ('120', '00210', '00120。'):
            with self.assertRaises(ValueError):
                validate(dialogue('copy', [turns[0], wrong]))
        alternate = ['屏幕上显示的是00120，纸条上记的是00210。', '好，我记下了。',
                     '请照抄纸条上的内容。', '00210']
        self.assertEqual(validate(dialogue('copy', alternate))['answer'], '00210')
        with self.assertRaises(ValueError):
            validate(dialogue('copy', alternate[2:]))

    def test_oracle_ignores_saved_gold_and_extracts_unknown_from_missing_facts(self):
        row = dialogue('state', ['我的小狗叫豆豆。', '好，我记下了。',
                                 '我的编号现在是多少？', '我还不知道。'])
        row.update(answer='00120', metadata={'entities': ['陈松'], 'gold': '00120'})
        checked = validate(row)
        self.assertEqual(checked['answer'], '无法确定')
        self.assertEqual(checked['names'], ['豆豆'])
        row['messages'][-1]['content'] = '你的编号是00120。'
        with self.assertRaises(ValueError):
            validate(row)

    def test_reserved_name_is_rejected_before_oracle_scoring(self):
        row = dialogue('state', ['我叫青戊戊。', '好，我记下了。',
                                 '我叫什么名字？', '你叫青戊戊。'])
        with self.assertRaises(ValueError):
            validate(row)

    def test_historical_name_scan_checks_both_widths_and_json_escape_forms(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'old.jsonl'
            source.write_text(json.dumps(['陈清宁晓'], ensure_ascii=False) + '\n' +
                              json.dumps(['蓝月云禾'], ensure_ascii=True) + '\n', encoding='utf-8')
            digest = file_sha(source)
            pools, evidence = scan_evaluation_name_pool({source: digest})
            self.assertEqual(evidence['candidates']['dev']['historical_collisions'], 2)
            self.assertEqual(evidence['candidates']['sealed']['historical_collisions'], 2)
            self.assertFalse({'陈清宁', '陈清宁晓'} & set(pools['dev']))
            self.assertFalse({'蓝月云', '蓝月云禾'} & set(pools['sealed']))
            self.assertEqual(evidence['sources'][source.as_posix()]['sha256_after'], digest)

    def test_possible_location_queries_either_position_and_survives_swap(self):
        counts = [0, 0]
        for index in range(200):
            row = build_row('location', index, 'dev', 'proof')
            observed = validate(row)
            if observed['category'] == 'possible_option':
                counts[observed['alternative_position']] += 1
        self.assertEqual(counts, [11, 11])
        for alternatives in ('书房或教室', '教室或书房'):
            turns = [f'每个人只能在一个地方。李安在{alternatives}。李安在书房吗？请说明依据，再给答案。',
                     f'依据：李安在{alternatives}；答案：无法确定。']
            self.assertEqual(validate(dialogue('location', turns))['answer'], '无法确定')

    def test_copy_order_zero_and_length_heuristics_are_at_chance(self):
        for split in ('train', 'dev', 'sealed'):
            checked = [validate(build_row('copy', i, split, 'dialogue')) for i in range(200)]
            coded = [row['copy_shape'] for row in checked if row['category'] != 'name']
            self.assertEqual(len(coded), 160)
            for shape in coded:
                target, values = shape['target_position'], shape['displayed_values']
                self.assertIn(len(values[target]), range(3, 10))
            rules = (
                lambda values: next((i for i, value in enumerate(values) if value.startswith('0')), 0),
                lambda values: min(range(2), key=lambda index: len(values[index])),
                lambda values: max(range(2), key=lambda index: len(values[index])),
                lambda values: 0,
                lambda values: 1,
            )
            for rule in rules:
                self.assertEqual(sum(rule(s['displayed_values']) == s['target_position'] for s in coded), 80)

    def test_strict_bindings_reject_wrong_answer_and_copy_slots(self):
        row = build_row('tracking', 1, 'train', 'proof')
        checked = validate(row)
        self.assertIn(checked['answer'], row['metadata']['critical_values'])
        for changes in (
            {'answer_spans': [{'message_index': 1, 'start': 0, 'end': 1}]},
            {'answer_spans': []},
            {'critical_spans': [{'message_index': 1, 'start': 0, 'end': 1}]},
            {'metadata': {**row['metadata'], 'critical_values': row['metadata']['entities']}},
            {'metadata': {**row['metadata'], 'entities': ['李安']}},
            {'id': row['id'].replace(':train:', ':dev:')},
            {'id': row['id'].replace(':tracking:', ':location:')},
            {'id': row['id'].replace(':1:', ':2:')},
            {'source_document_id': 'unrelated', 'fact_id': 'unrelated'},
        ):
            with self.assertRaises(ValueError):
                validate({**row, **changes})

    def test_mixed_identifier_critical_span_keeps_every_character(self):
        row = next(row for i in range(1, 200, 5)
                   if (row := build_row('copy', i, 'train', 'dialogue'))['messages'][-1]['content'].startswith('0'))
        answer = row['messages'][-1]['content']
        self.assertTrue(any(char.isalpha() for char in answer))
        self.assertEqual(row['critical_spans'], [{'message_index': len(row['messages']) - 1, 'start': 0, 'end': len(answer)}])
        shortened = {**row['critical_spans'][0], 'end': 1}
        with self.assertRaises(ValueError):
            validate({**row, 'critical_spans': [shortened]})

    def test_directory_checks_membership_and_historical_evidence_even_with_new_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / 'old.jsonl'
            legacy.write_text('[]\n', encoding='utf-8')
            pool, evidence = scan_evaluation_name_pool({legacy: file_sha(legacy)})
            source_pool = root / 'pool.json'
            source_pool.write_text(json.dumps(pool, ensure_ascii=False), encoding='utf-8')
            dest = root / 'context'
            manifest = build_course(dest, train=2, dev=2, sealed=2, name_pool_path=source_pool, historical_evidence=evidence)
            self.assertEqual(validate_directory(dest), manifest['partitions'])
            history_file = dest / 'historical-name-exclusion.json'
            history = json.loads(history_file.read_text(encoding='utf-8'))
            history['candidates']['dev']['frozen_names_seen_in_scanned_sources'] = 1
            history_file.write_text(json.dumps(history, ensure_ascii=False), encoding='utf-8')
            manifest['historical_name_exclusion']['sha256'] = file_sha(history_file)
            (dest / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'historical exclusion counts'):
                validate_directory(dest)
            dev = json.loads((dest / 'dev.jsonl').read_text(encoding='utf-8').splitlines()[0])
            name = dev['metadata']['entities'][0]
            pool['dev'].remove(name)
            pool['dev'].append('苏天玉蓉')
            pool_path = dest / 'name-pool.json'
            pool_path.write_text(json.dumps(pool, ensure_ascii=False), encoding='utf-8')
            manifest['name_pool']['sha256'] = file_sha(pool_path)
            manifest['historical_name_exclusion'] = None
            (dest / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'outside its frozen'):
                validate_directory(dest)

    def test_partition_integrity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'context'
            manifest = build_course(dest, train=18, dev=9, sealed=9)
            self.assertEqual(validate_directory(dest), manifest['partitions'])
            self.assertEqual(manifest['partitions']['train']['unique_worlds'], 72)
            self.assertEqual(manifest['partitions']['train']['rows'], 108)
            with self.assertRaises(FileExistsError):
                build_course(dest)
            train = dest / 'train.jsonl'
            rows = [json.loads(line) for line in train.read_text(encoding='utf-8').splitlines()]
            duplicate = copy.deepcopy(rows[0])
            duplicate['id'] += ':duplicate'
            duplicate['source_document_id'] += ':duplicate'
            duplicate['fact_id'] += ':duplicate'
            with train.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(duplicate, ensure_ascii=False) + '\n')
            with self.assertRaises(ValueError):
                validate_directory(dest)


if __name__ == '__main__':
    unittest.main()
