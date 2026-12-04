import copy
import json
import unittest
from build_goal_planning_tools import make_scene
from derive_tool_contract_v2 import derive,verify_equivalence,FINAL,STOP

class ToolStopContractTests(unittest.TestCase):
    def test_only_declarations_and_first_carrier_change(self):
        original=make_scene(0,'train','remaining',True);r=derive(original,{'source_index':0,'source_file_sha256':'frozen'})
        self.assertEqual(r['wire_messages'][1:],original['wire_messages'][1:])
        self.assertEqual(r['messages'][1:],original['messages'][1:])
        self.assertEqual(json.loads(r['wire_messages'][0]['content'])['protocol']['final'],FINAL)
        self.assertEqual(r['metadata']['expected_stop'],STOP)
        self.assertEqual(r['id'],original['id'])
        self.assertTrue(verify_equivalence(original,r))

    def test_semantic_change_is_not_disguised_as_stop_fix(self):
        original=make_scene(0,'train','remaining',True);r=derive(original,{})
        r['wire_messages'][-1]['content']='还剩999元。'
        with self.assertRaisesRegex(ValueError,'semantic wire'):verify_equivalence(original,r)

    def test_unrelated_metadata_and_facts_stay_frozen(self):
        original=make_scene(0,'train','remaining',True);r=derive(original,{})
        r['source_facts']['quantity']=999
        with self.assertRaisesRegex(ValueError,'source identity'):verify_equivalence(original,r)
        r=derive(original,{});r['metadata']['lookup_tools_available']=True
        with self.assertRaisesRegex(ValueError,'metadata'):verify_equivalence(original,r)

if __name__=='__main__':unittest.main()
