import tempfile
import unittest
from pathlib import Path
from prepare_logic_trace import trace_fields, render_trace, prepare


def row(fact, place, negated, answer):
    return dict(query_subject="甲兔",query_object=place,question_negated=negated,answer=answer,
                facts=["乙兔在甲丁地。",fact],question="前文。甲兔"+("不在" if negated else "在")+place+"吗？")


class LogicTraceTests(unittest.TestCase):
    def test_known_equality_and_negation_are_separate(self):
        item=row("甲兔在甲甲地。","甲甲地",True,"否")
        fields=trace_fields(item)
        self.assertEqual(fields,dict(fact="甲兔在甲甲地",place="甲甲地",comparison="是",negated="是",answer="否"))
        self.assertEqual(render_trace(item),"推导：甲兔在甲甲地，问地：甲甲地，比：是，否定：是；答案：否。")
        self.assertEqual(trace_fields(row("甲兔在甲甲地。","甲乙地",True,"是"))["comparison"],"否")

    def test_open_unknown_and_exclusion(self):
        self.assertEqual(trace_fields(row("甲兔只能在甲甲地或甲乙地。","甲甲地",True,"无法确定"))["comparison"],"无")
        self.assertEqual(trace_fields(row("甲兔只能在甲甲地或甲乙地。","甲丙地",False,"否"))["comparison"],"否")
        self.assertEqual(trace_fields(row("甲兔不在甲甲地。","甲甲地",True,"是"))["comparison"],"否")
        self.assertEqual(trace_fields(row("甲兔不在甲甲地。","甲乙地",False,"无法确定"))["comparison"],"无")

    def test_conflicting_annotation_rejected(self):
        with self.assertRaises(ValueError):trace_fields(row("甲兔在甲甲地。","甲甲地",False,"否"))
        item=row("甲兔在甲甲地。","甲甲地",False,"是");item["question"]="前文。甲兔在甲乙地吗？"
        with self.assertRaises(ValueError):trace_fields(item)

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)/"existing";out.mkdir();(out/"keep").write_text("keep")
            with self.assertRaises(FileExistsError):prepare(Path("not-read"),out)
            self.assertEqual((out/"keep").read_text(),"keep")


if __name__=="__main__":unittest.main()
