import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trial_natural_chat_tools import assess_tool_record, assert_untagged, execute_tool, parse_tool_call, run_tool


class TestTrialTools(unittest.TestCase):
    def test_parse_and_execute(self):
        call, error = parse_tool_call('调用：{"name":"add","arguments":{"a":2,"b":3}}')
        self.assertIsNone(error)
        self.assertEqual(execute_tool(call), "5")
        call, error = parse_tool_call('调用：{"name":"multiply","arguments":{"a":7,"b":8}}')
        self.assertIsNone(error)
        self.assertEqual(execute_tool(call), "56")

    def test_invalid_or_unsupported(self):
        self.assertIsNotNone(parse_tool_call("答案：5")[1])
        self.assertIsNotNone(parse_tool_call("调用：not json")[1])
        with self.assertRaises(ValueError):
            execute_tool({"name": "get_weather", "arguments": {"city": "上海"}})

    def test_tags_rejected(self):
        assert_untagged("帮帮我")
        with self.assertRaises(ValueError):
            assert_untagged("【工具】帮帮我")

    def trial(self, first, final, tool="add", arguments=None, result=None):
        if arguments is None:
            arguments = {"a": 2, "b": 3}
        with patch("trial_natural_chat_tools.generate_text",
                   side_effect=[([], first), ([], final)]):
            if result is not None:
                with patch("trial_natural_chat_tools.execute_tool", return_value=result):
                    return run_tool(None, None, None, "", 1024, "测试请求", tool,
                                    arguments, 128, set(), "cpu")
            return run_tool(None, None, None, "", 1024, "测试请求", tool,
                            arguments, 128, set(), "cpu")

    def test_wrong_nonempty_answer_is_not_a_closed_loop(self):
        record = self.trial('调用：{"name":"add","arguments":{"a":2,"b":3}}',
                            "2加3等于9。")
        self.assertFalse(record["closed_loop"])

    def test_result_substring_does_not_pass(self):
        for final in ("结果是15。", "5不是正确答案，答案是8。", "2加3等于5。答案是8。",
                      '调用：{"name":"add","arguments":{"a":2,"b":3}}'):
            with self.subTest(final=final):
                self.assertFalse(self.trial(
                    '调用：{"name":"add","arguments":{"a":2,"b":3}}', final)["closed_loop"])

    def test_wrong_operation_with_matching_parameters_does_not_pass(self):
        record = self.trial('调用：{"name":"multiply","arguments":{"a":2,"b":3}}',
                            "2乘3等于6。")
        self.assertFalse(record["closed_loop"])

    def test_parameters_remain_a_separate_metric_for_wrong_tool_names(self):
        record = assess_tool_record({"first_output": '调用：{"name":"mul","arguments":{"a":7,"b":8}}',
                                     "host_result": None, "final": ""},
                                    "multiply", {"a": 7, "b": 8})
        self.assertTrue(record["parameters_correct"])
        self.assertFalse(record["closed_loop"])

    def test_saved_executor_result_is_independently_checked(self):
        record = assess_tool_record({"first_output": '调用：{"name":"add","arguments":{"a":2,"b":3}}',
                                     "host_result": "9", "final": "结果是9。"},
                                    "add", {"a": 2, "b": 3})
        self.assertFalse(record["closed_loop"])
        self.assertEqual(record["failure_stage"], "execution")

    def test_corrupt_time_does_not_pass(self):
        record = self.trial('调用：{"name":"get_time","arguments":{}}',
                            "现在是午2026点320分。", "get_time", {},
                            "2026-12-03 14:03:16 CST")
        self.assertFalse(record["closed_loop"])

    def test_complete_time_result_passes(self):
        record = self.trial('调用：{"name":"get_time","arguments":{}}',
                            "现在是2026-12-03 14:03:16 CST。", "get_time", {},
                            "2026-12-03 14:03:16 CST")
        self.assertTrue(record["closed_loop"])

    def test_equation_and_bare_result_pass(self):
        for final in ("2加3等于5。", "结果是5。", "5", "2 + 3 = 5。"):
            with self.subTest(final=final):
                self.assertTrue(self.trial(
                    '调用：{"name":"add","arguments":{"a":2,"b":3}}', final)["closed_loop"])

    def test_incorrect_equation_operands_do_not_pass(self):
        self.assertFalse(self.trial(
            '调用：{"name":"add","arguments":{"a":2,"b":3}}',
            "1加4等于5。")["closed_loop"])

    def test_extra_arguments_and_boolean_operands_rejected(self):
        for arguments in ({"a": 2, "b": 3, "extra": 1}, {"a": True, "b": 3}):
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    execute_tool({"name": "add", "arguments": arguments})

    def test_parse_rejects_trailing_text_and_duplicate_keys(self):
        for payload in ('调用：{"name":"add","arguments":{"a":2,"b":3}}\n答案：5。',
                        '调用：{"name":"add","arguments":{"a":2,"a":9,"b":3}}',
                        '调用：{"name":"add","arguments":{},"extra":1}'):
            with self.subTest(payload=payload):
                self.assertIsNotNone(parse_tool_call(payload)[1])


if __name__ == "__main__":
    unittest.main()
