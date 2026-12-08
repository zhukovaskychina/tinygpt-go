import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rescore_natural_tools import rescore


class TestOfflineRescore(unittest.TestCase):
    def test_frozen_raw_is_preserved_and_wrong_time_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw, suite = root / "raw.jsonl", root / "suite.json"
            row = {"category": "tool", "input": "报时", "expected_tool": "get_time",
                   "first_output": '调用：{"name":"get_time","arguments":{}}',
                   "host_result": "2026-12-03 14:03:16 CST", "final": "现在是午2026点320分。",
                   "closed_loop": True, "error": None}
            raw.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            suite.write_text(json.dumps({"tools": [{"tool": "get_time", "text": "报时", "arguments": {}}]},
                                        ensure_ascii=False), encoding="utf-8")
            frozen = raw.read_bytes()
            report = rescore(raw, suite, root / "out")
            self.assertEqual(report["counts"]["legacy_closed_loop"], 1)
            self.assertEqual(report["counts"]["closed_loop"], 0)
            self.assertFalse(report["model_generation_run"])
            self.assertEqual(raw.read_bytes(), frozen)
            with self.assertRaises(ValueError):
                rescore(raw, suite, root / "out")

    def test_missing_or_duplicate_trials_fail_instead_of_shrinking_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw, suite = root / "raw.jsonl", root / "suite.json"
            suite.write_text('{"tools":[{"tool":"get_time","text":"报时","arguments":{}}]}', encoding="utf-8")
            raw.write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing"):
                rescore(raw, suite, root / "missing")
            row = {"category": "tool", "input": "报时", "expected_tool": "get_time",
                   "first_output": "不知道。", "closed_loop": False}
            raw.write_text((json.dumps(row, ensure_ascii=False) + "\n") * 2, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                rescore(raw, suite, root / "duplicate")


if __name__ == "__main__":
    unittest.main()
