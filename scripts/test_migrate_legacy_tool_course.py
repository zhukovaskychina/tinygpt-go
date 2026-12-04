import copy
import json
from pathlib import Path
import tempfile
import unittest
import migrate_legacy_tool_course as m


class LegacyToolTests(unittest.TestCase):
    def test_arithmetic_parameters_results_and_lossless_role_carrier(self):
        row=dict(messages=[dict(role='user',content='【工具】请计算6乘25。'),
                 dict(role='assistant',content='调用：{"name":"mul","arguments":{"a":6,"b":25}}'),
                 dict(role='user',content='结果：150'),dict(role='assistant',content='6乘25等于150。')])
        migrated=m.migrate_row(row,'train',1,dict(path='fixture',sha256='x',line_sha256='y'))
        m.validate_migrated(migrated)
        call=json.loads(migrated['wire_messages'][2]['content'])
        self.assertEqual(call,dict(call_id='c1',name='multiply',arguments=dict(a=6,b=25)))
        self.assertEqual(migrated['wire_messages'][3]['role'],'tool')
        self.assertEqual(m.restore_wire(migrated['messages'],migrated['metadata']['adapter_map']),migrated['wire_messages'])
        for change in ['args','result','call_id','schema']:
            bad=copy.deepcopy(migrated)
            if change=='args':
                call=json.loads(bad['wire_messages'][2]['content']);call['arguments']['a']+=1;bad['wire_messages'][2]['content']=m.dumps(call)
            elif change=='result':bad['wire_messages'][3]['content']='{"ok":true,"value":151}'
            elif change=='call_id':bad['wire_messages'][3]['tool_call_id']='c2'
            else:bad['tool_schemas'][0]['parameters']={'wrong':'integer'}
            # Keep adapter lossless so oracle checks, rather than a stale
            # carrier, must detect wrong semantics/linkage/schema.
            bad['messages'],bad['metadata']['adapter_map']=m.adapt_wire(bad['wire_messages'])
            with self.assertRaises(ValueError):m.validate_migrated(bad)

    def test_captured_lookup_is_offline_and_error_is_not_success(self):
        row=dict(messages=[dict(role='user',content='【工具】森林今天天气怎么样？'),
                 dict(role='assistant',content='调用：{"name":"get_weather","arguments":{"city":"森林"}}'),
                 dict(role='user',content='结果：错误：城市不对'),dict(role='assistant',content='我查不到森林的天气。')])
        migrated=m.migrate_row(row,'opened-retention',5,dict(path='fixture',sha256='x',line_sha256='y'))
        m.validate_migrated(migrated)
        self.assertEqual(json.loads(migrated['wire_messages'][3]['content']),dict(ok=False,error='城市不对'))
        self.assertEqual(migrated['wire_messages'][-1]['content'],'我查不到森林的天气。')
        self.assertIn('captured',migrated['metadata']['execution_environment'])
        wrong=copy.deepcopy(migrated);wrong['wire_messages'][-1]['content']='森林今天是晴。'
        wrong['messages'],wrong['metadata']['adapter_map']=m.adapt_wire(wrong['wire_messages'])
        with self.assertRaises(ValueError):m.validate_migrated(wrong)

    def test_full_course_independent_numbers_and_old100_correspondence(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'new';report=m.build_course(out)
            self.assertEqual(report['rows'],dict(train=1024,opened_retention=100))
            self.assertEqual(report['legacy_training_operations'],dict(add=512,mul=512))
            self.assertEqual(report['legacy_eval_operations'],dict(add=32,multiply=31,get_weather=23,get_time=10,no_call=4))
            for path in [out/'train.jsonl',out/'eval.opened-retention100.jsonl']:
                for raw in path.read_text(encoding='utf-8').splitlines():
                    row=json.loads(raw);m.validate_migrated(row)
                    if row['operation'] in ['add','multiply']:
                        # Independent Python operation from original operands.
                        call=json.loads(row['wire_messages'][2]['content']);a=call['arguments']['a'];b=call['arguments']['b']
                        expected=sum([a,b]) if row['operation']=='add' else a*b
                        self.assertEqual(json.loads(row['wire_messages'][3]['content'])['value'],expected)
            self.assertFalse(report['training_ready'])
            with self.assertRaises(FileExistsError):m.build_course(out)


if __name__=='__main__':unittest.main()
