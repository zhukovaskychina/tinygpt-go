import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_natural_tools_clean as clean


def dialogue(name="add", a=2, b=3):
    result = a + b if name == "add" else a * b
    op = "加" if name == "add" else "乘"
    return {"capability": "tools", "messages": [
        {"role": "user", "content": f"请计算{a}{op}{b}。"},
        {"role": "assistant", "content": "调用：" + json.dumps(
            {"name": name, "arguments": {"a": a, "b": b}}, ensure_ascii=False)},
        {"role": "user", "content": f"结果：{result}"},
        {"role": "assistant", "content": f"{a}{op}{b}等于{result}。"}]}


class TestCleanTools(unittest.TestCase):
    def test_alias_is_fixed_without_mutating_input(self):
        row = dialogue("mul", 7, 8)
        old = copy.deepcopy(row)
        fixed, changes = clean.clean_row(row)
        self.assertEqual(row, old)
        self.assertIn('"multiply"', fixed["messages"][1]["content"])
        self.assertTrue(changes)
        self.assertEqual(clean.clean_row(fixed)[0], fixed)

    def test_direct_math_and_tool_have_distinct_visible_prompts(self):
        tool = dialogue("multiply", 3, 5)
        direct = {"capability": "math", "messages": [tool["messages"][0],
                  {"role": "assistant", "content": "答案：15。"}]}
        self.assertEqual(clean.audit_actions([tool, direct])["action_conflicts"], 1)
        fixed, _ = clean.clean_row(direct)
        self.assertIn("不调用工具", fixed["messages"][0]["content"])
        self.assertEqual(clean.audit_actions([tool, fixed])["action_conflicts"], 0)

    def test_normalized_whitespace_does_not_hide_conflict(self):
        tool = dialogue()
        direct = {"capability": "chat", "messages": [
            {"role": "user", "content": "请计算 2 加 3。"},
            {"role": "assistant", "content": "答案：5。"}]}
        self.assertEqual(clean.audit_actions([tool, direct])["action_conflicts"], 1)

    def test_direct_arithmetic_with_chat_metadata_is_also_disambiguated(self):
        direct = {"capability": "chat", "messages": [
            {"role": "user", "content": "1乘2等于多少？"},
            {"role": "assistant", "content": "答案：2。"}]}
        fixed, _ = clean.clean_row(direct)
        self.assertTrue(fixed["messages"][0]["content"].startswith(clean.DIRECT))

    def test_bad_results_and_unsupported_tools_are_quarantined(self):
        wrong = dialogue()
        wrong["messages"][2]["content"] = "结果：9"
        unsupported = dialogue("get_weather")
        legacy_time = dialogue()
        legacy_time["messages"][1]["content"] = '调用：{"name":"get_time","arguments":{}}'
        legacy_time["messages"][2]["content"] = "结果：晚上5点15分"
        for row in (wrong, unsupported, legacy_time):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    clean.clean_row(row)

    def test_wrong_final_is_not_silently_rewritten_as_correct(self):
        row = dialogue()
        row["messages"][3]["content"] = "结果是8。"
        with self.assertRaises(ValueError):
            clean.clean_row(row)

    def test_first_turn_supplement_is_valid_and_balanced(self):
        rows = clean.make_first_turn_rows(24, "unit-test")
        report = clean.audit_actions(rows)
        self.assertEqual(report["first_turn_calls"], {"add": 24, "multiply": 24, "get_time": 24})
        self.assertEqual(len({clean.message_key(r) for r in rows}), 72)
        for row in rows:
            self.assertEqual(clean.clean_row(row)[0], row)

    def test_build_freezes_inputs_preserves_six_caps_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            train, replay, suite = root / "train.jsonl", root / "replay.jsonl", root / "suite.json"
            train.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in
                                         (dialogue(), dialogue("multiply", 4, 3))) + "\n", encoding="utf-8")
            replay_rows = []
            for cap in clean.CAPS:
                for i in range(2):
                    row = dialogue("multiply", i + 4, 3) if cap == "tools" else {
                        "capability": cap, "messages": [{"role": "user", "content": f"{cap}你好{i}"},
                                                        {"role": "assistant", "content": "你好。"}]}
                    replay_rows.append(row)
            replay.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in replay_rows) + "\n", encoding="utf-8")
            suite.write_text('{"tools":[]}', encoding="utf-8")
            frozen = [p.read_bytes() for p in (train, replay, suite)]
            output = root / "out"
            report = clean.build_dataset(train, replay, suite, output, supplement_per_tool=4,
                                         replay_per_cap=2)
            self.assertEqual(report["audit"]["action_conflicts"], 0)
            self.assertEqual(report["replay"]["per_capability"], {cap: 2 for cap in clean.CAPS})
            self.assertEqual(report["train"]["rows"], 14)
            self.assertEqual(report["train_replay_exact_overlap"], 1)
            self.assertFalse(report["training_authorized"])
            self.assertFalse(report["deployment"])
            self.assertEqual(frozen, [p.read_bytes() for p in (train, replay, suite)])
            with self.assertRaises(ValueError):
                clean.build_dataset(train, replay, suite, output, supplement_per_tool=4, replay_per_cap=2)
            again = root / "again"
            clean.build_dataset(train, replay, suite, again, supplement_per_tool=4, replay_per_cap=2)
            self.assertEqual((output / "train.jsonl").read_bytes(), (again / "train.jsonl").read_bytes())


if __name__ == "__main__":
    unittest.main()
