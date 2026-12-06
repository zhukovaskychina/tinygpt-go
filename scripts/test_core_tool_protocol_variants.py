import copy
import importlib
import importlib.util
import json
import unittest
from collections import Counter

from course_repair_contract import PROTOCOL
from course_row_contract import adapt_wire, canonical


def make_row():
    schema = {
        "name": "sum_values",
        "description": "返回两个参数相加的结果",
        "inputSchema": {
            "type": "object",
            "properties": {"left": {"type": "number"}, "right": {"type": "number"}},
            "required": ["left", "right"],
            "additionalProperties": False,
        },
    }
    wire = [
        {"role": "system", "content": canonical({"tools": [schema], "protocol": PROTOCOL})},
        {"role": "user", "content": "三加四是多少？"},
        {"role": "assistant", "content": '{"call_id":"c1","name":"sum_values","arguments":{"left":3,"right":4}}'},
        {"role": "tool", "name": "sum_values", "tool_call_id": "c1", "content": '{"value":7}'},
        {"role": "assistant", "content": "一共7。"},
    ]
    messages, mapping = adapt_wire(wire)
    return {
        "id": "row-1",
        "fact_id": "fact-1",
        "source_document_id": "doc-1",
        "capability": "tools",
        "schema": "tinygpt-course-row-v1",
        "source_origin_class": "new",
        "split": "train",
        "package_source": {"path": "original.jsonl", "sha256": "0" * 64, "line": 8},
        "messages": messages,
        "metadata": {"adapter_map": mapping},
        "wire_messages": wire,
    }


def refresh_carriers(row):
    row["messages"], row["metadata"]["adapter_map"] = adapt_wire(row["wire_messages"])


