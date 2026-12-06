import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest


def load_math_modules():
    for name in ("build_elementary_algorithm_math", "validate_elementary_algorithm_math"):
        if importlib.util.find_spec(name) is None:
            raise AssertionError(f"missing offline arithmetic module: {name}")
    import build_elementary_algorithm_math as builder
    import validate_elementary_algorithm_math as validator
    return builder, validator


def replace_response(row, response):
    row["messages"][1]["content"] = response
    start = response.rindex('；答案：') + len('；答案：')
    row["answer_spans"] = [{"message_index": 1, "start": start, "end": len(response) - 1}]


def write_candidate_version(path, version, partitions):
    path.mkdir()
    files = {}
    for split in ('train', 'dev', 'sealed'):
        rows = partitions.get(split, [])
        data = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows).encode()
        (path / f'{split}.jsonl').write_bytes(data)
        files[f'{split}.jsonl'] = {'rows': len(rows), 'sha256': hashlib.sha256(data).hexdigest()}
    (path / 'manifest.json').write_text(json.dumps({'version': f'elementary-core-coverage-math-{version}', 'files': files}), encoding='utf-8')


class ElementaryCoreMathTest(unittest.TestCase):
    def test_each_family_supplies_paired_independently_verified_rows(self):
        builder, validator = load_math_modules()
        families = (
            "integer-add", "integer-sub", "integer-mul", "integer-div",
            "decimal-add", "fraction-add", "linear-x", "rectangle-area",
        )
        for family in families:
            for index in range(6):
                with self.subTest(family=family, index=index):
                    natural = builder.build_row(family, index, "train", "natural")
                    proof = builder.build_row(family, index, "train", "proof")
                    self.assertEqual(validator.validate(natural), validator.validate(proof))
                    self.assertEqual(natural["source_document_id"], proof["source_document_id"])
                    self.assertEqual(natural["fact_id"], proof["fact_id"])
                    self.assertNotEqual(natural["id"], proof["id"])
                    self.assertNotEqual(natural["messages"][0], proof["messages"][0])
                    self.assertEqual(natural["capability"], "math")
                    self.assertEqual(proof["capability"], "cot")
                    self.assertEqual(natural["format"], "trace")
                    self.assertEqual(proof["format"], "trace")
                    self.assertIn(natural["metadata"]["level"], (1, 2, 3))
                    self.assertFalse(natural["training_ready"])

    def test_carry_borrow_partial_product_division_and_final_mutations_fail(self):
        builder, validator = load_math_modules()
        mutations = (
            ("integer-add", r"进[01]", lambda m: "进" + str(1 - int(m[0][-1]))),
            ("integer-sub", r"借1", "借0"),
            ("integer-mul", r"乘数十位：[^；]+；", ""),
            ("integer-div", r"，余[0-9]+", ""),
            ("integer-div", r"，余[0-9]+", "，余99"),
            ("rectangle-area", r"答案：(\d+)平方厘米", r"答案：\g<1>厘米"),
            ("fraction-add", r"，化简得[^；]+", "，化简得2/4"),
            ("linear-x", r"验算：[^；]+；", ""),
            ("decimal-add", r"答案：[^。]+", "答案：9999.000"),
        )
        for family, pattern, replacement in mutations:
            with self.subTest(family=family, pattern=pattern, replacement=replacement):
                for index in range(30):
                    row = builder.build_row(family, index, "train", "natural")
                    old = row["messages"][1]["content"]
                    changed, hits = re.subn(pattern, replacement, old, count=1)
                    if hits and changed != old:
                        break
                else:
                    self.fail("mutation fixture is missing the required calculation step")
                replace_response(row, changed)
                with self.assertRaises(ValueError):
                    validator.validate(row)

    def test_oracle_binds_actual_question_and_disregards_claimed_answer(self):
        builder, validator = load_math_modules()
        row = builder.build_row("integer-add", 2, "train", "natural")
        verified = validator.validate(row)
        row["answer"] = "wrong metadata answer"
        self.assertEqual(validator.validate(row), verified)
        row["metadata"]["parameters"] = {"a": 1234, "b": 5}
        with self.assertRaisesRegex(ValueError, 'parameter metadata'):
            validator.validate(row)
        row["messages"][0]["content"] = re.sub(r"\d+", "9999", row["messages"][0]["content"], count=1)
        with self.assertRaises(ValueError):
            validator.validate(row)

    def test_single_digit_multiplier_shows_column_carry_not_just_final_product(self):
        builder, validator = load_math_modules()
        row = builder.build_row("integer-mul", 0, "train", "natural")
        answer, hits = re.subn(r"个位：([0-9])×([0-9])\+0=([0-9]+)，写([0-9])进([0-9])；", "",
                              row["messages"][1]["content"], count=1)
        self.assertEqual(hits, 1)
        replace_response(row, answer)
        with self.assertRaises(ValueError):
            validator.validate(row)

    def test_same_primitive_cannot_cross_split_even_with_different_ids(self):
        builder, validator = load_math_modules()
        row = builder.build_row("integer-add", 0, "train", "natural")
        duplicate = copy.deepcopy(row)
        duplicate["split"] = "sealed"
        duplicate["source_document_id"] = "other-parent"
        duplicate["fact_id"] = "other-fact"
        duplicate["id"] = "other-view"
        with self.assertRaisesRegex(ValueError, "primitive.*cross-split"):
            validator.validate_partition({"train": [row], "sealed": [duplicate]})

    def test_small_corpus_has_unique_text_frozen_hashes_and_refuses_overwrite(self):
        builder, validator = load_math_modules()
        with TemporaryDirectory() as directory:
            out = Path(directory) / "math"
            manifest = builder.build_corpus(out, train=3, dev=2, sealed=1)
            self.assertEqual(validator.validate_corpus(out)["unique_facts"], 48)
            self.assertEqual(manifest["unique_facts"], 48)
            self.assertEqual(manifest["rows"], 96)
            train_rows = [json.loads(line) for line in (out / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len({row["messages"][0]["content"] for row in train_rows}), 48)
            with self.assertRaises(FileExistsError):
                builder.build_corpus(out, train=1, dev=1, sealed=1)
            with (out / "train.jsonl").open("a", encoding="utf-8") as stream:
                stream.write("\n")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                validator.validate_corpus(out)

    def test_previous_sources_exclude_actual_commutative_primitives(self):
        builder, validator = load_math_modules()
        row = builder.build_row("integer-add", 0, "sealed", "natural")
        key, _ = validator.validate(row)
        _, a, b = key
        with TemporaryDirectory() as directory:
            source = Path(directory) / "old.jsonl"
            source.write_text(json.dumps({"messages": [{"role": "user", "content": f"请计算{b}加{a}。"}]}, ensure_ascii=False) + "\n", encoding="utf-8")
            exclusions = validator.exclusions_from_source(source, "legacy")
            self.assertIn(key, exclusions[0])
            without_overlap = builder.build_row("integer-add", 0, "sealed", "natural", excluded=exclusions[0])
            self.assertNotEqual(validator.validate(without_overlap)[0], key)

    def test_exhausted_old_two_digit_pool_uses_a_real_wider_holdout(self):
        builder, validator = load_math_modules()
        excluded = frozenset(validator.primitive('integer-add', a, b) for a in range(10, 100) for b in range(a, 100))
        row = builder.build_row('integer-add', 0, 'dev', 'natural', excluded=excluded)
        key, _ = validator.validate(row)
        self.assertNotIn(key, excluded)
        self.assertGreaterEqual(min(key[1:]), 100)
        self.assertGreaterEqual(row['metadata']['level'], 2)

    def test_equation_keys_join_inverse_families_and_numeric_representations(self):
        _, validator = load_math_modules()
        named = [
            ('integer-add', 16, 28), ('integer-sub', 44, 16), ('linear-x', 16, 44),
            ('decimal-add', '16.000', '28.000'), ('fraction-add', '32/2', '84/3'),
        ]
        keys = {validator.equation_key(validator.primitive(*case)) for case in named}
        self.assertEqual(len(keys), 1)
        named = [('integer-mul', 13, 12), ('integer-div', 156, 12), ('rectangle-area', 12, 13)]
        self.assertEqual(len({validator.equation_key(validator.primitive(*case)) for case in named}), 1)

    def test_actual_metadata_mutations_cannot_change_family_parameters_or_level(self):
        builder, validator = load_math_modules()
        row = builder.build_row('integer-add', 2, 'train', 'natural')
        for container, field, value in (
            ('row', 'subject', 'essay'), ('row', 'category', 'integer-div'),
            ('metadata', 'parameters', {'a': 7, 'b': 8}),
            ('metadata', 'level', 1), ('metadata', 'learning_kind', 'fact'),
            ('metadata', 'cohort', 'fit_cohort'),
        ):
            with self.subTest(field=field):
                mutated = copy.deepcopy(row)
                (mutated if container == 'row' else mutated[container])[field] = value
                with self.assertRaises(ValueError):
                    validator.validate(mutated)

    def test_old_inverse_is_an_equation_exposure_and_excludes_holdout(self):
        builder, validator = load_math_modules()
        row = builder.build_row('integer-add', 1, 'sealed', 'natural')
        key, answer = validator.validate(row)
        _, operand, _ = key
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'history.jsonl'
            visible = {'messages': [{'role': 'user', 'content': f'请计算{answer}减{operand}。'}]}
            path.write_text(''.join(json.dumps(visible, ensure_ascii=False) + '\n' for _ in range(2)), encoding='utf-8')
            history = validator.read_history([('legacy', path)])
            observed = history.exposure(key)
            self.assertEqual(observed[0]['literal_rows'], 0)
            self.assertEqual(observed[0]['equation_rows'], 2)
            with self.assertRaisesRegex(ValueError, 'prior.*equation'):
                validator.validate_partition({'sealed': [row]}, history=history)

    def test_joint_distribution_gate_rejects_carry_shift_even_when_width_is_equal(self):
        _, validator = load_math_modules()
        matched = {'train': {'3x3/carry=1': 80, '3x3/carry=2': 20},
                   'dev': {'3x3/carry=1': 8, '3x3/carry=2': 2},
                   'sealed': {'3x3/carry=1': 8, '3x3/carry=2': 2}}
        self.assertTrue(validator.check_matched_profiles(matched)['passed'])
        matched['dev'] = {'3x3/carry=1': 2, '3x3/carry=2': 8}
        with self.assertRaisesRegex(ValueError, 'joint.*TV'):
            validator.check_matched_profiles(matched)

    def test_ancestor_holdout_equation_cannot_move_into_training_under_inverse_wording(self):
        builder, validator = load_math_modules()
        historical = builder.render_row('integer-sub', 423, 136, 0, 'sealed', 'natural')
        historical['metadata']['equation_family_id'] = 'misleading metadata'
        next_row = builder.render_row('integer-add', 136, 287, 0, 'train', 'natural')
        with TemporaryDirectory() as directory:
            prior = Path(directory) / 'prior'
            write_candidate_version(prior, 'v1', {'sealed': [historical]})
            ledger = validator.read_candidate_reservations([prior])
            key, _ = validator.validate(next_row)
            equation = validator.equation_key(key)
            self.assertTrue(ledger.permits(equation, 'sealed'))
            self.assertFalse(ledger.permits(equation, 'train'))
            with self.assertRaisesRegex(ValueError, 'candidate reservation'):
                validator.validate_partition({'train': [next_row]}, reservations=ledger)

    def test_conflicting_ancestor_partitions_reserve_equation_out_of_every_new_split(self):
        builder, validator = load_math_modules()
        row_old = builder.render_row('integer-add', 136, 287, 0, 'opened-dev', 'natural')
        row_inverse = builder.render_row('integer-sub', 423, 136, 0, 'train', 'natural')
        key, _ = validator.validate(row_old)
        with TemporaryDirectory() as directory:
            left, right = (Path(directory) / name for name in ('first', 'second'))
            write_candidate_version(left, 'v1', {'dev': [row_old]})
            write_candidate_version(right, 'v2', {'train': [row_inverse]})
            ledger = validator.read_candidate_reservations([left, right])
            equation = validator.equation_key(key)
            self.assertFalse(any(ledger.permits(equation, split) for split in ('train', 'dev', 'sealed')))


if __name__ == "__main__":
    unittest.main()
