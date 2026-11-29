import json
import tempfile
import unittest
from pathlib import Path
from prepare_trace_coverage import assert_exact_subset,prepare


class TraceCoverageTests(unittest.TestCase):
    def test_nested_bytes_and_order(self):
        lines=[json.dumps(dict(id=str(i),question="题"+str(i)),ensure_ascii=False)+"\n" for i in range(4)]
        assert_exact_subset([lines[0],lines[2]],lines)
        with self.assertRaises(ValueError):assert_exact_subset([lines[2],lines[0]],lines)
        changed=json.dumps(dict(id="0",question="改题"),ensure_ascii=False)+"\n"
        with self.assertRaises(ValueError):assert_exact_subset([changed],lines)
        with self.assertRaises(ValueError):assert_exact_subset([lines[0],lines[0]],lines)

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)/"existing";out.mkdir();(out/"keep").write_text("keep")
            with self.assertRaises(FileExistsError):prepare(Path("not-read"),Path("not-read"),out)
            self.assertEqual((out/"keep").read_text(),"keep")


if __name__=="__main__":unittest.main()
