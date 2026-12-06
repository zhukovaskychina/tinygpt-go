import copy
import unittest
from build_planning_tools import make_scene,adapt_wire
import build_planning_tools_boundary as build
import validate_planning_tools_boundary as oracle

class ToolBoundaryTests(unittest.TestCase):
    def world(self):return make_scene(11,'train','stock')[1]

    def test_all_18_given_text_types_have_zero_calls_and_grounded_answers(self):
        for i in range(18):
            row,world=build.make_row(self.world(),i,'train','no_tool','given_text_'+str(i))
            with self.subTest(i=i):
                self.assertEqual(row['oracle_trace'],[])
                self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])

    def test_all_11_failure_types_have_actual_failed_returns(self):
        for i,family in enumerate(build.FAILURES):
            row,world=build.make_row(self.world(),200+i,'train','failure',family)
            with self.subTest(family=family):
                self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])
                self.assertFalse(row['oracle_trace'][-1]['result']['ok'])
                self.assertNotIn('服务失败就',row['natural_user_input'])

    def test_source_corruption_is_not_hidden_by_a_still_matching_answer(self):
        r,w=build.make_row(self.world(),1,'train','no_tool','given_text_1')
        r['wire_messages'][1]['content']=r['wire_messages'][1]['content'].replace('每本'+str(w['books'][0]['unit_price'])+'元','每本999元')
        r['natural_user_input']=r['wire_messages'][1]['content'];r['wire_messages'][-1]['content']='999元。'
        self.assertFalse(oracle.assess(r,w,False)['metrics']['full_chain'])

    def test_retry_uses_corrected_arguments_and_does_not_claim_success(self):
        r,w=build.make_row(self.world(),205,'train','failure','reserve_permission_retry')
        self.assertNotEqual(r['oracle_trace'][0]['arguments']['quantity'],r['oracle_trace'][1]['arguments']['quantity'])
        r['wire_messages'][-1]['content']='预约成功了。'
        self.assertFalse(oracle.assess(r,w,False)['metrics']['final_content'])

    def test_failed_upstream_stops_dependent_reservation(self):
        r,w=build.make_row(self.world(),210,'train','failure','search_stock_failure')
        self.assertEqual([x['kind'] for x in r['oracle_trace']],['search','stock'])
        self.assertIn('未办理预约',r['wire_messages'][-1]['content'])
        r['wire_messages'].append(copy.deepcopy(r['wire_messages'][-1]))
        self.assertFalse(oracle.assess(r,w,False)['metrics']['strict_stop'])

if __name__=='__main__':unittest.main()
