import json
import tempfile
import unittest
from pathlib import Path
from prepare_proof_supervision import select_lines, prepare, grounded_target


class ProofSubsetTests(unittest.TestCase):
    def test_unknown_also_copies_queried_fact(self):
        row = dict(query_subject="甲兔", answer="无法确定", facts=["乙兔在甲甲地。", "甲兔不在甲乙地。"],
                   messages=[dict(role="user",content="甲兔在甲甲地吗？"),dict(role="assistant",content="推导：，已有信息不能确定；答案：无法确定。")])
        self.assertEqual(grounded_target(row), "推导：甲兔不在甲乙地；答案：无法确定。")
        row["facts"].append("甲兔在甲丙地。")
        with self.assertRaises(ValueError):
            grounded_target(row)

    def test_selection_is_complete_and_preserves_bytes(self):
        lines = []
        for parent in ("one", "two", "three"):
            for i in range(12):
                lines.append(json.dumps(dict(parent_id=parent, id=f"{parent}-{i}"), separators=(", ", ": ")) + "\n")
        selected = select_lines(lines, 2, "fixed/train")
        self.assertEqual(len(selected), 24)
        self.assertEqual(selected, select_lines(lines, 2, "fixed/train"))
        self.assertTrue(all(line in lines for line in selected))
        counts = {}
        for line in selected:
            parent = json.loads(line)["parent_id"]
            counts[parent] = counts.get(parent, 0)+1
        self.assertEqual(sorted(counts.values()), [12, 12])
        with self.assertRaises(ValueError):
            select_lines(lines[:-1], 2, "fixed/train")

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "existing"
            out.mkdir()
            marker = out / "keep"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                prepare(Path("not-read"), out)
            self.assertEqual(marker.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
