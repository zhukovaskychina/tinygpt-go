import json
from pathlib import Path
import tempfile
import unittest

from audit_expanded_role_optimizer_exposure import compare


class ReceiptTest(unittest.TestCase):
    def test_rejects_different_draw_counts_or_source_order(self):
        sources = {"expanded": "e", "role": "g", "replay": "r", "supplement": "s"}
        fields = {"steps_done": 2000, "new_rows_consumed": [74160, 5048]}
        actual = {"inputs": {k: {"sha256": value} for k, value in
                             (("trainer", "t"), ("new0", "e"), ("new1", "g"), ("replay", "r"), ("tool_supplement", "s"))},
                  "seed": 42, "batch": 120, "deployment": False, "checkpoint_sha256": "w", **fields}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sidecar.json"
            path.write_text(json.dumps(actual), encoding="utf-8")
            self.assertEqual(compare(fields, path, sources, "t")["checkpoint_sha256"], "w")
            with self.assertRaisesRegex(ValueError, "differs: new_rows_consumed"):
                compare({**fields, "new_rows_consumed": [74161, 5047]}, path, sources, "t")
            with self.assertRaisesRegex(ValueError, "source identity mismatch"):
                compare(fields, path, {**sources, "role": "e"}, "t")


if __name__ == "__main__":
    unittest.main()
