import json
import tempfile
import unittest
from pathlib import Path

import build_tang300_course as tang

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/elementary-comprehensive-sources-v1'


class TangCourseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.converter = tang.Converter(SOURCE / 'TSPhrases.txt', SOURCE / 'TSCharacters.txt')
        cls.source = json.loads((SOURCE / 'tangshisanbaishou.traditional.json').read_text(encoding='utf-8'))

    def test_all_entries_full_text_and_long_poem_preserved(self):
        poems = tang.prepare_poems(self.source, self.converter)
        self.assertEqual(len(poems), 320)
        self.assertEqual(len({p['poem_id'] for p in poems}), 320)
        source_rows = [r for section in self.source['content'] for r in section['content']]
        self.assertEqual([p['source_paragraphs'] for p in poems], [r['paragraphs'] for r in source_rows])
        long = next(p for p in poems if p['title'] == '长恨歌')
        self.assertGreater(len(long['body']), 850)
        self.assertTrue(long['body'].startswith('汉皇重色思倾国'))
        self.assertTrue(long['body'].endswith('此恨绵绵无绝期。'))
        train, evaluation = tang.build_rows(poems)
        self.assertEqual(len(train), 1280)
        self.assertEqual(len(evaluation), 320)
        for p in poems:
            rows = [r for r in train if r['poem_id'] == p['poem_id']]
            self.assertEqual(len(rows), 4)
            self.assertTrue(all(r['messages'][1]['content'] == p['body'] for r in rows))
            ev = next(r for r in evaluation if r['poem_id'] == p['poem_id'])
            self.assertNotIn(ev['messages'][0]['content'], {r['messages'][0]['content'] for r in rows})
            self.assertEqual(ev['evaluation_kind'], 'seen_text_memory_unseen_wording')

    def test_static_quiet_night_and_editorial_notes(self):
        poems = tang.prepare_poems(self.source, self.converter)
        p = next(p for p in poems if p['title'] == '静夜思')
        self.assertEqual(p['body'], '床前明月光，疑是地上霜。举头望明月，低头思故乡。')
        self.assertTrue(p['normalizations'])
        p = next(p for p in poems if p['title'] == '山中送别')
        self.assertTrue(p['editorial_notes'])
        self.assertNotIn('一作', p['body'])
        self.assertNotIn('(', p['body'])

    def test_natural_queries_disambiguate_same_author_title(self):
        poems = tang.prepare_poems(self.source, self.converter)
        train, ev = tang.build_rows(poems)
        prompts = {}
        for row in train + ev:
            prompt = row['messages'][0]['content']
            self.assertNotIn('【', prompt)
            self.assertNotIn(row['poem_id'], prompt)
            self.assertNotIn('\n', row['messages'][1]['content'])
            if prompt in prompts:
                self.assertEqual(prompts[prompt], row['messages'][1]['content'])
            prompts[prompt] = row['messages'][1]['content']
        conflict = [p for p in poems if p['title'] == '隋宫' and p['author'] == '李商隐']
        self.assertEqual(len(conflict), 2)
        self.assertEqual({p['query_name'] for p in conflict}, {'李商隐的七言绝句《隋宫》', '李商隐的七言律诗《隋宫》'})

    def test_frozen_outputs_and_oov_are_reported_not_filtered(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'course'
            vocab = Path(tmp) / 'vocab.json'
            vocab.write_text('{"vocabulary":"床前明月光"}', encoding='utf-8')
            report = tang.build_course(SOURCE / 'tangshisanbaishou.traditional.json', SOURCE / 'TSPhrases.txt', SOURCE / 'TSCharacters.txt', out, vocab_json=vocab)
            self.assertEqual(report['source_entries'], 320)
            self.assertEqual(report['coverage']['entries_with_full_text_train'], 320)
            self.assertGreater(report['vocabulary']['course_oov_unique'], 0)
            self.assertEqual(report['required_context'], 2048)
            self.assertFalse(report['training_ready'])
            with self.assertRaises(FileExistsError):
                tang.build_course(SOURCE / 'tangshisanbaishou.traditional.json', SOURCE / 'TSPhrases.txt', SOURCE / 'TSCharacters.txt', out)

    def test_duplicate_source_entries_keep_stable_unique_ids(self):
        original = self.source['content'][0]['content'][0]
        source = {'content': [{'type': self.source['content'][0]['type'], 'content': [original, original]}]}
        one = tang.prepare_poems(source, self.converter)
        two = tang.prepare_poems(source, self.converter)
        self.assertEqual(len(one), 2)
        self.assertEqual(len({p['poem_id'] for p in one}), 2)
        self.assertEqual([p['poem_id'] for p in one], [p['poem_id'] for p in two])
        self.assertEqual(one[0]['body'], one[1]['body'])


if __name__ == '__main__':
    unittest.main()
