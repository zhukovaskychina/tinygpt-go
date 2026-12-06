"""CPU-only controller gates against frozen and temporary fixtures."""

import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import run_core_optimization as controller
from core_optimization_plan import SOURCES, integrate_weights
from course_row_contract import adapt_wire, digest


REPO = Path(__file__).resolve().parents[1]
LEARNING_UNIT = REPO / "out/elementary-learning-unit-repair-20261205-v1"
PARENT_EVIDENCE = (
    REPO / "out/elementary-unified-repair-20261204-v1/closing-evidence-v1/student-training-v1"
)


class CoreControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = json.loads(
            (LEARNING_UNIT / "package/manifest.training.json").read_text(encoding="utf8")
        )
        cls.prior = {
            key: (PARENT_EVIDENCE / Path(item["path"]).name).read_bytes()
            for key, item in cls.legacy["prior_exposures"].items()
        }

    def course(self):
        manifest = copy.deepcopy(self.legacy)
        prior = dict(self.prior)
        manifest["component_weights"] = integrate_weights(
            self.legacy["pools"], self.legacy["component_weights"]
        )
        manifest["core_optimization"] = {"batch": 32}
        for key, source in SOURCES.items():
            manifest["pools"][key] = {
                "capability": source["capability"],
                "replay_class": "new",
                "rows": 7,
            }
            manifest["exposure_policies"][key] = {
                "kind": "context" if source["capability"] == "user_state" else "rule",
                "passes": 1,
                "ceiling": 2,
            }
            prior[key] = bytes(7)
            manifest["prior_exposures"][key] = {
                "sha256": hashlib.sha256(prior[key]).hexdigest(),
                "path": key,
            }
        return manifest, prior

    def test_gpu_query_refuses_busy_device_without_signals(self):
        response = subprocess.CompletedProcess([], 0, stdout="814\n914\n")
        with patch.object(controller.subprocess, "run", return_value=response) as run:
            with self.assertRaisesRegex(RuntimeError, "GPU occupied"):
                controller.require_idle_gpu()
        run.assert_called_once_with(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        )

    def test_input_freeze_refuses_changed_original_byte(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original"
            source.write_bytes(b"frozen source")
            frozen = {}
            digest = hashlib.sha256(b"frozen source").hexdigest()
            controller.freeze_file(frozen, source, digest)
            source.write_bytes(b"changed source")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                controller.freeze_file(frozen, source, digest)
            self.assertEqual(frozen, {str(source): digest})

    def test_admission_rejects_wrong_digest_before_using_windows_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source-admission.json"
            path.write_text(json.dumps({"files": {"Z:/unavailable": "unchecked"}}))
            with self.assertRaisesRegex(ValueError, "SHA256"):
                controller.validate_source_admission({}, path, "f" * 64, {})

    def test_reviewed_source_binding_rejects_changed_content_with_same_provenance(self):
        source = REPO / "data/elementary-core-coverage-v3/math/train.jsonl"
        with source.open(encoding="utf8") as stream:
            original = json.loads(next(stream))
        self.assertIs(original["training_ready"], False)
        original_sha = digest(original)
        packed = copy.deepcopy(original)
        packed.update(
            package_source=dict(path=str(source), sha256=controller.sha(source), line=1,
                                original_row_sha256=original_sha),
            training_ready=True,
            readiness_scope="Reviewed programmatic source",
        )
        controller.verify_reviewed_row(packed, original_sha)
        changed_answer = copy.deepcopy(packed)
        changed_answer["messages"][-1]["content"] = "错误答案"
        changed_metadata = copy.deepcopy(packed)
        changed_metadata["metadata"]["view"] = "wrong-view"
        for changed in (changed_answer, changed_metadata):
            with self.subTest(id=changed["id"], messages=changed["messages"] != packed["messages"]):
                self.assertEqual(changed["package_source"], packed["package_source"])
                with self.assertRaisesRegex(ValueError, "differs from the reviewed row"):
                    controller.verify_reviewed_row(changed, original_sha)

    def test_finite_plan_uses_actual_ancestral_prior_and_partial_tail(self):
        manifest, prior = self.course()
        plan = controller.derive_plan(manifest, self.legacy, prior)
        self.assertEqual(plan["total_visits"], self.legacy["plan"]["total_visits"] + 56)
        steps, tail = divmod(plan["total_visits"], 32)
        self.assertEqual((plan["steps"], plan["last_batch_rows"]), (steps + 1, tail))
        self.assertAlmostEqual(plan["row_coefficients"]["math.algorithm.core"] * 7 / plan["steps"], .02)
        self.assertEqual(plan["pools"]["poetry.new"]["cumulative_ceiling"], 5)
        prior["user_state.state.core"] = b"\x01" + bytes(6)
        with self.assertRaisesRegex(ValueError, "zero"):
            controller.derive_plan(manifest, self.legacy, prior)

    def test_finite_plan_rejects_changed_legacy_exposure_policy(self):
        manifest, prior = self.course()
        manifest["exposure_policies"]["dialogue.old"]["ceiling"] = 5
        with self.assertRaisesRegex(ValueError, "legacy exposure"):
            controller.derive_plan(manifest, self.legacy, prior)

    def test_real_reviewed_source_sizes_recompute_new_finite_budget(self):
        manifest, prior = self.course()
        data = REPO / "data"
        sources = {
            "math": data / "elementary-core-coverage-v3/math/train.jsonl",
            "context": data / "elementary-core-coverage-v2/context/train.jsonl",
        }
        for kind, path in sources.items():
            selector = "view" if kind == "math" else "offline_family"
            with path.open(encoding="utf8") as stream:
                rows = (json.loads(line) for line in stream)
                counts = Counter((row["capability"], row["metadata"][selector]) for row in rows)
            for key, desc in SOURCES.items():
                if desc["source"] != kind:
                    continue
                count = counts[desc["capability"], desc.get("view", desc.get("family"))]
                manifest["pools"][key]["rows"] = count
                prior[key] = bytes(count)
                manifest["prior_exposures"][key]["sha256"] = hashlib.sha256(prior[key]).hexdigest()
        plan = controller.derive_plan(manifest, self.legacy, prior)
        self.assertEqual((plan["total_visits"], plan["steps"], plan["last_batch_rows"]),
                         (592813, 18526, 13))

    def test_plan_rejects_unproven_replacement_of_teacher_prose(self):
        manifest, prior = self.course()
        manifest["pools"]["essay.new"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "legacy source descriptor"):
            controller.derive_plan(manifest, self.legacy, prior)

    def test_tool_rewrite_must_preserve_real_trajectory_and_registry(self):
        original = REPO / "out/elementary-unified-repair-20261204-v1/package/train/tools.new.jsonl"
        with original.open(encoding="utf8") as stream:
            row = json.loads(next(stream))
        parent = self.legacy["pools"]["tools.new"]
        existing = json.loads(row["wire_messages"][0]["content"])
        before = existing["protocol"]["final"]
        after = "用自然中文回答后结束回复，不再调用工具"
        variants = {"canonical": before, "example": after}
        existing["protocol"]["final"] = after
        rewritten = copy.deepcopy(row)
        rewritten["wire_messages"][0]["content"] = json.dumps(existing, ensure_ascii=False)
        rewritten["messages"], _ = adapt_wire(rewritten["wire_messages"])
        rewritten["augmentation_source"] = dict(
            parent_canonical_row_sha256=digest(row), parent_line=1, parent_path=parent["path"],
            parent_sha256=parent["sha256"], final_before=before, final_after=after, variant="example",
        )
        controller.verify_tool_pair(row, rewritten, parent, 1, variants)
        different_registry = copy.deepcopy(rewritten)
        existing["protocol"]["environment"] = "changed"
        different_registry["wire_messages"][0]["content"] = json.dumps(existing, ensure_ascii=False)
        different_registry["messages"], _ = adapt_wire(different_registry["wire_messages"])
        with self.assertRaisesRegex(ValueError, "outside protocol.final"):
            controller.verify_tool_pair(row, different_registry, parent, 1, variants)
        rewritten["wire_messages"][-1]["content"] += "甲"
        rewritten["messages"], _ = adapt_wire(rewritten["wire_messages"])
        with self.assertRaisesRegex(ValueError, "outside system content"):
            controller.verify_tool_pair(row, rewritten, parent, 1, variants)

    def test_admitted_panels_match_current_real_provider(self):
        base = REPO / "out"
        real = {
            "core-math": base / "elementary-core-math-acceptance-20261205-v1",
            "core-worlds": base / "elementary-core-context-matched-20261205-v2/independent-world",
            "core-names": base / "elementary-core-context-matched-20261205-v2/same-world-name",
        }
        specs = {}
        for label, folder in real.items():
            manifest = folder / "manifest.json"
            content = json.loads(manifest.read_text(encoding="utf8"))
            specs[label] = dict(cases=str(folder / "cases.jsonl"), cases_sha256=content["cases_sha256"],
                                manifest=str(manifest), manifest_sha256=controller.sha(manifest))
        frozen = {}
        with patch.object(controller, "ROOT", base):
            cases = controller.validate_additional_cases(frozen, specs)
        self.assertEqual({key: result[2] for key, result in cases.items()},
                         {"core-math": 2052, "core-worlds": 1200, "core-names": 1200})
        self.assertEqual(len(frozen), 6)

    def test_final_audit_checks_real_visits_cap_and_coefficient(self):
        with tempfile.TemporaryDirectory() as directory:
            training = Path(directory)
            plan = {
                "steps": 2,
                "batch": 32,
                "last_batch_rows": 3,
                "total_visits": 35,
                "pools": {
                    "old": dict(rows=17, additional_passes=2, cumulative_ceiling=4, visits=34),
                    "new": dict(rows=2, additional_passes=1, cumulative_ceiling=2, visits=1),
                },
                "eligible_indices": {"old": list(range(17)), "new": [0]},
                "pool_weights": {"old": .4, "new": .6},
            }
            prior = {"old": bytes([2] * 17), "new": bytes([0, 2])}
            (training / "old.exposure.u8").write_bytes(bytes([2] * 17))
            (training / "new.exposure.u8").write_bytes(bytes([1, 0]))
            (training / "old.cumulative-exposure.u8").write_bytes(bytes([4] * 17))
            (training / "new.cumulative-exposure.u8").write_bytes(bytes([1, 2]))
            meta = {
                "update_rows_distribution": {"32": 1, "3": 1},
                "pool_statistics": {
                    "old": {"objective_coefficient_sum": .8, "rows": 34},
                    "new": {"objective_coefficient_sum": 1.2, "rows": 1},
                },
                "actual_replay_accounting": {
                    "weighted_old_replay_share": .4,
                    "total_objective_coefficient_mass": 2.,
                    "total_visits": 35,
                    "unknown_objective_coefficient_mass": 0.,
                },
            }
            audit = controller.audit_exposure(training, plan, prior, meta)
            self.assertEqual(audit["actual_visits"], 35)
            self.assertEqual(audit["source_coefficient_mass_per_update"], {"old": .4, "new": .6})
            meta["pool_statistics"]["new"]["objective_coefficient_sum"] /= 3
            with self.assertRaisesRegex(ValueError, "coefficient"):
                controller.audit_exposure(training, plan, prior, meta)
            meta["pool_statistics"]["new"]["objective_coefficient_sum"] = 1.2
            (training / "new.cumulative-exposure.u8").write_bytes(bytes([1, 3]))
            with self.assertRaisesRegex(ValueError, "cumulative"):
                controller.audit_exposure(training, plan, prior, meta)

    def test_final_status_waits_for_successful_compression_and_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "reports").mkdir()
            model = root / "candidate.json"
            model.write_bytes(b"model")
            archive = model.with_suffix(".json.xz")
            archive.write_bytes(b"archive")
            stamp = lambda: "2026-12-05T12:34:56+08:00"
            bad = subprocess.CompletedProcess([], 1)
            with patch.object(controller, "ROOT", root):
                with self.assertRaisesRegex(RuntimeError, "compression"):
                    controller.finish_candidate(model, bad.returncode, {}, {"base": {}}, stamp)
                self.assertFalse((root / "reports/compression.finished.json").exists())
                status = controller.finish_candidate(model, 0, {}, {"base": {}}, stamp)
            self.assertEqual(status["status"], "evaluations_finished_pending_semantic_review")
            self.assertIs(status["deployment"], False)
            self.assertIs(status["semantic_release_gate"], False)


if __name__ == "__main__":
    unittest.main()
