import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_units_prototype as u


class TestMixedUnitVerifier(unittest.TestCase):
    def test_rejects_wrong_second_dimension(self):
        bad = u.row(
            "mixed", "mixed", "length:米-厘米",
            "1米10克等于多少厘米？",
            "1米=100厘米，100+10=110厘米；答案：110厘米。",
            110, "米", "厘米")
        with self.assertRaises(SystemExit):
            u.verify([bad])

    def test_accepts_valid_mixed(self):
        good = u.row(
            "mixed", "mixed", "length:米-厘米",
            "1米10厘米等于多少厘米？",
            "1米=100厘米，100+10=110厘米；答案：110厘米。",
            110, "米", "厘米")
        u.verify([good])

    def test_known_conversion_constants(self):
        self.assertEqual(u.convert(1, "米", "厘米"), 100)
        self.assertEqual(u.convert(1, "千克", "克"), 1000)
        self.assertEqual(u.convert(1, "小时", "分钟"), 60)
        self.assertEqual(u.convert(1, "升", "毫升"), 1000)

    def test_rejects_cross_dimension_and_non_integer(self):
        with self.assertRaises(SystemExit):
            u.convert(1000, "克", "米")
        with self.assertRaises(SystemExit):
            u.convert(1001, "克", "千克")


if __name__ == "__main__":
    unittest.main()
