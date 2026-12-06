import collections
import math
import unittest
from typed_exposure_schedule import make_plan,shuffled_batches,require_execution_amendment


class TypedExposureTests(unittest.TestCase):
    def fixture(self):
        inventory={'poetry':3,'essay':2,'rule':5,'context':3}
        weights=dict(poetry=.2,essay=.2,rule=.4,context=.2)
        policy=dict(poetry=dict(kind='memory',passes=3,ceiling=5),essay=dict(kind='language',passes=2,ceiling=4),rule=dict(kind='rule',passes=1,ceiling=2),context=dict(kind='context',passes=1,ceiling=2))
        prior=dict(poetry=bytes([1,2,1]),essay=bytes([2,1]),rule=bytes([2,1,1,2,1]),context=bytes([1,2,1]))
        return inventory,weights,policy,prior

    def test_finite_counts_real_tail_and_no_repeat_weight_inflation(self):
        n,w,p,prior=self.fixture();plan=make_plan(n,w,p,prior,8)
        self.assertEqual((plan['total_visits'],plan['steps'],plan['last_batch_rows']),(18,3,2))
        batches=list(shuffled_batches(plan,17));self.assertEqual(list(map(len,batches)),[8,8,2])
        observed=collections.Counter(x for b in batches for x in b)
        for k in n:
            for i in range(n[k]):
                count=observed[k,i];expected=0 if prior[k][i]+p[k]['passes']>p[k]['ceiling'] else p[k]['passes']
                self.assertEqual(count,expected)
                self.assertLessEqual(prior[k][i]+count,p[k]['ceiling'])
            self.assertAlmostEqual(sum(observed[k,i] for i in range(n[k]))*plan['row_coefficients'][k]/plan['steps'],w[k])
        self.assertEqual(observed['rule',0],0);self.assertEqual(observed['rule',3],0)
        # Unequal losses, sizes, repeat counts: compare independent source means.
        values={k:[(i+1)**2+.1*len(k) for i in range(n[k])] for k in n}
        measured=sum(values[k][i]*plan['row_coefficients'][k] for b in batches for k,i in b)/plan['steps']
        expected=sum(w[k]*sum(values[k][i] for i in plan['eligible_indices'][k])/len(plan['eligible_indices'][k]) for k in n)
        self.assertAlmostEqual(measured,expected)

    def test_order_is_deterministic_but_seed_changes_order(self):
        plan=make_plan(*self.fixture(),8)
        self.assertEqual(list(shuffled_batches(plan,3)),list(shuffled_batches(plan,3)))
        self.assertNotEqual(list(shuffled_batches(plan,3)),list(shuffled_batches(plan,4)))

    def test_rule_ceiling_and_policy_shape_are_not_silently_relaxed(self):
        n,w,p,prior=self.fixture()
        for bad in [dict(p,rule=dict(kind='rule',passes=1,ceiling=3)),dict(p,context=dict(kind='context',passes=2,ceiling=4)),dict(p,essay=dict(kind='language',passes=True,ceiling=4)),dict(p,essay=dict(kind='other',passes=2,ceiling=4))]:
            with self.assertRaises(ValueError):make_plan(n,w,bad,prior,8)
        with self.assertRaises(ValueError):make_plan(n,w,p,dict(prior,rule=bytes([2])*5),8)
        with self.assertRaises(ValueError):make_plan(n,w,p,dict(prior,poetry=bytes([1])),8)
        with self.assertRaises(ValueError):make_plan(n,dict(w,essay=float('nan')),p,prior,8)
        with self.assertRaises(ValueError):make_plan(n,w,p,prior,True)

    def test_execution_requires_scoped_blanket_ceiling_amendment(self):
        plan=make_plan(*self.fixture(),8)
        with self.assertRaisesRegex(ValueError,'explicit.*amendment'):require_execution_amendment(plan,None)
        with self.assertRaises(ValueError):require_execution_amendment(plan,{'approved':True,'scope':['poetry'],'user_instruction':'yes'})
        require_execution_amendment(plan,{'approved':True,'scope':['poetry','essay'],'user_instruction':'Only these memory/language pools may exceed two visits.'})

    def test_excluded_rows_still_count_in_cumulative_maximum(self):
        plan=make_plan({'memory':2},{'memory':1.},{'memory':dict(kind='memory',passes=1,ceiling=5)},{'memory':bytes([5,0])},2)
        self.assertEqual(plan['pools']['memory']['cumulative_max_after_phase'],5)


if __name__=='__main__':unittest.main()
