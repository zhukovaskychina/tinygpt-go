import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from types import SimpleNamespace

import eval_tool_repair_gate as r
import k_repair_parent as kp


class ToolRepairTest(unittest.TestCase):
    def test_known_failure_can_continue_and_new_failure_rejects(self):
        def gate(ref, current):
            return {"regressions_over_five_points": [k for k, n in ref.items() if n - current[k] > 5]}
        h = SimpleNamespace(matrix_gate=gate)
        before = {"names": {"correct": 100, "n": 120}}
        refs = {"A": {"chat": 81}, "run1": {"tools": 98}}
        current = {"matrix": {"chat": 75, "tools": 90}, "retention": {"names": {"correct": 94, "n": 120}}}
        out = r.decision(h, refs, before, current, r.KNOWN)
        self.assertEqual(set(out["hard_failures"]), r.KNOWN)
        self.assertTrue(out["repair_only_remaining"])
        current["matrix"]["chat"] = 76
        self.assertTrue(r.decision(h, refs, before, current, r.KNOWN)["repair_only_remaining"])
        current["retention"]["names"]["correct"] = 93
        self.assertFalse(r.decision(h, refs, before, current, r.KNOWN)["repair_only_remaining"])
        current["matrix"]["tools"] = 93
        current["retention"]["names"]["correct"] = 94
        out = r.decision(h, refs, before, current, r.KNOWN)
        self.assertEqual(out["hard_failures"], [])
        self.assertFalse(out["repair_only_remaining"])

    def test_repair_trace_uses_real_rows(self):
        keys = list(kp.QUOTAS)
        caps = [cap for cap, n in kp.CAPS.items() for _ in range(n)]
        sizes = {n: 60 for n in keys}
        batch = [(i, idx) for i, n in enumerate(keys) for idx in range(kp.QUOTAS[n])]
        raw = b"".join(struct.pack("<BI", *x) for x in batch)
        rec = {"ordered_draws_sha256": hashlib.sha256(raw).hexdigest(), "source_rows_consumed": kp.QUOTAS,
               "effective_source_epochs": {n: q / sizes[n] for n, q in kp.QUOTAS.items()}, "total_tool_rows_consumed": 32,
               "total_replay_rows_consumed": 78, "old_cap_consumed": kp.CAPS, "supplement_rows_consumed_by_cell": {"fixture": 24}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "draws.bin"
            path.write_bytes(raw)
            kp.check_trace(path, {1: rec}, keys, sizes, caps)
            path.write_bytes(raw[:-1])
            with self.assertRaisesRegex(ValueError, "truncated"):
                kp.check_trace(path, {1: rec}, keys, sizes, caps)
            path.write_bytes(raw + b"x")
            with self.assertRaisesRegex(ValueError, "after"):
                kp.check_trace(path, {1: rec}, keys, sizes, caps)
            path.write_bytes(struct.pack("<BI", 30, 0) + raw[5:])
            with self.assertRaisesRegex(ValueError, "source"):
                kp.check_trace(path, {1: rec}, keys, sizes, caps)


if __name__ == "__main__":
    unittest.main()
