import collections
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest
import build_pinyin_curriculum as b


class PinyinTests(unittest.TestCase):
    def test_boundaries_are_conservative(self):
        for reading,initial,final in [('bā','b','a'),('míng','m','ing'),('chuán','ch','uan'),('nǚ','n','ü'),('lüè','l','üe')]:
            parsed,reason=b.parse_reading(reading)
            self.assertEqual(parsed,(initial,final));self.assertIsNone(reason)
        for reading in ['yi','yī','wǒ','ā','zī','chī','rì','jū','qǔ','xué','ma','ń','mǎá']:
            self.assertIsNone(b.parse_reading(reading)[0],reading)

    def test_full_candidate_independent_raw_source_oracle(self):
        rows=b.read_jsonl(b.FACTS); raw=json.loads(b.RAW.read_text(encoding='utf-8-sig'))
        candidates,excluded=b.build_rows(rows,b.sha(b.FACTS),b.sha(b.RAW))
        actual_dir=b.ROOT/'data/pinyin-balanced-candidate-v1'
        self.assertEqual(b.read_jsonl(actual_dir/'train.candidate.jsonl'),candidates)
        self.assertEqual(b.read_jsonl(actual_dir/'excluded.jsonl'),excluded)
        self.assertEqual(len(candidates),5006)
        self.assertEqual(len(excluded),715)
        # Independent parser: precomposed-vowel translation, no Unicode NFD,
        # no generator parsing helpers or generator oracle calls.
        marked='āáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜ'
        bare='aaaaooooeeeeiiiiuuuuüüüü'
        table=str.maketrans(marked,bare)
        initial_re=re.compile(r'^(zh|ch|sh|[bpmfdtnlgkhjqxrzc s])(.+)$'.replace(' ',''))
        groups=collections.defaultdict(list)
        for r in raw:groups[r['word']].append(r)
        originals={r['id']:r for r in rows}
        expected_chars=set()
        for r in rows:
            if r['category']!='character_pronunciation':continue
            pron=r['messages'][1]['content'][:-1]
            if sum(c in marked for c in pron)!=1:continue
            match=initial_re.fullmatch(pron.translate(table))
            if not match:continue
            ini,fin=match.groups()
            if ini in {'j','q','x'} and fin.startswith('u'):continue
            if ini in {'z','c','s','zh','ch','sh','r'} and fin=='i':continue
            if fin not in set('a o e ai ei ao ou an en ang eng ong ia ie iao iu ian in iang ing iong ua uo uai ui uan un uang ueng u ü üe üan ün i'.split()):continue
            expected_chars.add(r['character'])
        self.assertEqual({r['character'] for r in candidates},expected_chars)
        all_pron_chars={r['character'] for r in rows if r['category']=='character_pronunciation'}
        self.assertEqual({r['character'] for r in excluded},all_pron_chars-expected_chars)
        for r in candidates:
            src=originals[r['source_fact_id']]; char=r['character']; pron=r['provided_reading']
            self.assertEqual(src['messages'][1]['content'],pron+'。')
            source=groups[char]
            self.assertEqual({x['pinyin'].replace('ɡ','g') for x in source},{pron})
            self.assertFalse(any('另见' in x.get('explanation','')+x.get('more','') for x in source))
            ini,fin=initial_re.fullmatch(pron.translate(table)).groups()
            expected=ini if r['category']=='pinyin_initial' else fin
            self.assertEqual(r['messages'][1]['content'],expected+'。')
            self.assertIn(pron,r['messages'][0]['content'])
            self.assertIn('所给拼音',r['messages'][0]['content'])
            self.assertEqual(r['fact_id'],src['id'])
        self.assertEqual(collections.Counter(r['category'] for r in candidates),dict(pinyin_initial=2503,pinyin_final=2503))

    def test_manifest_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'candidate'; report=b.build_course(out)
            self.assertEqual(report['rows'],5006)
            self.assertEqual(report['unique_characters'],2503)
            self.assertFalse(report['training_ready'])
            self.assertEqual(report['files']['train.candidate.jsonl']['sha256'],b.sha(out/'train.candidate.jsonl'))
            with self.assertRaises(FileExistsError):b.build_course(out)


if __name__=='__main__':unittest.main()
