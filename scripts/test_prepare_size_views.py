import collections
import copy
import json
import tempfile
import unittest
from pathlib import Path
from prepare_size_views import make_views, prepare


class SizeViewTests(unittest.TestCase):
    def source(self,split='train'):
        path=Path(__file__).resolve().parents[1]/f'data/reasoning-single-fact/v1/size/{split}.direct.jsonl'
        return [json.loads(x) for x in path.read_text(encoding='utf-8-sig').splitlines()]

    def test_six_views_preserve_semantics_and_source_families(self):
        original=self.source();before=copy.deepcopy(original);views=make_views(original)
        self.assertEqual(original,before);self.assertEqual(len(views),720)
        self.assertEqual(len({r['id'] for r in views}),720);self.assertEqual(len({r['question'] for r in views}),720)
        self.assertEqual(collections.Counter(r['source_logical_id'] for r in views),{r['id']:6 for r in original})
        source={r['id']:r for r in original}
        for r in views:
            base=source[r['source_logical_id']]
            for key in ('facts','answer','query_subject','query_object','question_negated','support','counterfactual_group','parent_id','group','fact_scene','semantic_scene','split'):
                self.assertEqual(r[key],base[key])
            query=base['query_subject']+'比'+base['query_object']+'大吗？';fact=base['facts'][0]
            self.assertEqual(r['question'].count(query),1);self.assertEqual(r['question'].count(fact),1)
            self.assertNotIn('\n',r['question']);self.assertNotIn('答案：',r['question'])
            self.assertEqual(r['messages'],[dict(role='user',content=r['question']),base['messages'][1]])
            greater,lesser=fact.removesuffix('大。').split('比')
            answer='是' if (r['query_subject'],r['query_object'])==(greater,lesser) else '否' if (r['query_object'],r['query_subject'])==(greater,lesser) else '无法确定'
            self.assertEqual(answer,r['answer'])
        self.assertEqual(sorted(collections.Counter(r['group'] for r in views).values()),[252,468])

    def test_literal_frames_and_cross_fold_boundaries(self):
        rows=self.source();v=make_views(rows[:1]);base=rows[0];fact=base['facts'][0];query=base['query_subject']+'比'+base['query_object']+'大吗？';prefix='请根据已知信息回答。'
        self.assertEqual([r['question'] for r in v],[base['question'],prefix+base['question'],'已知：'+fact+'问：'+query,prefix+'已知：'+fact+'问：'+query,'问：'+query+'已知：'+fact,prefix+'问：'+query+'已知：'+fact])
        full=make_views(rows);questions={r['question'] for r in full};worlds={r['semantic_scene'] for r in full}
        for split in ('dev','holdout'):
            other=self.source(split)
            self.assertFalse(questions&{r['question'] for r in other});self.assertFalse(worlds&{r['semantic_scene'] for r in other})

    def test_reject_inconsistent_source_frame(self):
        row=self.source()[0];row['question']='错误题面'
        with self.assertRaises(ValueError):make_views([row])

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)/'existing';out.mkdir();(out/'keep').write_text('keep')
            with self.assertRaises(FileExistsError):prepare(out)
            self.assertEqual((out/'keep').read_text(),'keep')


if __name__=='__main__':unittest.main()
