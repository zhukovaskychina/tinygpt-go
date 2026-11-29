"""Invariants for the frozen information OR sampling package."""
import collections
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest

from prepare_information_or_focus import prepare

BASE = Path('data/reasoning-cohort-balance/v1')
TRAIN = 'information/train.direct.jsonl'


class InformationORFocus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.out = Path(cls.temp.name) / 'package'
        prepare(cls.out)
        cls.manifest = json.loads((cls.out / 'manifest.json').read_bytes())
        cls.base = json.loads((BASE / 'manifest.json').read_bytes())
        cls.rows = [json.loads(s) for s in (cls.out / TRAIN).read_bytes().splitlines()]

    def test_only_information_training_category_bytes_change(self):
        self.assertEqual(set(self.manifest['files']), set(self.base['files']))
        for name, entry in self.base['files'].items():
            with self.subTest(path=name):
                original = (BASE / name).read_bytes()
                current = (self.out / name).read_bytes()
                meta = self.manifest['files'][name]
                self.assertEqual(hashlib.sha256(current).hexdigest(), meta['sha256'])
                if name != TRAIN:
                    self.assertEqual(current, original)
                    self.assertEqual(meta, entry)
                    continue
                self.assertEqual(meta['category_counts'], collections.Counter(r['category'] for r in self.rows))
                self.assertEqual({**meta, 'category_counts': entry['category_counts'], 'sha256': entry['sha256']}, entry)
                changed = 0
                for old, new in zip(original.splitlines(keepends=True), current.splitlines(keepends=True), strict=True):
                    old_row, new_row = json.loads(old), json.loads(new)
                    old_cat, new_cat = old_row['category'], new_row['category']
                    changed += old_cat != new_cat
                    self.assertEqual({**new_row, 'category': old_cat}, old_row)
                    self.assertEqual(new.replace(f'"category":"{new_cat}"'.encode(),
                                                 f'"category":"{old_cat}"'.encode(), 1), old)
                self.assertEqual(changed, 768)

    def test_displayed_candidate_order_and_polarity(self):
        reversed_orders = 0
        for r in self.rows:
            kind = r['contrast_kind']
            want = 'semantic-' + kind
            if kind.startswith('or-'):
                m = re.search(r'只能在([^或。]+)或([^或。]+)。', r['messages'][0]['content'])
                self.assertIsNotNone(m)
                first, second = m.groups()
                reversed_orders += first > second
                neg = r['question_negated']
                self.assertIs(type(neg), bool)
                self.assertTrue(r['question'].endswith(('不在' if neg else '在') + r['query_object'] + '吗？'))
                if kind == 'or-inside':
                    self.assertIn(r['query_object'], (first, second))
                    want += '-first' if r['query_object'] == first else '-second'
                else:
                    self.assertNotIn(r['query_object'], (first, second))
                    want += '-negative' if neg else '-positive'
            self.assertEqual(r['category'], want)
        self.assertGreater(reversed_orders, 0)

    def test_eight_equal_sample_buckets_and_label_shares(self):
        groups = collections.defaultdict(list)
        for row in self.rows:
            groups[row['category'].removeprefix('semantic-')].append(row)
        expected = {'in-inside':64, 'in-outside':448, 'not-inside':64, 'not-outside':448,
                    'or-inside-first':96, 'or-inside-second':96,
                    'or-outside-positive':288, 'or-outside-negative':288}
        self.assertEqual({k:len(v) for k,v in groups.items()}, expected)
        labels = collections.Counter()
        semantics = collections.Counter()
        for bucket, rows in groups.items():
            for row in rows:
                weight = Fraction(1, len(groups) * len(rows))
                labels[row['answer']] += weight
                semantics[row['contrast_kind']] += weight
            if bucket.startswith('or-inside'):
                self.assertEqual(collections.Counter(row['question_negated'] for row in rows), {False:48, True:48})
        self.assertEqual(semantics, {k:Fraction(1,4) if k.startswith('or-') else Fraction(1,8)
                                     for k in ('in-inside','in-outside','not-inside','not-outside','or-inside','or-outside')})
        self.assertEqual(labels, {'是':Fraction(5,16),'否':Fraction(5,16),'无法确定':Fraction(3,8)})

    def test_manifest_lineage_reproducibility_and_preservation(self):
        immutable = set(self.base) - {'kind','generator_sha256','base_manifest_sha256','files','sampling'}
        for field in immutable:
            self.assertEqual(self.base[field], self.manifest[field])
        self.assertEqual(self.manifest['base_manifest_sha256'], hashlib.sha256((BASE/'manifest.json').read_bytes()).hexdigest())
        generator = Path(__file__).with_name('prepare_information_or_focus.py')
        self.assertEqual(self.manifest['generator_sha256'], hashlib.sha256(generator.read_bytes()).hexdigest())
        with self.assertRaises(FileExistsError):
            prepare(self.out)
        second = Path(self.temp.name) / 'regen'
        prepare(second)
        for name in [*self.base['files'], 'README.md','manifest.json']:
            self.assertEqual((self.out/name).read_bytes(), (second/name).read_bytes())


if __name__ == '__main__':
    unittest.main()
