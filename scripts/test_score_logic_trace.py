import copy
import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from test_score_proof_supervision import fixture
from prepare_logic_trace import render_trace
from score_proof_supervision import summarize as fact_summary
from score_logic_trace import summarize,bind_source


def trace_fixture():
    rows,report=fixture("proof")
    for row,result in zip(rows,report["results"]):
        target=render_trace(row)
        row["messages"][1]["content"]=target;result["generated"]=target
    return rows,report


class TraceScoringTests(unittest.TestCase):
    def test_same_fact_definition_for_control_and_trace(self):
        rows,report=fixture("proof")
        original=fact_summary(rows,report);score=summarize(rows,report,view="fact")
        base=dict(score);base.pop("trace");reference=dict(original);reference.pop("grounding")
        self.assertEqual(base,reference)
        self.assertEqual(score["trace"]["fact"],[6,6])
        report["results"][0]["generated"]=report["results"][0]["generated"].replace("答案：是。","答案：推导：是。")
        report["results"][0].update(predicted="",correct=False)
        score=summarize(rows,report,view="fact")
        self.assertEqual(score["trace"]["fact"],[6,6])
        self.assertEqual(score["trace"]["all_fields_and_answer"],[5,6])

    def test_final_answer_markers_do_not_change_completed_steps(self):
        rows,report=trace_fixture()
        report["results"][0]["generated"]=report["results"][0]["generated"].replace("答案：是。","答案：推导：是。")
        report["results"][0].update(predicted="",correct=False)
        score=summarize(rows,report)
        for key in ("fact","place","comparison","negated"):
            self.assertEqual(score["trace"][key],[6,6])
        self.assertEqual(score["trace"]["correct_given_gold_comparison_and_negation"],[5,6])

    def test_no_valid_bits_have_explicit_zero_denominators(self):
        rows,report=trace_fixture()
        for result in report["results"]:
            result["generated"]=re.sub(r"，比：[^，]+，否定：","，比：错误，否定：",result["generated"])
        score=summarize(rows,report)
        self.assertEqual(score["trace"]["combination_consistent_with_generated_bits"],[0,0])
        self.assertEqual(score["trace"]["correct_given_gold_comparison_and_negation"],[0,0])

    def test_frozen_binding_and_report_mode(self):
        root=Path(__file__).resolve().parents[1]/"data/babi-proof-supervision/v3-trace"
        relative="curriculum/information-step1.train.proof.jsonl";original=(root/relative).read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);source=folder/relative;source.parent.mkdir();source.write_bytes(original)
            manifest=folder/"manifest.json";manifest.write_bytes((root/"manifest.json").read_bytes())
            key=str(source.resolve());report=dict(cases=key,answer_format="proof",sha256={key:hashlib.sha256(original).hexdigest()})
            self.assertEqual(len(bind_source(source,manifest,report)[0]),96)
            report["answer_format"]="direct"
            with self.assertRaises(ValueError):bind_source(source,manifest,report)
            report["answer_format"]="proof";report["sha256"][key]="0"*64
            with self.assertRaises(ValueError):bind_source(source,manifest,report)
            first=original.splitlines(keepends=True)[0];source.write_bytes(first);report["sha256"][key]=hashlib.sha256(first).hexdigest()
            with self.assertRaises(ValueError):bind_source(source,manifest,report)

    def test_perfect_offline_fixture_components(self):
        rows,report=trace_fixture();score=summarize(rows,report)
        self.assertEqual(score["accuracy"],[6,6])
        self.assertEqual(score["same_query_different_facts_all_correct"],[2,2])
        self.assertEqual(score["trace"]["fact"],[6,6])
        self.assertEqual(score["trace"]["place"],[6,6])
        self.assertEqual(score["trace"]["comparison"],[6,6])
        self.assertEqual(score["trace"]["negated"],[6,6])
        self.assertEqual(score["trace"]["all_fields_and_answer"],[6,6])

    def test_components_not_coupled_to_bad_final(self):
        rows,report=trace_fixture()
        report["results"][0]["generated"]=report["results"][0]["generated"].replace("答案：是。","答案：是；否。")
        report["results"][0].update(predicted="",correct=False)
        score=summarize(rows,report)
        self.assertEqual(score["trace"]["fact"],[6,6])
        self.assertEqual(score["trace"]["comparison"],[6,6])
        self.assertEqual(score["trace"]["all_fields_and_answer"],[5,6])

    def test_correct_answer_does_not_repair_wrong_step(self):
        rows,report=trace_fixture()
        report["results"][0]["generated"]=report["results"][0]["generated"].replace("，比：是，","，比：否，")
        score=summarize(rows,report)
        self.assertEqual(score["accuracy"],[6,6])
        self.assertEqual(score["trace"]["comparison"],[5,6])
        self.assertEqual(score["trace"]["all_fields_and_answer"],[5,6])
        self.assertEqual(score["trace"]["combination_consistent_with_generated_bits"],[5,6])

    def test_partial_or_tampered_report_rejected(self):
        rows,report=trace_fixture();bad=copy.deepcopy(report);bad["results"].pop()
        with self.assertRaises(ValueError):summarize(rows,bad)
        bad=copy.deepcopy(report);bad["results"][0]["case"]["answer"]="否"
        with self.assertRaises(ValueError):summarize(rows,bad)


if __name__=="__main__":unittest.main()
