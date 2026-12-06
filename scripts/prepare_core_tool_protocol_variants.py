"""Prepare and verify a same-row, same-exposure tool protocol repair on CPU."""

import argparse
import copy
import hashlib
import importlib
import importlib.util
import json
import operator
import sys
from collections import Counter
from datetime import datetime
from functools import cache
from itertools import zip_longest
from pathlib import Path, PurePosixPath

from course_quality_rules import _schema_check
from course_repair_contract import PROTOCOL
from course_row_contract import adapt_wire, canonical, checked_messages, digest, restore_wire, sha, validate_wire
from eval_planning_tools import strict_json


REPO = Path(__file__).resolve().parents[1]
FROZEN = REPO / "out/elementary-learning-unit-repair-20261205-v1"
REFERENCE = REPO / "out/elementary-training-prep-20261204-v1/reference"
MCP_ROOT = REPO / "out/selfintro-mcp-cot-coverage-20261204-v1"
PRICE_ROOT = REPO / "out/gpu2-five-skills-distill-20261204-v1"
PRICE_MANIFEST = PRICE_ROOT / "input-manifest.json"
PRICE_DATA = PRICE_ROOT / "inputs/tools.jsonl"
PRICE_RUNNER = PRICE_ROOT / "source/run.py"
PRICE_MANIFEST_SHA = "827050318f9659ff41d733cb02ed4b34d39d18b056d9f1537f5f13cf790869ec"
PRICE_RUNNER_SHA = "1a61b2f0749fb32663e7d593063a882b3b05a849fb28d35bf881273c5ee1a0f4"
V1_REPORT_SHA = "a2058e3bff3c8c268464d9e10ec6d943f2d186a0c9d9c3b0a9f6a4b2714a9dd1"
BASE_MANIFEST = FROZEN / "package/manifest.training.json"
BASE_SHA = "de5410f2ff55c67371b737641eaa963a954e8c705a4be3a76b392e33fc4c7a00"
VOCAB_SHA = "749c2a034facd47c22c40334959b9ac33f708a31e533a64b322660ea15003973"
PERSONA_SHA = "14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51"
POOLS = ("tools.new", "tools.numeric.supplement", "tools.long.new")
FIXTURE_SOURCES = {
    "mcp-v2/mcp-read-memory-tools.jsonl": "mcp_course",
    "discovery/registered-tool-dialogues.jsonl": "mcp_course",
    "persistent-memory/cross-session-memory.jsonl": "persistent_memory",
}
VARIANTS = {
    "canonical": PROTOCOL["final"],
    "final-1": "以自然中文回答并结束本次回复，不再调用",
    "final-2": "用自然中文作答，答完停止，不再调用工具",
    "final-3": "用自然中文回答后结束回复，不再调用工具",
}
ARITHMETIC = {
    "返回两个参数相加的结果": (operator.add, False),
    "返回第一个参数减第二个参数的结果": (operator.sub, False),
    "返回两个参数相乘的结果": (operator.mul, False),
    "计算两个整数a加b，返回整数结果。": (operator.add, True),
    "计算两个整数a乘b，返回整数结果。": (operator.mul, True),
}
PRICE_FAILURE_DESCRIPTION = "按物品名称查询单价；可能返回服务失败"


def read_json(path):
    return strict_json(Path(path).read_text(encoding="utf-8"))


def jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line, text in enumerate(stream, 1):
            yield line, strict_json(text)


def require_sha(path, expected):
    if sha(path) != expected:
        raise ValueError(f"frozen input SHA mismatch: {path}")


def local_path(remote, closing_prior=False):
    parts = PurePosixPath(remote).parts
    if parts[:3] != ("/", "root", "autodl-tmp") or len(parts) < 5 or ".." in parts:
        raise ValueError(f"unexpected frozen path: {remote}")
    local = REPO.joinpath("out", *parts[3:])
    if not local.exists() and closing_prior and parts[3:-1] == (
        "elementary-unified-repair-20261204-v1", "student-training-v1"
    ):
        local = local.parent.parent / "closing-evidence-v1" / "student-training-v1" / local.name
    return local


