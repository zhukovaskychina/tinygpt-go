import copy,json,unittest
from course_row_contract import convert,digest,normalize_text,undo_text,adapt_wire,restore_wire
class Contract(unittest.TestCase):
    def source(self,**kw):return {'path':'fixture.jsonl','sha256':'0'*64,'pool':'dialogue','replay_class':'new',**kw}
    def test_paragraph_and_marker_roundtrip(self):
        original='【对话】甲\r\n\r\n乙【工具】丙'
        text,edits,offsets=normalize_text(original)
        self.assertEqual(text,'甲  乙丙');self.assertEqual(undo_text(text,edits),original)
        self.assertEqual(offsets[-1],len(text))
    def test_existing_answer_offsets_survive_newline(self):
        raw={'id':'q','messages':[{'role':'user','content':'【解题】算一下'},{'role':'assistant','content':'先算。\n答案：12'}],'answer_spans':[{'message_index':1,'start':7,'end':9}]}
        # Explicit source offsets are Unicode characters, not UTF-8 byte offsets.
        raw['answer_spans'][0].update(start=raw['messages'][1]['content'].index('12'),end=len(raw['messages'][1]['content']))
        row,changes=convert(raw,self.source(pool='math'),1);span=row['answer_spans'][0]
        self.assertEqual(row['messages'][1]['content'][span['start']:span['end']],'12')
        self.assertEqual(raw['messages'][1]['content'],'先算。\n答案：12')
    def test_tool_ids_and_json_values_preserved(self):
        wire=[{'role':'system','content':'当前工具说明。'},{'role':'user','content':'【工具】读取资料'},{'role':'assistant','content':'{\n"call_id":"c1","name":"read","arguments":{"path":"a"}\n}'},{'role':'tool','tool_call_id':'c1','name':'read','content':json.dumps({'content':[{'type':'text','text':'甲\n乙'}]},ensure_ascii=False)},{'role':'assistant','content':'读到了。\n已经结束。'}]
        row,_=convert({'wire_messages':wire},self.source(pool='tools'),1)
        self.assertEqual(restore_wire(row['messages'],row['metadata']['adapter_map']),row['wire_messages'])
        self.assertEqual(json.loads(wire[2]['content']),json.loads(row['wire_messages'][2]['content']))
        self.assertEqual(json.loads(wire[3]['content']),json.loads(row['wire_messages'][3]['content']))
        damaged=copy.deepcopy(wire);damaged[3]['tool_call_id']='wrong'
        with self.assertRaises(ValueError):convert({'wire_messages':damaged},self.source(pool='tools'),1)
    def test_explicit_pool_map_and_answer_binding(self):
        raw={'category':'gpu2-7','capability':'cot','messages':[{'role':'user','content':'信息够吗？'},{'role':'assistant','content':'没有共同对象。\n答案：无法确定。'}]}
        row,_=convert(raw,self.source(pool=None,category_pool_map={'gpu2-7':'reasoning'},terminal_answer_marker='答案：'),1)
        self.assertEqual(row['capability'],'reasoning');self.assertEqual(row['split'],'unassigned')
        span=row['answer_spans'][0];self.assertEqual(row['messages'][-1]['content'][span['start']:span['end']],'无法确定')
    def test_metadata_not_fed_and_no_quality_promotion(self):
        raw={'quality_status':'format-only','metadata':{'private_answer':'【解题】秘密'},'messages':[{'role':'user','content':'你好'},{'role':'assistant','content':'你好呀'}]}
        row,_=convert(raw,self.source(),1)
        self.assertEqual(row['quality_status'],'format-only');self.assertNotIn('秘密',str(row['messages']));self.assertFalse(row['training_ready'])
if __name__=='__main__':unittest.main(verbosity=2)
