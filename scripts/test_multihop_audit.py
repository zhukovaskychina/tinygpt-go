import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from audit_multihop_answer import PREFIX, audit_file, audit_pack
from audit_train_eval_alignment import compare, parse_question, stats


def fixture(split):
    rows = []
    for i, (label, query) in enumerate((("是", (0, 2)), ("否", (2, 0)), ("无法确定", (0, 3)))):
        for j, kind in enumerate(("base", "rename")):
            prefix = "乙" if split == "holdout" else "甲"
            names = [prefix + chr(0x4e50 + 8*i + 4*j + k) for k in range(4)]
            # Different facts with actually seen names, as expected by eval-seen.
            if split == "seen":
                names = [names[1], names[0], names[2], names[3]]
            a, b, c, _ = names
            q = PREFIX + f"{a}比{b}大。{b}比{c}大。{names[query[0]]}比{names[query[1]]}大吗？"
            group = f"{split}{i}"
            rows.append({"id": group + kind, "split": split, "group": group, "kind": kind,
                         "answer": label, "question": q,
                         "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": f"答案：{label}。"}]})
    return rows


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.pools = {role: {p + chr(0x4e50 + k) for k in range(30)}
                      for role, p in (("train", "甲"), ("holdout", "乙"))}

    def write(self, name, rows):
        p = self.path / name
        p.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        return p

    def mkpack(self, seen=None, held=None):
        hashes = {}
        for role, rows in (("train", fixture("train")), ("eval-seen", seen or fixture("seen")),
                           ("eval-holdout", held or fixture("holdout"))):
            p = self.write(role + ".jsonl", rows)
            hashes[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        meta = {"schema": "test", "hop_lengths": [2], "counts": {"train": 6, "eval_seen": 6, "eval_holdout": 6},
                "file_hashes": hashes}
        (self.path / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")

    def test_good_pack_and_scene_count(self):
        self.mkpack()
        self.assertTrue(audit_pack(self.path, self.pools, {}, 3)["passed"])
        self.assertIn("too-few-independent-scenes-per-hop",
                      audit_pack(self.path, self.pools, {}, 4)["files"]["seen"]["violations"])

    def test_cross_pool_names_in_query_and_actually_unseen_names_block(self):
        seen, held = fixture("seen"), fixture("holdout")
        for rows, replacement in ((seen, "甲外"), (held, fixture("train")[0]["question"][len(PREFIX):][:2])):
            row = rows[-1]
            row["question"] = row["question"][:-5] + replacement + "大吗？"
            row["messages"][0]["content"] = row["question"]
        self.pools["train"].add("甲外")
        self.mkpack(seen, held)
        result = audit_pack(self.path, self.pools, {}, 3)
        self.assertFalse(result["passed"])
        self.assertEqual(result["files"]["holdout"]["cross_pool_names"], 1)
        self.assertEqual(result["actual_name_exposure"], {
            "seen_names_absent_from_actual_train": 1, "holdout_names_present_in_actual_train": 1})

    def test_messages_labels_and_nonbijective_views(self):
        rows = fixture("train")
        rows[0]["messages"][1]["content"] = "答案：否。"
        # Substituting a direct fact query preserves its yes label, but breaks the rename bijection.
        row = rows[1]
        first = row["question"][len(PREFIX):].split("。")[0]
        row["question"] = row["question"].rsplit("。", 1)[0] + "。" + first + "吗？"
        row["messages"][0]["content"] = row["question"]
        rows[2]["answer"] = "无法确定"
        p = self.write("data.jsonl", rows)
        report, _ = audit_file(p, self.pools["train"], self.pools["holdout"])
        self.assertIn("rename-not-fresh-bijection", report["violations"])
        self.assertIn("training-messages", report["violations"])
        self.assertIn("closure-label", report["violations"])

    def test_semantic_overlap_with_reordered_facts_and_new_group_id(self):
        seen = fixture("seen")
        for i, old in enumerate(fixture("train")[:2]):
            a, b, q = old["question"][len(PREFIX):].split("。")
            seen[i]["question"] = PREFIX + "。".join((b, a, q))
            seen[i]["messages"][0]["content"] = seen[i]["question"]
        self.mkpack(seen=seen)
        result = audit_pack(self.path, self.pools, {}, 3)
        self.assertEqual(result["between_splits"]["train/seen"], {"groups": 0, "questions": 0, "scenes": 2})
        self.assertFalse(result["passed"])

    def test_structural_shift_and_numbered_prefix(self):
        seen = fixture("seen")
        row = seen[-1]
        row["question"] = row["question"].replace(PREFIX, PREFIX + "甲红比甲绿大。", 1)
        row["messages"][0]["content"] = row["question"]
        report = compare(stats(self.write("train", fixture("train"))), [stats(self.write("seen", seen))], 0.05)
        self.assertFalse(report["passed"])
        self.assertGreater(report["comparisons"][0]["tv_by_label"]["无法确定"]["fact_count"], 0)
        self.assertEqual(parse_question(PREFIX + "F1：甲红比甲蓝大。F2：甲蓝比甲绿大。甲红比甲绿大吗？"),
                         ([("甲红", "甲蓝"), ("甲蓝", "甲绿")], "甲红", "甲绿"))


if __name__ == "__main__":
    unittest.main()