class ToolProtocolVariantsTests(unittest.TestCase):
    def setUp(self):
        module = "prepare_core_tool_protocol_variants"
        self.assertIsNotNone(importlib.util.find_spec(module), "offline replacement entry point is missing")
        self.impl = importlib.import_module(module)
        self.parent = make_row()
        self.parent_source = {"path": "parent.jsonl", "sha256": "a" * 64}
        self.code_sha = "b" * 64
        self.encoding = self.impl.load_encoding()
        self.variant = "final-1"

    def rewrite(self):
        return self.impl.rewrite_row(self.parent, self.variant, self.parent_source, 1, self.code_sha)

    def verify(self, child, line=1):
        return self.impl.verify_pair(
            self.parent, child, self.variant, self.parent_source, line, self.code_sha, self.encoding,
        )

    def test_valid_rewrite_keeps_model_target_and_original_provenance(self):
        child = self.rewrite()
        self.assertEqual(self.parent["wire_messages"][1:], child["wire_messages"][1:])
        self.assertEqual(self.parent["messages"][1:], child["messages"][1:])
        self.assertEqual(self.parent["package_source"], child["package_source"])
        self.assertNotEqual(self.parent["messages"][0], child["messages"][0])
        evidence = self.verify(child)
        self.assertEqual(evidence["parent_input_tokens"], evidence["input_tokens"])
        self.assertGreater(evidence["supervised_tokens"], 0)

    def test_rejects_changes_to_wire_even_if_carrier_roundtrips(self):
        for index, old, new in ((3, "7", "8"), (2, '"left":3', '"left":2'), (0, "相加", "相乘"), (1, "三加四", "三加五"), (4, "7", "8")):
            with self.subTest(index=index):
                child = self.rewrite()
                child["wire_messages"][index]["content"] = child["wire_messages"][index]["content"].replace(old, new)
                refresh_carriers(child)
                with self.assertRaisesRegex(ValueError, "outside protocol.final"):
                    self.verify(child)

    def test_rejects_adapter_and_lineage_changes(self):
        for mutate, reason in (
            (lambda row: row["messages"][0].update(content="不正确的载体"), "adapter"),
            (lambda row: row["metadata"]["adapter_map"][0].update(wire_indices=[1, 0]), "adapter"),
            (lambda row: row.update(id="row-2"), "outside protocol.final"),
            (lambda row: row.update(fact_id="fact-2"), "outside protocol.final"),
            (lambda row: row["package_source"].update(line=9), "outside protocol.final"),
            (lambda row: row["augmentation_source"].update(code_sha256="0" * 64), "augmentation source"),
        ):
            with self.subTest(reason=reason):
                child = self.rewrite()
                mutate(child)
                with self.assertRaisesRegex(ValueError, reason):
                    self.verify(child)
        with self.assertRaisesRegex(ValueError, "augmentation source"):
            self.verify(self.rewrite(), line=2)

    def test_rejects_unknown_protocol_semantics_or_extra_keys(self):
        for change in ({"final": "可以继续调用工具"}, {"failure_permission": "可以假装成功"}):
            with self.subTest(change=change):
                context = json.loads(self.parent["wire_messages"][0]["content"])
                context["protocol"] = {**PROTOCOL, **change}
                self.parent["wire_messages"][0]["content"] = canonical(context)
                refresh_carriers(self.parent)
                with self.assertRaisesRegex(ValueError, "canonical parent protocol"):
                    self.rewrite()

    def test_real_encoder_rejects_oov_and_task_label_in_input_or_target(self):
        for index, corrupt, reason in ((1, "𠮷", "OOV"), (4, "【工具】", "task marker")):
            with self.subTest(index=index):
                self.parent = make_row()
                self.parent["wire_messages"][index]["content"] += corrupt
                refresh_carriers(self.parent)
                with self.assertRaisesRegex(ValueError, reason):
                    self.verify(self.rewrite())

    def test_variants_are_balanced_both_inside_and_outside_ancestral_ceiling(self):
        ids = [f"row-{i}" for i in range(37)]
        prior = bytes([1, 2, 1, 2, 1, 2, 1] * 5 + [2, 1])
        assigned = self.impl.variant_assignments(ids, prior, passes=1, ceiling=2)
        self.assertEqual(assigned, self.impl.variant_assignments(ids, prior, passes=1, ceiling=2))
        self.assertGreater(len(set(assigned)), 1)
        for exposures in (1, 2):
            counts = Counter(v for v, previous in zip(assigned, prior, strict=True) if previous == exposures)
            self.assertEqual(set(counts), {"canonical", "final-1", "final-2", "final-3"})
            self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)

    def test_arithmetic_oracle_recomputes_result_from_arguments(self):
        self.assertEqual(self.impl.validate_calls(self.parent, {})["arithmetic_reexecuted"], 1)
        wrong = copy.deepcopy(self.parent)
        wrong["wire_messages"][3]["content"] = '{"value":8}'
        with self.assertRaisesRegex(ValueError, "arithmetic result"):
            self.impl.validate_calls(wrong, {})

    def frozen_price_failure(self, pool):
        manifest = self.impl.read_json(self.impl.BASE_MANIFEST)
        path = self.impl.local_path(manifest["pools"][pool]["path"])
        example = next(row for _, row in self.impl.jsonl(path)
                       if row["source_document_id"].removeprefix("long-tools:") == "g2-tools-00013")
        self.assertIn("练习本4号", example["wire_messages"][1]["content"])
        return example

    def test_price_failure_rejects_wrong_item_even_with_original_error_and_valid_adapter(self):
        for pool in ("tools.new", "tools.long.new"):
            with self.subTest(pool=pool):
                row = self.frozen_price_failure(pool)
                row["wire_messages"][2]["content"] = row["wire_messages"][2]["content"].replace("练习本4号", "课本")
                refresh_carriers(row)
                with self.assertRaisesRegex(ValueError, "wrong lookup"):
                    self.impl.validate_calls(row, {})

    def test_price_failure_rejects_changed_request_unchanged_call_and_altered_error(self):
        for index, old, new, reason in (
            (1, "练习本4号", "课本", "frozen price fixture request"),
            (3, "service_unavailable", "invalid_item", "frozen price fixture result"),
            (3, "false", "0", "frozen price fixture result"),
        ):
            with self.subTest(reason=reason, index=index, replacement=new):
                row = self.frozen_price_failure("tools.long.new")
                row["wire_messages"][index]["content"] = row["wire_messages"][index]["content"].replace(old, new)
                refresh_carriers(row)
                with self.assertRaisesRegex(ValueError, reason):
                    self.impl.validate_calls(row, {})


if __name__ == "__main__":
    unittest.main()
