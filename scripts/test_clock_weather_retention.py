import copy
import json
from pathlib import Path
import unittest

import build_clock_weather_retention as b
import validate_clock_weather_retention as v
import eval_planning_tools as e
from build_planning_tools import adapt_wire


class FixtureCourseTests(unittest.TestCase):
    def resync(self,row):
        row['messages'],row['metadata']['adapter_map']=adapt_wire(row['wire_messages']);return row

    def test_all_720_scenes_have_independent_oracle_and_disjoint_facts_worlds_names(self):
        splits={}
        for split,n in [('train',300),('opened-dev',60)]:
            pairs=[b.make_scene(split,op,i) for op in ('weather','time') for i in range(n)]
            splits[split]=([x[0] for x in pairs],[x[1] for x in pairs])
        r=v.validate_dataset(splits)
        self.assertEqual(r['train']['rows'],600);self.assertEqual(r['opened-dev']['rows'],120)
        self.assertEqual(r['train']['actual_target_counts'],{'weather:success':280,'weather:failure':20,'weather:clarification':40,'time:success':298,'time:failure':2,'time:clarification':40})
        self.assertEqual(r['train']['unique_shared_facts'],599)
        self.assertTrue(all(not x for x in r['split_overlap'].values()))
        self.assertFalse(r['training_ready'])

    def test_independent_oracle_rejects_city_result_final_and_link_mutations(self):
        row,world=b.make_scene('train','weather',3)
        index=next(i for i,m in enumerate(row['wire_messages']) if m['role']=='tool')
        for mutation in ('city','missing','result','final','link'):
            bad=copy.deepcopy(row)
            if mutation in ('city','missing'):
                call=json.loads(bad['wire_messages'][index-1]['content']);call['arguments']={'city':'干扰城'} if mutation=='city' else {};bad['wire_messages'][index-1]['content']=e.dumps(call)
            elif mutation=='result':bad['wire_messages'][index]['content']=e.dumps(dict(ok=True,weather='晴'))
            elif mutation=='final':bad['wire_messages'][-1]['content']='实时天气是晴天。'
            else:bad['wire_messages'][index]['tool_call_id']='wrong'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):v.validate_row(self.resync(bad),world)

    def test_schema_binding_uses_description_parameter_not_name_or_metadata(self):
        row,world=b.make_scene('opened-dev','weather',0)
        row['category']='time';row['metadata']['operation']='time'
        schema=next(s for s in row['tool_schemas'] if s['name']=='fixture_weather');schema['name']='clock_sounding_name'
        ex=e.OfflineExecutor([schema],world)
        self.assertEqual(ex.execute(dict(call_id='z',name='clock_sounding_name',arguments=dict(city_name='干扰城'))),dict(ok=True,weather='冰雹'))
        with self.assertRaisesRegex(ValueError,'invalid_arguments'):ex.execute(dict(call_id='z',name='clock_sounding_name',arguments=dict(city='干扰城')))
        bad=copy.deepcopy(schema);bad['description']='猜测天气'
        with self.assertRaisesRegex(ValueError,'unsupported'):e.OfflineExecutor([bad],world)

    def test_closed_loop_all_variants_execute_real_fixture_default_newline(self):
        for split,indices in [('train',(0,1,2,240,258,280,281,298,299)),('opened-dev',(0,1,48,52,56,59))]:
            for op in ('time','weather'):
                for i in indices:
                    row,world=b.make_scene(split,op,i);outputs=iter(m['content'] for m in row['wire_messages'] if m['role']=='assistant')
                    def generate(_):
                        text=next(outputs);return dict(text=text,stop_reason='newline',generated_ids=[ord(c) for c in text])
                    r=e.run_episode(row,generate,lambda s:[ord(c) for c in s],'角色：小学生。\n',world=world)
                    self.assertTrue(r['metrics']['full_chain'],(split,op,i,r['violations'],r['metrics']))

    def test_wrong_city_gets_actual_other_city_result_never_reference(self):
        row,world=b.make_scene('opened-dev','weather',3);call=json.loads(row['wire_messages'][2]['content']);key=next(iter(call['arguments']));call['arguments'][key]='干扰城'
        outputs=iter([e.dumps(call),'离线模拟记录里是冰雹。']);requests=[]
        def generate(request):
            requests.append(request);text=next(outputs);return dict(text=text,stop_reason='newline',generated_ids=[])
        r=e.run_episode(row,generate,lambda s:[ord(c) for c in s],'',world=world)
        self.assertEqual(json.loads(r['actions'][0]['execution_result']),dict(ok=True,weather='冰雹'))
        self.assertIn('冰雹',requests[-1]['wire_messages'][-1]['content']);self.assertFalse(r['metrics']['full_chain'])

    def test_actual_frozen_files_hashes_and_independent_oracle(self):
        folder=Path(__file__).resolve().parents[1]/'data/clock-weather-retention-v1'
        manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        self.assertFalse(manifest['training_ready']);self.assertFalse(manifest['deployment'])
        for name,expected in manifest['files'].items():self.assertEqual(e.sha(folder/name),expected)
        splits={}
        for split in ('train','opened-dev'):splits[split]=(e.read_jsonl(folder/f'{split}.jsonl'),e.read_jsonl(folder/f'{split}.worlds.jsonl'))
        self.assertEqual(v.validate_dataset(splits),manifest['validation'])


if __name__=='__main__':unittest.main()
