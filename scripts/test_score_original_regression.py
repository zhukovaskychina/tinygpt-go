import unittest
from score_original_regression import answer, validate, summarize


class OriginalRegressionTests(unittest.TestCase):
    def test_fields_and_stop(self):
        for text, mode, expected in [
            ("答案：否。", "direct", "否"),
            ("答案： 是。", "direct", ""),
            ("答案：是。还有", "direct", ""),
            ("推导：据事实；答案：无法确定。", "proof", "无法确定"),
            ("推导：据事实；答案： 是 。", "proof", "是"),
            ("推导：；答案：是。", "proof", ""),
            ("推导：据事实；答案：是。；答案：否。", "proof", ""),
            ("推导：据事实\n；答案：是。", "proof", ""),
        ]:
            with self.subTest(text=text):
                self.assertEqual(answer(text, mode, "stop"), expected)
                self.assertEqual(answer(text, mode, "length"), "")

    def test_identity_integrity(self):
        row = dict(id="one", answer="是", question="题目", group="group", query_a="甲", query_b="乙", query_negated=False, fact_scene="world")
        result = dict(case=dict(row), generated="答案：是。", predicted="是", correct=True, stop_reason="stop")
        report = dict(answer_format="direct", results=[result])
        self.assertEqual(validate([row], report, "direct"), {"one": result})
        report["results"] = []
        with self.assertRaises(ValueError):
            validate([row], report, "direct")
        report["results"] = [result, result]
        with self.assertRaises(ValueError):
            validate([row], report, "direct")
        report["results"] = [result]
        result["correct"] = False
        with self.assertRaises(ValueError):
            validate([row], report, "direct")

    def test_groups_need_all_answers(self):
        rows = [dict(id=str(i), answer="是", group="g", query_a="甲", query_b="乙", query_negated=False, fact_scene="world"+str(i)) for i in range(2)]
        results = {"0": dict(correct=True, predicted="是"), "1": dict(correct=False, predicted="未知")}
        metrics = summarize(rows, results)
        self.assertEqual(metrics["accuracy"], [1, 2])
        self.assertEqual(metrics["parents_all_correct"], [0, 1])
        self.assertEqual(metrics["same_query_multiple_worlds_all_correct"], [0, 1])
        self.assertEqual(metrics["valid_fields"], 2)
        self.assertEqual(metrics["valid_classes"], 1)


if __name__ == "__main__":
    unittest.main()
