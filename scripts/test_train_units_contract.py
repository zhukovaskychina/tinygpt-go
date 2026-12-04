"""Sampling invariants run without torch; numerical checks use the real GPT when installed."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import train_units_contract as trainer


class SamplingTests(unittest.TestCase):
    def test_balanced_replay_weights_preserve_total_and_each_capability_share(self):
        expected = dict(new=1.0, math=1.0, reasoning=0.8, chat=0.8, essay=4.0, tools=0.8, cot=1.0)
        for batch in (240, 480):
            weights = trainer.source_loss_weights(batch, True)
            self.assertEqual(weights, expected)
            counts = trainer.quotas(batch)
            self.assertAlmostEqual(sum(counts[c] * weights[c] for c in trainer.CAPS), batch * 0.4)
            for cap in trainer.CAPS:
                self.assertAlmostEqual(counts[cap] * weights[cap], batch / 15)
            self.assertEqual(trainer.source_loss_weights(batch, False), {c: 1.0 for c in counts})

    def test_balanced_manual_loss_uses_original_batch_divisor(self):
        weights = trainer.source_loss_weights(240, True)
        # Independently calculated: 144*1 +16*2 +20*3*.8 +20*4*.8
        # +4*5*4 +20*6*.8 +16*7 = 576; divide by 240, not sum of losses.
        means = dict(new=1, math=2, reasoning=3, chat=4, essay=5, tools=6, cot=7)
        counts = trainer.quotas(240)
        actual = sum(counts[c] * means[c] * weights[c] for c in counts) / 240
        self.assertAlmostEqual(actual, 2.4)
        self.assertEqual(weights['new'], 1.0)
        class Source:
            cap_index = bytearray([255, trainer.CAPS.index('essay'), trainer.CAPS.index('reasoning')])
        source = Source()
        self.assertEqual(trainer.sample_loss_weights([(source, i) for i in (1, 0, 2)], weights), [4.0, 1.0, 0.8])

    def test_exact_quota_and_two_cycles_without_replacement(self):
        quotas = trainer.quotas(240)
        self.assertEqual(quotas, dict(new=144, math=16, reasoning=20, chat=20,
                                      essay=4, tools=20, cot=16))
        for batch in (0, 60, 241):
            with self.assertRaises(ValueError):
                trainer.quotas(batch)
        a = trainer.CycleSampler(range(17), 42)
        b = trainer.CycleSampler(range(17), 42)
        selected = a.take(34)
        self.assertEqual(selected, b.take(34))
        self.assertEqual(set(selected[:17]), set(range(17)))
        self.assertEqual(set(selected[17:]), set(range(17)))
        self.assertEqual(a.statistics()["exposure_distribution"], {"2": 17})
        with self.assertRaises(ValueError):
            a.take(1)

    def test_inventory_is_checked_before_sampling(self):
        trainer.check_inventory({name: count * 3 for name, count in trainer.quotas(240).items()}, 240, 6)
        with self.assertRaisesRegex(ValueError, "essay"):
            trainer.check_inventory(dict(new=288000, math=16000, reasoning=20000,
                                         chat=20000, essay=3999, tools=20000, cot=16000), 240, 2000)

    def test_microbatches_preserve_all_rows_and_reject_oversized_row(self):
        class Source:
            def length(self, i):
                return [3, 7, 4, 8, 5][i]
        source = Source()
        selected = [(source, i) for i in range(5)]
        batches = list(trainer.microbatches(selected, 16, 128))
        self.assertEqual(sorted(i for mb in batches for _, i in mb), list(range(5)))
        for mb in batches:
            span = max(s.length(i) for s, i in mb)
            self.assertLessEqual(len(mb) * span, 16)
            self.assertLessEqual(len(mb) * span * span, 128)
        with self.assertRaisesRegex(ValueError, "budget"):
            list(trainer.microbatches(selected, 6, 100))

    def test_statistics_are_bounded_and_deterministic(self):
        a, b = trainer.CycleSampler(range(200), 3), trainer.CycleSampler(range(200), 3)
        a.take(250)
        b.take(250)
        stats = a.statistics()
        self.assertEqual(stats, b.statistics())
        self.assertEqual(stats["unique_rows_seen"], 200)
        self.assertEqual(stats["max_exposure"], 2)
        self.assertEqual(stats["exposure_distribution"], {"1": 150, "2": 50})
        self.assertLessEqual(len(stats["ordered_preview"]), 32)
        self.assertNotIn("seen_counts", stats)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy not installed")
class EncodingTests(unittest.TestCase):
    def test_cache_contains_only_shifted_supervised_positions_and_targets(self):
        row = {"messages": [{"role": "user", "content": "question"},
                            {"role": "assistant", "content": "answer"}], "capability": "chat"}
        def encode(row, encoder, prefix):
            return [0, 2, 3, 4, 5, 1], [False, False, False, True, True, True]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            source = trainer.Corpus(path, None, "", encode, 6, replay=True)
            self.assertEqual(source.loss_positions.tolist(), [2, 3, 4])
            self.assertEqual(source.loss_targets.tolist(), [4, 5, 1])
            self.assertEqual(source.content_tokens, len("questionanswer"))
            self.assertEqual(source.by_cap["chat"].tolist(), [0])
            self.assertEqual(source.cap_index, bytearray([trainer.CAPS.index('chat')]))
            with self.assertRaisesRegex(ValueError, "invalid length"):
                trainer.Corpus(path, None, "", encode, 5)


@unittest.skipUnless(importlib.util.find_spec("torch"), "torch not installed")
class NumericalTests(unittest.TestCase):
    def test_reference_loss_gradient_adam_and_short_trajectory(self):
        root = Path(__file__).resolve().parents[1]
        reference = root / "scripts" / "train_binding_course.py"
        if not reference.is_file():
            reference = Path("D:/workspaces/GolandProjects/tinygpt-go/scripts/train_binding_course.py")
        if not reference.is_file():
            self.skipTest("reference trainer unavailable; use --reference-trainer on GPU")
        proof = trainer.verify_equivalence(root / "tools", reference, "cpu", False)
        self.assertTrue(proof["passed"])
        self.assertEqual(len(proof["updates"]), 3)

    def test_weighted_reference_loss_gradient_adam_and_short_trajectory(self):
        root = Path(__file__).resolve().parents[1]
        reference = root / "scripts" / "train_binding_course.py"
        if not reference.is_file():
            reference = Path("D:/workspaces/GolandProjects/tinygpt-go/scripts/train_binding_course.py")
        if not reference.is_file():
            self.skipTest("reference trainer unavailable; use --reference-trainer on GPU")
        proof = trainer.verify_equivalence(root / "tools", reference, "cpu", False, True)
        self.assertTrue(proof["passed"])
        self.assertTrue(proof["balance_replay_loss"])
        self.assertEqual(len(proof["updates"]), 3)


if __name__ == "__main__":
    unittest.main()
