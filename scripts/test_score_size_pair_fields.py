import copy
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile
import unittest

import score_size_pair_fields as score


def example():
    return dict(
        id="synthetic-row", task="size", difficulty="basic", group="world",
        template=0, split="train", facts=["丁球比己球大。"],
        fact_scene='["size",[["丁球","己球"]]]',
        question="请根据已知信息回答。丁球比己球大。丁球比庚球大吗？",
        query_subject="丁球", query_object="庚球", question_negated=False,
        answer="无法确定", contrast_kind="shared-endpoint",
        proof_components=dict(fact=["丁", "己"], query=["丁", "庚"],
                              matches=[True, False, False, False]),
        messages=[
            dict(role="user", content="请根据已知信息回答。丁球比己球大。丁球比庚球大吗？"),
            dict(role="assistant", content="推导：事实丁己，问丁庚，比是否否否；答案：无法确定。"),
        ],
    )


class FieldAndProtocolTests(unittest.TestCase):
    def test_source_truth_is_not_taken_from_structured_target(self):
        row = example()
        fields = score.source_fields(row)
        self.assertEqual((fields.fact, fields.query, fields.matches, fields.cohort, fields.orientation),
                         ("丁己", "丁庚", "是否否否", "shared-endpoint", "1000"))
        for key, value in (("answer", "是"), ("fact_scene", '["size",[["己球","丁球"]]]'),
                           ("proof_components", dict(fact=["丁", "己"], query=["丁", "庚"],
                                                     matches=[1, 0, 0, 0])),
                           ("query_subject", "甲球")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                score.source_fields(dict(row, **{key: value}))

    def test_strict_protocol_and_exact_alignment_are_separate(self):
        fields = score.source_fields(example())
        truth = "推导：事实丁己，问丁庚，比是否否否；答案：无法确定。"
        result = score.assess(fields, truth, "stop")
        self.assertTrue(result["all_fields_and_answer"])
        for text in (
            "推导：根据已知；答案：无法确定。",
            "推导：问丁庚，事实丁己，比是否否否；答案：无法确定。",
            "推导：事实丁，问丁庚，比是否否否；答案：无法确定。",
            "推导：事实丁己，问丁庚，比是否否；答案：无法确定。",
        ):
            with self.subTest(text=text):
                result = score.assess(fields, text, "stop")
                self.assertTrue(result["final_correct"])
                self.assertFalse(result["exact_format"])
                self.assertEqual(result["slots_correct"], [False] * 4)
                self.assertEqual(result["bits_correct"], [False] * 4)
        for text in (
            "推导：事实丁己，问丁庚，比是否否否；答案： 无法确定 。",
            "推导：事实丁己，问丁庚，比是否否否；答案：无法确定",
        ):
            with self.subTest(text=text):
                result = score.assess(fields, text, "stop")
                self.assertTrue(result["final_correct"])
                self.assertFalse(result["exact_format"])
                self.assertEqual(result["slots_correct"], [True] * 4)
                self.assertEqual(result["bits_correct"], [True] * 4)
                self.assertFalse(result["all_fields_and_answer"])
        for text in (truth + "；答案：否。", truth + "\n"):
            result = score.assess(fields, text, "stop")
            self.assertFalse(result["final_correct"])
            self.assertEqual(result["slots_correct"], [False] * 4)
            self.assertEqual(result["bits_correct"], [False] * 4)
        result = score.assess(fields, truth, "limit")
        self.assertFalse(result["exact_format"])
        self.assertFalse(result["final_correct"])
        self.assertFalse(result["all_fields_and_answer"])

    def test_a_self_consistent_copy_does_not_count_as_faithful(self):
        fields = score.source_fields(example())
        text = "推导：事实甲乙，问丙丁，比否否否否；答案：无法确定。"
        result = score.assess(fields, text, "stop")
        self.assertTrue(result["copy_to_bits_consistent"])
        self.assertTrue(result["bits_to_final_consistent"])
        self.assertEqual(result["bits_correct"], [False, True, True, True])
        self.assertTrue(result["final_correct"])
        self.assertFalse(result["all_fields_and_answer"])
        result = score.assess(fields, "推导：事实丁己，问丁庚，比是是是是；答案：无法确定。", "stop")
        self.assertFalse(result["bits_to_final_consistent"])
        result = score.assess(fields, "推导：事实丁己，问丁庚，比是否否否；答案：未知。", "stop")
        self.assertEqual(result["slots_correct"], [True] * 4)
        self.assertEqual(result["bits_correct"], [True] * 4)
        self.assertFalse(result["exact_format"])
        self.assertFalse(result["final_correct"])
        self.assertFalse(result["all_fields_and_answer"])


class BoundScorerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.root = Path(__file__).resolve().parent.parent / "data/reasoning-size-pair-fields/v1"
        self.manifest = self.root / "manifest.json"
        self.model = self.directory / "synthetic.json"
        self.report_path = self.directory / "predictions.json"
        self.out = self.directory / "score.json"
        self.vocab = (self.root / "vocabulary.txt").read_bytes().decode("utf-8")
        self.record = dict(version=1, config=dict(score.CONFIG), vocabulary=self.vocab, weights=[0] * 493568)
        self.write_json(self.model, self.record)

    @staticmethod
    def write_json(path, record):
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")

    def fake_report(self, rel=score.MICRO, training=score.MICRO, changes=None):
        path, reference = self.root / rel, self.root / training
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        changes = changes or {}
        groups = defaultdict(list)
        confusion = defaultdict(Counter)
        results = []
        for i, row in enumerate(rows):
            (text, parsed, stop) = changes.get(i, (row["messages"][1]["content"], row["answer"], "stop"))
            correct = parsed == row["answer"]
            result = dict(case=score.native_case(row), generated=text, predicted=parsed, correct=correct,
                          stop_reason=stop, unknown_chars=0, milliseconds=0,
                          generated_tokens=64 if stop == "limit" else len(text))
            if not parsed:
                result["error"] = "output limit reached without stop token" if stop == "limit" else "invalid output fields"
            results.append(result)
            groups[row["group"]].append(correct)
            confusion[row["answer"]][parsed or "<invalid>"] += 1
        return dict(
            model=str(self.model), cases=str(path), config=dict(score.CONFIG),
            answer_format="proof", random_baseline=False, decode=score.DECODE,
            sha256={str(p): score.sha(p.read_bytes()) for p in (path, reference, self.root / "persona.json", self.model)},
            results=results,
            scores={"size/basic": dict(correct=sum(r["correct"] for r in results), total=len(rows),
                                       format=sum(bool(r["predicted"]) for r in results), unknown_chars=0)},
            confusion=confusion,
            scene_consistency={"size": dict(correct_groups=sum(all(v) for v in groups.values()),
                                            total_groups=len(groups), partial_groups=0)},
        )

    def run_score(self, report, rel=score.MICRO, training=score.MICRO):
        self.write_json(self.report_path, report)
        return score.run(self.manifest, self.root / rel, self.root / training, self.report_path, self.out)

    def test_complete_micro_and_exclusive_output(self):
        report = self.fake_report()
        metrics = self.run_score(report)
        self.assertEqual(metrics["accuracy"], [96, 96])
        self.assertEqual(metrics["all_fields_and_answer"], [96, 96])
        self.assertEqual(metrics["micro_world_triplets"]["all_fields_and_answer"], [32, 32])
        self.assertEqual(metrics["known_forward_reverse_pairs"]["accuracy"], [32, 32])
        self.assertEqual(metrics["gold_conditioned_counterexample"]["match_vectors"], [72, 96])
        self.assertEqual(metrics["gold_conditioned_counterexample"]["match_bits"], [360, 384])
        self.assertTrue(metrics["micro_gate_eligible"])
        self.assertFalse(metrics["micro_fit_criterion"]["update_step_verified"])
        original = self.out.read_bytes()
        with self.assertRaisesRegex(ValueError, "preserve"):
            self.run_score(report)
        self.assertEqual(self.out.read_bytes(), original)

    def test_other_views_with_micro_reference_are_not_gate(self):
        for i, (rel, count, pairs) in enumerate(
            ((score.FULL, 1600, 40), ("size/dev.proof.jsonl", 24, 8), ("size/dev-shared.proof.jsonl", 192, 0))
        ):
            with self.subTest(rel=rel):
                self.out = self.directory / f"comparison-{i}.json"
                metrics = self.run_score(self.fake_report(rel), rel=rel)
                self.assertEqual(metrics["accuracy"], [count, count])
                self.assertEqual(metrics["known_forward_reverse_pairs"]["accuracy"], [pairs, pairs])
                self.assertFalse(metrics["micro_gate_eligible"])
                self.assertNotIn("micro_fit_criterion", metrics)

    def test_native_limit_and_malformed_steps_preserve_report_text(self):
        complete = self.fake_report()
        first, second = complete["results"][:2]
        malformed = f'推导：事实；答案：{first["case"]["answer"]}。'
        metrics = self.run_score(self.fake_report(changes={
            0: (malformed, first["case"]["answer"], "stop"),
            1: (second["generated"], "", "limit"),
        }))
        self.assertEqual(metrics["accuracy"], [95, 96])
        self.assertEqual(metrics["all_fields_and_answer"], [94, 96])
        self.assertEqual(metrics["stop_counts"], {"stop": 95, "limit": 1})
        self.assertEqual(metrics["case_details"][0]["generated"], malformed)
        self.assertEqual(metrics["case_details"][1]["generated"], second["generated"])
        self.assertEqual(metrics["case_details"][1]["slots_correct"], [False] * 4)

    def test_trimmed_native_text_keeps_answer_but_never_passes_exact_gate(self):
        report = self.fake_report()
        first = report["results"][0]
        first["generated_tokens"] += 1
        untrimmed = copy.deepcopy(report)
        untrimmed["results"][0]["generated"] += " "
        with self.assertRaisesRegex(ValueError, "TrimSpace"):
            self.run_score(untrimmed)
        metrics = self.run_score(report)
        self.assertEqual(metrics["accuracy"], [96, 96])
        self.assertEqual(metrics["exact_format"], [95, 96])
        self.assertEqual(metrics["all_fields_and_answer"], [95, 96])
        self.assertEqual(metrics["boundary_trimmed_cases"], 1)
        self.assertEqual(metrics["boundary_trimmed_runes"], 1)
        self.assertEqual(metrics["case_details"][0]["generated"], first["generated"])
        self.assertEqual(metrics["case_details"][0]["slots_correct"], [True] * 4)
        self.assertFalse(metrics["micro_fit_criterion"]["met"])

    def test_early_native_failure_is_wrong_and_cannot_masquerade_as_limit(self):
        report = self.fake_report(changes={0: ("", "", "limit")})
        row = report["results"][0]
        row["generated_tokens"] = 23
        with self.assertRaisesRegex(ValueError, "stop.*error|budget"):
            self.run_score(report)
        wrong_error = copy.deepcopy(report)
        wrong_error["results"][0].update(generated_tokens=64, error="invalid output fields")
        with self.assertRaisesRegex(ValueError, "budget"):
            self.run_score(wrong_error)
        row["error"] = "non-finite decoding logit"
        metrics = self.run_score(report)
        self.assertEqual(metrics["stop_counts"], {"runtime_error": 1, "stop": 95})
        self.assertEqual(metrics["accuracy"], [95, 96])
        self.assertEqual(metrics["all_fields_and_answer"], [95, 96])
        self.assertEqual(metrics["case_details"][0]["native_stop_reason"], "limit")
        self.assertEqual(metrics["case_details"][0]["generated"], "")
        self.assertEqual(metrics["case_details"][0]["bits_correct"], [False] * 4)

    def test_unknown_final_keeps_only_independently_valid_intermediate_fields(self):
        complete = self.fake_report()
        known = complete["results"]
        first = known[0]["generated"]
        # 未 is not in the frozen vocabulary. This is an equally invalid
        # final class but could actually be generated by the pinned model.
        bad_final = first.split("；答案：")[0] + "；答案：已知。"
        missing = known[1]["generated"].replace("事实", "", 1)
        repeated = known[2]["generated"] + "；答案：是。"
        truncated = known[3]["generated"]
        metrics = self.run_score(self.fake_report(changes={
            0: (bad_final, "已知", "stop"),
            1: (missing, known[1]["case"]["answer"], "stop"),
            2: (repeated, "", "stop"),
            3: (truncated, "", "limit"),
        }))
        for key in ("slots_correct", "bits_correct"):
            self.assertEqual(metrics["case_details"][0][key], [True] * 4)
            for row in metrics["case_details"][1:4]:
                self.assertEqual(row[key], [False] * 4)
        self.assertEqual(metrics["accuracy"], [93, 96])
        self.assertEqual(metrics["exact_format"], [92, 96])
        self.assertEqual(metrics["all_fields_and_answer"], [92, 96])
        self.assertEqual(metrics["all_source_fields"], [93, 96])

    def test_normal_stop_at_empty_final_keeps_all_eight_fields(self):
        first = self.fake_report()["results"][0]["generated"]
        text = first.split("；答案：")[0] + "；答案："
        report = self.fake_report(changes={0: (text, "", "stop")})
        report["results"][0]["error"] = "invalid answer field"
        metrics = self.run_score(report)
        row = metrics["case_details"][0]
        self.assertEqual(row["generated"], text)
        self.assertEqual(row["native_stop_reason"], "stop")
        self.assertEqual(row["tokens"], len(text))
        self.assertEqual(row["slots_correct"], [True] * 4)
        self.assertEqual(row["bits_correct"], [True] * 4)
        self.assertEqual(metrics["all_source_fields"], [96, 96])
        for key in ("accuracy", "exact_format", "all_fields_and_answer"):
            self.assertEqual(metrics[key], [95, 96])

    def test_reject_incomplete_forged_or_differently_bound_report(self):
        original = self.fake_report()
        for name, mutate in (
            ("partial", lambda r: r["results"].pop()),
            ("duplicate", lambda r: r["results"].__setitem__(1, r["results"][0])),
            ("wrong question", lambda r: r["results"][0]["case"].__setitem__("question", "甲")),
            ("wrong gold", lambda r: r["results"][0]["case"].__setitem__("answer", "未知")),
            ("wrong prediction", lambda r: r["results"][0].__setitem__("predicted", "未知")),
            ("wrong correctness", lambda r: r["results"][0].__setitem__("correct", False)),
            ("fake native stop", lambda r: r["results"][0].__setitem__("stop_reason", "length")),
            ("wrong native totals", lambda r: r["scores"]["size/basic"].__setitem__("format", 95)),
            ("wrong model digest", lambda r: r["sha256"].__setitem__(str(self.model), "0" * 64)),
            ("extra Go digest key", lambda r: r["sha256"].__setitem__(str(self.directory / "extra"), "0" * 64)),
            ("missing Go persona", lambda r: r["sha256"].pop(str(self.root / "persona.json"))),
        ):
            with self.subTest(name=name):
                report = copy.deepcopy(original)
                mutate(report)
                with self.assertRaises(ValueError):
                    self.run_score(report)
                self.assertFalse(self.out.exists())

    def test_reject_invalid_manifest_views_and_fake_checkpoint(self):
        report = self.fake_report()
        self.write_json(self.report_path, report)
        self.manifest = self.directory / "manifest.json"
        self.manifest.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "frozen"):
            self.run_score(report)
        self.manifest = self.root / "manifest.json"
        with self.assertRaisesRegex(ValueError, "only declared"):
            score.run(self.manifest, self.root / "size/holdout.proof.jsonl", self.root / score.MICRO,
                      self.report_path, self.out)
        with self.assertRaisesRegex(ValueError, "micro reference"):
            score.run(self.manifest, self.root / score.MICRO, self.root / score.FULL, self.report_path, self.out)
        for change, message in (
            ({"weights": []}, "parameter count"),
            ({"byte_fallback": True}, "fallback"),
            ({"config": dict(score.CONFIG, gelu=True)}, "architecture"),
            ({"vocabulary": self.vocab[::-1]}, "ordered checkpoint"),
            ({"version": 4}, "v1"),
        ):
            with self.subTest(change=next(iter(change))):
                self.write_json(self.model, dict(self.record, **change))
                report["sha256"][str(self.model)] = score.sha(self.model.read_bytes())
                with self.assertRaisesRegex(ValueError, message):
                    self.run_score(report)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
