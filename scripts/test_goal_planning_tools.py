import copy
import json
import unittest
import build_goal_planning_tools as build
import validate_goal_planning_tools as oracle
from build_planning_tools import adapt_wire

class GoalPlanningTests(unittest.TestCase):
    def test_primary_is_natural_goal_twelve_then_eight_without_lookup(self):
        r=build.make_scene(0,'train','remaining',True)
        self.assertEqual([x['result']['value'] for x in r['oracle_trace']],[12,8])
        self.assertEqual(r['wire_messages'][-1]['content'],'还剩8元。')
        self.assertNotIn('先',r['natural_user_input']);self.assertNotIn('再',r['natural_user_input'])
        self.assertEqual({oracle.parse_schema(s)[0] for s in r['tool_schemas']},{'multiply','subtract','add'})
        self.assertTrue(oracle.assess(r)['metrics']['full_chain'])

    def test_all_eight_actual_goal_branches(self):
        for i,family in enumerate(build.FAMILIES):
            with self.subTest(family=family):self.assertTrue(oracle.assess(build.make_scene(i,'train',family))['metrics']['full_chain'])

    def test_missing_price_cannot_be_guessed_before_user_says_it(self):
        r=build.make_scene(7,'train','missing_price');del r['wire_messages'][2:4]
        self.assertFalse(oracle.assess(r,False)['metrics']['full_chain'])

    def test_latest_user_correction_controls_arguments(self):
        r=build.make_scene(8,'train','correct_price');old=r['source_facts']['original_unit_price']
        first=next(m for m in r['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{'));call=json.loads(first['content'])
        schema=next(s for s in r['tool_schemas'] if s['name']==call['name']);_,left,right=oracle.parse_schema(schema);call['arguments'][right]=old;first['content']=build.dumps(call)
        result=oracle.assess(r,False);self.assertFalse(result['metrics']['latest_correction']);self.assertFalse(result['metrics']['full_chain'])

    def test_two_independent_products_can_be_computed_in_either_order(self):
        r=build.make_scene(9,'train','two_totals');wire=r['wire_messages'];first=copy.deepcopy(wire[2:4]);second=copy.deepcopy(wire[4:6]);wire[2:6]=second+first
        for call_index,i in enumerate((2,4),1):
            call=json.loads(wire[i]['content']);call['call_id']='c'+str(call_index);wire[i]['content']=build.dumps(call);wire[i+1]['tool_call_id']=call['call_id']
        r['messages'],r['metadata']['adapter_map']=adapt_wire(wire)
        self.assertTrue(oracle.assess(r)['metrics']['full_chain'])

    def test_wrong_chaining_result_and_extra_call_are_rejected(self):
        r=build.make_scene(10,'train','extra_cost')
        for kind in ('wrong_chaining','wrong_result','extra_after_final','early_stop'):
            with self.subTest(kind=kind):self.assertFalse(oracle.assess(oracle.mutate(r,kind),False)['metrics']['full_chain'])

if __name__=='__main__':unittest.main()
