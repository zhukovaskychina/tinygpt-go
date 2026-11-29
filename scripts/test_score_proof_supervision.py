import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from score_counterfactual import summarize as direct_summary
from score_proof_supervision import summarize, bind_source


def fixture(mode):
    rows, results = [], []
    for state, fact in enumerate(("甲兔在甲甲地。", "甲兔在甲乙地。", "甲兔只能在甲甲地或甲乙地。")):
        for negated in (False, True):
            label = "无法确定" if state == 2 else ("是" if (state == 0) != negated else "否")
            target = ("推导："+fact[:-1]+"；" if mode == "proof" else "")+"答案："+label+"。"
            question = fact+"甲兔"+("不在" if negated else "在")+"甲甲地吗？"
            row = dict(id=f"{state}-{negated}", task="information", curriculum_step=1, answer_format=mode,
                       question=question, answer=label, facts=[fact], query_subject="甲兔", query_object="甲甲地", question_negated=negated,
                       counterfactual_group="parent", semantic_scene=f"world{state}", group="connected", support_fact_count=None if state == 2 else 1,
                       messages=[dict(role="user",content=question),dict(role="assistant",content=target)])
            rows.append(row)
            results.append(dict(case=dict(id=row["id"],question=question,answer=label), generated=target,
                                predicted=label,correct=True,stop_reason="stop"))
    return rows,dict(answer_format=mode,results=results)


class ProofScoringTests(unittest.TestCase):
    def test_fact_measure_is_independent_of_bad_final_field(self):
        rows,report=fixture("proof")
        report["results"][0].update(generated="推导：甲兔在甲甲地；答案：是；否。",predicted="",correct=False)
        score=summarize(rows,report)
        self.assertEqual(score["accuracy"],[5,6])
        self.assertEqual(score["grounding"]["exact_related_fact"],[6,6])
        self.assertEqual(score["grounding"]["exact_fact_and_correct_answer"],[5,6])

    def test_frozen_source_binding_rejects_annotation_and_partial_forgery(self):
        root=Path(__file__).resolve().parents[1]/"data/babi-proof-supervision/v2-grounded"
        relative="curriculum/information-step1.train.proof.jsonl"
        original=(root/relative).read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);source=folder/relative;source.parent.mkdir()
            source.write_bytes(original);manifest=folder/"manifest.json";manifest.write_bytes((root/"manifest.json").read_bytes())
            key=str(source.resolve());digest=hashlib.sha256(original).hexdigest()
            report=dict(cases=key,sha256={key:digest},answer_format="proof")
            rows,entry,_=bind_source(source,manifest,report)
            self.assertEqual(len(rows),96);self.assertEqual(entry["split"],"train")
            tampered=copy.deepcopy(rows);tampered[0]["counterfactual_group"]="forged-independent-parent"
            source.write_text("\n".join(json.dumps(row,ensure_ascii=False) for row in tampered)+"\n",encoding="utf-8")
            with self.assertRaises(ValueError):bind_source(source,manifest,report)
            source.write_bytes(original);report["sha256"][key]="0"*64
            with self.assertRaises(ValueError):bind_source(source,manifest,report)
            one=(json.dumps(rows[0],ensure_ascii=False)+"\n").encode()
            source.write_bytes(one);report["sha256"][key]=hashlib.sha256(one).hexdigest()
            with self.assertRaises(ValueError):bind_source(source,manifest,report)

    def test_perfect_fixture_is_not_a_model_score(self):
        rows, report = fixture("proof")
        score = summarize(rows, report)
        self.assertEqual(score["accuracy"], [6,6])
        self.assertEqual(score["same_query_different_facts_all_correct"], [2,2])
        self.assertEqual(score["complete_parent_cohorts"], [1,1])
        self.assertEqual(score["grounding"]["exact_related_fact"], [6,6])
        self.assertEqual(score["grounding"]["exact_fact_and_correct_answer"], [6,6])

    def test_query_copy_does_not_count_as_fact_copy(self):
        rows, report = fixture("proof")
        # The actual fact says 甲乙地; copying the question's 甲甲地 is wrong.
        report["results"][2]["generated"] = "推导：甲兔在甲甲地；答案：否。"
        score = summarize(rows, report)
        self.assertEqual(score["accuracy"], [6,6])
        self.assertEqual(score["grounding"]["exact_related_fact"], [5,6])
        self.assertEqual(score["grounding"]["exact_fact_and_correct_answer"], [5,6])

    def test_direct_metrics_remain_identical(self):
        rows, report = fixture("direct")
        self.assertEqual(summarize(rows,report),direct_summary(rows,report))
        report["results"][0].update(generated="答案：猫。",predicted="猫",correct=False)
        self.assertEqual(summarize(rows,report),direct_summary(rows,report))

    def test_bad_or_partial_reports_rejected(self):
        rows, report = fixture("proof")
        bad=copy.deepcopy(report);bad["results"]=bad["results"][:-1]
        with self.assertRaises(ValueError):summarize(rows,bad)
        bad=copy.deepcopy(report);bad["results"][0]["stop_reason"]="length"
        with self.assertRaises(ValueError):summarize(rows,bad)
        bad=copy.deepcopy(report);bad["results"][0]["generated"]="推导：；答案：是。"
        with self.assertRaises(ValueError):summarize(rows,bad)


if __name__=="__main__":unittest.main()