def load_encoding():
    """Use the same frozen causal encoder and target adapter as the learning-unit trainer."""
    trainer_path = FROZEN / "scripts/train_comprehensive_course.py"
    sys.path[:0] = [str(FROZEN / "scripts"), str(FROZEN / "tools")]
    try:
        spec = importlib.util.spec_from_file_location("_frozen_core_tool_variant_trainer", trainer_path)
        trainer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(trainer)
        targeted = importlib.import_module("context8k_runtime").targeted_encoding
    finally:
        del sys.path[:2]
    if sha(Path(__file__).with_name("course_repair_contract.py")) != sha(FROZEN / "scripts/course_repair_contract.py"):
        raise ValueError("current critical slot rules differ from frozen trainer")
    vocab_path, persona_path = REFERENCE / "vocabulary.json", REFERENCE / "persona.json"
    require_sha(vocab_path, VOCAB_SHA)
    require_sha(persona_path, PERSONA_SHA)
    vocab = read_json(vocab_path)
    if not isinstance(vocab, str) or len(set(vocab)) != len(vocab) or len(vocab) != 5188:
        raise ValueError("expected frozen 5188-character vocabulary")
    encoder = {char: index + 2 for index, char in enumerate(vocab)}
    prefix = trainer.persona_prefix(read_json(persona_path))
    for text in VARIANTS.values():
        trainer.reject_task_markers(text, "protocol.final")
        if len(text) != len(PROTOCOL["final"]) or set(text) - set(encoder):
            raise ValueError("protocol.final length or OOV violation")

    def encode(row):
        try:
            ids, mask, answer, stop = targeted(trainer.encode_dialog, row, encoder, prefix)
        except KeyError as error:
            raise ValueError(f"encoder OOV or missing field: {error}") from error
        critical = trainer.critical_mask(trainer.annotate_critical(row), prefix, len(ids))
        if (
            len(ids) - 1 > 8192 or ids[0] != 0 or ids[-1] != 1 or not mask[-1]
            or not stop or stop[-1] != len(ids) - 1
            or any(not mask[i] for i in answer + stop)
            or any(bit and not mask[i] for i, bit in enumerate(critical))
        ):
            raise ValueError("encoder context, supervision or EOS boundary violation")
        return ids, mask, answer, stop, critical

    return encode


def variant_assignments(row_ids, prior, passes, ceiling):
    if len(row_ids) != len(set(row_ids)) or any(not isinstance(rid, str) or not rid for rid in row_ids):
        raise ValueError("missing or duplicate frozen row ID")
    if len(row_ids) != len(prior) or not 1 <= passes <= ceiling <= 2 or any(p > ceiling for p in prior):
        raise ValueError("invalid frozen context exposure policy or prior shape")
    assignments = [None] * len(row_ids)
    groups = {True: [], False: []}
    for index, (rid, previous) in enumerate(zip(row_ids, prior, strict=True)):
        groups[previous + passes <= ceiling].append((digest([index + 1, rid]), index))
    names = tuple(VARIANTS)
    for group in groups.values():
        for rank, (_, index) in enumerate(sorted(group)):
            assignments[index] = names[rank % len(names)]
    return assignments


def checked_adapter(row):
    wire, messages = row["wire_messages"], row["messages"]
    checked_messages(messages)
    rebuilt, mapping = adapt_wire(wire)
    if (
        rebuilt != messages or mapping != row["metadata"]["adapter_map"]
        or restore_wire(messages, mapping) != wire
    ):
        raise ValueError("wire and Go adapter diverged")


def augmentation(parent, variant, parent_source, line, code_sha):
    return {
        "schema": "core-tool-protocol-final-v1",
        "parent_path": parent_source["path"],
        "parent_sha256": parent_source["sha256"],
        "parent_line": line,
        "parent_canonical_row_sha256": digest(parent),
        "variant": variant,
        "field": "wire_messages[0].content.protocol.final",
        "final_before": PROTOCOL["final"],
        "final_after": VARIANTS[variant],
        "code_sha256": code_sha,
    }


