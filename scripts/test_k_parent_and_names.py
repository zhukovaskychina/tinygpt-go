import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import k_parent_and_names as k


class NameGateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raw = Path(self.temp.name) / "raw.jsonl"
        self.src = self.raw.with_name("course.jsonl")
        self.source, self.predictions = [], []
        slots = list(itertools.chain.from_iterable(k.FACETS.values()))
        for i, (view, comparator, slot) in enumerate(itertools.product(("ab", "ba"), ("大", "小"), slots)):
            item = dict(id=str(i), group="group", view=view, comparator=comparator, slot=slot, style="common",
                        split="train", question="比较" + str(i), answer="甲乙")
            answer = "答案：甲乙。"
            self.source.append(dict(item, messages=[{"content": item["question"]}, {"content": answer}]))
            self.predictions.append(dict(item, gold_ids=[7, 2, 1], output_ids=[7], raw=answer,
                                         finish_reason="newline", correct=True))
        self.write(self.src, self.source)

    def write(self, path, records):
        path.write_bytes(b"".join((json.dumps(r) + "\n").encode() for r in records))

    def groups(self):
        self.write(self.raw, self.predictions)
        return k.strict_groups(self.raw, self.src, "train", 1)

    def test_real_stop_required_for_whole_group(self):
        self.assertEqual(self.groups()["all24"]["correct"], 1)
        self.predictions[0].update(finish_reason="length", correct=False)
        got = self.groups()
        self.assertEqual([got[n]["correct"] for n in (*k.FACETS, "all24")], [0, 1, 1, 0])
        self.predictions[0]["correct"] = True
        with self.assertRaisesRegex(ValueError, "stop"):
            self.groups()

    def test_substituted_question_repeated_or_missing_id(self):
        self.predictions[0]["question"] = "替换问题"
        with self.assertRaisesRegex(ValueError, "prompt"):
            self.groups()
        self.predictions[0] = self.predictions[1]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.groups()
        self.predictions.pop(0)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.groups()

    def test_reject_incomplete_or_escaped_receipt(self):
        h = Mock()
        h.read.return_value = {"attempt": "../other", "outputs": {"raw.jsonl": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "attempt"):
            k.completed(h, Path(self.temp.name), ["raw.jsonl"])
        h.read.return_value = {"attempt": "attempt-1", "outputs": {}}
        with self.assertRaisesRegex(ValueError, "missing"):
            k.completed(h, Path(self.temp.name), ["raw.jsonl"])


if __name__ == "__main__":
    unittest.main()
