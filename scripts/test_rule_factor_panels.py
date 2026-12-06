import copy
import random
import tempfile
import unittest
from pathlib import Path

from build_rule_factor_panels import inspect_panel, operation_shape, math_challenge, logic_group, build


def fixture(prompt,answer,cap='math',axis='OOD_structure_challenge'):
    return {'axis':axis,'pool':'fixture','capability':cap,'answer':answer,'messages':[
        {'role':'user','content':prompt},{'role':'assistant','content':answer}],
        'metadata':{'evaluation_only':True,'training_allowed':False}}


class FactorPanelTests(unittest.TestCase):
    def test_refuses_existing_output_before_any_source_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):build(Path(tmp)/'missing-source',Path(tmp))

    def test_three_operations_with_parentheses_exact(self):
        r=fixture('题纸编号73，这个编号不参与计算。请计算：(12+34)×(56-50)。只给结果。','276')
        d=inspect_panel(r)
        self.assertEqual(d['operations'],3)
        r['messages'][-1]['content']='277';r['answer']='277'
        with self.assertRaises(ValueError):inspect_panel(r)

    def test_fraction_literals_are_numbers_not_steps(self):
        self.assertEqual(operation_shape('1/3+1/6')[1],1)
        self.assertEqual(operation_shape('(12×34+56)÷7')[1],3)

    def test_new_wording_actual_text_and_trace(self):
        r=fixture('题纸编号88，这个编号不参与计算。请告诉我这个算式的计算值：999+1。请列出每一步算式，最后写答案。',
                  '999+1=1000；答案：1000',axis='seen_fact_new_wording')
        r['answer']='1000';inspect_panel(r)
        r['metadata']['fake_answer']='17'
        inspect_panel(r)
        r['messages'][0]['content']=r['messages'][0]['content'].replace('999+1','999+2')
        with self.assertRaises(ValueError):inspect_panel(r)

    def test_math_generation_independent_oracle_and_mutation(self):
        rng=random.Random(1)
        for i in range(40):
            r=math_challenge(rng,i)
            inspect_panel(r)
            bad=copy.deepcopy(r);bad['messages'][-1]['content']='999999999999999';bad['answer']='999999999999999'
            with self.assertRaises(ValueError):inspect_panel(bad)

    def test_logic_complete_group_and_edge_mutation(self):
        rng=random.Random(3);pool=['甲','乙','丙','丁','戊','己','庚','辛','壬','癸']
        for i in range(16):
            group=logic_group(rng,pool,'familiar_train_names',i)
            self.assertEqual({r['answer'] for r in group},{'是','否','无法确定'})
            for r in group:
                d=inspect_panel(r)
                self.assertEqual(d['query_seen'],2)
                if r['answer']!='无法确定':self.assertGreaterEqual(d['hops'],2)
            bad=copy.deepcopy(group[0]);bad['messages'][-1]['content']='否';bad['answer']='否'
            with self.assertRaises(ValueError):inspect_panel(bad)


if __name__=='__main__':unittest.main()
