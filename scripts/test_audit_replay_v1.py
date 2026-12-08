import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_replay_v1 import audit


class TestReplayAudit(unittest.TestCase):
    def _write(self, rows):
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "replay.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return tmp, path

    def test_counts_and_roles(self):
        rows = [
            {"capability": "math", "messages": [{"role": "user", "content": "一"}, {"role": "assistant", "content": "二"}]},
            {"capability": "chat", "messages": [{"role": "user", "content": "三"}, {"role": "assistant", "content": "四"}]},
        ]
        tmp, path = self._write(rows)
        try:
            report = audit(path, set("一二三四"), "")
            self.assertEqual(report["per_capability"], {"chat": 1, "math": 1})
            self.assertEqual(report["rows"], 2)
        finally:
            tmp.cleanup()

    def test_invalid_capability_rejected(self):
        tmp, path = self._write([
            {"capability": "unknown", "messages": [{"role": "user", "content": "一"}, {"role": "assistant", "content": "二"}]},
        ])
        try:
            with self.assertRaises(ValueError):
                audit(path, set("一二"), "")
        finally:
            tmp.cleanup()

    def test_oov_and_role_rejected(self):
        tmp, path = self._write([
            {"capability": "math", "messages": [{"role": "user", "content": "z"}, {"role": "assistant", "content": "二"}]},
        ])
        try:
            report = audit(path, set("一二"), "")
            self.assertEqual(report["oov_chars"], "z")
        finally:
            tmp.cleanup()
        tmp, path = self._write([
            {"capability": "math", "messages": [{"role": "assistant", "content": "一"}, {"role": "user", "content": "二"}]},
        ])
        try:
            with self.assertRaises(ValueError):
                audit(path, set("一二"), "")
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
