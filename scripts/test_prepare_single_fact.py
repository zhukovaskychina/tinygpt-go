import collections
import re
import tempfile
import unittest
from pathlib import Path
from prepare_single_fact import build_rows, prepare


def independent_world(row):
    if row['task']=='size':
        return ('size',tuple(sorted(tuple(re.fullmatch(r'(.+)比(.+)大。',f).groups()) for f in row['facts'])))
    fact=row['facts'][0].removesuffix('。')
    if '只能在' in fact:
        actor,places=fact.split('只能在');allowed=tuple(sorted(places.split('或')))
    else:
        actor,place=fact.split('在');allowed=(place,)
    return ('information',actor,allowed)


class SingleFactTests(unittest.TestCase):
    def test_geometry_unique_prompts_and_cross_fold_worlds(self):
        data,assignment=build_rows()
        self.assertEqual(data,build_rows()[0])
        expected={'size':(120,24,24),'information':(192,96,96)}
        ids=set()
        for task,folds in data.items():
            prior_worlds=set();prior_questions=set();prior_groups=set()
            for split,n in zip(('train','dev','holdout'),expected[task]):
                rows=folds[split];self.assertEqual(len(rows),n)
                self.assertEqual(collections.Counter(r['answer'] for r in rows),dict.fromkeys(('是','否','无法确定'),n//3))
                self.assertEqual(len({r['question'] for r in rows}),n)
                worlds={independent_world(r) for r in rows};questions={r['question'] for r in rows};groups={r['group'] for r in rows}
                self.assertFalse(prior_worlds&worlds);self.assertFalse(prior_questions&questions);self.assertFalse(prior_groups&groups)
                prior_worlds|=worlds;prior_questions|=questions;prior_groups|=groups
                parents=collections.Counter(r['counterfactual_group'] for r in rows)
                self.assertEqual(set(parents.values()),{6 if task=='size' else 12})
                for r in rows:
                    self.assertNotIn(r['id'],ids);ids.add(r['id'])
                    self.assertEqual(r['messages'],[dict(role='user',content=r['question']),dict(role='assistant',content='答案：'+r['answer']+'。')])
                    self.assertEqual(r['split'],split);self.assertEqual(r['answer_format'],'direct');self.assertEqual(len(r['facts']),1)
                    self.assertEqual(r['support'],[] if r['answer']=='无法确定' else r['facts'])
                if task=='size':self.assertLessEqual(len(groups),len(parents)//2)
        self.assertEqual(len(ids),552)
        self.assertEqual(len(assignment['size_pairs']['train']),20)

    def test_labels_from_independent_graph_and_open_world_enumeration(self):
        data,_=build_rows()
        for task,folds in data.items():
            for rows in folds.values():
                for r in rows:
                    query=r['question'].rsplit('。',1)[-1]
                    if task=='size':
                        a,b=re.fullmatch(r'(.+)比(.+)大吗？',query).groups()
                        names=sorted({a,b}|{v for edge in independent_world(r)[1] for v in edge})
                        reach={(x,y):False for x in names for y in names}
                        for x,y in independent_world(r)[1]:reach[x,y]=True
                        for k in names:
                            for x in names:
                                for y in names:reach[x,y]|=reach[x,k] and reach[k,y]
                        answer='是' if reach[a,b] else '否' if reach[b,a] else '无法确定'
                        self.assertEqual((a,b),(r['query_subject'],r['query_object']))
                    else:
                        actor,op,place=re.fullmatch(r'(.+?)(不在|在)(.+)吗？',query).groups()
                        _,who,allowed=independent_world(r);self.assertEqual(actor,who)
                        possible={p for p in [str(i)+'地' for i in range(8)]+['未列举位置'] if p in allowed}
                        self.assertTrue(possible)
                        truth={(p==place) if op=='在' else (p!=place) for p in possible}
                        answer='是' if truth=={True} else '否' if truth=={False} else '无法确定'
                        self.assertEqual((actor,place,op=='不在'),(r['query_subject'],r['query_object'],r['question_negated']))
                    self.assertEqual(answer,r['answer'],r['id'])

    def test_dsu_is_exact_incidence_component_not_parent_or_fold(self):
        data,_=build_rows()
        for folds in data.values():
            for rows in folds.values():
                incidence=collections.defaultdict(set);parent_groups={}
                for r in rows:
                    incidence[independent_world(r)].add(r['parent_id']);parent_groups[r['parent_id']]=r['group']
                neighbors={p:{p} for p in parent_groups}
                for parents in incidence.values():
                    for p in parents:neighbors[p]|=parents
                unused=set(neighbors);component_labels=[]
                while unused:
                    todo=[next(iter(unused))];component=set()
                    while todo:
                        p=todo.pop()
                        if p in component:continue
                        component.add(p);todo.extend(neighbors[p]-component)
                    unused-=component
                    labels={parent_groups[p] for p in component};self.assertEqual(len(labels),1);component_labels.extend(labels)
                self.assertEqual(len(set(component_labels)),len(component_labels))

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)/'existing';out.mkdir();(out/'keep').write_text('keep')
            with self.assertRaises(FileExistsError):prepare(out)
            self.assertEqual((out/'keep').read_text(),'keep')


if __name__=='__main__':unittest.main()
