import json
from pathlib import Path
import tempfile
import unittest
import compose_expanded_course as c


class ComposeTests(unittest.TestCase):
    def row(self,q,a,**extra):return dict(messages=[{'role':'user','content':q},{'role':'assistant','content':a}],capability='chat',subject='language_dialogue',**extra)
    def write(self,p,rows):p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf-8');return p
    def test_all_sources_mandatory_and_open_references(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);base=self.write(p/'base.jsonl',[self.row('【对话】你好','你好'),self.row('背诗','诗句',poem_id='p1'),self.row('1+1','2',core_fact='f1')])
            new=self.write(p/'new.jsonl',[self.row('你好','你好'),self.row('同题作文','第一篇'),self.row('同题作文','第二篇'),self.row('朋友叫什么','周明川')])
            vocab=p/'vocab.json';vocab.write_text('{"vocabulary":"你好"}',encoding='utf-8')
            persona=p/'persona.json';persona.write_text('{"name":"甲","city":"乙","grade":"一年级","father":"丙"}',encoding='utf-8')
            result=c.compose([('base',base),('new',new)],[],vocab,persona,p/'out',expected_poems=1,expected_core_facts=1,forbidden_entities=['周明川'])
            self.assertEqual(result['rows'],5);self.assertEqual(result['duplicate_rows'],1)
            self.assertEqual(result['multiple_reference_contexts'],1)
            self.assertEqual(result['heldout_entity_guard']['rejected_rows_by_source']['new'],1)
            rows=list(map(json.loads,(p/'out/train.candidate.jsonl').read_text(encoding='utf-8').splitlines()))
            self.assertEqual(sum(r['messages'][0]['content']=='同题作文' for r in rows),2)
            self.assertEqual(result['mandatory_coverage'],{'poetry_entries':1,'poetry_rows':1,'core_facts':1,'core_rows':1})
            self.assertFalse(result['training_ready'])
            with self.assertRaises(FileExistsError):c.compose([('base',base)],[],vocab,persona,p/'out',expected_poems=1,expected_core_facts=1)

    def test_never_silently_admit_wrong_split_or_newline(self):
        for row in [self.row('问\n坏','答'),self.row('问','答',split='sealed')]:
            with self.assertRaises(ValueError):c.validate_row(row)

    def test_rule_fact_guard_unifies_quotient_remainder_and_reversed_comparison(self):
        quotient={'capability':'math','messages':[{'role':'user','content':'请计算：12÷3。只给结果。'}]}
        remainder={'capability':'math','messages':[{'role':'user','content':'把12个球平均装进3个袋子，每袋装几个，还剩几个？只给商和余数，格式为商q，余数r。'}]}
        self.assertEqual(c.rule_fact_key(quotient),c.rule_fact_key(remainder))
        tagged=dict(quotient,messages=[{'role':'user','content':'【解题】请计算：12÷3。只给结果。'}])
        self.assertEqual(c.rule_fact_key(tagged),c.rule_fact_key(remainder))
        def compare(a,b):return {'capability':'math','messages':[{'role':'user','content':f'比较{a}和{b}，前者是大于、小于还是等于后者？只回答关系。'}]}
        self.assertEqual(c.rule_fact_key(compare(3,4)),c.rule_fact_key(compare(4,3)))

    def test_document_guard_is_independent_of_source_alias(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);train=self.write(p/'train.jsonl',[self.row('改写的题目','回答',document_id='shared-document')])
            ev=self.write(p/'dev.jsonl',[self.row('原题目','回答',document_id='shared-document')])
            vocab=p/'vocab.json';vocab.write_text('{"vocabulary":"你好"}',encoding='utf-8')
            persona=p/'persona.json';persona.write_text('{"name":"甲","city":"乙","grade":"一年级","father":"丙"}',encoding='utf-8')
            result=c.compose([('train-alias',train)],[('dev-alias',ev)],vocab,persona,p/'out',expected_poems=0,expected_core_facts=0)
            self.assertEqual(result['rows'],0)


if __name__=='__main__':unittest.main()
