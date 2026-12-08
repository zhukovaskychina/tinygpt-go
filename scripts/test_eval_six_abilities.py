import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_six_abilities as e


class TestEvaluator(unittest.TestCase):
    def test_every_capability_has_100_items(self):
        self.assertEqual(set(e.SETS),
                         {"math", "reasoning", "chat", "chat_mt", "essay", "tools", "cot"})
        self.assertNotIn("chat_mt", e.DEFAULT_SETS.split(","))
        for name, (path, limit, tokens) in e.SETS.items():
            self.assertGreaterEqual(limit, 100, name)
            self.assertTrue(path.endswith(".generalization.jsonl"))

    def test_essay_budget_exceeds_longest_observed_target(self):
        self.assertGreaterEqual(e.SETS["essay"][2], 1024)

    def test_rubric_weights_sum_to_100(self):
        self.assertEqual(sum(e.ESSAY_RUBRIC.values()), 100)
        self.assertEqual(sum(e.CHAT_RUBRIC.values()), 100)

    def test_generation_budget_respects_context(self):
        self.assertEqual(e.generation_budget(1024, 50, 1024), 973)
        self.assertEqual(e.generation_budget(4096, 50, 1024), 1024)

    def test_tool_multi_turn_scores_later_turns(self):
        rows = [{"messages": [
            {"role": "user", "content": "查天气"},
            {"role": "assistant", "content": '调用：{"name":"get_weather","arguments":{"city":"上海"}}'},
            {"role": "user", "content": "结果：晴"},
            {"role": "assistant", "content": "上海晴。"}]}]
        outputs = [[
            '调用：{"name":"get_weather","arguments":{"city":"上海"}}',
            "上海晴。",
        ]]
        report = e.score_tools(rows, outputs, mode="gold-history")
        self.assertEqual(report["final_correct"], 1)
        self.assertEqual(report["full_correct"], 1)
        self.assertEqual(report["turns_checked"], 2)

    def test_tool_wrong_second_turn_is_not_full(self):
        rows = [{"messages": [
            {"role": "user", "content": "查天气"},
            {"role": "assistant", "content": '调用：{"name":"get_weather","arguments":{"city":"上海"}}'},
            {"role": "user", "content": "结果：晴"},
            {"role": "assistant", "content": "上海晴。"}]}]
        outputs = [[
            '调用：{"name":"get_weather","arguments":{"city":"上海"}}',
            "北京晴。",
        ]]
        report = e.score_tools(rows, outputs)
        self.assertEqual(report["full_correct"], 0)
        self.assertEqual(report["final_correct"], 0)


if __name__ == "__main__":
    unittest.main()
