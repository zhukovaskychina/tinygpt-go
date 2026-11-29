import json
import tempfile
import unittest
from pathlib import Path
from score_single_fact import bind_source, summarize


class SingleFactScoreTests(unittest.TestCase):
    def fixture(self,directory,task='size',split='dev'):
        root=Path(__file__).resolve().parents[1]/'data/reasoning-single-fact/v1'
        manifest=Path(directory)/'manifest.json';manifest.write_bytes((root/'manifest.json').read_bytes());m=json.loads(manifest.read_bytes())
        relative=f'{task}/{split}.direct.jsonl';source=Path(directory)/relative;source.parent.mkdir();source.write_bytes((root/relative).read_bytes())
        key=str(source.resolve());report=dict(cases=key,model='model',answer_format='direct',sha256={key:m['files'][relative]['sha256'],'training':m['files'][f'{task}/train.direct.jsonl']['sha256'],'model':'a'*64,'persona':m['files']['persona.json']['sha256']},results=[])
        rows=[json.loads(x) for x in source.read_text(encoding='utf-8').splitlines()]
        for r in rows:report['results'].append(dict(case=dict(id=r['id'],question=r['question'],answer=r['answer']),generated='答案：'+r['answer']+'。',predicted=r['answer'],correct=True,stop_reason='stop'))
        return source,manifest,report,m

    def test_complete_actual_geometries_and_invalid_stop(self):
        for task,split,n in (('size','train',120),('size','dev',24),('information','train',192),('information','dev',96)):
            with self.subTest(task=task,split=split),tempfile.TemporaryDirectory() as directory:
                source,manifest,report,_=self.fixture(directory,task,split)
                rows,entry,_=bind_source(source,manifest,report,task)
                self.assertEqual(len(rows),n);self.assertEqual(summarize(rows,report)['accuracy'],[n,n])
                r=report['results'][0];r.update(stop_reason='length',predicted='',correct=False)
                score=summarize(rows,report);self.assertEqual(score['accuracy'],[n-1,n])
                self.assertEqual(score['complete_parent_cohorts'][0],len(entry['parent_ids'])-1)

    def test_wrong_training_task_cannot_hide_behind_cases_hash(self):
        for task,other in (('size','information'),('information','size')):
            with self.subTest(task=task),tempfile.TemporaryDirectory() as directory:
                source,manifest,report,m=self.fixture(directory,task,'train')
                report['sha256']['training']=m['files'][f'{other}/train.direct.jsonl']['sha256']
                with self.assertRaises(ValueError):bind_source(source,manifest,report,task)

    def test_partial_results_source_mutation_and_wrong_task_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report,_=self.fixture(directory)
            rows,_,_=bind_source(source,manifest,report,'size');report['results'].pop()
            with self.assertRaises(ValueError):summarize(rows,report)
            with self.assertRaises(ValueError):bind_source(source,manifest,report,'information')
            source.write_bytes(source.read_bytes()+b'\n')
            with self.assertRaises(ValueError):bind_source(source,manifest,report,'size')

    def test_no_holdout_scoring_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report,_=self.fixture(directory,'information','holdout')
            with self.assertRaises(ValueError):bind_source(source,manifest,report,'information')


if __name__=='__main__':unittest.main()