def with_final(wire, before, after):
    content = wire[0]["content"]
    old_field, new_field = f'"final":{canonical(before)}', f'"final":{canonical(after)}'
    if content.count(old_field) != 1:
        raise ValueError("expected exactly one frozen protocol.final literal")
    replaced = content.replace(old_field, new_field, 1)
    expected = strict_json(content)
    expected["protocol"]["final"] = after
    if strict_json(replaced) != expected:
        raise ValueError("replacement does not address protocol.final")
    return [{**wire[0], "content": replaced}, *wire[1:]]


def rewrite_row(parent, variant, parent_source, line, code_sha):
    if "augmentation_source" in parent:
        raise ValueError("parent already has augmentation provenance")
    checked_adapter(parent)
    wire = parent["wire_messages"]
    context = strict_json(wire[0]["content"])
    if context.get("protocol") != PROTOCOL or not isinstance(context.get("tools"), list):
        raise ValueError("expected canonical parent protocol and frozen registration")
    child = copy.deepcopy(parent)
    child["wire_messages"] = with_final(child["wire_messages"], PROTOCOL["final"], VARIANTS[variant])
    child["messages"], _ = adapt_wire(child["wire_messages"])
    child["augmentation_source"] = augmentation(parent, variant, parent_source, line, code_sha)
    return child


def verify_pair(parent, child, variant, parent_source, line, code_sha, encode):
    checked_adapter(parent)
    checked_adapter(child)
    if child.get("augmentation_source") != augmentation(parent, variant, parent_source, line, code_sha):
        raise ValueError("augmentation source does not identify assigned parent line and variant")
    wire = with_final(child["wire_messages"], VARIANTS[variant], PROTOCOL["final"])
    restored = {k: v for k, v in child.items() if k != "augmentation_source"}
    restored["wire_messages"] = wire
    restored["messages"], _ = adapt_wire(wire)
    if digest(restored) != digest(parent):
        raise ValueError("replacement changed content outside protocol.final")
    old_ids, old_mask, *old_slots = encode(parent)
    new_ids, new_mask, *new_slots = encode(child)
    if (
        len(old_ids) != len(new_ids) or old_mask != new_mask or old_slots != new_slots
        or any(old != new for old, new, bit in zip(old_ids, new_ids, new_mask, strict=True) if bit)
    ):
        raise ValueError("actual encoded assistant targets, masks or stop boundaries changed")
    return {
        "parent_input_tokens": len(old_ids) - 1,
        "input_tokens": len(new_ids) - 1,
        "supervised_tokens": sum(new_mask),
        "stop_tokens": len(new_slots[1]),
    }


def load_fixtures():
    fixtures = {}
    for source, module in FIXTURE_SOURCES.items():
        data = MCP_ROOT / source
        manifest = read_json(data.with_name("manifest.json"))
        require_sha(data, manifest["sha256"])
        validator = importlib.import_module(module).validate
        size = len(fixtures)
        for _, row in jsonl(data):
            key = (row["category"], row["document_id"])
            if key in fixtures:
                raise ValueError("duplicate fixture identity")
            fixtures[key] = (row["fixture"], validator)
        if len(fixtures) - size != manifest["rows"]:
            raise ValueError("frozen fixture count mismatch")
    return fixtures


@cache
def load_price_failure_oracle():
    require_sha(PRICE_MANIFEST, PRICE_MANIFEST_SHA)
    require_sha(PRICE_RUNNER, PRICE_RUNNER_SHA)
    descriptor = read_json(PRICE_MANIFEST)["files"]["tools.jsonl"]
    require_sha(PRICE_DATA, descriptor["sha256"])
    rows = {row["id"]: row for _, row in jsonl(PRICE_DATA)}
    if len(rows) != descriptor["rows"]:
        raise ValueError("price oracle fixture row count or identity drift")
    sys.path.insert(0, str(PRICE_RUNNER.parent))
    try:
        spec = importlib.util.spec_from_file_location("_frozen_price_fixture_runner", PRICE_RUNNER)
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
    finally:
        sys.path.pop(0)
    failures = {
        rid: row for rid, row in rows.items()
        if row["offline_simulation"] is True and len(row["expected_operations"]) == 1
        and row["expected_operations"][0]["kind"] == "lookup"
    }
    return failures, runner.execute


