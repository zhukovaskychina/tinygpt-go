import collections
import copy
import gzip
import json
from pathlib import Path
import tempfile
import unittest
import prepare_babi_zh_stage12 as p
import audit_babi_zh_stage12 as audit
from prepare_babi_counterfactual import counterfactuals, atomic_row, facts_of, merge_related_groups, root_scene, world_key, load_root_scenes


class CounterfactualTests(unittest.TestCase):
    def test_reference_rejects_ambiguity_and_official_test(self):
        a,b=list(p.DOMAIN)[:2]
        facts=[p.Fact('in','甲兔',places=(a,))]
        row=p.make_record(9,1,2,facts,'甲兔',a,'是',1,facts,{})
        row['source_split']='official-train'
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'reference.jsonl.gz'
            def write(rows):
                with gzip.open(path,'wt',encoding='utf-8') as handle:
                    for value in rows:handle.write(json.dumps(value,ensure_ascii=False)+'\n')
            write([row])
            self.assertEqual(load_root_scenes(path),{row['fact_scene']:world_key('information',facts)})
            changed=copy.deepcopy(row);changed['facts']=[p.Fact('in','甲兔',places=(b,)).text()]
            write([row,changed])
            with self.assertRaises(ValueError):load_root_scenes(path)
            changed['source_split']='official-test';write([changed])
            with self.assertRaises(ValueError):load_root_scenes(path)

    def test_original_root_uses_same_key_as_old_exclusion(self):
        a,b=list(p.DOMAIN)[:2]
        original=[p.Fact('or','甲兔',places=(a,b))]
        parent=p.make_record(10,1,2,original,'甲兔',a,'无法确定',1,[],{})
        parent['facts']=[p.Fact('or','甲兔',places=(a,b)).text(),p.Fact('not','甲兔',places=(b,)).text()]
        parent['curriculum_step']=2
        expected=world_key('information',original)
        roots={parent['root_source_world']:expected}
        parent['official_root_semantic_scene']=root_scene(parent,roots)
        rows=counterfactuals(parent)
        self.assertTrue(all(row['root_semantic_scene']==expected for row in rows))
        self.assertTrue(all(expected in {row['semantic_scene'],row['root_semantic_scene'],row['parent_semantic_scene']} for row in rows))
        with self.assertRaises(ValueError):root_scene(parent,{})

    def test_size_flip_preserves_real_depth(self):
        facts=[p.Fact('edge','甲球','乙球'),p.Fact('edge','乙球','丙球')]
        row=p.make_record(18,1,3,facts,'甲球','丙球','是',2,facts,{})
        original=copy.deepcopy(row)
        rows=counterfactuals(row)
        self.assertEqual(len(rows),4)
        self.assertEqual({r['answer'] for r in rows},{'是','否'})
        for r in rows:
            self.assertEqual(audit.size_judge(r),(r['answer'],2))
            self.assertEqual({r['query_subject'],r['query_object']},{'甲球','丙球'})
            self.assertEqual(r['root_source_world'],row['root_source_world'])
        self.assertEqual(row,original)
        by_query=collections.defaultdict(collections.Counter)
        for r in rows:by_query[r['query_subject'],r['query_object']][r['answer']]+=1
        self.assertTrue(all(v=={'是':1,'否':1} for v in by_query.values()))

    def test_information_balances_identical_queries(self):
        a,b,c=list(p.DOMAIN)[:3]
        facts=[p.Fact('or','甲兔',places=(a,b)),p.Fact('not','甲兔',places=(b,)),p.Fact('in','乙兔',places=(c,))]
        row=p.make_record(10,1,3,facts,'甲兔',a,'是',2,facts[:2],{})
        rows=counterfactuals(row)
        self.assertEqual(len(rows),12)
        self.assertEqual(collections.Counter(r['answer'] for r in rows),{'是':4,'否':4,'无法确定':4})
        by_query=collections.defaultdict(collections.Counter)
        for r in rows:
            by_query[r['query_subject'],r['query_object'],r['question_negated']][r['answer']]+=1
            got=audit.information_judge(audit.info_facts(r),r['query_subject'],r['query_object'],r['question_negated'],p.DOMAIN)
            self.assertEqual(got,r['answer'])
        self.assertTrue(all(v=={'是':1,'否':1,'无法确定':1} for v in by_query.values()))
        self.assertEqual({r['support_fact_count'] for r in rows if r['answer']!='无法确定'},{1,2})
        atomic=[atomic_row(r) for r in rows]
        for source,renamed in zip(rows,atomic):
            self.assertEqual(source['answer'],renamed['answer'])
            self.assertEqual(source['group'],renamed['group'])
            self.assertEqual(len(renamed['query_subject']),1)
            self.assertEqual(len(renamed['query_object']),1)
        self.assertEqual(len({r['question'] for r in atomic}),12)

    def test_related_worlds_merge_groups(self):
        rows=[dict(source_story_group=s,semantic_scene='shared',fact_scene='f',root_source_world=s,root_semantic_scene=s,parent_semantic_scene=s,split='train') for s in ('one','two')]
        merge_related_groups({'train':rows})
        self.assertEqual(rows[0]['group'],rows[1]['group'])
        rows[1]['split']='dev'
        with self.assertRaises(ValueError):merge_related_groups({'mixed':rows})


if __name__=='__main__':unittest.main()
