import json
import tempfile
import unittest
from pathlib import Path
from score_size_views import bind_source, summarize


class SizeViewScoreTests(unittest.TestCase):
    def fixture(self,directory,split='train'):
        root=Path(__file__).resolve().parents[1]/'data/reasoning-single-fact-size-views/v1'
        manifest=Path(directory)/'manifest.json';manifest.write_bytes((root/'manifest.json').read_bytes());m=json.loads(manifest.read_bytes())
        relative=f'size/{split}.direct.jsonl';source=Path(directory)/relative;source.parent.mkdir();source.write_bytes((root/relative).read_bytes())
        key=str(source.resolve());report=dict(cases=key,model='model',answer_format='direct',sha256={key:m['files'][relative]['sha256'],'training':m['files']['size/train.direct.jsonl']['sha256'],'model':'a'*64,'persona':m['files']['persona.json']['sha256']},results=[])
        rows=[json.loads(x) for x in source.read_text(encoding='utf-8').splitlines()]
        for r in rows:report['results'].append(dict(case=dict(id=r['id'],question=r['question'],answer=r['answer']),generated='答案：'+r['answer']+'。',predicted=r['answer'],correct=True,stop_reason='stop'))
        return source,manifest,report

    def test_view_count_is_not_logical_count_and_one_bad_view_fails_family(self):
        for split,n,logical in (('train',720,120),('dev',24,24)):
            with self.subTest(split=split),tempfile.TemporaryDirectory() as directory:
                source,manifest,report=self.fixture(directory,split);rows,_,_=bind_source(source,manifest,report)
                score=summarize(rows,report);self.assertEqual(score['accuracy'],[n,n]);self.assertEqual(score['logical_questions_all_views_correct'],[logical,logical])
                report['results'][0].update(stop_reason='length',predicted='',correct=False)
                score=summarize(rows,report);self.assertEqual(score['accuracy'],[n-1,n]);self.assertEqual(score['logical_questions_all_views_correct'],[logical-1,logical])

    def test_wrong_original_training_cannot_hide_in_train_cases_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report=self.fixture(directory)
            m=json.loads((Path(__file__).resolve().parents[1]/'data/reasoning-single-fact/v1/manifest.json').read_bytes())
            report['sha256']['training']=m['files']['size/train.direct.jsonl']['sha256']
            with self.assertRaises(ValueError):bind_source(source,manifest,report)

    def test_partial_and_mutated_source_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report=self.fixture(directory,'dev');rows,_,_=bind_source(source,manifest,report)
            report['results'].pop()
            with self.assertRaises(ValueError):summarize(rows,report)
            source.write_bytes(source.read_bytes()+b'\n')
            with self.assertRaises(ValueError):bind_source(source,manifest,report)

    def test_holdout_disabled(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report=self.fixture(directory,'holdout')
            with self.assertRaises(ValueError):bind_source(source,manifest,report)


if __name__=='__main__':unittest.main()
