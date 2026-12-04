import copy
import json
from pathlib import Path
import unittest

import eval_planning_tools as e
from build_goal_planning_tools import make_scene
from build_planning_tools import make_scene as planning_scene


class ClosedLoopTests(unittest.TestCase):
    def test_opened_training_modules_cover_all_declared_scope_with_real_executors(self):
        root=Path(__file__).resolve().parents[1]
        modules=[('verified-v1',14),('goal-planning-v1',8),('boundary-v4',29)]
        checked=0
        for directory,count in modules:
            folder=root/'data/planning-tools-course-v1'/directory;chosen={}
            with (folder/'train.jsonl').open(encoding='utf-8') as f:
                for line in f:
                    row=json.loads(line);chosen.setdefault(row['category'],row)
                    if len(chosen)==count:break
            self.assertEqual(len(chosen),count)
            worlds={};needed={r['source_document_id'] for r in chosen.values()}
            if (folder/'train.worlds.jsonl').exists():
                with (folder/'train.worlds.jsonl').open(encoding='utf-8') as f:
                    for line in f:
                        w=json.loads(line)
                        if w['world_id'] in needed:worlds[w['world_id']]=w
                        if len(worlds)==len(needed):break
            for row in chosen.values():
                outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
                result=self.run_case(row,outputs,worlds.get(row['source_document_id']))
                self.assertTrue(result['metrics']['full_chain'],(row['id'],result['metrics'],result['violations']))
                checked+=1
        # These are scripted-reference codec/executor tests, never model scores.
        self.assertEqual(checked,51)

    def scripted(self,outputs,inspect=None):
        iterator=iter(outputs)
        def generate(request):
            if inspect:inspect(request)
            value=next(iterator)
            return dict(text=value,stop_reason='eos',generated_ids=[ord(c) for c in value])
        return generate
    def run_case(self,row,outputs,world=None,inspect=None):
        return e.run_episode(row,self.scripted(outputs,inspect),lambda s:[ord(c)+2 for c in s],'角色：小学生。\n',world=world)

    def test_wrong_call_gets_its_own_result_never_gold_then_strict_chain_fails(self):
        row=make_scene(0,'train','remaining',primary=True)
        calls=[json.loads(m['content']) for m in row['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{')]
        wrong=copy.deepcopy(calls[0]);key=next(iter(wrong['arguments']));wrong['arguments'][key]+=1
        requests=[]
        result=self.run_case(row,[e.dumps(wrong),e.dumps(calls[1]),'还剩8元。'],inspect=lambda r:requests.append(r))
        a=list(wrong['arguments'].values());actual=a[0]*a[1]
        self.assertNotEqual(actual,12)
        delivered=json.loads(result['actions'][0]['execution_result'])
        self.assertEqual(delivered,dict(ok=True,value=actual))
        carried=json.loads(requests[1]['messages'][-1]['content'])
        self.assertEqual(json.loads(carried['tool_result'])['value'],actual)
        self.assertFalse(result['metrics']['arguments']);self.assertFalse(result['metrics']['full_chain'])
        self.assertFalse(result['metrics']['actual_result_binding_correct'])
        self.assertTrue(result['metrics']['strict_final_exact'])

    def test_actual_result_flow_is_independent_of_reference_parameter_accuracy(self):
        row=make_scene(0,'train','remaining',primary=True)
        original=[json.loads(m['content']) for m in row['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{')]
        for wrong_first,cost,expected in [(True,16,True),(False,3,False),(True,12,False)]:
            calls=copy.deepcopy(original)
            if wrong_first:
                for key in calls[0]['arguments']:calls[0]['arguments'][key]=4
            key=next(k for k,v in calls[1]['arguments'].items() if v==12);calls[1]['arguments'][key]=cost
            result=self.run_case(row,[e.dumps(calls[0]),e.dumps(calls[1]),f'还剩{20-cost}元。'])
            self.assertIs(result['metrics']['actual_result_binding_correct'],expected)
            self.assertEqual(result['actual_result_binding']['edge_denominator'],1)
            self.assertFalse(result['metrics']['full_chain'])
            if wrong_first and cost==16:
                self.assertFalse(result['metrics']['reference_linking_exact']);self.assertFalse(result['metrics']['arguments'])

    def test_single_call_has_no_dependency_credit_or_denominator(self):
        row=make_scene(0,'train','one_total',primary=True)
        result=self.run_case(row,[m['content'] for m in row['wire_messages'] if m['role']=='assistant'])
        self.assertIsNone(result['metrics']['actual_result_binding_correct'])
        self.assertEqual(result['actual_result_binding']['status'],'not_applicable')
        self.assertEqual(result['actual_result_binding']['edge_denominator'],0)
        self.assertTrue(result['metrics']['full_chain'])

    def test_two_products_to_sum_binds_both_actual_producers_not_only_last(self):
        row=make_scene(1,'train','two_totals');calls=[json.loads(m['content']) for m in row['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{')]
        first=calls[0];key=next(iter(first['arguments']));first['arguments'][key]+=1
        schema={s['name']:e.bind_schema(s) for s in row['tool_schemas']};ex=e.OfflineExecutor(row['tool_schemas']);actual=ex.execute(first)['value']
        left,right=schema[calls[2]['name']]['operands'];calls[2]['arguments'][left]=actual
        result=self.run_case(row,[e.dumps(c) for c in calls]+['测试最终答复。'])
        self.assertTrue(result['metrics']['actual_result_binding_correct']);self.assertEqual(result['actual_result_binding']['edge_denominator'],2)
        calls[2]['arguments'][left]+=1
        result=self.run_case(row,[e.dumps(c) for c in calls]+['测试最终答复。'])
        self.assertFalse(result['metrics']['actual_result_binding_correct'])

    def test_book_search_producer_links_to_both_stock_and_later_reservation(self):
        row,world=planning_scene(3,'train','reserve')
        calls=[json.loads(m['content']) for m in row['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{')]
        other=world['books'][1];other['available']=100
        world_hash=e.digest(world);row['source_world_sha256']=world_hash
        calls[0]['arguments']=dict(topic=other['topic'],grade=other['grade'])
        for call in calls[1:]:call['arguments']['book_id']=other['book_id']
        result=self.run_case(row,[e.dumps(c) for c in calls]+['已查询离线记录。'],world)
        self.assertTrue(result['metrics']['actual_result_binding_correct'])
        self.assertEqual(result['actual_result_binding']['edge_denominator'],2)
        calls[-1]['arguments']['book_id']=world['books'][0]['book_id']
        result=self.run_case(row,[e.dumps(c) for c in calls]+['已查询离线记录。'],world)
        self.assertFalse(result['metrics']['actual_result_binding_correct'])

    def test_price_to_product_uses_actual_price_even_if_wrong_book_selected(self):
        row,world=planning_scene(4,'train','total')
        calls=[json.loads(m['content']) for m in row['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{')]
        calls[0]['arguments']['book_id']=world['books'][1]['book_id']
        calls[1]['arguments']['left']=world['books'][1]['unit_price']
        result=self.run_case(row,[e.dumps(c) for c in calls]+['已计算。'],world)
        self.assertTrue(result['metrics']['actual_result_binding_correct']);self.assertFalse(result['metrics']['arguments'])
        calls[1]['arguments']['left']=world['books'][0]['unit_price']
        result=self.run_case(row,[e.dumps(c) for c in calls]+['已计算。'],world)
        self.assertFalse(result['metrics']['actual_result_binding_correct'])

    def test_reference_trace_metadata_cannot_steer_generation_or_execution(self):
        row=make_scene(0,'train','remaining',primary=True)
        outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        row['oracle_trace']=[dict(operation='wrong',arguments=dict(a=999,b=999),result=dict(value=12345))]
        row['family']='a deliberately false family'
        result=self.run_case(row,outputs)
        self.assertTrue(result['metrics']['full_chain'])
        self.assertEqual(json.loads(result['actions'][0]['execution_result'])['value'],12)

    def test_missing_information_user_events_are_external_not_gold_assistant(self):
        row=make_scene(6,'train','missing_price')
        expected=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        requests=[]
        result=self.run_case(row,['单价是多少？']+expected[1:],inspect=lambda r:requests.append(r))
        self.assertEqual(result['user_events_delivered'],1)
        actual_users=[m['content'] for m in requests[1]['wire_messages'] if m['role']=='user']
        self.assertEqual(actual_users,[m['content'] for m in row['wire_messages'] if m['role']=='user'])
        self.assertNotIn(expected[0],requests[1]['prompt'])
        self.assertFalse(result['metrics']['strict_reference_dialogue'])
        self.assertTrue(result['alternative_review_candidate'])

    def test_marker_output_is_preserved_and_ends_without_cleaning_or_execution(self):
        row=make_scene(0,'train','remaining',primary=True)
        raw='【工具】'+row['wire_messages'][2]['content']
        result=self.run_case(row,[raw])
        self.assertEqual(result['actions'][0]['raw_output'],raw)
        self.assertEqual(result['violations'][0]['code'],'task_marker_output')
        self.assertFalse(result['calls']);self.assertFalse(result['metrics']['full_chain'])

    def test_missing_parameter_not_filled_and_unknown_tool_not_selected_for_model(self):
        row=make_scene(0,'train','remaining',primary=True)
        call=json.loads(row['wire_messages'][2]['content']);call['arguments'].pop(next(iter(call['arguments'])))
        result=self.run_case(row,[e.dumps(call)])
        self.assertEqual(result['violations'][0]['code'],'invalid_arguments')
        self.assertNotIn('execution_result',result['actions'][0])
        call['name']='imaginary_tool';result=self.run_case(row,[e.dumps(call)])
        self.assertEqual(result['violations'][0]['code'],'unknown_tool')

    def test_real_lookup_failure_result_and_retry_events(self):
        from build_planning_tools_boundary import make_row
        _,world=planning_scene(0,'train','stock')
        row,world=make_row(world,0,'train','failure','price_timeout_retry')
        outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        result=self.run_case(row,outputs,world)
        self.assertEqual(result['user_events_delivered'],1)
        self.assertEqual([json.loads(a['execution_result']) for a in result['actions'] if 'execution_result' in a],
                         [dict(ok=False,error='timeout')]*2)
        self.assertTrue(result['metrics']['full_chain'])

    def test_reordered_independent_products_are_review_candidate_not_automatic_pass(self):
        row=make_scene(1,'train','two_totals')
        outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        first,second=json.loads(outputs[0]),json.loads(outputs[1])
        first['arguments'],second['arguments']=second['arguments'],first['arguments']
        result=self.run_case(row,[e.dumps(first),e.dumps(second)]+outputs[2:])
        self.assertFalse(result['metrics']['full_chain']);self.assertTrue(result['alternative_review_candidate'])
        self.assertTrue(result['metrics']['actual_result_binding_correct'])

    def test_max_actions_and_eos_stop_are_real_conditions(self):
        row=make_scene(0,'train','remaining',primary=True)
        result=e.run_episode(row,self.scripted([row['wire_messages'][2]['content']]),lambda s:list(s),'p',max_actions=1)
        self.assertEqual(result['violations'][-1]['code'],'action_limit')
        outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        generator=self.scripted(outputs)
        def truncated(request):
            out=generator(request);out['stop_reason']='length';return out
        result=e.run_episode(row,truncated,lambda s:list(s),'p')
        self.assertEqual(result['violations'][0]['code'],'length_stop')

    def test_captured_weather_and_clock_never_fall_back_to_gold_or_real_services(self):
        from migrate_legacy_tool_course import SCHEMAS
        executor=e.OfflineExecutor(SCHEMAS,fixtures={'weather':{'森林':{'ok':False,'error':'城市不对'}}})
        self.assertEqual(executor.execute(dict(call_id='c1',name='get_weather',arguments={'city':'森林'})),dict(ok=False,error='城市不对'))
        self.assertEqual(executor.execute(dict(call_id='c2',name='get_weather',arguments={'city':'别处'})),dict(ok=False,error='fixture_unavailable'))
        self.assertEqual(executor.execute(dict(call_id='c3',name='get_time',arguments={})),dict(ok=False,error='fixture_unavailable'))

    def test_generator_error_is_episode_failure_with_actual_prompt_retained(self):
        row=make_scene(0,'train','remaining',primary=True)
        def generate(request):raise ValueError('context budget exceeded')
        result=e.run_episode(row,generate,lambda s:list(s),'p')
        self.assertEqual(result['violations'][0]['code'],'generation_error')
        self.assertIn('prompt_ids_sha256',result['actions'][0])
        self.assertFalse(result['metrics']['full_chain'])

    def test_actual_default_newline_stop_and_extra_calls_or_content_are_not_credited(self):
        row=make_scene(0,'train','remaining',primary=True)
        outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
        def generator():
            scripted=self.scripted(outputs)
            def newline(request):
                out=scripted(request);out['stop_reason']='newline';return out
            return newline
        result=e.run_episode(row,generator(),lambda s:list(s),'p')
        self.assertTrue(result['metrics']['full_chain'])
        self.assertEqual(result['stop_contract']['observed'],dict(newline=3))
        self.assertTrue(result['stop_contract']['source_claim_needs_reconciliation'])
        diagnostic=e.run_episode(row,generator(),lambda s:list(s),'p',final_stops=('eos',))
        self.assertFalse(diagnostic['metrics']['strict_stop'])
        extra=json.loads(outputs[0]);extra['call_id']='c3'
        result=self.run_case(row,outputs[:-1]+[e.dumps(extra),outputs[-1]])
        self.assertFalse(result['metrics']['strict_stop']);self.assertFalse(result['metrics']['full_chain'])
        result=self.run_case(row,outputs[:-1]+[outputs[-1]+'\n'+e.dumps(extra)])
        self.assertEqual(result['violations'][0]['code'],'empty_or_multiline_output')

    def test_all_legacy100_scenarios_run_real_offline_registry_without_checkpoint(self):
        path=Path(__file__).resolve().parents[1]/'data/legacy-tools-unified-v1/eval.opened-retention100.jsonl'
        rows=e.read_jsonl(path);self.assertEqual(len(rows),100)
        for row in rows:
            outputs=[m['content'] for m in row['wire_messages'] if m['role']=='assistant']
            result=self.run_case(row,outputs)
            self.assertTrue(result['metrics']['full_chain'],(row['id'],result['metrics'],result['violations']))

    def test_pure_model_math_is_not_silently_replaced_with_a_calculator(self):
        row=make_scene(0,'train','remaining',primary=True);row['capability']='math'
        with self.assertRaisesRegex(ValueError,'pure-model math'):
            self.run_case(row,[])


if __name__=='__main__':unittest.main()
