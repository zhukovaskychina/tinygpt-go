import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_chat_alignment import classify


class TestChatAlignment(unittest.TestCase):
    def test_exact_and_variation_classes(self):
        self.assertEqual(classify("我读三年级。", "我读三年级。"), "exact")
        self.assertEqual(classify("我爸爸叫zhukovasky。",
                                  "zhukovasky是我爸爸的名字。"), "key_fragment_variation")
        self.assertEqual(classify("我读小学三年级。", "我现在读三年级。"),
                         "key_fragment_variation")
        self.assertEqual(classify("这个我没学过。", "这个我没学过，不过我想听听。"),
                         "containment")
        self.assertEqual(classify("我叫野兔。", "我叫野兔，在上海读小学三年级。"),
                         "short/early-stop")
        self.assertEqual(classify("今天天气很好。", "有些商场的积分可以换礼物。"), "content")

    def test_refusal_variation(self):
        self.assertEqual(classify("这个词我不太懂。", "这个我还没学过。"),
                         "refusal_variation")


if __name__ == "__main__":
    unittest.main()
