import json
import tempfile
import unittest
from pathlib import Path
from score_cohort_balance import bind_source, summarize

class SemanticScoring(unittest.TestCase):
    def fixture(self,directory,task='size',fold='dev'):
        root=Path('data/reasoning-cohort-balance/v1');m=json.loads((root/'manifest.json').read_bytes())
        manifest=Path(directory)/'manifest.json';manifest.write_bytes((root/'manifest.json').read_bytes())
        relative=f'{task}/{fold}.direct.jsonl';source=Path(directory)/relative;source.parent.mkdir();source.write_bytes((root/relative).read_bytes())
        key=str(source.resolve());report=dict(cases=key,model='model',answer_format='direct',sha256={key:m['files'][relative]['sha256'],'training':m['files'][f'{task}/train.direct.jsonl']['sha256'],'model':'a'*64,'persona':m['files']['persona.json']['sha256']},results=[])
        for line in source.read_text(encoding='utf-8').splitlines():
            r=json.loads(line)
            report['results'].append(dict(case=dict(id=r['id'],question=r['question'],answer=r['answer']),generated='答案：'+r['answer']+'。',predicted=r['answer'],correct=True,stop_reason='stop'))
        return source,manifest,report,m
    def test_all_geometries_and_strict_stop(self):
        for task,fold,n in [('size','train',1600),('size','dev',24),('size','dev-shared',192),('information','train',1792),('information','dev',640)]:
            with self.subTest(task=task,fold=fold),tempfile.TemporaryDirectory() as d:
                s,m,r,_=self.fixture(d,task,fold);rows,_,_=bind_source(s,m,r,task)
                score=summarize(rows,r)
                self.assertEqual(score['accuracy'],[n,n]);self.assertEqual(score['macro_recall'],1)
                self.assertEqual(score['minimum_semantic_cohort_accuracy'],1)
                if task=='information':self.assertEqual(score['negation_pairs_all_correct'],[n//2,n//2])
                first=r['results'][0];first.update(stop_reason='length',predicted='',correct=False)
                self.assertEqual(summarize(rows,r)['accuracy'],[n-1,n])
    def test_wrong_training_reference_partial_and_source(self):
        with tempfile.TemporaryDirectory() as d:
            s,m,r,meta=self.fixture(d,'size','train')
            r['sha256']['training']=meta['files']['information/train.direct.jsonl']['sha256']
            with self.assertRaises(ValueError):bind_source(s,m,r,'size')
        with tempfile.TemporaryDirectory() as d:
            s,m,r,_=self.fixture(d);rows,_,_=bind_source(s,m,r,'size');r['results'].pop()
            with self.assertRaises(ValueError):summarize(rows,r)
            s.write_bytes(s.read_bytes()+b'\n')
            with self.assertRaises(ValueError):bind_source(s,m,r,'size')
    def test_minority_class_not_hidden_by_majority(self):
        with tempfile.TemporaryDirectory() as d:
            s,m,r,_=self.fixture(d,'size','train');rows,_,_=bind_source(s,m,r,'size')
            for result in r['results']:
                result.update(generated='答案：无法确定。',predicted='无法确定',correct=result['case']['answer']=='无法确定')
            score=summarize(rows,r)
            self.assertEqual(score['accuracy'],[1520,1600])
            self.assertEqual(score['minimum_class_recall'],0)
            self.assertAlmostEqual(score['macro_recall'],1/3)
    def test_rare_semantic_failure_visible_under_high_overall_score(self):
        with tempfile.TemporaryDirectory() as d:
            s,m,r,_=self.fixture(d,'information','dev');rows,_,_=bind_source(s,m,r,'information')
            for row,result in zip(rows,r['results']):
                if row['contrast_kind']=='not-inside':result.update(generated='答案：无法确定。',predicted='无法确定',correct=False)
            score=summarize(rows,r)
            self.assertEqual(score['accuracy'],[608,640])
            self.assertEqual(score['minimum_semantic_cohort_accuracy'],0)
            self.assertEqual(score['negation_pairs_all_correct'],[304,320])
    def test_holdout_refused(self):
        for task in ('size','information'):
            with tempfile.TemporaryDirectory() as d:
                s,m,r,_=self.fixture(d,task,'holdout')
                with self.assertRaises(ValueError):bind_source(s,m,r,task)
if __name__=='__main__':unittest.main()
