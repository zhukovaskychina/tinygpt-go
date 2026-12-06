"""Replay gates through the public builder; uses tiny, real JSONL fixtures."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location("replay", Path(__file__).with_name("build_units_contract_replay.py"))


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(Path(SPEC.origin).exists(), "replay builder is not implemented")
        self.mod = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(self.mod)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def row(self, q, a="好", cap="chat"):
        return {"capability": cap, "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]}

    def write(self, name, rows):
        path = self.root / name
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        return path

    def build(self, rows, eval_rows=(), **kw):
        source = self.write("source.jsonl", rows)
        ev = self.write("eval.jsonl", eval_rows)
        return self.mod.build_replay([source], [ev], self.root / "out", set("【对话】问答：\n好甲乙丙丁戊己庚辛壬癸再"), "", quotas={"chat": 2}, consumption={"chat": 3}, max_seq=40, **kw)

    def test_unique_eval_oov_and_context_filters(self):
        rows = [self.row("甲"), self.row("【对话】甲"), self.row("乙"), self.row("丙"), self.row("Ω"), self.row("丁" * 80), self.row("戊")]
        report = self.build(rows, [self.row("【对话】丙", "不同")])
        self.assertEqual(report["capabilities"]["chat"]["unique_rows"], 2)
        excluded = report["capabilities"]["chat"]["excluded"]
        self.assertEqual(excluded["duplicate_dialogue"], 1)
        self.assertEqual(excluded["eval_question_overlap"], 1)
        self.assertEqual(excluded["oov"], 1)
        self.assertEqual(excluded["context"], 1)
        self.assertEqual(report["capabilities"]["chat"]["expected_exposure"], 1.5)
        output = [json.loads(line) for line in (self.root / "out/chat.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len({self.mod.dialogue_hash(row["messages"]) for row in output}), 2)
        self.assertTrue(all(row["messages"][0]["content"].startswith("【对话】") for row in output))
        self.assertEqual(len((self.root / "out/provenance.jsonl").read_text().splitlines()), 2)

    def test_tags_only_first_user_and_preserve_later_turns(self):
        messages = self.row("甲")["messages"] + self.row("再问")["messages"]
        result = self.mod.tag_messages(messages, "chat")
        self.assertEqual(result[0]["content"], "【对话】甲")
        self.assertEqual(result[2]["content"], "再问")
        self.assertEqual(messages[0]["content"], "甲")
        self.assertEqual(self.mod.tag_messages(result, "chat"), result)

    def test_shared_followup_is_not_a_task_identity(self):
        rows = [self.row(c) for c in "甲乙"]
        for row in rows:
            row["messages"] += self.row("再问")["messages"]
        eval_row = self.row("丙")
        eval_row["messages"] += self.row("再问")["messages"]
        report = self.build(rows, [eval_row])
        self.assertEqual(report["capabilities"]["chat"]["unique_rows"], 2)
        self.assertEqual(report["capabilities"]["chat"]["excluded"].get("eval_question_overlap", 0), 0)

    def test_insufficient_inventory_fails_without_frozen_output(self):
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.build([self.row("甲")])
        self.assertFalse((self.root / "out/manifest.json").exists())

    def test_refuses_overwrite_and_is_deterministic(self):
        rows = [self.row(c) for c in "甲乙丙丁戊己庚辛壬癸"]
        self.build(rows)
        original = (self.root / "out/chat.jsonl").read_bytes()
        with self.assertRaises(FileExistsError):
            self.build(rows)
        self.mod.build_replay([self.root / "source.jsonl"], [self.root / "eval.jsonl"], self.root / "out2", set("【对话】问答：\n好甲乙丙丁戊己庚辛壬癸"), "", quotas={"chat": 2}, consumption={"chat": 3}, max_seq=40)
        self.assertEqual(original, (self.root / "out2/chat.jsonl").read_bytes())

    def test_exposure_over_two_rejected(self):
        source = self.write("source.jsonl", [self.row("甲"), self.row("乙")])
        with self.assertRaisesRegex(ValueError, "exposure"):
            self.mod.build_replay([source], [], self.root / "out", set("【对话】问答：\n好甲乙"), "", quotas={"chat": 2}, consumption={"chat": 5})

    def test_checkpoint_vocabulary_string_and_list(self):
        path = self.root / "vocab.json"
        path.write_text(json.dumps({"vocabulary": "甲乙\n"}), encoding="utf-8-sig")
        self.assertEqual(self.mod.load_vocabulary(path, json_format=True), set("甲乙\n"))
        path.write_text(json.dumps(["甲", "乙", "\n"]), encoding="utf-8")
        self.assertEqual(self.mod.load_vocabulary(path, json_format=True), set("甲乙\n"))

    def test_available_essay_inventory_is_used_within_two_cycles(self):
        source = self.write("source.jsonl", [self.row(c, cap="essay") for c in "甲乙丙"])
        result = self.mod.build_replay([source], [], self.root / "out", set("【作文】问答：\n好甲乙丙"), "", quotas={"essay": 4}, minimums={"essay": 2}, consumption={"essay": 4})
        self.assertEqual(result["unique_rows"], 3)
        self.assertEqual(result["capabilities"]["essay"]["maximum_row_uses"], 2)

    def test_raw_essay_adapter_retains_original_text_and_provenance(self):
        source = self.write("essays.jsonl", [{"title": "甲", "content": "好"}, {"title": "乙", "content": "好"}])
        report = self.mod.build_replay([], [], self.root / "out", set("【作文】请以《甲乙》为题写一篇。好问答：\n"), "", raw_essay_sources=[source], quotas={"essay": 2}, consumption={"essay": 2})
        rows = [json.loads(line) for line in (self.root / "out/essay.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual({r["messages"][0]["content"] for r in rows}, {"【作文】请以《甲》为题写一篇作文。", "【作文】请以《乙》为题写一篇作文。"})
        self.assertTrue(all(r["messages"][1]["content"] == "好" for r in rows))
        self.assertEqual(report["sources"][0]["format"], "raw-bnu-essay")


if __name__ == "__main__":
    unittest.main()
