import unittest
import audit_babi_zh_stage12 as audit
import prepare_babi_zh_stage12 as p
from prepare_size_threeway import construct_worlds, merge_components, make_rows, structural_baselines


class ThreeWayTests(unittest.TestCase):
    def test_known_depth_unknown_mentions_and_equal_fact_count(self):
        a,b,c,d=list(p.OBJECTS.values())[:4]
        cases=[([p.Fact('edge',a,b)],1),
               ([p.Fact('edge',a,c),p.Fact('edge',c,b)],2),
               ([p.Fact('edge',a,c),p.Fact('edge',c,b),p.Fact('edge',a,d),p.Fact('edge',d,b)],2)]
        for facts,depth in cases:
            with self.subTest(depth=depth,facts=len(facts)):
                result=construct_worlds(facts,a,b,depth,'unit-key')
                self.assertIsNotNone(result)
                worlds,trace=result
                self.assertEqual(len({len(world) for world in worlds}),1)
                self.assertEqual(len({frozenset(x for f in world for x in (f.a,f.b)) for world in worlds}),1)
                self.assertTrue({a,b} <= {x for f in worlds[2] for x in (f.a,f.b)})
                degrees=[]
                for world in worlds:
                    nodes={x for f in world for x in (f.a,f.b)}
                    self.assertTrue(all(len(node)==2 for node in nodes))
                    degrees.append(tuple((node,sum(f.b==node for f in world),sum(f.a==node for f in world)) for node in sorted(nodes)))
                self.assertEqual(len(set(degrees)),1)
                x,y=trace['unknown_swap'];swap=lambda name:y if name==x else x if name==y else name
                self.assertEqual({(swap(f.a),swap(f.b)) for f in worlds[0]},{(f.a,f.b) for f in worlds[2]})
                for index,world in enumerate(worlds):
                    expected=('是','否','无法确定')[index]
                    row=dict(id='unit',facts=[f.text() for f in world],question=f'{a}比{b}大吗？',query_subject=a,query_object=b)
                    self.assertEqual(audit.size_judge(row),(expected,depth if index<2 else None))
                self.assertEqual(result,construct_worlds(facts,a,b,depth,'unit-key'))

    def test_full_cohort_filter_and_search_budget(self):
        a,b=list(p.OBJECTS.values())[:2];calls=[]
        def reject(worlds):
            calls.append(worlds);return False
        result=construct_worlds([p.Fact('edge',a,b)],a,b,1,'reject',accept=reject,max_candidates=3)
        self.assertIsNone(result)
        self.assertEqual(len(calls),3)

    def test_source_group_cannot_cross_splits_without_shared_world(self):
        rows=[]
        for split in ('train','dev'):
            rows.append(dict(source_group='same',split=split,semantic_scene=split+'/current',
                             root_semantic_scene=split+'/root-open',root_source_world=split+'/root',
                             parent_semantic_scene=split+'/parent',source_parent_worlds=[split+'/source']))
        with self.assertRaises(ValueError):merge_components({'fixture':rows})

    def test_unknown_null_and_structural_baselines(self):
        a,b=list(p.OBJECTS.values())[:2];facts=[p.Fact('edge',a,b)]
        parent=p.make_record(18,1,2,facts,a,b,'是',1,facts,{})
        parent.update(counterfactual_group='fixture',semantic_scene=parent['fact_scene'],root_semantic_scene=parent['fact_scene'])
        worlds,trace=construct_worlds(facts,a,b,1,'rows')
        rows=make_rows(parent,[parent],worlds,trace)
        self.assertEqual(len(rows),6)
        for row in rows:
            if row['answer']=='无法确定':
                self.assertIsNone(row['proof_depth']);self.assertIsNone(row['support_fact_count'])
        self.assertTrue(all(bound==[2,6] for bound in structural_baselines(rows).values()))


if __name__=='__main__':unittest.main()