def validate_price_failure(wire, calls, frozen, execute, long_context):
    users = list(frozen["users"])
    if long_context:
        names = "、".join(schema["name"] for schema in frozen["schemas"])
        users[0] += f"本次只使用工具{names}，其余注册项属于其他任务。"
    if [message["content"] for message in wire if message["role"] == "user"] != users:
        raise ValueError("frozen price fixture request differs")
    if len(calls) != 1 or calls[0][0]["description"] != PRICE_FAILURE_DESCRIPTION:
        raise ValueError("frozen price fixture requires exactly one registered price invocation")
    _, call, result = calls[0]
    remaining = copy.deepcopy(frozen["expected_operations"])
    expected = execute(frozen, call, remaining)
    if remaining or canonical(result) != canonical(expected):
        raise ValueError("frozen price fixture result differs from offline execution")


def validate_calls(row, fixtures):
    wire = row["wire_messages"]
    validate_wire(wire)
    schemas = strict_json(wire[0]["content"])["tools"]
    registry = {schema["name"]: schema for schema in schemas}
    if len(schemas) != len(registry) or wire[-1]["role"] != "assistant" or wire[-1]["content"].startswith("{"):
        raise ValueError("invalid frozen registry or missing natural final response")
    stats = Counter()
    calls = []
    for index, message in enumerate(wire[2:], 2):
        if message["role"] != "tool":
            continue
        call = strict_json(wire[index - 1]["content"])
        schema = registry[call["name"]]
        args = call["arguments"]
        _schema_check(args, schema["inputSchema"])
        calls.append((schema, call, strict_json(message["content"])))
    stats["call_count"] = len(calls)
    stats[f"rows_with_{len(calls)}_calls"] = 1
    if len(calls) > 3:
        raise ValueError("frozen call chain exceeds three calls")

    fixture_key = (row.get("category"), row["source_document_id"])
    if fixture_key in fixtures:
        # Reuse the existing offline oracle with its separately frozen world.
        fixture, validate = fixtures[fixture_key]
        validate({**row, "fixture": fixture})
        stats["mcp_fixture_rows_validated"] = 1
        stats["mcp_fixture_calls_reexecuted"] = len(calls)
        return stats
    if row.get("metadata", {}).get("mcp_version_reference") or row.get("metadata", {}).get("persisted_fixture_sha256"):
        raise ValueError(f"missing independent fixture: {fixture_key}")

    document = row["source_document_id"]
    price_id = document.removeprefix("long-tools:")
    has_price_call = any(schema["description"] == PRICE_FAILURE_DESCRIPTION for schema, _, _ in calls)
    if price_id.startswith("g2-tools-") or has_price_call:
        price_fixtures, execute = load_price_failure_oracle()
        if price_id in price_fixtures:
            validate_price_failure(wire, calls, price_fixtures[price_id], execute, document != price_id)
            stats["price_failure_fixture_calls_reexecuted"] = 1
            return stats
        if has_price_call:
            raise ValueError(f"missing frozen price failure fixture: {price_id}")

    prior_results = []
    for schema, call, result in calls:
        args = call["arguments"]
        description = schema["description"]
        if description not in ARITHMETIC:
            raise ValueError(f"unsupported frozen description: {description}")
        operation, with_ok = ARITHMETIC[description]
        operands = tuple(schema["inputSchema"]["required"])
        if operands not in (("left", "right"), ("a", "b"), ("first", "second")) or set(operands) != set(args):
            raise ValueError("arithmetic operand order or schema differs")
        left, right = operands
        expected = {"value": operation(args[left], args[right])}
        if with_ok:
            expected["ok"] = True
        if canonical(result) != canonical(expected):
            raise ValueError("frozen arithmetic result disagrees with re-executed arguments")
        if prior_results and operation is operator.sub:
            if args[right] != prior_results[-1]:
                raise ValueError("subtraction does not consume the previous computed cost")
            stats["arithmetic_result_links_checked"] += 1
        if len(prior_results) == 2 and operation is operator.add:
            if sorted((args[left], args[right])) != sorted(prior_results):
                raise ValueError("sum does not consume both previous computed values")
            stats["arithmetic_result_links_checked"] += 2
        prior_results.append(expected["value"])
        stats["arithmetic_reexecuted"] += 1
    return stats


