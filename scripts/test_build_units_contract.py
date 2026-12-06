import copy
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import build_units_contract as units


class UnitsContractTests(unittest.TestCase):
    def test_bidirectional_math_and_modes(self):
        for pair in units.PAIRS:
            for direction in ('forward', 'reverse'):
                for mode in ('direct', 'trace'):
                    row = units.make_row(pair, direction, 13, mode, 0, 2, 9)
                    units.verify_row(row)
                    self.assertEqual(row['answer'], str(row['answer_value']))
                    self.assertEqual(row['question'], row['messages'][0]['content'])
        fwd = units.make_row(('米', '厘米'), 'forward', 13, 'trace', 0, 0, 0)
        rev = units.make_row(('米', '厘米'), 'reverse', 13, 'trace', 0, 0, 0)
        self.assertIn('13×100=1300', fwd['messages'][1]['content'])
        self.assertIn('1300÷100=13', rev['messages'][1]['content'])

    def test_corrupt_numbers_units_equation_and_instruction_rejected(self):
        row = units.make_row(('米', '厘米'), 'forward', 13, 'trace', 0, 1, 0)
        for field, old, new in [('assistant', '1300', '1301'),
                                ('assistant', '1米=100厘米', '1米=10厘米'),
                                ('assistant', '答案：1300厘米', '答案：1300米'),
                                ('question', '目标量：13米', '目标量：14米'),
                                ('question', '写出计算过程', '只给答案')]:
            changed = copy.deepcopy(row)
            idx = 1 if field == 'assistant' else 0
            changed['messages'][idx]['content'] = changed['messages'][idx]['content'].replace(old, new)
            if field == 'question':
                changed['question'] = changed['messages'][0]['content']
            with self.assertRaises(ValueError):
                units.verify_row(changed)

    def test_split_isolation_balance_and_wording_identity(self):
        splits = units.build_splits(576, 42, 3)
        train = splits['train']
        self.assertEqual(len(train), 576)
        self.assertEqual(len({r['question'] for r in train}), 576)
        self.assertEqual(set(Counter((r['family'], r['from_unit'], r['to_unit'], r['format']) for r in train).values()), {6})
        self.assertTrue(all(r['base_value'] % 10 not in (7, 8) for r in train))
        self.assertTrue(all(r['base_value'] % 10 == 7 for r in splits['dev.numeric']))
        self.assertTrue(all(r['base_value'] % 10 == 8 for r in splits['sealed.numeric']))
        train_cases = {r['case_id'] for r in train}
        for name in ('dev.numeric', 'dev.combo', 'sealed.numeric'):
            self.assertFalse(train_cases & {r['case_id'] for r in splits[name]})
        self.assertTrue({r['case_id'] for r in splits['dev.wording']} <= train_cases)
        for rows in splits.values():
            for row in rows:
                units.verify_row(row)

    def test_refuses_overwrite_and_is_deterministic(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'data'
            one = units.generate(target, train_rows=576, seed=42, eval_per_cell=3)
            with self.assertRaises(FileExistsError):
                units.generate(target, train_rows=576, seed=42, eval_per_cell=3)
            two = units.generate(Path(root) / 'other', train_rows=576, seed=42, eval_per_cell=3)
            self.assertEqual(one['file_hashes'], two['file_hashes'])
            self.assertTrue(one['alignment']['passed'])

    def test_distractor_position_varies_and_vocab_gate_rejects(self):
        positions = set()
        for variant in (2, 5, 8):
            row = units.make_row(('米', '厘米'), 'forward', 13, 'trace', 0, 2, variant)
            units.verify_row(row)
            positions.add(row['question'].index('目标量：'))
        self.assertEqual(len(positions), 3)
        with tempfile.TemporaryDirectory() as root:
            vocab = Path(root) / 'vocab.json'
            vocab.write_text('{"vocabulary":"0123456789"}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'vocabulary gate failed'):
                units.generate(Path(root) / 'data', train_rows=576, vocab=vocab)
            self.assertFalse((Path(root) / 'data').exists())

    def test_numeric_panels_cover_representative_digit_widths(self):
        splits = units.build_splits(576, 42, 3)
        for name in ('dev.numeric', 'sealed.numeric'):
            values = [r['base_value'] for r in splits[name]]
            self.assertGreater(max(values), 900)
            self.assertEqual({len(str(n)) for n in values}, {1, 2, 3})
            hist = Counter(len(str(n)) for n in values)
            self.assertLess(abs(hist[3] / len(values) - .9), .05)

    def test_combo_reserves_inverse_equivalent_fact(self):
        splits = units.build_splits(576, 42, 3)
        def undirected(row):
            return tuple(sorted((row['from_unit'], row['to_unit']))), row['base_value']
        train = {undirected(r) for r in splits['train']}
        combo = {undirected(r) for r in splits['dev.combo']}
        self.assertFalse(train & combo)


if __name__ == '__main__':
    unittest.main()
