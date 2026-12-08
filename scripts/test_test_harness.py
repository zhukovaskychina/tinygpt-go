import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_binding_course as t


class TestHarness(unittest.TestCase):
    def test_module_is_import_safe(self):
        self.assertTrue(hasattr(t, "sample_update"))
        self.assertTrue(hasattr(t, "main"))

    def test_no_module_level_argparse_exit(self):
        # Importing the module must not consume unittest argv or exit.
        self.assertEqual(t.__name__, "train_binding_course")


if __name__ == "__main__":
    unittest.main()
