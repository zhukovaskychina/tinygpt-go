import json,re,unittest
from knowledge_checks import admit,question_key,parse_card
class Checks(unittest.TestCase):
    def content(self):return {'question':'种植角的两盆相同植物，一盆长期放在没有光的柜子里，能一直正常生长吗？','answer':'通常不能。植物长期生长需要适合的光照，缺光会影响制造养分。还要结合水分和温度等条件观察，不能把所有变化都归因于光照。'}
    def test_valid_single_line_messages(self):
        value=self.content();value['answer']+='\n可以持续记录变化。';m=admit(json.dumps(value,ensure_ascii=False),'eos',re.compile('不存在名字'))
        self.assertEqual([x['role'] for x in m],['user','assistant']);self.assertNotIn('\n',m[1]['content'])
    def test_truncation_extra_keys_context_and_held_rejected(self):
        value=self.content()
        with self.assertRaisesRegex(ValueError,'truncated'):admit(json.dumps(value),'length',re.compile('无名'))
        with self.assertRaisesRegex(ValueError,'held name'):admit(json.dumps(value),'eos',re.compile('种植角'))
        value['question']='如图中的两盆植物长期放在不同的地方，为什么长得不一样呢？'
        with self.assertRaisesRegex(ValueError,'external context'):admit(json.dumps(value),'eos',re.compile('无名'))
        value=self.content();value['extra']='no'
        with self.assertRaisesRegex(ValueError,'JSON keys'):admit(json.dumps(value),'eos',re.compile('无名'))
    def test_native_card_requires_real_closing_boundary(self):
        value=[self.content() for _ in range(8)];text='核对概念。'+chr(60)+'/think>'+json.dumps(value,ensure_ascii=False)
        final,items=parse_card(text);self.assertEqual(len(items),8)
        with self.assertRaisesRegex(ValueError,'native thinking'):parse_card(json.dumps(value))
        with self.assertRaisesRegex(ValueError,'eight QA'):parse_card('思考</think>[]')
    def test_task_labels_rejected_and_question_key(self):
        value=self.content();value['question']='【对话】'+value['question']
        with self.assertRaisesRegex(ValueError,'marker'):admit(json.dumps(value),'eos',re.compile('无名'))
        self.assertEqual(question_key('水，为什么流动？'),question_key('水为什么流动?'))
if __name__=='__main__':unittest.main(verbosity=2)
