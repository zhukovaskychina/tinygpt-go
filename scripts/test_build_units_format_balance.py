import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_format_balance import audit, build_maps, select_balanced


class TestFormatBalance(unittest.TestCase):
    def test_direction_has_four_trace_and_four_direct(self):
        ratio = [json.loads(line) for line in
                 Path("data/units-format-ratio-v1/train.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
        trace, direct = build_maps()
        rows = select_balanced(ratio, trace, direct, "test")
        report = audit(rows)
        self.assertEqual(report["selected"], 384)
        self.assertEqual((report["trace"], report["direct"]), (192, 192))
        for key, value in report["by_direction"].items():
            self.assertEqual(value, 4, key)
        self.assertEqual(len(report["by_direction"]), 24 * 2 * 2)

    def test_question_set_is_preserved(self):
        ratio = [json.loads(line) for line in
                 Path("data/units-format-ratio-v1/train.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
        trace, direct = build_maps()
        rows = [r for r in select_balanced(ratio, trace, direct, "test")
                if r["kind"] in ("apply-trace", "apply-direct")]
        source = [r for r in ratio if r["kind"] in ("apply-trace", "apply-direct")]
        self.assertEqual(Counter(r["messages"][0]["content"] for r in rows),
                         Counter(r["messages"][0]["content"] for r in source))


if __name__ == "__main__":
    unittest.main()
