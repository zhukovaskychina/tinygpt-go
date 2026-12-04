import tempfile
import unittest
from pathlib import Path

import build_elementary_core_math as core


class CoreMathTests(unittest.TestCase):
    def test_complete_facts_and_fixed_gold(self):
        facts = list(core.facts())
        self.assertEqual(len(facts), 862)
        index = {(f['operation'], f['a'], f['b']): f for f in facts}
        self.assertEqual(index['add', 1, 1]['answer'], 2)
        self.assertEqual(index['multiply', 9, 9]['answer'], 81)
        self.assertEqual(index['subtract', 20, 19]['answer'], 1)
        self.assertEqual(index['divide', 81, 9]['answer'], 9)
        self.assertEqual(sum(f['operation']=='multiply' and f['a']>0 and f['b']>0 for f in facts), 81)

    def test_reject_mutated_gold(self):
        fact = dict(next(core.facts()), answer=999)
        with self.assertRaises(ValueError): core.validate_fact(fact)

    def test_natural_rows_and_freeze(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'course'
            manifest = core.build_course(out)
            self.assertEqual(manifest['rows'], 1724)
            self.assertTrue((out/'eval.basic-memory.jsonl').exists())
            self.assertNotIn('【', (out/'train.jsonl').read_text(encoding='utf-8'))
            with self.assertRaises(FileExistsError): core.build_course(out)


if __name__ == '__main__': unittest.main()
