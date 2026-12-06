import copy
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest

from build_elementary_core_context import build_row
from prepare_core_context_matched import (
    balanced_name_copy, case, check_renamed_pair, describe_copy, exact_quota_pairs, prepare,
    rename_messages, renamed_row, sample_independent_pairs,
)
from validate_elementary_core_context import validate

class ContextMatchingTests(unittest.TestCase):
    def setUp(self):
        pool = {'train': ['林晓禾', '林晓舟', '林晓远', '林晓月']}
        self.original = next(
            row for index in range(60)
            if (row := build_row('state', index, 'train', 'dialogue', name_pool=pool))
            and any('林晓' in message['content'] for message in row['messages'][1::2])
        )
        names = validate(self.original)['names']
        self.replacement = dict(zip(names, ['陈秋云', '陈秋月', '陈秋禾', '陈秋宁']))

    def test_all_turns_recomputed_with_new_gold_and_spans(self):
        modified = renamed_row(self.original, self.replacement)
        checked = validate(modified)
        self.assertEqual(checked['names'], sorted(self.replacement.values()))
        self.assertEqual(modified['answer_spans'], self.original['answer_spans'])
        self.assertEqual(len(modified['messages']), len(self.original['messages']))
        for message in modified['messages']:
            self.assertNotIn('林晓', message['content'])
        self.assertTrue(any('陈秋' in message['content'] for message in modified['messages'][1::2]))

    def test_reject_only_replacing_the_first_turn(self):
        modified = renamed_row(self.original, self.replacement)
        modified['messages'][1:] = copy.deepcopy(self.original['messages'][1:])
        with self.assertRaises(ValueError):
            check_renamed_pair(self.original, modified, self.replacement)

    def test_reject_length_change_or_reused_alias(self):
        old = next(iter(self.replacement))
        for replacement in ({**self.replacement, old: '陈秋'}, {**self.replacement, old: old}):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                renamed_row(self.original, replacement)

    def test_reject_changed_evidence_reference_even_if_label_is_right(self):
        pool = {'train': ['林晓禾', '林晓舟', '林晓远', '林晓月', '林晓桂', '林晓宁']}
        original = build_row('location', 0, 'train', 'proof', name_pool=pool)
        observed = validate(original)
        replacement = {name: '陈秋' + name[-1] for name in observed['names']}
        modified = renamed_row(original, replacement)
        evidence = modified['messages'][-1]['content']
        correct = next(name for name in replacement.values() if name in evidence)
        wrong = next(name for name in replacement.values() if name not in evidence)
        modified['messages'][-1]['content'] = evidence.replace(correct, wrong, 1)
        with self.assertRaisesRegex(ValueError, 'proof'):
            check_renamed_pair(original, modified, replacement)

    def test_longer_name_is_replaced_once_before_its_prefix(self):
        messages = [{'role': 'user', 'content': '林小白和林小白舟一起走。'}]
        replaced = rename_messages(messages, {'林小白': '陈秋禾', '林小白舟': '陈秋月云'})
        self.assertEqual(replaced, [{'role': 'user', 'content': '陈秋禾和陈秋月云一起走。'}])

    def test_exact_matching_uses_minimum_per_cell_and_does_not_repeat_worlds(self):
        def worlds(prefix, letters):
            return [SimpleNamespace(parent=f'{prefix}{i}', shape=(letter,)) for i, letter in enumerate(letters)]

        pairs = exact_quota_pairs(worlds('train', 'aaab'), worlds('dev', 'ac'), 'test')
        self.assertEqual(len(pairs), 1)
        left, right = pairs[0]
        self.assertIn(left.parent, {'train0', 'train1', 'train2'})
        self.assertEqual(right.parent, 'dev0')

    def test_runner_contract_uses_last_reference_and_preserves_full_rolling_messages(self):
        item = case(self.original, 'same_world_name', 'trained_world_original_names', 'sha', 'pair')
        self.assertTrue(item['rolling'])
        self.assertEqual(item['maximum'], 256)
        self.assertEqual(item['messages'], self.original['messages'])
        self.assertEqual(item['expected'], self.original['messages'][-1]['content'])
        self.assertEqual(item['oracle_kind'], 'reference')
        self.assertEqual(len(item['assistant_references']), len(item['messages']) // 2)

    def test_name_copy_selection_balances_field_order_and_target_position(self):
        worlds = []
        for display_first in (0, 1):
            for target in (0, 1):
                for i in range(2 + target):
                    observed = {'category': 'name', 'copy_shape': {
                        'display_first_field': display_first, 'target_position': target,
                        'displayed_values': ['林晓禾', '陈秋月'],
                    }}
                    worlds.append(SimpleNamespace(parent=f'{display_first}:{target}:{i}', observed=observed))
        selected = balanced_name_copy(worlds, 8, random.Random('test'))
        outcomes = describe_copy(world.observed for world in selected)['name']
        self.assertEqual(outcomes['worlds'], 8)
        self.assertEqual(set(outcomes['correct'].values()), {4})

    def test_independent_copy_ignores_surplus_worlds_with_no_opposite_target(self):
        def pair(index, category, target, values):
            observed = {'category': category, 'copy_shape': {'field_pair': 0, 'display_first_field': 0,
                        'target_position': target, 'displayed_values': values, 'turns': 1}}
            return (SimpleNamespace(parent=f'train:{index}', shape=('copy',), observed=observed),
                    SimpleNamespace(parent=f'dev:{index}', shape=('copy',), observed=observed))

        full = [pair(0, 'name', 0, ['林晓禾', '陈秋月']), pair(1, 'name', 1, ['林晓禾', '陈秋月']),
                pair(2, 'name', 1, ['林晓禾林', '陈秋月']), pair(3, 'mixed', 1, ['00AB', '712B'])]
        sample, capacities = sample_independent_pairs(full, 10)
        self.assertEqual({left.parent for left, _ in sample}, {'train:0', 'train:1'})
        self.assertEqual(capacities['name'], 2)
        self.assertEqual(capacities['mixed'], 0)

    def test_frozen_output_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp)
            frozen = existing / 'manifest.json'
            frozen.write_bytes(b'existing')
            with self.assertRaises(FileExistsError):
                prepare(existing / 'unreadable-source', existing, 100)
            self.assertEqual(frozen.read_bytes(), b'existing')


if __name__ == '__main__':
    unittest.main()
