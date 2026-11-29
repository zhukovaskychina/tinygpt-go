"""Independent finite-world tests; no model execution or held predictions."""
import collections
import itertools
import json
import unittest
import prepare_semantic_contrast as subject


class SemanticContrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data,cls.assignment=subject.build_rows()

    def test_geometry_and_classes(self):
        expected={'size':{'train':(1600,(40,40,1520)),'dev':(24,(8,8,8)),'dev-shared':(192,(0,0,192)),'holdout':(24,(8,8,8))},
                  'information':{'train':(1792,(576,576,640)),'dev':(640,(192,192,256)),'holdout':(640,(192,192,256))}}
        for task,folds in expected.items():
            for fold,(n,counts) in folds.items():
                rows=self.data[task][fold]
                self.assertEqual(len(rows),n)
                self.assertEqual(len({r['question'] for r in rows}),n)
                self.assertEqual(len({r['id'] for r in rows}),n)
                c=collections.Counter(r['answer'] for r in rows)
                self.assertEqual(tuple(c[k] for k in ('是','否','无法确定')),counts)

    def test_independent_oracles(self):
        places=self.assignment['places']+['OTHER']
        for task,folds in self.data.items():
            for rows in folds.values():
                for r in rows:
                    w=json.loads(r['semantic_scene'])[1]
                    if task=='information':
                        constraint=w[r['query_subject']]
                        possible=[p for p in places if (not constraint['allowed'] or p in constraint['allowed']) and p not in constraint['excluded']]
                        truth=[(p==r['query_object']) != r['question_negated'] for p in possible]
                        gold='是' if all(truth) else '否' if not any(truth) else '无法确定'
                    else:
                        # Enumerate all strict total orders extending this single edge.
                        names=sorted(set(sum(w,[])+[r['query_subject'],r['query_object']]))
                        truth=[]
                        for order in itertools.permutations(names):
                            rank={a:i for i,a in enumerate(order)}
                            if all(rank[a]>rank[b] for a,b in w):
                                truth.append(rank[r['query_subject']]>rank[r['query_object']])
                        gold='是' if all(truth) else '否' if not any(truth) else '无法确定'
                    self.assertEqual(r['answer'],gold,r['id'])

    def test_old_questions_are_literal_semantic_subsets(self):
        for task in ('size','information'):
            for fold in ('train','dev','holdout'):
                old=subject.old_rows(task,fold)
                new={r['question']:r for r in self.data[task][fold]}
                for r in old:
                    self.assertIn(r['question'],new)
                    for key in ('answer','facts','rules','semantic_scene','question_negated'):
                        self.assertEqual(r[key],new[r['question']][key])

    def test_split_worlds_and_source_components(self):
        for task,folds in self.data.items():
            seen=set();seen_parents=set();seen_groups=set()
            for fold in ('train','dev','holdout'):
                rows=folds[fold]+(folds.get('dev-shared',[]) if fold=='dev' else [])
                worlds={r['semantic_scene'] for r in rows}
                parents={r['parent_id'] for r in rows};groups={r['group'] for r in rows}
                self.assertFalse(seen & worlds)
                self.assertFalse(seen_parents & parents)
                self.assertFalse(seen_groups & groups)
                seen |= worlds
                seen_parents |= parents;seen_groups |= groups
            for rows in folds.values():
                # Independently union parent nodes whenever literal worlds overlap.
                parents={r['parent_id']:r['parent_id'] for r in rows}
                def find(a):
                    while parents[a]!=a:a=parents[a]
                    return a
                owners={}
                for r in rows:
                    p=find(r['parent_id']);w=r['semantic_scene']
                    if w in owners:parents[p]=find(owners[w])
                    else:owners[w]=p
                root_to_group={};group_to_root={}
                for r in rows:
                    root=find(r['parent_id']);group=r['group']
                    self.assertEqual(root_to_group.setdefault(root,group),group)
                    self.assertEqual(group_to_root.setdefault(group,root),root)

    def test_hard_negatives_and_effective_sampling(self):
        counts=collections.Counter()
        for r in self.data['size']['train']:
            if r['answer']=='无法确定':
                edge=json.loads(r['semantic_scene'])[1][0]
                counts[len(set(edge)&{r['query_subject'],r['query_object']})]+=1
        self.assertEqual(counts,{1:640,0:880})
        categories=collections.defaultdict(set)
        for r in self.data['size']['train']:categories[r['category']].add(r['answer'])
        self.assertEqual(len(categories),3)
        self.assertTrue(all(len(v)==1 for v in categories.values()))
        self.assertEqual(set.union(*categories.values()),{'是','否','无法确定'})

    def test_every_location_pair_has_direct_discrimination(self):
        pairs=set()
        for r in self.data['information']['train']:
            state=json.loads(r['semantic_scene'])[1][r['query_subject']]
            if len(state['allowed'])==1 and r['query_object']!=state['allowed'][0]:
                self.assertEqual(r['answer'],'是' if r['question_negated'] else '否')
                pairs.add(tuple(sorted([state['allowed'][0],r['query_object']])))
        self.assertEqual(pairs,set(itertools.combinations(sorted(self.assignment['places']),2)))

if __name__=='__main__':unittest.main()
