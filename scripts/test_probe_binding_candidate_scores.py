import math
from pathlib import Path
import sys
import unittest

import torch
from probe_binding_candidate_scores import choices, paired, score_options, unique_top

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import torch_gpt as tg


class CandidateScoreTests(unittest.TestCase):
    def test_padded_batch_matches_sequential_teacher_forcing(self):
        torch.manual_seed(23)
        torch.set_num_threads(1)
        rows = [{"question": "【抽取】林青比林青山大。方白比李白小。第一条比较的左边是谁？",
                 "id": "left", "slot": "left", "answer": "林青"},
                {"question": "【抽取】名单：李白、方白、林青、林青山。请写出第三个名字。",
                 "id": "ordinal", "slot": "ordinal", "answer": "林青"}]
        vocab = sorted(set("问：答：答案。\n" + "".join(r["question"] for r in rows)))
        enc = tg.Encoder(vocab)
        model = tg.GPT(dict(dim=8, heads=2, layers=1, context=96, vocab_size=enc.size())).eval()
        with torch.inference_mode():
            actual = score_options(torch, tg, model, enc, "", rows, "cpu")
            for r in rows:
                for name in choices(r):
                    prompt = [tg.BOS] + enc.encode("问：" + r["question"] + "\n答：答案：")
                    logp = 0.
                    for token in enc.encode(name + "。"):
                        probs = model(torch.tensor([prompt]))[0, -1].softmax(-1)
                        logp += math.log(float(probs[token]))
                        prompt.append(token)
                    last = model(torch.tensor([prompt]))[0, -1].softmax(-1)
                    logp += math.log(float(last[tg.EOS] + last[enc.encode("\n")[0]]))
                    self.assertAlmostEqual(actual[r["id"]][name], logp, places=4)

    def test_question_contrast_removes_shared_name_preference(self):
        x = {"gold": "甲", "scores": {"甲": -12., "乙": -2., "丙": -20., "丁": -30.}}
        y = {"gold": "乙", "scores": {"甲": -12., "乙": -2., "丙": -20., "丁": -30.}}
        self.assertEqual(paired(x, y), (0., False))
        x["scores"]["甲"] += 3
        self.assertEqual(paired(x, y), (3., False))
        self.assertIsNone(unique_top({"甲": -4., "乙": -4.}))


if __name__ == "__main__":
    unittest.main()
