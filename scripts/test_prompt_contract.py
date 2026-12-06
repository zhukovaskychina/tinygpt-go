import copy
import unittest

import prompt_contract as contract


class PromptContractTests(unittest.TestCase):
    def test_only_recognized_leading_labels_are_removed_repeatedly(self):
        for label in ('对话', '作文', '解题', '推理', '工具', '推导'):
            text = f'【{label}】自然问题'
            self.assertTrue(contract.has_task_label(text))
            self.assertEqual(contract.strip_task_labels(text), '自然问题')
        self.assertEqual(contract.strip_task_labels(' \n【对话】 【推理】\t【推导】自然问题'), '自然问题')
        self.assertFalse(contract.has_task_label('自然问题'))

    def test_internal_mentions_and_unknown_brackets_preserved(self):
        for text in ('请解释【推理】的意思。', '【重点】保留这个标题', '【未知】【工具】不是任务前缀',
                     '  不带标签的问题  ', '《唐诗三百首》是什么？'):
            self.assertEqual(contract.strip_task_labels(text), text)
            self.assertFalse(contract.has_task_label(text))
        self.assertEqual(contract.strip_task_labels('【对话】请解释【工具】。'), '请解释【工具】。')

    def test_all_user_turns_normalized_without_mutation_or_assistant_changes(self):
        messages = [{'role': 'user', 'content': '【对话】第一问', 'id': 1},
                    {'role': 'assistant', 'content': '【推导】助手原文  '},
                    {'role': 'user', 'content': '【工具】【推理】第二问'}]
        before = copy.deepcopy(messages)
        normalized = contract.normalize_messages(messages)
        self.assertEqual([m['content'] for m in normalized], ['第一问', '【推导】助手原文  ', '第二问'])
        self.assertEqual(messages, before)
        self.assertIsNot(normalized, messages)
        for old, new in zip(messages, normalized):
            self.assertIsNot(old, new)
        contract.validate_task_tag_free(normalized)
        normalized[0]['content'] = '新内容'
        self.assertEqual(messages, before)

    def test_validation_checks_later_user_turn_and_ignores_assistant_label(self):
        contract.validate_task_tag_free([{'role': 'assistant', 'content': '【作文】原文'}])
        with self.assertRaisesRegex(ValueError, '2'):
            contract.validate_task_tag_free([{'role': 'user', 'content': '第一问'},
                                             {'role': 'assistant', 'content': '回答'},
                                             {'role': 'user', 'content': ' 【解题】第二问'}])

    def test_strict_course_removes_all_six_markers_in_all_roles_but_preserves_protocol(self):
        messages = [{'role': 'user', 'content': '【对话】请解释【推理】。', 'category': '【作文】'},
                    {'role': 'assistant', 'content': '【推导】这是【工具】示例。'},
                    {'role': 'user', 'content': '【重点】计算【解题】这一问。'},
                    {'role': 'assistant', 'content': '{"call_id":"c1","name":"add","arguments":{"a":2,"b":3}}'}]
        before = copy.deepcopy(messages)
        result = contract.normalize_training_messages(messages)
        contract.assert_no_task_markers(result)
        self.assertEqual(result[0]['content'], '请解释。')
        self.assertEqual(result[1]['content'], '这是示例。')
        self.assertEqual(result[2]['content'], '【重点】计算这一问。')
        self.assertEqual(result[3]['content'], messages[3]['content'])
        self.assertEqual(result[0]['category'], '【作文】')
        self.assertEqual(messages, before)
        for index in range(len(messages)):
            bad = copy.deepcopy(result)
            bad[index]['content'] += '引文【作文】'
            with self.assertRaisesRegex(ValueError, str(index)):
                contract.assert_no_task_markers(bad)


if __name__ == '__main__':
    unittest.main()
