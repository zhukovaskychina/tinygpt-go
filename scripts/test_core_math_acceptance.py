import unittest
from prepare_core_math_acceptance import sample_strata
class StratifiedCases(unittest.TestCase):
 def test_rare_algorithm_cells_are_retained_and_population_mass_recoverable(self):
  groups={'rare':[dict(fact_id='rare')],'common':[dict(fact_id=str(i)) for i in range(99)]}
  actual=sample_strata(groups,20)
  self.assertEqual({k:len(v) for k,v in actual.items()},{'rare':1,'common':19})
  self.assertNotAlmostEqual(len(actual['rare'])/20,len(groups['rare'])/100)
  recovered={k:sum(len(groups[k])/100/len(actual[k]) for _ in actual[k]) for k in groups}
  self.assertAlmostEqual(recovered['rare'],.01);self.assertAlmostEqual(recovered['common'],.99)
 def test_whole_fact_selection_is_deterministic_across_views(self):
  a={'p':[dict(fact_id=str(i),view='natural') for i in range(50)]};b={'p':[dict(fact_id=str(i),view='proof') for i in range(50)]}
  self.assertEqual([r['fact_id'] for r in sample_strata(a,20)['p']],[r['fact_id'] for r in sample_strata(b,20)['p']])
 def test_no_replacement_or_empty_support(self):
  with self.assertRaises(ValueError):sample_strata({'p':[]},20)
  with self.assertRaises(ValueError):sample_strata({'p':[dict(fact_id='x')]},20)
if __name__=='__main__':unittest.main()
