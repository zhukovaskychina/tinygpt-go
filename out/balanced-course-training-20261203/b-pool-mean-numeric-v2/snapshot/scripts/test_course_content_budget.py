import copy
import unittest

import course_content_budget as b


class ContentBudgetTests(unittest.TestCase):
    def test_known_student_and_appended_vocab_context_raise_minimum(self):
        old = dict(dim=384, layers=9, heads=12, vocab_size=4161, context=1024, gelu=True)
        self.assertEqual(b.student_budget(old)['actual_student_parameters'], 19_528_704)
        new = dict(old, vocab_size=6002, context=2048)
        report = b.student_budget(new)
        self.assertEqual(report['actual_student_parameters'], 21_335_808)
        self.assertEqual(report['minimum_semantic_content_characters'], 42_671_616)
        with self.assertRaises(ValueError): b.student_budget({'hidden_size':4096, 'num_hidden_layers':32})
        with self.assertRaises(ValueError): b.student_budget(dict(new, alibi=True))

    def test_schema_results_transport_and_forged_wire_cannot_pad_semantics(self):
        from build_planning_tools import adapt_wire
        wire = [dict(role='system', content='S'*10000), dict(role='user', content='查甲'),
                dict(role='assistant', content='调用'),
                dict(role='tool', content='R'*10000, name='lookup', tool_call_id='c1'),
                dict(role='assistant', content='甲为晴')]
        messages, _ = adapt_wire(wire)
        row = dict(id='r1', source_document_id='d1', messages=messages, wire_messages=wire)
        audit = b.ContentAudit(); result = audit.add(row)
        self.assertEqual(result['semantic_content_characters'], 7)
        self.assertGreater(result['content_characters'], 20000)
        wrapper_only = copy.deepcopy(row); wrapper_only['id']='r2'; wrapper_only['source_document_id']='d2'
        wrapper_only['wire_messages'][0]['content']='different schema'
        wrapper_only['messages'],_=adapt_wire(wrapper_only['wire_messages'])
        audit.add(wrapper_only)
        self.assertEqual(audit.report()['gate_semantic_content_characters'],7)
        self.assertEqual(audit.report()['unique_semantic_rows'],1)
        forged = copy.deepcopy(row); forged['wire_messages'][1]['content'] += '伪造'
        with self.assertRaisesRegex(ValueError, 'wire'): b.ContentAudit().add(forged)
        del row['wire_messages']
        with self.assertRaisesRegex(ValueError, 'wire'): b.ContentAudit().add(row)

    def test_distinct_full_rows_count_but_duplicate_wrapping_and_messages_are_diagnosed(self):
        a = b.ContentAudit()
        for question in ['甲文问一', '甲文问二']:
            a.add(dict(id=question, source_document_id='same-original', messages=[dict(role='user', content=question), dict(role='assistant', content='对')]))
        r = a.report()
        self.assertEqual(r['semantic_content_characters'], 10)
        self.assertEqual(r['unique_semantic_text_characters'], 9)
        self.assertEqual(r['document_max_row_semantic_characters'], 5)
        self.assertEqual(r['gate_semantic_content_characters'], 10)
        self.assertEqual(r['repeated_document_rows'], 1)
        a.add(dict(id='changed-id', source_document_id='changed-doc', category='other',
                   messages=[dict(role='user', content='甲文问一'),dict(role='assistant', content='对')]))
        self.assertEqual(a.report()['gate_semantic_content_characters'], 10)
        self.assertEqual(a.report()['unique_semantic_rows'], 2)


if __name__ == '__main__': unittest.main()
