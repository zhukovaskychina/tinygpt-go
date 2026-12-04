import copy,json,unittest
from mcp_course import make,validate,adapt_wire
from prepare import extra_math,validate_extra
from persistent_memory import validate as validate_persistent
from comparison_remainder import validate as validate_explained
class Coverage(unittest.TestCase):
    def sync(self,r):r['messages'],r['metadata']['adapter_map']=adapt_wire(r['wire_messages']);return r
    def test_actual_results_and_required_args(self):
        r=make(20,'search_read_compute');self.assertTrue(validate(r))
        changed=copy.deepcopy(r)
        tool=next(m for m in changed['wire_messages'] if m['role']=='tool')
        tool['content']='{"content":[{"type":"text","text":"forged"}],"isError":false}'
        with self.assertRaises(ValueError):validate(self.sync(changed))
    def test_unknown_tool_name_is_not_routed_by_keyword(self):
        r=make(31,'read_file');self.assertTrue(validate(r))
        changed=copy.deepcopy(r);call=next(m for m in changed['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{'))
        payload=json.loads(call['content']);payload['name']='old_read';call['content']=json.dumps(payload)
        with self.assertRaises(ValueError):validate(self.sync(changed))
        changed=copy.deepcopy(r)
        call=next(m for m in changed['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{'))
        payload=json.loads(call['content']);payload['arguments']['extra']='unexpected';call['content']=json.dumps(payload)
        with self.assertRaises(ValueError):validate(self.sync(changed))
    def test_latest_path_and_failed_memory(self):
        r=make(22,'correct_path');self.assertTrue(validate(r))
        changed=copy.deepcopy(r);call=next(m for m in changed['wire_messages'] if m['role']=='assistant' and m['content'].startswith('{'))
        payload=json.loads(call['content']);payload['arguments']['path']='/notes/old00022.txt';call['content']=json.dumps(payload)
        with self.assertRaises(ValueError):validate(self.sync(changed))
        r=make(23,'memory_missing');r['wire_messages'][-1]['content']='保存的昵称是小兔。'
        with self.assertRaises(ValueError):validate(self.sync(r))
    def test_success_requires_actual_save_and_readback(self):
        r=make(24,'memory_update_readback');self.assertTrue(validate(r))
        r['wire_messages']=[m for i,m in enumerate(r['wire_messages']) if i not in (2,3)]
        with self.assertRaises(ValueError):validate(self.sync(r))
    def test_all_new_short_traces_and_mutation(self):
        rows=extra_math()
        for r in rows:validate_extra(r)
        for offset in range(0,3000,500):
            r=copy.deepcopy(rows[offset]);a=r['messages'][-1]['content'];r['messages'][-1]['content']=a.replace('答案：','答案：999')
            with self.assertRaises(ValueError):validate_extra(r)
        r=copy.deepcopy(rows[0]);r['messages'][-1]['content']='1+1=2；'+r['messages'][-1]['content'].split('；')[-1]
        with self.assertRaises(ValueError):validate_extra(r)
    def test_fraction_and_remainder_bad_explanations(self):
        good={'messages':[{'role':'user','content':'比较1/2和2/3的大小，请先求前者减后者的差，再写答案。'},{'role':'assistant','content':'差值：(1/2)-(2/3)=-1/6；差值是负数；答案：小于'}]}
        validate_explained(good)
        bad=copy.deepcopy(good);bad['messages'][-1]['content']=bad['messages'][-1]['content'].replace('负数','正数')
        with self.assertRaises(ValueError):validate_explained(bad)
        bad={'messages':[{'role':'user','content':'把17个物品每5个分成一组，能分几组，还余几个？请写出乘法验算，最后写商和余数。'},{'role':'assistant','content':'5×2+7=17；余数7小于除数5；答案：商2，余数7'}]}
        with self.assertRaises(ValueError):validate_explained(bad)
if __name__=='__main__':unittest.main(verbosity=2)
