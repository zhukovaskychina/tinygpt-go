import unittest
from score_baseline_oracles import judge
class IndependentWorldTests(unittest.TestCase):
    def test_open_world_and_negated_query(self):
        self.assertEqual(judge('每个人只能在一个地方。甲兔不在甲甲地。甲兔在甲乙地吗？')['value'],'无法确定')
        self.assertEqual(judge('每个人只能在一个地方。甲兔只能在甲甲地或甲乙地。甲兔不在甲甲地。甲兔在甲乙地吗？')['value'],'是')
        self.assertEqual(judge('每个人只能在一个地方。甲兔在甲甲地。甲兔不在甲乙地吗？')['value'],'是')
    def test_size_transitivity_and_missing_evidence(self):
        self.assertEqual(judge('请根据已知信息回答。红球比蓝球大。蓝球比白球大。红球比白球大吗？')['value'],'是')
        self.assertEqual(judge('红球比蓝球大。白球比红球大吗？')['value'],'无法确定')
    def test_drop_prevents_later_motion(self):
        q='小甲在厨房。苹果在厨房。小甲拿起苹果。小甲走到卧室。小甲放下苹果。小甲走到书房。请问苹果目前在哪儿？'
        self.assertEqual(judge(q)['value'],'卧室')
    def test_contradictory_input_is_not_scored_as_model_failure(self):
        with self.assertRaises(ValueError):judge('甲兔在甲甲地。甲兔不在甲甲地。甲兔在甲甲地吗？')
if __name__=='__main__':unittest.main(verbosity=2)
