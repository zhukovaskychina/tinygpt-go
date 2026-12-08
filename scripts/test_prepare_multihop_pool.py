import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_multihop_pool as generator


def entities(row):
    *facts, query = row["question"].removeprefix(generator.PREFIX).split("。")
    fields = [fact.removesuffix("大").split("比") for fact in facts]
    fields.append(query.removesuffix("大吗？").split("比"))
    return [name for pair in fields for name in pair]


class MultihopPoolTest(unittest.TestCase):
    def test_split_isolation_and_structural_renaming(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            train_path = root / "train-pool.txt"
            holdout_path = root / "holdout-pool.txt"
            # Deliberately include names that are substrings of other names.
            raw = [chr(0x4e80 + n) for n in range(300)]
            train = raw[:100] + [x + "花" for x in raw[:100]]
            holdout = raw[100:] + [x + "花" for x in raw[100:]]
            train_path.write_text("\n".join(train), encoding="utf-8")
            holdout_path.write_text("\n".join(holdout), encoding="utf-8")
            output = root / "pack"
            args = ["gen", "--out", str(output), "--hops", "2,4",
                    "--train-rows-per-hop", "20", "--eval-problems", "70", "--seed", "71"]
            with (patch.object(generator, "TRAIN_NAMES", train_path),
                  patch.object(generator, "HOLDOUT_NAMES", holdout_path),
                  patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO())):
                generator.main()
            exposure = set()
            for split in ["train", "eval-seen", "eval-holdout"]:
                rows = [json.loads(line) for line in (output / f"{split}.jsonl").read_text(
                    encoding="utf-8").splitlines()]
                self.assertEqual(len(rows), 40 if split == "train" else 280)
                self.assertEqual({r["answer"] for r in rows}, {"是", "否", "无法确定"})
                for base, rename in zip(rows[::2], rows[1::2], strict=True):
                    self.assertEqual(base["group"], rename["group"])
                    self.assertEqual(base["answer"], rename["answer"])
                    src, dst = entities(base), entities(rename)
                    self.assertEqual(len(src), len(dst))
                    self.assertFalse(set(src) & set(dst))
                    mapping = dict(zip(src, dst))
                    self.assertEqual([mapping[x] for x in src], dst)
                    self.assertEqual(len(mapping), len(set(dst)))
                    names = set(src + dst)
                    if split == "train":
                        self.assertTrue(names.issubset(train), sorted(names - set(train)))
                        exposure.update(names)
                    elif split == "eval-seen":
                        self.assertTrue(names.issubset(exposure))
                    else:
                        self.assertTrue(names.issubset(holdout))
                        self.assertFalse(names & exposure)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["seed"], 71)
            self.assertEqual(manifest["exposed_train_names"], len(exposure))


if __name__ == "__main__":
    unittest.main()
