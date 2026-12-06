import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from fractions import Fraction

import score_retention_math as s

ROOT=Path(__file__).resolve().parents[1]
CASES=ROOT/'out/balanced-course-training-20261203/eval-contract-v2/math.generalization.jsonl'


class RetentionMathTests(unittest.TestCase):
    def test_actual100_gold_independently_recomputed_and_all14_grammars_covered(self):
        audit=s.audit_cases(CASES)
        self.assertEqual(audit['rows'],100);self.assertEqual(audit['gold_verified'],100)
        self.assertEqual(len(audit['question_families']),14)
        self.assertEqual(audit['gold_issues'],[])
        self.assertEqual(audit['gold_missing_unit_warnings'],15)
        self.assertEqual(audit['source_sha256'],hashlib.sha256(CASES.read_bytes()).hexdigest())

    def test_value_format_variants_are_not_exact_regression(self):
        q='请计算3323加5082。'
        for answer in ['8405','答案：8405。','答：8405','结果是8405。','3323+5082=8405。']:
            score=s.score_prediction(q,answer,gold_reference='答案：8405。')
            self.assertTrue(score['value_correct']);self.assertTrue(score['content_correct'])
        self.assertFalse(s.score_prediction(q,'8405',gold_reference='答案：8405。')['strict_reference_exact'])
        q='请计算50分之36加50分之83。'
        for answer in ['119/50','2.38','50分之119','答案：2.3800。','36/50+83/50=119/50=2.38。']:
            self.assertTrue(s.score_prediction(q,answer)['content_correct'],answer)
        self.assertFalse(s.score_prediction('请计算8.86加11.173。','20.03')['value_correct'])

    def test_final_right_but_explicit_wrong_calculation_cannot_pass_content(self):
        score=s.score_prediction('请计算3323加5082。','3×4=13；答案：8405。')
        self.assertTrue(score['value_correct']);self.assertFalse(score['equations_correct'])
        self.assertFalse(score['content_correct'])
        self.assertFalse(s.score_prediction('请计算252乘39。','252×39=9829；答案：9828。')['content_correct'])
        self.assertTrue(s.score_prediction('请解方程。x加947等于1086，求x。','x+947=1086；答案：x=139。')['content_correct'])
        self.assertFalse(s.score_prediction('x加947等于1086，x是多少？','x=140')['content_correct'])

    def test_units_bind_to_the_requested_quantity_without_hiding_omissions(self):
        q='小明有一本810元的书，买了23本，一共多少元？'
        for answer in ['18630元','答案：18630（元）。','810×23=18630元。']:
            score=s.score_prediction(q,answer);self.assertTrue(score['content_correct']);self.assertFalse(score['missing_unit'])
        bare=s.score_prediction(q,'18630')
        self.assertTrue(bare['content_correct']);self.assertTrue(bare['missing_unit']);self.assertFalse(bare['unit_complete_correct'])
        wrong=s.score_prediction(q,'18630页');self.assertTrue(wrong['value_correct']);self.assertFalse(wrong['unit_binding_correct']);self.assertFalse(wrong['content_correct'])
        intermediate=s.score_prediction(q,'810×23=18630页；答案：18630元。')
        self.assertTrue(intermediate['value_correct']);self.assertFalse(intermediate['unit_binding_correct']);self.assertFalse(intermediate['content_correct'])
        self.assertTrue(s.score_prediction('一本书980页，已经读了552页，还剩多少页？','还剩428页。')['content_correct'])

    def test_comparison_direction_and_operand_binding(self):
        q='请比较9339440和5527020的大小。'
        for answer in ['大于','答案：大于。','9339440>5527020','5527020<9339440','9339440比5527020大。']:
            self.assertTrue(s.score_prediction(q,answer)['content_correct'],answer)
        self.assertFalse(s.score_prediction(q,'9339440<5527020')['content_correct'])
        self.assertFalse(s.score_prediction(q,'1<2')['content_correct'])

    def test_fail_closed_grammar_never_picks_the_last_number(self):
        with self.assertRaises(s.UnsupportedQuestion):s.derive_question('算一下这个东西有几个？')
        for answer in ['我猜8405吧，或者8406','8405；8406','幸运数字是8405','3323+5082']:
            result=s.score_prediction('请计算3323加5082。',answer)
            self.assertEqual(result['status'],'unscorable_review',answer)
            self.assertIsNone(result['content_correct'])
        self.assertEqual(s.score_prediction('x加947等于1086，x是多少？','x+947=1086')['status'],'unscorable_review')

    def test_observed_stop_is_independent_of_content_and_never_invented(self):
        q='请计算3323加5082。'
        self.assertIsNone(s.score_prediction(q,'8405')['strict_content_correct'])
        self.assertTrue(s.score_prediction(q,'8405',observed=dict(stop='newline',tokens=4,effective_limit=20))['strict_content_correct'])
        capped=s.score_prediction(q,'8405',observed=dict(stop='length_cap',tokens=4,effective_limit=4))
        self.assertTrue(capped['content_correct']);self.assertFalse(capped['strict_content_correct'])

    def test_gold_error_reported_not_silently_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cases.jsonl'
            row=dict(messages=[dict(role='user',content='请计算2加3。'),dict(role='assistant',content='答案：6。')])
            p.write_text(json.dumps(row,ensure_ascii=False)+'\n',encoding='utf-8');before=p.read_bytes()
            audit=s.audit_cases(p,expected_rows=1)
            self.assertEqual(len(audit['gold_issues']),1);self.assertEqual(p.read_bytes(),before)
            self.assertEqual(s.derive_question(row['messages'][0]['content'])['value'],Fraction(5))


if __name__=='__main__':unittest.main()
