import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_joint_arithmetic import build


class TestJointArithmetic(unittest.TestCase):
    def test_counts_and_forms(self):
        rows = build()
        self.assertEqual(len(rows), 24 * 6)
        forward = next(r for r in rows if "16千米是多少个1000米？" == r["messages"][0]["content"])
        inverse = next(r for r in rows if "17个1000米合多少千米？" == r["messages"][0]["content"])
        self.assertEqual(forward["messages"][1]["content"], "答案：16个。")
        self.assertEqual(inverse["messages"][1]["content"], "答案：17千米。")

    def test_no_direct_conversion_question(self):
        for row in build():
            self.assertNotIn("等于多少", row["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
