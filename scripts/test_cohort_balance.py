import collections
import json
import unittest
from pathlib import Path
import prepare_cohort_balance as subject

class CohortBalance(unittest.TestCase):
    def test_only_training_category_changes(self):
        files=subject.build_payloads()
        for name,payload in files.items():
            original=(subject.BASE/name).read_bytes()
            if not name.endswith('/train.direct.jsonl'):
                self.assertEqual(payload,original);continue
            old=[json.loads(s) for s in original.splitlines()]
            new=[json.loads(s) for s in payload.splitlines()]
            self.assertEqual(len(old),len(new))
            for a,b in zip(old,new):
                b=dict(b);b['category']=a['category'];self.assertEqual(a,b)
    def test_effective_sampling_and_query_negation(self):
        files=subject.build_payloads()
        for task,n,expected in [('size',4,{'是':.25,'否':.25,'无法确定':.5}),('information',6,{'是':1/3,'否':1/3,'无法确定':1/3})]:
            rows=[json.loads(s) for s in files[f'{task}/train.direct.jsonl'].splitlines()]
            groups=collections.defaultdict(list)
            for r in rows:groups[r['category']].append(r)
            self.assertEqual(len(groups),n);prob=collections.Counter()
            for group in groups.values():
                counts=collections.Counter(r['answer'] for r in group)
                for gold,count in counts.items():prob[gold]+=count/len(group)/n
                if task=='information':self.assertEqual(collections.Counter(r['question_negated'] for r in group),{True:len(group)//2,False:len(group)//2})
            for gold,p in expected.items():self.assertAlmostEqual(prob[gold],p)

if __name__=='__main__':unittest.main()
