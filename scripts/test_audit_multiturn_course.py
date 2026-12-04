import unittest
from pathlib import Path

import audit_multiturn_course as audit


def messages(*texts):
    return [{'role':'assistant' if i%2 else 'user','content':text} for i,text in enumerate(texts)]


class MultiturnAuditTests(unittest.TestCase):
    def test_user_and_pet_slots_updates_and_role_confusion(self):
        ms=messages('我叫小明，我的小狗叫豆豆。你能记住吗？','记住了。',
                    '我的小狗叫什么名字？','你的小狗叫豆豆。',
                    '更正，我叫小红。','好的。','那我叫什么名字？','我叫乌拉尔的野兔，读小学三年级。')
        checks,signals=audit.mechanical_checks(ms,{'name':'乌拉尔的野兔'})
        self.assertEqual([(c['kind'],c['correct']) for c in checks], [('pet_小狗_binding',True),('user_name_binding',False)])
        self.assertEqual(signals['user_name_update_or_correction'],1)
        self.assertEqual(checks[-1]['expected'],'小红')

    def test_arithmetic_history_and_self_contained_correction_distinguished(self):
        checks,signals=audit.mechanical_checks(messages('3加4等于多少？','3加4等于7。','再加8呢？','7加8等于15。',
                                                       '不对，是10减2。','抱歉，10减2等于8。'),{})
        dependencies=[c['history_dependency'] for c in checks if c['kind']=='arithmetic_answer_alignment']
        self.assertEqual(dependencies,['current_question_self_contained','previous_assistant_scalar','current_question_self_contained'])
        self.assertTrue(all(c['correct'] for c in checks))
        self.assertEqual(signals['self_contained_arithmetic_correction_not_history_test'],1)

    def test_unknown_semantics_are_not_declared_wrong_and_persona_not_user_memory(self):
        checks,signals=audit.mechanical_checks(messages('你叫什么名字？','我叫甲。','你刚才说你住在哪里？','我住在上海。'),{'name':'甲'})
        self.assertEqual(checks,[])
        self.assertEqual(signals['assistant_identity_query_not_user_memory'],1)
        self.assertEqual(signals['fixed_persona_recall_not_identifiable_history_dependency'],1)
        checks,signals=audit.mechanical_checks(messages('阅读故事：我叫甲。','读完了。','他是谁？','甲。'),{})
        self.assertEqual(checks,[])
        self.assertNotIn('user_name_declaration',signals)

    def test_existing_encoder_supervises_each_assistant_and_eos(self):
        source=Path(__file__).resolve().parents[1]/'tools/torch_train.py'
        proof=audit.verify_encoding(audit.load_encoder(source),messages('第一问','第一答','第二问','第二答'),'人设。\n')
        self.assertTrue(proof['passed'])
        self.assertTrue(proof['eos_supervised'])
        self.assertEqual(proof['supervised_tokens'],len('第一答\n第二答\n')+1)
        self.assertEqual(len(proof['assistant_content_spans']),2)


if __name__=='__main__':unittest.main()
