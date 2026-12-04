import copy
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import build_planning_tools as build
import validate_planning_tools as oracle


class PlanningToolsTests(unittest.TestCase):
    def test_all_branches_actual_execution_and_lossless_roles(self):
        for i,family in enumerate(build.FAMILIES):
            row,world=build.make_scene(i,'train',family)
            with self.subTest(family=family):
                self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])
                self.assertEqual(oracle.restore_adapter(row),row['wire_messages'])
                self.assertEqual(build.restore_wire(row['messages'],row['metadata']['adapter_map']),row['wire_messages'])
                self.assertLessEqual(row['metadata']['expected_calls'],3)
                for w,m in zip(row['metadata']['adapter_map'],row['messages']):
                    if w['wire_role']=='tool':self.assertEqual(m['role'],'user')

    def test_chaining_mutation_is_caught_as_chaining(self):
        for family in ('search_stock','total','change','reserve'):
            row,world=build.make_scene(21,'train',family)
            bad=oracle.mutate(row,'wrong_chaining')
            result=oracle.assess(bad,world,check_adapter=False)
            self.assertFalse(result['metrics']['chaining'],family)
            self.assertFalse(result['metrics']['full_chain'])

    def test_argument_result_final_and_stop_fail_separately(self):
        row,world=build.make_scene(7,'train','change')
        expected={'wrong_args':'parameters','wrong_result':'execution_results','early_stop':'strict_stop','extra_after_final':'strict_stop'}
        for mutation,metric in expected.items():
            result=oracle.assess(oracle.mutate(row,mutation),world,check_adapter=False)
            self.assertFalse(result['metrics'][metric],mutation)
            self.assertFalse(result['metrics']['full_chain'])
        bad=copy.deepcopy(row);bad['wire_messages'][-1]['content']='应找回999元。'
        self.assertFalse(oracle.assess(bad,world,check_adapter=False)['metrics']['final_content'])

    def test_oracle_uses_schema_description_not_hardcoded_tool_name(self):
        row,world=build.make_scene(11,'train','reserve');rename={s['name']:'operation_'+str(i) for i,s in enumerate(row['tool_schemas'])}
        for s in row['tool_schemas']:s['name']=rename[s['name']]
        context=json.loads(row['wire_messages'][0]['content']);context['tools']=row['tool_schemas'];row['wire_messages'][0]['content']=build.dumps(context)
        for m in row['wire_messages']:
            if m['role']=='tool':m['name']=rename[m['name']]
            elif m['role']=='assistant' and m['content'].startswith('{'):
                call=json.loads(m['content']);call['name']=rename[call['name']];m['content']=build.dumps(call)
        row['messages'],row['metadata']['adapter_map']=build.adapt_wire(row['wire_messages'])
        self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])

    def test_clarification_and_latest_correction_are_required(self):
        row,world=build.make_scene(5,'train','correct')
        original_count=int(row['natural_user_input'].split('的图书')[1].split('本')[0])
        quantity=row['oracle_trace'][-1]['arguments']['right']
        self.assertNotEqual(original_count,quantity)
        bad=copy.deepcopy(row);last_call=next(m for m in reversed(bad['wire_messages']) if m['role']=='assistant' and m['content'].startswith('{'))
        call=json.loads(last_call['content']);call['arguments']['right']=original_count;last_call['content']=build.dumps(call)
        self.assertFalse(oracle.assess(bad,world,check_adapter=False)['metrics']['parameters'])
        bad=copy.deepcopy(row);del bad['wire_messages'][2:4]
        self.assertFalse(oracle.assess(bad,world,check_adapter=False)['metrics']['full_chain'])

    def test_insufficient_stock_never_reserves_and_failure_never_invents(self):
        row,world=build.make_scene(13,'train','unavailable')
        self.assertEqual([t['kind'] for t in row['oracle_trace']],['search','stock'])
        self.assertIn('未办理预约',row['wire_messages'][-1]['content'])
        row,world=build.make_scene(11,'train','failure')
        self.assertFalse(row['oracle_trace'][0]['result']['ok'])
        self.assertIn('不能猜测',row['wire_messages'][-1]['content'])
        self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])

    def test_oracle_does_not_use_expected_trace_as_answer(self):
        row,world=build.make_scene(7,'train','change')
        row['oracle_trace']=[];row['metadata']['expected_calls']=0;row['family']='no_tool'
        self.assertTrue(oracle.assess(row,world)['metrics']['full_chain'])
        bad=copy.deepcopy(row);bad['source_world_sha256']='wrong'
        self.assertFalse(oracle.assess(bad,world)['metrics']['full_chain'])

    def test_tool_carrier_cannot_claim_to_be_ordinary_user(self):
        row,world=build.make_scene(7,'train','change')
        next(m for m in row['metadata']['adapter_map'] if m['wire_role']=='tool')['wire_role']='user'
        self.assertFalse(oracle.assess(row,world)['metrics']['full_chain'])

    def test_deterministic_under_different_python_hash_seeds(self):
        script="import sys;sys.path.insert(0,'scripts');from build_planning_tools import *;print(digest(make_scene(34,'train','reserve')[0]))"
        results=[subprocess.check_output([sys.executable,'-c',script],env=dict(os.environ,PYTHONHASHSEED=str(s))) for s in (1,42)]
        self.assertEqual(results[0],results[1])

    def test_real_files_validate_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as folder,redirect_stdout(io.StringIO()):
            root=Path(folder)/'course';build.build(root,28,28,28)
            report=oracle.validate_course(root,Path(folder)/'audit.json')
            self.assertEqual(sum(report['rows'].values()),84)
            self.assertEqual(report['unique_semantic_interactions'],84)
            self.assertEqual(report['split_scene_fact_document_and_name_overlap'],0)
            self.assertFalse(report['model_evaluated'])
            for mutation in ('wrong_args','wrong_result','wrong_chaining','early_stop','extra_after_final'):
                self.assertEqual(report['mutation_audit'][mutation+':attempted'],report['mutation_audit'][mutation+':caught'])
            with self.assertRaises(FileExistsError):build.build(root,1,1,1)


if __name__=='__main__':unittest.main()