def summarize_pool(key, parent, prior, policy, parent_path, prior_path, output_path, encode, fixtures, code_sha):
    row_ids = [row["id"] for _, row in jsonl(parent_path)]
    if len(row_ids) != parent["rows"]:
        raise ValueError(f"{key}: manifest row count changed")
    exposures = prior_path.read_bytes()
    passes, ceiling = policy["passes"], policy["ceiling"]
    variants = variant_assignments(row_ids, exposures, passes, ceiling)
    eligible = Counter()
    totals = Counter()
    oracle = Counter()
    lengths = []
    signatures = set()
    target_digest = hashlib.sha256()
    parent_source = {"path": parent["path"], "sha256": parent["sha256"]}
    with output_path.open("x", encoding="utf-8", newline="\n") as destination:
        for line, source in jsonl(parent_path):
            try:
                if source["id"] != row_ids[line - 1] or source["split"] != "train" or source["source_origin_class"] != "new":
                    raise ValueError("parent identity, split or row order differs")
                index = line - 1
                variant = variants[index]
                row = rewrite_row(source, variant, parent_source, line, code_sha)
                serialized = canonical(row)
                row = strict_json(serialized)
                evidence = verify_pair(source, row, variant, parent_source, line, code_sha, encode)
                signature = digest(row["messages"])
                if signature in signatures:
                    raise ValueError("duplicate augmented model transcript in pool")
                signatures.add(signature)
                target_digest.update(canonical([m["content"] for m in row["messages"] if m["role"] == "assistant"]).encode("utf-8"))
                target_digest.update(b"\n")
                oracle.update(validate_calls(row, fixtures))
                totals.update(evidence)
                lengths.append(evidence["input_tokens"])
                if exposures[index] + passes <= ceiling:
                    eligible[variant] += 1
                destination.write(serialized + "\n")
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{parent_path}:{line}: {error}") from error
    counts = Counter(variants)
    return {
        "path": str(output_path.resolve()),
        "sha256": sha(output_path),
        "rows": len(row_ids),
        "parent": {**parent_source, "local_path": str(parent_path.resolve()), "rows": len(row_ids)},
        "prior": {
            **prior,
            "local_path": str(prior_path.resolve()),
            "policy": policy,
            "exposure_counts": dict(Counter(exposures)),
            "eligible_rows": sum(eligible.values()),
            "excluded_at_cumulative_ceiling": len(row_ids) - sum(eligible.values()),
            "planned_visits": sum(eligible.values()) * passes,
        },
        "objective_scales": parent["objective_scales"],
        "variant_counts": {name: counts[name] for name in VARIANTS},
        "eligible_variant_counts": {name: eligible[name] for name in VARIANTS},
        "eligible_variant_fractions": {name: eligible[name] / sum(eligible.values()) for name in VARIANTS},
        "encoded": {
            **totals,
            "minimum_input_tokens": min(lengths),
            "maximum_input_tokens": max(lengths),
            "six_task_marker_occurrences": 0,
            "oov_characters": 0,
            "assistant_message_text_sha256": target_digest.hexdigest(),
            "assistant_ids_mask_slots_and_eos_match_parent": True,
        },
        "oracle": dict(oracle),
    }


