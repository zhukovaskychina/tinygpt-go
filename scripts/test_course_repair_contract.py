import copy
import json
import unittest

from course_repair_contract import balanced_class_weights, canonical_tool_row, critical_mask


class RepairContractTests(unittest.TestCase):
    def test_real_old_binary_mass_requires_nonuniform_new_unknown(self):
        result=balanced_class_weights({'是':1146,'否':1181,'无法确定':0},.03,{'是':100,'否':100,'无法确定':100},.0495)
        self.assertAlmostEqual(sum(result.values()),.0195)
        for label,count in {'是':1146,'否':1181,'无法确定':0}.items():
            self.assertAlmostEqual(.03*count/2327+result[label],.0495/3)
        self.assertGreater(result['无法确定'],result['是']*8)

    def test_impossible_or_absent_class_is_rejected(self):
        with self.assertRaises(ValueError):balanced_class_weights({'是':10,'否':0,'无法确定':0},.08,{'是':10,'否':10,'无法确定':10},.1)
        with self.assertRaises(ValueError):balanced_class_weights({'是':1,'否':1,'无法确定':0},.03,{'是':1,'否':1,'无法确定':0},.0495)

    def test_wire_normalization_changes_protocol_not_tool_names_or_results(self):
        context={'protocol':'旧协议','tools':[{'name':'加法甲','inputSchema':{'type':'object'}}]}
        wire=[{'role':'system','content':json.dumps(context,ensure_ascii=False)}, {'role':'user','content':'请计算12加7。'}, {'role':'assistant','content':'{"name":"加法甲","call_id":"c1","arguments":{"a":12,"b":7}}'}, {'role':'tool','name':'加法甲','tool_call_id':'c1','content':'{"ok":true,"value":19}'}, {'role':'assistant','content':'19。'}]
        original={'id':'t','wire_messages':wire,'metadata':{}}
        saved=copy.deepcopy(original);new=canonical_tool_row(original)
        self.assertEqual(original,saved)
        self.assertEqual(new['wire_messages'][1:],wire[1:])
        self.assertEqual(json.loads(new['wire_messages'][0]['content'])['tools'],context['tools'])
        self.assertEqual(canonical_tool_row(new)['messages'],new['messages'])
        self.assertNotIn('【工具】',str(new['messages']))

    def test_critical_slots_follow_actual_unicode_assistant_boundaries(self):
        row={'messages':[{'role':'user','content':'谁在甲地？'},{'role':'assistant','content':'小明在甲地。'}], 'critical_spans':[{'message_index':1,'start':0,'end':2}]}
        prefix='角色：学生。\n'
        length=1+len(prefix)+2+len(row['messages'][0]['content'])+1+2+len(row['messages'][1]['content'])+1+1
        mask=critical_mask(row,prefix,length)
        start=1+len(prefix)+2+len(row['messages'][0]['content'])+1+2
        self.assertEqual([i for i,x in enumerate(mask) if x],[start,start+1])
        row['critical_spans'][0]['message_index']=0
        with self.assertRaises(ValueError):critical_mask(row,prefix,length)


if __name__=='__main__':unittest.main()
