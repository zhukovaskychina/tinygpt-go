import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


class SourceAuditTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name('audit_elementary_course_sources.py')
        self.assertTrue(path.exists(), 'source audit not implemented')
        spec = importlib.util.spec_from_file_location('audit_sources', path)
        self.audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.audit)

    def test_arithmetic_is_computed_not_taken_from_answer_metadata(self):
        self.assertEqual(self.audit.arithmetic('请计算2加3。', '答案：5。')['correct'], True)
        self.assertEqual(self.audit.arithmetic('请计算2加3。', '答案：6。')['correct'], False)
        self.assertEqual(self.audit.arithmetic('请计算9除以3。', '答案：3。')['correct'], True)
        self.assertIsNone(self.audit.arithmetic('甲的苹果有多少？', '答案：3。'))
        self.assertIsNone(self.audit.arithmetic('请计算56减1乘6。','答案：50。'))
        self.assertIsNone(self.audit.arithmetic('请计算193.5除以5。','答案：38.7。'))
        self.assertTrue(self.audit.arithmetic('请计算9除以7。','答案：1余2。')['correct'])
        self.assertFalse(self.audit.arithmetic('请计算9除以7。','答案：1余3。')['correct'])
        self.assertIsNone(self.audit.arithmetic('请计算1加1。','答案：2个。'))

    def test_content_gold_checker_covers_decimals_fractions_and_word_problems(self):
        self.assertTrue(self.audit.math_gold('请计算8.86加11.173。','答案：20.033。')['correct'])
        self.assertTrue(self.audit.math_gold('请计算26分之29加26分之41。','答案：13分之35。')['correct'])
        self.assertTrue(self.audit.math_gold('长方形长8440宽3866，面积是多少？','答案：32629040。')['correct'])
        self.assertTrue(self.audit.math_gold('x加578等于1082，x是多少？','答案：x=504。')['correct'])
        self.assertFalse(self.audit.math_gold('请计算1加1。','答案：3。')['correct'])

    def test_question_conflicts_and_tags_across_every_user_turn(self):
        rows = [{'capability':'math','messages':[{'role':'user','content':'【解题】1加1等于几？'},{'role':'assistant','content':'答案：2。'}]},
                {'capability':'math','messages':[{'role':'user','content':'1加1等于几？'},{'role':'assistant','content':'答案：3。'}]}]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'rows.jsonl';path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
            result=self.audit.audit_jsonl(path)
        self.assertEqual(result['unique_first_questions'],1)
        self.assertEqual(result['questions_with_multiple_responses'],1)
        self.assertEqual(result['tagged_user_messages'],1)
        self.assertEqual(result['arithmetic']['incorrect'],1)

    def test_reading_only_checks_answer_in_passage(self):
        self.assertTrue(self.audit.reading_support('请阅读短文并回答问题。短文：甲去了北京。问题：甲去了哪里？','北京'))
        self.assertFalse(self.audit.reading_support('短文：甲去了上海。问题：北京是什么？','北京'))
        self.assertIsNone(self.audit.reading_support('不带短文的问答','北京'))

    def test_essay_flags_are_quality_signals_not_automatic_rejection(self):
        flags=self.audit.essay_flags('【作文】题目\n'+('玩具玩具'*15)+'12345')
        self.assertTrue(flags['repeated_substring'])
        self.assertTrue(flags['trailing_digits'])
        self.assertTrue(flags['header_marker'])

    def test_curated_question_answer_source_is_not_counted_as_empty_dialogues(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'qa.jsonl';path.write_text(json.dumps({'question':'中国的首都在哪里？','answer':'北京。','category':'国家常识'},ensure_ascii=False)+'\n',encoding='utf-8')
            result=self.audit.audit_jsonl(path)
        self.assertEqual(result['unique_dialogues'],1)
        self.assertEqual(result['capability_rows'],{'knowledge':1})


if __name__=='__main__':
    unittest.main()