def verify_existing(out, report_path, inputs, encode, fixtures, before):
    require_sha(report_path, V1_REPORT_SHA)
    original_report = read_json(report_path)
    if set(original_report["pools"]) != set(POOLS) or original_report["variants"] != VARIANTS:
        raise ValueError("original variant definitions or pool set differs")
    generator = report_path.parent / "source" / Path(__file__).name
    code_path = str(Path(__file__).resolve())
    generator_sha = original_report["frozen_inputs_before_and_after"][code_path]
    original_test = generator.with_name("test_core_tool_protocol_variants.py")
    require_sha(generator, generator_sha)
    before.update({
        str(report_path): V1_REPORT_SHA,
        str(generator): generator_sha,
        str(original_test): sha(original_test),
    })
    receipt = {}
    for key, (parent, prior, policy, parent_path, prior_path) in inputs.items():
        existing = original_report["pools"][key]
        product = report_path.with_name(key + ".jsonl")
        parent_source = {"path": parent["path"], "sha256": parent["sha256"]}
        if (
            Path(existing["path"]).resolve() != product or existing["rows"] != parent["rows"]
            or existing["parent"]["sha256"] != parent["sha256"]
            or existing["prior"]["sha256"] != prior["sha256"]
            or existing["prior"]["policy"] != policy
            or existing["objective_scales"] != parent["objective_scales"]
        ):
            raise ValueError(f"{key}: original report does not match frozen parent, prior or scale")
        require_sha(product, existing["sha256"])
        before[str(product)] = existing["sha256"]
        row_ids = [row["id"] for _, row in jsonl(parent_path)]
        if len(row_ids) != parent["rows"] or not row_ids:
            raise ValueError(f"{key}: frozen parent row count differs")
        prior_values = prior_path.read_bytes()
        variants = variant_assignments(row_ids, prior_values, policy["passes"], policy["ceiling"])
        oracle, totals = Counter(), Counter()
        pairs = zip_longest(jsonl(parent_path), jsonl(product), variants)
        for expected_line, (source, child, variant) in enumerate(pairs, 1):
            try:
                if source is None or child is None or variant is None:
                    raise ValueError("original product, parent or frozen variant assignment length differs")
                source_line, parent_row = source
                child_line, child_row = child
                if source_line != expected_line or child_line != expected_line:
                    raise ValueError("original product and parent lines are not aligned")
                totals.update(verify_pair(
                    parent_row, child_row, variant, parent_source, expected_line, generator_sha, encode,
                ))
                oracle.update(validate_calls(child_row, fixtures))
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{product}:{expected_line}: {error}") from error
        if expected_line != existing["rows"] or any(
            totals[metric] != existing["encoded"][metric]
            for metric in ("parent_input_tokens", "input_tokens", "supervised_tokens", "stop_tokens")
        ):
            raise ValueError(f"{key}: original row or encoding counts differ")
        recomputed_calls = sum(oracle[metric] for metric in (
            "arithmetic_reexecuted", "mcp_fixture_calls_reexecuted", "price_failure_fixture_calls_reexecuted",
        ))
        if recomputed_calls != oracle["call_count"]:
            raise ValueError(f"{key}: not every original call was re-executed")
        receipt[key] = {
            "path": str(product),
            "sha256": existing["sha256"],
            "rows": expected_line,
            "parent": existing["parent"],
            "prior": existing["prior"],
            "objective_scales": existing["objective_scales"],
            "encoded": dict(totals),
            "oracle": dict(oracle),
        }
    for path, expected in before.items():
        require_sha(path, expected)
    out.mkdir(parents=True, exist_ok=False)
    result = {
        "schema": "elementary-core-tool-protocol-validation-v2",
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "original_report": {"path": str(report_path), "sha256": V1_REPORT_SHA},
        "original_generation_code": {"path": str(generator), "sha256": generator_sha},
        "validation_code": {"path": code_path, "sha256": before[code_path]},
        "price_failure_fixture": {"path": str(PRICE_DATA), "sha256": before[str(PRICE_DATA)]},
        "price_failure_executor": {"path": str(PRICE_RUNNER), "sha256": PRICE_RUNNER_SHA},
        "pools": receipt,
        "frozen_inputs_before_and_after": before,
        "model_text_changed_by_validation": False,
        "student_updates": 0,
        "deployment": False,
    }
    receipt_path = out / "validation-receipt.json"
    with receipt_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(canonical({"validation_receipt": str(receipt_path), "sha256": sha(receipt_path)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--verify-existing", type=Path, help="Revalidate the original frozen report and data without regenerating.")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(out)
    require_sha(BASE_MANIFEST, BASE_SHA)
    manifest = read_json(BASE_MANIFEST)
    encode = load_encoding()
    fixture_data = [MCP_ROOT / source for source in FIXTURE_SOURCES]
    before = {
        str(path.resolve()): sha(path)
        for path in [
            BASE_MANIFEST,
            REFERENCE / "vocabulary.json",
            REFERENCE / "persona.json",
            PRICE_MANIFEST,
            PRICE_DATA,
            PRICE_RUNNER,
            FROZEN / "scripts/train_comprehensive_course.py",
            FROZEN / "scripts/context8k_runtime.py",
            FROZEN / "scripts/course_repair_contract.py",
            *fixture_data,
            *(path.with_name("manifest.json") for path in fixture_data),
            *(MCP_ROOT / "source" / (module + ".py") for module in sorted(set(FIXTURE_SOURCES.values()))),
            *(Path(__file__).with_name(name + ".py") for name in (
                "course_quality_rules", "course_repair_contract", "course_row_contract", "eval_planning_tools",
            )),
            Path(__file__),
        ]
    }
    sys.path.append(str(MCP_ROOT / "source"))
    try:
        fixtures = load_fixtures()
    finally:
        sys.path.pop()
    inputs = {}
    for key in POOLS:
        parent = manifest["pools"][key]
        prior = manifest["prior_exposures"][key]
        scale = parent["objective_scales"]
        parent_path = local_path(parent["path"])
        prior_path = local_path(prior["path"], closing_prior=True)
        for path, item in ((parent_path, parent), (prior_path, prior), (local_path(scale["path"]), scale)):
            require_sha(path, item["sha256"])
            before[str(path.resolve())] = item["sha256"]
        inputs[key] = (parent, prior, manifest["exposure_policies"][key], parent_path, prior_path)

    if args.verify_existing:
        verify_existing(out, args.verify_existing.resolve(), inputs, encode, fixtures, before)
        return
    out.mkdir(parents=True, exist_ok=False)
    pools = {}
    code_sha = before[str(Path(__file__).resolve())]
    for key, arguments in inputs.items():
        pools[key] = summarize_pool(key, *arguments, out / (key + ".jsonl"), encode, fixtures, code_sha)
        pools[key]["source_weight"] = manifest["component_weights"][key]
    for path, expected in before.items():
        require_sha(path, expected)
    report = {
        "schema": "elementary-core-tool-protocol-variants-v1",
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "base_manifest": {"path": str(BASE_MANIFEST.resolve()), "sha256": BASE_SHA},
        "variants": VARIANTS,
        "assignment": "SHA256 canonical [one-based parent line, ID], ranked in ancestry-eligible and excluded groups separately and assigned cyclically.",
        "price_failure_oracle": {
            "fixture": str(PRICE_DATA.resolve()),
            "fixture_sha256": before[str(PRICE_DATA.resolve())],
            "executor": str(PRICE_RUNNER.resolve()),
            "executor_sha256": PRICE_RUNNER_SHA,
            "request_binding": "Exact frozen request plus original registry suffix for the long-context view.",
        },
        "pools": pools,
        "row_additions": 0,
        "scene_additions": 0,
        "fact_additions": 0,
        "additional_exposure_from_transform": 0,
        "tool_registry_and_trajectories_unchanged": True,
        "prior_and_scales_inherited_by_row_index": True,
        "frozen_inputs_before_and_after": before,
        "scope": "Three replacement training pools mechanically verified. Capability and full curriculum admission remain separate.",
        "training_ready": False,
        "student_updates": 0,
        "deployment": False,
    }
    with (out / "implementation-report.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(canonical({"report": str(out / "implementation-report.json"), "pools": {
        key: {"rows": value["rows"], "eligible": value["prior"]["eligible_rows"]} for key, value in pools.items()
    }}))


if __name__ == "__main__":
    main()
