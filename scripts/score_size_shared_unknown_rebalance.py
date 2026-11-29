"""Offline scoring for the shared-unknown sampler-rebalance view and native Go reports."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re

import score_original_regression as proof


MANIFEST_SHA256 = "eda3ac03f4fdea08fabb0dd3477494ae8703839f556dc729ddb87269a51296a3"
PROTOCOL_SHA256 = "253f90f63fc68e241d75656f79e2742aeeb428b87bb1fed205c983b469e50a21"
NAMES = "甲乙丙丁戊己庚辛"
CLASSES = ("是", "否", "无法确定")
CONFIG = dict(vocab_size=649, context=4096, dim=64, heads=4, layers=3, fused=True)
DECODE = "argmax; BOS excluded; EOS/newline stop; random model seed42"
MICRO = "size/micro-train.proof.jsonl"
FULL = "size/train.proof.jsonl"
VIEWS = {
    MICRO: ("train", False, 96, 32),
    FULL: ("train", False, 1600, 40),
    "size/dev.proof.jsonl": ("dev", False, 24, 8),
    "size/dev-shared.proof.jsonl": ("dev", True, 192, 8),
}
INTERMEDIATE = re.compile(rf"推导：事实([{NAMES}]{{2}})，问([{NAMES}]{{2}})，比([是否]{{4}})；答案：([^\r\n]*)")
FINAL = re.compile(r"(?:是|否|无法确定)。")
MARKERS = ("推导：", "，问", "，比", "；答案：", "答案：")
FACT = re.compile(rf"([{NAMES}])球比([{NAMES}])球大。")
OBJECT = re.compile(rf"([{NAMES}])球")
MATCH_LABELS = dict.fromkeys(("1000", "0100", "0010", "0001", "0000"), "无法确定")
MATCH_LABELS.update({"1100": "是", "0011": "否"})
LIMIT_ERROR = "output limit reached without stop token"
RUNTIME_ERROR = "non-finite decoding logit"
PROOF_ERRORS = {"", "invalid output fields", "empty reasoning", "invalid answer field"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def decode(raw, encoding="utf-8-sig"):
    return json.loads(raw.decode(encoding), object_pairs_hook=unique_keys, parse_constant=invalid_constant)


def match_bits(fact, query):
    greater, lesser = fact
    subject, obj = query
    return "".join("是" if x else "否" for x in
                   (subject == greater, obj == lesser, subject == lesser, obj == greater))


def pattern(matches):
    return matches.translate(str.maketrans("是否", "10"))


@dataclass(frozen=True)
class Fields:
    fact: str
    query: str
    matches: str
    answer: str
    cohort: str
    orientation: str


def source_fields(row):
    facts = row["facts"]
    fact = FACT.fullmatch(facts[0]) if len(facts) == 1 else None
    query = [OBJECT.fullmatch(row[key]) for key in ("query_subject", "query_object")]
    if not fact or not all(query) or row["question_negated"] is not False or row.get("rules", []):
        raise ValueError("expected one canonical positive size fact and query")
    fact_names = "".join(fact.groups())
    query_names = "".join(obj[1] for obj in query)
    if len(set(fact_names)) != 2 or len(set(query_names)) != 2:
        raise ValueError("source has a self-comparison")
    if json.loads(row["fact_scene"]) != ["size", [[n + "球" for n in fact_names]]]:
        raise ValueError("source fact differs from its world")
    question = "请根据已知信息回答。" + facts[0] + row["query_subject"] + "比" + row["query_object"] + "大吗？"
    if row["question"] != question:
        raise ValueError("source question differs from its fact or query")
    matches = match_bits(fact_names, query_names)
    vector = pattern(matches)
    answer = MATCH_LABELS[vector]
    cohort = ("disjoint", "shared-endpoint", "same-pair")[len(set(fact_names) & set(query_names))]
    if row["answer"] != answer or row.get("contrast_kind", cohort) != cohort:
        raise ValueError("source answer or contrast disagrees with fact/query")
    components = row["proof_components"]
    if (components != dict(fact=list(fact_names), query=list(query_names), matches=[x == "是" for x in matches])
            or any(type(value) is not bool for value in components["matches"])):
        raise ValueError("source proof components disagree with independent fact/query check")
    expected_record = f"推导：事实{fact_names}，问{query_names}，比{matches}；答案：{answer}。"
    if row["messages"] != [dict(role="user", content=question), dict(role="assistant", content=expected_record)]:
        raise ValueError("source proof message disagrees with independent fact/query check")
    return Fields(fact_names, query_names, matches, answer, cohort, vector)


def assess(expected, text, stop, boundary_trimmed_runes=0):
    parsed = proof.answer(text, "proof", stop)
    match = INTERMEDIATE.fullmatch(text) if stop == "stop" and all(text.count(marker) == 1 for marker in MARKERS) else None
    result = dict(final_prediction=parsed, final_correct=parsed == expected.answer, exact_format=False,
                  slots_correct=[False] * 4, bits_correct=[False] * 4,
                  copy_to_bits_consistent=False, bits_to_final_consistent=False)
    if match:
        fact, query, matches, tail = match.groups()
        result["exact_format"] = not boundary_trimmed_runes and bool(FINAL.fullmatch(tail))
        result["slots_correct"] = [a == b for a, b in zip(fact + query, expected.fact + expected.query)]
        result["bits_correct"] = [a == b for a, b in zip(matches, expected.matches)]
        result["copy_to_bits_consistent"] = len(set(fact)) == len(set(query)) == 2 and match_bits(fact, query) == matches
        result["bits_to_final_consistent"] = MATCH_LABELS.get(pattern(matches)) == parsed
    result["match_vector_correct"] = all(result["bits_correct"])
    result["all_source_fields"] = all(result["slots_correct"]) and result["match_vector_correct"]
    result["all_fields_and_answer"] = result["exact_format"] and result["all_source_fields"] and result["final_correct"]
    return result


def view(path, root):
    try:
        rel = path.resolve().relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("input is outside the frozen proof package") from exc
    if rel not in VIEWS:
        raise ValueError("only declared size proof train/micro-train/dev/dev-shared are allowed")
    return rel


def load_rows(raw, entry, rel, manifest):
    fold, aux, count, worlds = VIEWS[rel]
    if (entry["task"], entry["format"], entry["split"], entry["auxiliary"],
            entry["rows"], entry["distinct_worlds"]) != ("size", "proof", fold, aux, count, worlds):
        raise ValueError(f"unexpected proof view metadata for {rel}")
    if entry["micro_gate_eligible"] is not (rel == MICRO) or entry["sha256"] != sha(raw):
        raise ValueError(f"unbound proof data for {rel}")
    rows = [decode(line) for line in raw.splitlines() if line.strip()]
    if len(rows) != count or len({r["id"] for r in rows}) != count or len({r["question"] for r in rows}) != count:
        raise ValueError("incomplete or duplicate source")
    fields = {}
    origin = entry["source_file"]
    for row in rows:
        if (row["task"] != "size" or row["split"] != fold or row["answer_format"] != "proof" or
                row["curriculum_step"] != 1 or row["constraint_count"] != 1 or
                row["source_version"] != manifest["source_version"] or
                not all(row[name] for name in ("id", "group", "counterfactual_group", "parent_id"))):
            raise ValueError("unexpected proof task, fold, version or group metadata")
        parent = row["derived_from"]
        if (parent["file"] != origin or parent["id"] != row["id"] or parent["sha256"] != manifest["source_files"][origin]
                or not parent["source_version"]):
            raise ValueError("source lineage mismatch")
        fields[row["id"]] = source_fields(row)
    for source_key, entry_key in (("answer", "class_counts"), ("category", "category_counts"),
                                  ("group", "connected_group_counts"), ("counterfactual_group", "counterfactual_group_counts")):
        if Counter(row[source_key] for row in rows) != entry[entry_key]:
            raise ValueError(f"source distribution mismatch for {source_key}")
    for keys, manifest_key in (
        (("counterfactual_group", "query_subject", "query_object", "question_negated"), "query_counts"),
        (("counterfactual_group", "semantic_scene"), "world_counts"),
    ):
        counts = Counter(json.dumps([row[k] for k in keys], ensure_ascii=False, separators=(",", ":")) for row in rows)
        if counts != entry[manifest_key]:
            raise ValueError(f"source geometry mismatch for {manifest_key}")
    if (len({row["fact_scene"] for row in rows}) != worlds or
            Counter(f.orientation for f in fields.values()) != entry["match_pattern_counts"]):
        raise ValueError("source world or match-pattern geometry mismatch")
    return rows, fields


def validate_config(config):
    if (not isinstance(config, dict) or set(config) - set(CONFIG) - {"gelu", "alibi"} or
            any(type(config.get(key)) is not type(want) or config[key] != want for key, want in CONFIG.items()) or
            config.get("gelu", False) is not False or config.get("alibi", False) is not False):
        raise ValueError("requires exact fused 649/64/3L/4H/4K ReLU architecture")


def model_vocabulary(model, vocab_sha):
    if (set(model) - {"version", "config", "vocabulary", "weights", "byte_fallback"}
            or type(model.get("version")) is not int or model["version"] != 1
            or model.get("byte_fallback", False) is not False):
        raise ValueError("requires an ordinary v1 checkpoint without byte fallback")
    validate_config(model["config"])
    vocab = model["vocabulary"]
    if not isinstance(vocab, str) or len(vocab) != 647 or len(set(vocab)) != 647 or sha(vocab.encode("utf-8")) != vocab_sha:
        raise ValueError("ordered checkpoint vocabulary differs")
    weights = model["weights"]
    if not isinstance(weights, list) or len(weights) != 493568:
        raise ValueError("checkpoint parameter count mismatch")
    try:
        if any(type(w) not in (int, float) or not math.isfinite(w) for w in weights):
            raise ValueError("invalid checkpoint weight")
    except OverflowError as exc:
        raise ValueError("non-finite checkpoint weight") from exc
    return set(vocab)


def validate_hashes(report, cases, training, persona, model, actual):
    inputs = report["sha256"]
    if report["model"] not in inputs or report["cases"] not in inputs or Path(report["cases"]).resolve() != cases:
        raise ValueError("Go path/hash occurrence mismatch")
    paths = (cases, training, persona, model)
    if len(set(paths)) != 4 - int(cases == training):
        raise ValueError("aliased input roles")
    observed = {Path(name).resolve(): digest for name, digest in inputs.items()}
    if len(observed) != len(inputs) or observed != dict(zip(paths, actual)):
        raise ValueError("Go input digest key set or contents differ")


def native_case(row):
    result = {key: row[key] for key in ("id", "task", "difficulty", "question", "answer", "group", "template")}
    optional = ("source", "source_version", "license", "scene_group", "facts", "rules", "support",
                "template_family", "split", "parent_id", "variant", "fact_scene")
    result.update((key, row[key]) for key in optional if row.get(key))
    for key in ("proof_depth", "distractor_count", "input_changed"):
        if row.get(key) is not None:
            result[key] = row[key]
    return result


def native_stop(stop, count, text, error):
    # The pinned vocabulary's only whitespace runes are space and newline;
    # replyStatus has already removed either at the string boundaries.
    if type(count) is not int or not len(text) <= count <= 64 or text != text.strip():
        raise ValueError("native stop, token count or TrimSpace output differs")
    if stop == "stop" and count < 64 and error in PROOF_ERRORS:
        return "stop", count - len(text)
    if stop == "limit" and count == 64 and error == LIMIT_ERROR:
        return "limit", 0
    # A greedy decoder can fail before reaching budget. replyRawStatus
    # discards partial decoded text in that case, but retains the token count.
    if stop == "limit" and count < 64 and error == RUNTIME_ERROR and text == "":
        return "runtime_error", 0
    raise ValueError("native stop, budget token count, and error are inconsistent")


def prediction_details(rows, fields, report, vocab):
    if report["answer_format"] != "proof" or report["random_baseline"] is not False or report["decode"] != DECODE:
        raise ValueError("requires native greedy proof protocol")
    results = proof.validate(rows, report, "proof")
    scopes = defaultdict(lambda: dict(correct=0, total=0, format=0, unknown_chars=0))
    native_groups = defaultdict(list)
    confusion = defaultdict(Counter)
    details = []
    for row in rows:
        r = results[row["id"]]
        if r["case"] != native_case(row) or type(r["case"]["template"]) is not int or type(r["correct"]) is not bool:
            raise ValueError("native case metadata or boolean type differs")
        if not isinstance(r["generated"], str) or not isinstance(r["predicted"], str) or not isinstance(r.get("error", ""), str):
            raise ValueError("invalid native result field type")
        count, text, error = r["generated_tokens"], r["generated"], r.get("error", "")
        stop, trimmed = native_stop(r["stop_reason"], count, text, error)
        if not set(r["generated"]) <= vocab:
            raise ValueError("generated text cannot come from the ordered vocabulary")
        unknown = sum(c not in vocab for c in row["question"])
        if type(r["unknown_chars"]) is not int or r["unknown_chars"] != unknown or r.get("fallback_runes", 0) != 0:
            raise ValueError("native unknown/fallback counts differ")
        d = assess(fields[row["id"]], text, stop, trimmed)
        parsed = d["final_prediction"]
        if bool(r.get("error", "")) == bool(parsed):
            raise ValueError("native proof parser error status differs")
        confusion[row["answer"]][parsed or "<invalid>"] += 1
        native_groups[row["group"]].append(d["final_correct"])
        key = "size/" + row["difficulty"]
        scopes[key]["correct"] += d["final_correct"]
        scopes[key]["total"] += 1
        scopes[key]["format"] += bool(parsed)
        scopes[key]["unknown_chars"] += unknown
        details.append(dict(id=row["id"], stop=stop, native_stop_reason=r["stop_reason"], native_error=error,
                            tokens=count, generated=text, boundary_trimmed_runes=trimmed, **d))
    scene = dict(correct_groups=sum(all(v) for v in native_groups.values()), total_groups=len(native_groups), partial_groups=0)
    if (report["scores"] != scopes or report["confusion"] != confusion or
            report["scene_consistency"] != {"size": scene} or report.get("partial_scenes")):
        raise ValueError("native aggregate or group scores differ")
    return details


def measures(details):
    n = len(details)
    result = {key: [sum(bool(d[field]) for d in details), n] for key, field in (
        ("accuracy", "final_correct"), ("exact_format", "exact_format"),
        ("match_vector", "match_vector_correct"), ("all_source_fields", "all_source_fields"),
        ("all_fields_and_answer", "all_fields_and_answer"),
        ("copy_to_bits_consistency", "copy_to_bits_consistent"), ("bits_to_final_consistency", "bits_to_final_consistent"),
    )}
    result["copy_slots"] = {key: [sum(d["slots_correct"][i] for d in details), n] for i, key in
                            enumerate(("fact_greater", "fact_lesser", "query_subject", "query_object"))}
    result["match_bits"] = {key: [sum(d["bits_correct"][i] for d in details), n] for i, key in
                            enumerate(("q_subject_eq_fact_greater", "q_object_eq_fact_lesser",
                                       "q_subject_eq_fact_lesser", "q_object_eq_fact_greater"))}
    return result


def group_rate(groups, results):
    return {label: [sum(all(results[r["id"]][key] for r in group) for group in groups), len(groups)] for label, key in
            (("accuracy", "final_correct"), ("all_fields_and_answer", "all_fields_and_answer"))}


def summarize(rows, fields, details, rel):
    results = {d["id"]: d for d in details}
    slices = {key: defaultdict(list) for key in ("by_class", "by_semantic", "by_unknown_orientation")}
    groups = {key: defaultdict(list) for key in ("parent_id", "counterfactual_group", "group", "fact_scene")}
    known_by_world, known_by_query = defaultdict(list), defaultdict(list)
    confusion = defaultdict(Counter)
    for row in rows:
        identity = row["id"]
        expected, scored = fields[identity], results[identity]
        pred = scored["final_prediction"]
        confusion[expected.answer][pred if pred in CLASSES else ("<invalid-class>" if pred else "<invalid-field>")] += 1
        slices["by_class"][expected.answer].append(scored)
        slices["by_semantic"][expected.cohort].append(scored)
        if expected.answer == "无法确定":
            slices["by_unknown_orientation"][expected.orientation].append(scored)
        else:
            known_by_world[row["fact_scene"]].append(row)
            known_by_query[expected.query].append(row)
        for key, family in groups.items():
            family[row[key]].append(row)
    expected_pairs = {MICRO: 32, FULL: 40, "size/dev.proof.jsonl": 8, "size/dev-shared.proof.jsonl": 0}[rel]
    for pairs in (known_by_world, known_by_query):
        if len(pairs) != expected_pairs or any(len(v) != 2 or {r["answer"] for r in v} != {"是", "否"} for v in pairs.values()):
            raise ValueError("known forward/reverse pair geometry differs")
    result = measures(details)
    result.update({key: {name: measures(v) for name, v in bucket.items()} for key, bucket in slices.items()})
    result.update(
        stop_counts=dict(Counter(d["stop"] for d in details)),
        boundary_trimmed_cases=sum(d["boundary_trimmed_runes"] > 0 for d in details),
        boundary_trimmed_runes=sum(d["boundary_trimmed_runes"] for d in details),
        valid_final_fields=sum(bool(d["final_prediction"]) for d in details),
        valid_final_classes=sum(d["final_prediction"] in CLASSES for d in details),
        invalid_final_fields=sum(not d["final_prediction"] for d in details),
        invalid_final_classes=sum(d["final_prediction"] not in CLASSES for d in details),
        predicted_class_counts={c: sum(d["final_prediction"] == c for d in details) for c in CLASSES},
        confusion=confusion,
        groups={key: group_rate(list(family.values()), results) for key, family in groups.items()},
        known_forward_reverse_pairs=group_rate(list(known_by_world.values()), results),
        known_same_query_reversed_fact=group_rate(list(known_by_query.values()), results),
    )
    if rel == MICRO:
        world_groups = list(groups["fact_scene"].values())
        if len(world_groups) != 32 or any(len(v) != 3 or {r["answer"] for r in v} != set(CLASSES) for v in world_groups):
            raise ValueError("micro worlds must be 32 complete yes/no/unknown triplets")
        simulated = {"是": "1100", "否": "0011", "无法确定": "0000"}
        vector = sum(simulated[f.answer] == f.orientation for f in fields.values())
        bits = sum(a == b for f in fields.values() for a, b in zip(simulated[f.answer], f.orientation))
        if (vector, bits) != (72, 360):
            raise ValueError("micro structural counterexample geometry differs")
        result["micro_world_triplets"] = group_rate(world_groups, results)
        result["gold_conditioned_counterexample"] = dict(
            match_vectors=[vector, len(rows)], match_bits=[bits, 4 * len(rows)],
            meaning="Offline illustration supplied with gold class. This is not a model algorithm or model score.",
        )
        result["micro_fit_criterion"] = dict(required_all_fields_and_answer=[96, 96],
                                            met=result["all_fields_and_answer"] == [96, 96],
                                            update_step_verified=False)
    return result


def run(manifest_path, cases, training, report_path, out):
    if out.exists() or out.is_symlink():
        raise ValueError("preserve existing score artifact")
    if sha(Path(proof.__file__).read_bytes()) != PROTOCOL_SHA256:
        raise ValueError("frozen proof parser changed")
    manifest_raw = manifest_path.read_bytes()
    if sha(manifest_raw) != MANIFEST_SHA256:
        raise ValueError("requires independently frozen size-pair-fields manifest")
    manifest = decode(manifest_raw)
    root = manifest_path.parent.resolve()
    rel, train_rel = view(cases, root), view(training, root)
    if train_rel not in (FULL, MICRO) or (rel == MICRO and train_rel != MICRO):
        raise ValueError("requires declared proof training reference; micro fit uses the micro reference")
    entry = manifest["files"][rel]
    case_raw = cases.read_bytes()
    training_raw = case_raw if train_rel == rel else training.read_bytes()
    rows, fields = load_rows(case_raw, entry, rel, manifest)
    if train_rel != rel:
        load_rows(training_raw, manifest["files"][train_rel], train_rel, manifest)
    persona = (root / "persona.json").resolve()
    persona_sha = sha(persona.read_bytes())
    if persona_sha != manifest["files"]["persona.json"]["sha256"]:
        raise ValueError("frozen persona bytes differ")
    report_raw = report_path.read_bytes()
    report = decode(report_raw)
    model_path = Path(report["model"]).resolve()
    model_raw = model_path.read_bytes()
    model_sha = sha(model_raw)
    hashes = sha(case_raw), sha(training_raw), persona_sha, model_sha
    validate_hashes(report, cases.resolve(), training.resolve(), persona, model_path, hashes)
    validate_config(report["config"])
    vocab = model_vocabulary(decode(model_raw, "utf-8"), manifest["files"]["vocabulary.txt"]["sha256"])
    details = prediction_details(rows, fields, report, vocab)
    result = summarize(rows, fields, details, rel)
    result.update(task="size", split=entry["split"], auxiliary=entry["auxiliary"], cases_view=rel, training_view=train_rel,
                  expected_rows=entry["rows"], micro_gate_eligible=rel == MICRO and train_rel == MICRO,
                  model=str(model_path), model_sha256=model_sha,
                  cases=str(cases.resolve()), cases_sha256=hashes[0],
                  training=str(training.resolve()), training_sha256=hashes[1],
                  persona=str(persona), manifest=str(manifest_path.resolve()), predictions=str(report_path.resolve()),
                  persona_sha256=persona_sha, manifest_sha256=MANIFEST_SHA256, predictions_sha256=sha(report_raw),
                  script_sha256=sha(Path(__file__).read_bytes()), proof_parser_sha256=PROTOCOL_SHA256,
                  scope="Public internal single-fact proof diagnostics. The micro fit criterion does not verify training update provenance.",
                  scoring_note="Final accuracy follows the native Go proof parser on its boundary-trimmed text. "
                               "Intermediate counts use the displayed unshifted fields independently of the final class. "
                               "Exact format and the full chain also require no hidden boundary trim. "
                               "Budget limits and recognized early runtime errors are wrong on every field.",
                  case_details=details)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with out.open("x", encoding="utf-8", newline="\n") as destination:
        destination.write(payload)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "cases", "training", "report", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.manifest, args.cases, args.training, args.report, args.out)
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps({key: result[key] for key in ("accuracy", "exact_format", "all_fields_and_answer", "micro_gate_eligible")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
