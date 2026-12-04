import copy,json,unittest
from course_row_contract import adapt_wire,digest,restore_wire
from course_quality_rules import analyze

def row(cap,messages,**extra):
    return {'id':cap+':fixture','capability':cap,'subject':cap,'category':'fixture','format':'dialogue','messages':messages,'source_document_id':'fixture-parent','fact_id':'fixture-fact','source_origin_class':'new','split':'unassigned','quality_status':'not-independently-reviewed','metadata':{},'training_ready':False,'deployment':False,**extra}
def pair(q,a):return [{'role':'user','content':q},{'role':'assistant','content':a}]
def tool_row(native=False):
    schema={'name':'times','description':'两个整数相乘','inputSchema':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b'],'additionalProperties':False}} if native else {'name':'times','description':'两个整数相乘','parameters':{'a':'integer','b':'integer'}}
    wire=[{'role':'system','content':json.dumps({'tools':[schema]},ensure_ascii=False)},{'role':'user','content':'计算2乘3。'},{'role':'assistant','content':'{"call_id":"c1","name":"times","arguments":{"a":2,"b":3}}'},{'role':'tool','tool_call_id':'c1','name':'times','content':'{"value":6}'},{'role':'assistant','content':'结果是6。'}]
    messages,mapping=adapt_wire(wire)
    return row('tools',messages,wire_messages=wire,metadata={'adapter_map':mapping,'adapter':'lossless-go-carriers-v1'})
class Quality(unittest.TestCase):
    def test_tool_schema_values_and_role_identity_preserved(self):
        original=tool_row();result=analyze(original);fixed=result['row'];context=json.loads(fixed['wire_messages'][0]['content'])
        self.assertIn('inputSchema',context['tools'][0]);self.assertNotIn('parameters',context['tools'][0])
        self.assertEqual(fixed['wire_messages'][2:],original['wire_messages'][2:]);self.assertEqual(restore_wire(fixed['messages'],fixed['metadata']['adapter_map']),fixed['wire_messages'])
        self.assertIn('parameters',json.loads(original['wire_messages'][0]['content'])['tools'][0]);self.assertFalse(result['quarantine'])
    def test_bad_tool_result_id_is_quarantined(self):
        original=tool_row();original['wire_messages'][3]['tool_call_id']='wrong'
        self.assertTrue(analyze(original)['quarantine'])
    def test_native_optional_schema_preserved(self):
        original=tool_row(True);result=analyze(original)
        self.assertEqual(result['row']['wire_messages'],original['wire_messages'])
        self.assertFalse(any(f['rule']=='tool_schema_flat_to_inputSchema' for f in result['findings']))
    def test_reading_category_is_not_knowledge(self):
        original=row('reading',pair('短文：今天下雨。 问题：天气怎样？','下雨。'),category='gpu2-knowledge',metadata={'reading_kind':'literal','evidence':['今天下雨']})
        result=analyze(original);self.assertEqual(result['row']['category'],'reading-literal');self.assertEqual(result['row']['messages'],original['messages'])
    def test_fraction_expansion_is_true_and_answer_span_rebound(self):
        original=row('math',pair('题纸编号3599，这个编号不参与计算。下面算式的结果是多少：94/19+67/62？请列出每一步算式，最后写答案。','94/19+67/62=7101/1178；答案：7101/1178'),category='fraction-add',format='trace')
        result=analyze(original);answer=result['row']['messages'][-1]['content']
        self.assertIn('94/19=5828/1178',answer);self.assertIn('67/62=1273/1178',answer)
        self.assertTrue(answer.endswith('答案：7101/1178'));self.assertGreaterEqual(answer.count('='),3)
        span=result['row']['answer_spans'][0];self.assertEqual(answer[span['start']:span['end']],'7101/1178')
    def test_incorrect_numeric_gold_recomputed_from_actual_question(self):
        original=row('math',pair('算式2+3等于多少？只给结果。','6'),category='integer-add',format='direct')
        fixed=analyze(original)['row'];self.assertEqual(fixed['messages'][-1]['content'],'5')
    def test_valid_decimal_spelling_is_preserved(self):
        original=row('math',pair('算式1÷2等于多少？只给结果。','0.5'),format='direct')
        result=analyze(original);self.assertEqual(result['row']['messages'][-1]['content'],'0.5')
        self.assertEqual(result['row']['answer'],'0.5');self.assertFalse(result['quarantine'])
    def test_laughter_word_not_damaged(self):
        original=row('dialogue',pair('解释哈哈镜。','哈哈镜能让影像变形。'))
        self.assertEqual(analyze(original)['row']['messages'],original['messages'])
        original=row('dialogue',pair('一','哈哈，第一件事。')+pair('二','哈哈，第二件事。')+pair('三','哈哈，第三件事。'))
        fixed=analyze(original)['row'];self.assertEqual(fixed['messages'][1]['content'],'哈哈，第一件事。');self.assertEqual(fixed['messages'][3]['content'],'第二件事。')
    def test_single_hop_not_fake_multihop(self):
        original=row('cot',pair('请根据已知信息回答。丁比丙小。己比丁小。丙和丁谁大？请写出推导过程。','推导：丁比丙小，己比丁小；这些条件连起来可以得到丙比丁大。答案：丙比丁大。'))
        fixed=analyze(original)['row']['messages'][-1]['content'];self.assertNotIn('连起来',fixed);self.assertNotIn('己',fixed);self.assertIn('丙比丁大',fixed)
    def test_inverse_relational_answer_is_semantically_equal(self):
        original=row('cot',pair('请根据已知信息回答。丙比甲大。甲比庚大。丙和庚谁大？请写出推导过程。','推导：丙比甲大，甲比庚大；这些条件连起来可以得到丙比庚大。答案：庚比丙小。'))
        result=analyze(original);self.assertEqual(result['row']['messages'],original['messages'])
        self.assertFalse(any(f['rule']=='cot_final_recomputed' for f in result['findings']))
    def test_suspected_pet_affect_not_confused_with_cautious_response(self):
        bad=row('dialogue',pair('它哈气不理我了。','看来它很开心，戳中萌点了。'))
        result=analyze(bad);self.assertTrue(result['quarantine']);self.assertTrue(any(f['confidence']=='suspected' for f in result['findings']))
        good=row('dialogue',pair('它哈气不理我了。','不一定是开心，先让它自己待一会儿吧。'))
        self.assertFalse(analyze(good)['quarantine'])
    def test_exact_patch_never_applied_to_other_row(self):
        original=row('essay',pair('作文','原句。'))
        patch={'rows':{original['id']:{'messages_sha256':digest(original['messages']),'replacements':[{'message_index':1,'before':'原句。','after':'改句。'}]}},'parents':{}}
        self.assertEqual(analyze(original,patch)['row']['messages'][-1]['content'],'改句。')
        other=copy.deepcopy(original);other['id']='another';self.assertEqual(analyze(other,patch)['row']['messages'][-1]['content'],'原句。')
    def test_direct_one_hop_reasoning_not_treated_as_error(self):
        original=row('reasoning',pair('请阅读这些比较事实：甲比乙大；甲比丙大。问题：乙比甲大吗？只回答是、否或无法确定。','否'),format='direct')
        self.assertEqual(analyze(original)['row']['messages'],original['messages'])
if __name__=='__main__':unittest.main(verbosity=2)
