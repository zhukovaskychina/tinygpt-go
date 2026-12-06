"""Run the frozen comprehensive core optimization and preserve review evidence."""

import datetime
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from importlib.machinery import PathFinder
from itertools import zip_longest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LEARNING_UNIT = ROOT.parent / "elementary-learning-unit-repair-20261205-v1"
COMPARATOR = ROOT.parent / "elementary-exposure-policy-20261205-v2"
PARENT = ROOT.parent / "elementary-unified-repair-20261204-v1"
OLD = ROOT.parent / "elementary-training-prep-20261204-v1"
BASE = ROOT.parent / "elementary-context8k-20261204-v1"
PREVIOUS = ROOT.parent / "elementary-batch128-onepass-20261204-v1"
DIAG = ROOT.parent / "elementary-root-cause-20261204-v1"
PERSONA = OLD / "reference/persona.json"
PY = sys.executable

sys.path.insert(0, str(ROOT / "scripts"))
from core_optimization_plan import SOURCES, integrate_weights
from typed_exposure_schedule import make_plan, require_execution_amendment


ANCESTOR_SHA = "989c6c2b0a1657c8851de0b5dcf19687adb63ebe3f92275d39d4ff118da8fba4"
LEGACY_MANIFEST_SHA = "de5410f2ff55c67371b737641eaa963a954e8c705a4be3a76b392e33fc4c7a00"
LEGACY_FREEZE_SHA = "1ae6769696f65b9bf97be3f8dc38666ac46da101aca26d97a5753329d69c6981"
EXTERNAL_FREEZE_SHA = "a7001a01455d3827ac50f3077df2a1789fc9fb9992cc9735314f931e73f04e63"
COMMON_SHA = "9d5d0fb2acd913a33ab5bd759bfe9e18e0aae0b81c4c3608ef9edcd6595ced2d"
TECHNICAL_TOOL_POOLS = {"tools.new", "tools.long.new", "tools.numeric.supplement"}
TRAINING_SETTINGS = {
    "batch": 32,
    "lr": .0003,
    "microbatch": 32,
    "max_microbatch_attention": 268435456,
    "seed": 20261205,
    "answer_aux_weight": .5,
    "critical_aux_weight": .5,
    "stop_aux_weight": .25,
    "clip": 1.,
    "dtype": "fp32",
    "log_every": 250,
    "observer_every": 4096,
}
TASK_MARKERS = ("【对话】", "【作文】", "【解题】", "【推理】", "【工具】", "【推导】")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, record):
    with path.open("x", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def freeze_file(frozen, path, expected=None):
    path = Path(path)
    actual = sha(path)
    if expected is not None and actual != expected:
        raise ValueError(f"SHA256 mismatch: {path}")
    if str(path) in frozen and actual != frozen[str(path)]:
        raise ValueError(f"SHA256 changed during input freeze: {path}")
    frozen[str(path)] = actual
    return actual


def verify_frozen(frozen):
    for path, digest in frozen.items():
        require(sha(path) == digest, f"frozen SHA256 changed: {path}")


def require_idle_gpu():
    active = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if active:
        raise RuntimeError(f"GPU occupied; no existing process was signaled: {active}")


def derive_plan(manifest, legacy, prior, tool_rewrites=None):
    current = manifest["pools"]
    old = legacy["pools"]
    require(len(old) == 25 and set(current) == set(old) | set(SOURCES),
            "expected 25 historical and eight admitted course pools")
    for key in ("required_init", "evaluation_names", "exposure_contract_amendment",
                "replay_ratio", "excluded_categories", "student_budget"):
        require(manifest[key] == legacy[key], f"historical manifest field changed: {key}")
    require(manifest["required_init"]["sha256"] == ANCESTOR_SHA, "wrong ancestor")
    tool_rewrites = tool_rewrites or {}
    for name, desc in old.items():
        actual = current[name]
        preserved = {"objective_scales"}
        if name in tool_rewrites:
            preserved.update(("path", "sha256"))
            require({field: actual[field] for field in ("path", "sha256")}
                    == tool_rewrites[name]["replacement"], f"wrong tool replacement: {name}")
            require({field: desc[field] for field in ("path", "sha256")}
                    == tool_rewrites[name]["parent"], f"wrong tool parent: {name}")
        require(
            {k: v for k, v in actual.items() if k not in preserved}
            == {k: v for k, v in desc.items() if k not in preserved},
            f"legacy source descriptor changed: {name}",
        )
        require(manifest["prior_exposures"][name] == legacy["prior_exposures"][name],
                f"legacy prior descriptor changed: {name}")
        require(manifest["exposure_policies"][name] == legacy["exposure_policies"][name],
                f"legacy exposure policy changed: {name}")
        old_scale = desc["objective_scales"]
        scale = actual["objective_scales"]
        require(
            {k: v for k, v in scale.items() if k != "path"}
            == {k: v for k, v in old_scale.items() if k != "path"},
            f"legacy scale changed: {name}",
        )
    for name, desc in SOURCES.items():
        require(current[name]["capability"] == desc["capability"] and
                current[name]["replay_class"] == "new", f"incorrect admission pool: {name}")
        kind = "context" if desc["capability"] == "user_state" else "rule"
        require(manifest["exposure_policies"][name] == dict(kind=kind, passes=1, ceiling=2),
                f"new-source exposure policy differs: {name}")
        require(not any(prior[name]), f"new source prior must be zero: {name}")
    for name, data in prior.items():
        require(hashlib.sha256(data).hexdigest() == manifest["prior_exposures"][name]["sha256"],
                f"prior SHA256 differs: {name}")
    weights = integrate_weights(old, legacy["component_weights"])
    require(manifest["component_weights"] == weights, "course source transfer differs")
    batch = manifest["core_optimization"]["batch"]
    require(batch == TRAINING_SETTINGS["batch"], "effective batch differs")
    plan = make_plan({k: v["rows"] for k, v in current.items()}, weights,
                     manifest["exposure_policies"], prior, batch)
    require_execution_amendment(plan, manifest["exposure_contract_amendment"])
    return plan


def validate_source_admission(frozen, path, expected, sources):
    freeze_file(frozen, path, expected)
    admission = load(path)
    require(admission.get("ready") is True and
            admission.get("source_scope") == "elementary-core-reviewed-sources-v1",
            "reviewed source admission required")
    require(set(sources) == {"math", "context"}, "both admitted source families are required")
    # The admission file refers to the machine that ran the review. Use its paths
    # as provenance keys and verify bytes only at the packaged paths.
    original = {name.replace("\\", "/"): value for name, value in admission["files"].items()}
    manifests = {}
    for name, desc in sources.items():
        original_path = desc["path"].replace("\\", "/")
        original_directory = admission["source_directories"][name].replace("\\", "/")
        original_manifest = original_path.rsplit("/", 1)[0] + "/manifest.json"
        require(original_path == original_directory + "/train.jsonl" and
                original.get(original_path) == desc["sha256"] and original_manifest in original,
                f"source admission does not bind reviewed {name} train and manifest")
        mirror = ROOT / "reference/reviewed-sources" / name
        manifest_path = mirror / "manifest.json"
        require(frozen.get(str(manifest_path)) == original[original_manifest],
                f"runtime admission does not bind the reviewed {name} manifest")
        approved = load(manifest_path)
        expected_schema = ("elementary-core-coverage-math-v3" if name == "math"
                           else "elementary-core-context-v2")
        require(approved.get("version", approved.get("schema")) == expected_schema and
                approved["files"]["train.jsonl"]["sha256"] == desc["sha256"],
                f"reviewed {name} version or train SHA differs")
        train_path = mirror / "train.jsonl"
        require(frozen.get(str(train_path)) == desc["sha256"],
                f"runtime admission does not bind the reviewed {name} training rows")
        freeze_file(frozen, train_path, desc["sha256"])
        for code, code_sha in approved["source_code_sha256"].items():
            file = mirror / "source-snapshot" / Path(code).name
            require(frozen.get(str(file)) == code_sha, f"unbound reviewed source code: {file}")
        manifests[name] = approved
    return admission, manifests


def reviewed_row_digests(path):
    from course_row_contract import digest

    result = []
    with path.open(encoding="utf8") as stream:
        for number, line in enumerate(stream, 1):
            row = json.loads(line)
            require(row["training_ready"] is False,
                    f"expected unadmitted original row at {path}:{number}")
            result.append(digest(row))
    return result


def verify_reviewed_row(row, reviewed_sha):
    from course_row_contract import digest

    origin = row["package_source"]
    require(row["training_ready"] is True and origin["original_row_sha256"] == reviewed_sha,
            f"admitted row readiness or original SHA256 differs: {row['id']}")
    restored = {key: value for key, value in row.items()
                if key not in ("package_source", "readiness_scope")}
    restored["training_ready"] = False
    require(digest(restored) == reviewed_sha, f"packaged content differs from the reviewed row: {row['id']}")


def verify_tool_pair(parent, child, parent_identity, line, variants):
    from course_row_contract import adapt_wire, digest

    old_wire, new_wire = parent["wire_messages"], child["wire_messages"]
    unchanged = {"wire_messages", "messages", "augmentation_source"}
    require({k: v for k, v in parent.items() if k not in unchanged}
            == {k: v for k, v in child.items() if k not in unchanged},
            f"tool rewrite changed row identity or metadata on line {line}")
    require(old_wire[1:] == new_wire[1:] and
            {k: v for k, v in old_wire[0].items() if k != "content"}
            == {k: v for k, v in new_wire[0].items() if k != "content"},
            f"tool rewrite changed the wire outside system content on line {line}")
    old_registry = json.loads(old_wire[0]["content"])
    new_registry = json.loads(new_wire[0]["content"])
    before = old_registry["protocol"].pop("final")
    after = new_registry["protocol"].pop("final")
    require(old_registry == new_registry and before == variants["canonical"]
            and after in variants.values(),
            f"tool rewrite changed a registry field outside protocol.final on line {line}")
    require(adapt_wire(old_wire)[0] == parent["messages"] and
            adapt_wire(new_wire)[0] == child["messages"], f"tool rewrite adapter differs on line {line}")
    proof = child["augmentation_source"]
    require(proof["parent_canonical_row_sha256"] == digest(parent) and proof["parent_line"] == line and
            proof["parent_path"] == parent_identity["path"] and
            proof["parent_sha256"] == parent_identity["sha256"] and
            variants.get(proof["variant"]) == after and
            proof["final_before"] == before and proof["final_after"] == after,
            f"tool rewrite lacks exact parent inheritance on line {line}")


def validate_tool_rewrites(frozen, contract):
    proof_path = Path(contract["path"])
    require(proof_path == ROOT / "reference/tool-protocol-rewrite.json" and
            frozen.get(str(proof_path)) == contract["sha256"],
            "runtime admission must freeze the tool rewrite proof")
    proof = load(proof_path)
    rewrites = contract["pools"]
    require(proof["pools"] == rewrites and set(rewrites) == TECHNICAL_TOOL_POOLS,
            "tool rewrite proof must bind exactly the three selected new-source pools")
    report_path = ROOT / "reference/reviewed-sources/tool-protocol/manifest.json"
    require(str(report_path) in frozen, "runtime admission omitted the tool protocol review report")
    report = load(report_path)
    require(report["schema"] == "elementary-core-tool-protocol-variants-v1" and
            report["base_manifest"]["sha256"] == LEGACY_MANIFEST_SHA and
            report["prior_and_scales_inherited_by_row_index"] is True and
            report["row_additions"] == 0 and report["additional_exposure_from_transform"] == 0,
            "tool protocol review has the wrong ancestor or inherited exposure")
    for name, item in rewrites.items():
        parent, replacement = item["parent"], item["replacement"]
        require(Path(replacement["path"]) == ROOT / "package/train" / f"{name}.jsonl",
                f"wrong replacement path: {name}")
        for descriptor in (parent, replacement):
            freeze_file(frozen, descriptor["path"], descriptor["sha256"])
        count = 0
        with Path(parent["path"]).open(encoding="utf8") as old_stream, \
                Path(replacement["path"]).open(encoding="utf8") as new_stream:
            for count, (old_line, new_line) in enumerate(zip_longest(old_stream, new_stream), 1):
                require(old_line is not None and new_line is not None,
                        f"tool rewrite changed row count: {name}")
                verify_tool_pair(json.loads(old_line), json.loads(new_line), parent,
                                 count, report["variants"])
        require(count == item["rows"], f"tool rewrite proof count differs: {name}")
    return rewrites


def validate_cpu_and_go(cpu_log, go_checks):
    text = cpu_log.read_text(encoding="utf8")
    count = re.search(r"^Ran ([0-9]+) tests in ", text, re.MULTILINE)
    required = ("test_actual_updates_and_all_ledgers_match_independent_weighted_adam",
                "test_batch32_real_updates_partial_tail_and_coefficient_ledgers")
    require(
        count and int(count[1]) >= 15 and text.rstrip().endswith("\nOK")
        and not re.search(r" \.\.\. skipped\b|^OK \(skipped=", text, re.MULTILINE)
        and all(re.search(rf"^{test}\b.* \.\.\. ok$", text, re.MULTILINE) for test in required),
        "expected 15 or more passing non-skipped CPU tests including both real Adam cases",
    )
    checks = [entry["value"] for entry in load(go_checks)["results"]
              if entry["status"] == "fulfilled"]
    require(len(checks) == 3 and
            {entry["command"] for entry in checks if entry["result"]["exit_code"] == 0}
            == {"build", "vet", "test"}, "required Go build, vet and tests must pass")


def freeze_runtime_admission(frozen, manifest_path, digest):
    admission_path = ROOT / "reference/runtime-admission.json"
    freeze_file(frozen, admission_path, digest)
    record = load(admission_path)
    require(record.get("schema") == "elementary-core-runtime-admission-v1" and
            record.get("ready") is True and record.get("deployment") is False and
            record.get("student_execution_authorized") is True and
            record.get("cumulative_cap_expansion") is False,
            "runtime admission must be explicit and experimental")
    required = [
        manifest_path, Path(__file__).resolve(), ROOT / "reference/source-admission.json",
        ROOT / "reports/cpu-final.log", ROOT / "reports/go-checks.json",
    ]
    for directory in ("scripts", "source", "tools"):
        required.extend((ROOT / directory).glob("*.py"))
    for entry, expected in record["files"].items():
        path = Path(entry)
        require(path.is_absolute(), f"runtime admission path must be remote absolute: {path}")
        freeze_file(frozen, path, expected)
    for path in required:
        require(str(path) in frozen, f"runtime admission omits: {path}")
    validate_cpu_and_go(ROOT / "reports/cpu-final.log", ROOT / "reports/go-checks.json")


def validate_case_file(frozen, case_path, manifest_path, case_sha=None, manifest_sha=None):
    require(manifest_path == case_path.with_name("manifest.json"),
            f"case evaluator requires the sibling manifest.json: {case_path}")
    freeze_file(frozen, manifest_path, manifest_sha)
    spec = load(manifest_path)
    require(isinstance(spec["limitations"], list) and spec["limitations"],
            f"case manifest is missing limitations: {manifest_path}")
    if case_sha is not None:
        require(case_sha == spec["cases_sha256"], f"case SHA256 declaration differs: {case_path}")
    freeze_file(frozen, case_path, spec["cases_sha256"])


def validate_additional_cases(frozen, specs):
    require(isinstance(specs, dict) and len(specs) >= 2,
            "matched algorithms and context acceptance panels are required")
    cases = {}
    ids = set()
    reserved = {"memory-rule", "natural", "repaired-formats", "poetry-all", "conditional",
                "tools-canonical", "planning-canonical", "long-eval", "post-eval"}
    for label, spec in specs.items():
        require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", label) and label not in reserved,
                f"invalid or reserved acceptance panel name: {label}")
        case_path, manifest_path = Path(spec["cases"]), Path(spec["manifest"])
        require(case_path.is_absolute() and case_path.is_relative_to(ROOT),
                f"new cases must be inside this experiment snapshot: {case_path}")
        validate_case_file(frozen, case_path, manifest_path, spec["cases_sha256"],
                           spec["manifest_sha256"])
        count = 0
        with case_path.open(encoding="utf8") as stream:
            for line in stream:
                case = json.loads(line)
                for key in ("id", "panel", "category", "source_id", "scope", "expected"):
                    require(isinstance(case[key], str) and case[key].strip(),
                            f"invalid {key} in {case_path}")
                require(case["id"] not in ids and case["oracle_kind"] == "reference" and
                        type(case["rolling"]) is bool and type(case["maximum"]) is int and
                        1 <= case["maximum"] <= 768, f"invalid reference case: {case['id']}")
                messages = case["messages"]
                require(len(messages) >= 2 and len(messages) % 2 == 0 and
                        messages[-1]["content"] == case["expected"],
                        f"invalid target/history boundary: {case['id']}")
                for index, message in enumerate(messages):
                    require(message["role"] == ("assistant" if index % 2 else "user") and
                            isinstance(message["content"], str) and message["content"].strip() and
                            "\n" not in message["content"] and "\r" not in message["content"] and
                            not any(marker in message["content"] for marker in TASK_MARKERS),
                            f"invalid model message: {case['id']}")
                ids.add(case["id"])
                count += 1
        require(count > 0, f"empty new acceptance panel: {label}")
        cases[label] = (case_path, spec["cases_sha256"], count)
    return cases


def collect_legacy_inputs(frozen):
    legacy_freeze = LEARNING_UNIT / "frozen-inputs.training.json"
    freeze_file(frozen, legacy_freeze, LEGACY_FREEZE_SHA)
    previous = load(legacy_freeze)["files"]
    external_freeze = COMPARATOR / "reports/external-evaluation-input-freeze.json"
    freeze_file(frozen, external_freeze, EXTERNAL_FREEZE_SHA)
    external = load(external_freeze)["files"]
    require(len(external) == 71, "legacy evaluation dependency count changed")
    for path, digest in external.items():
        freeze_file(frozen, path, digest)
    for path in (PERSONA, OLD / "evaluation/reasoning.opened-groups102.jsonl",
                 OLD / "evaluation/tools.closedloop.opened100.jsonl",
                 PARENT / "package/evaluation/tools.canonical.opened100.jsonl"):
        # Some historical implicit imports and controls were absent from the
        # earlier supplemental freeze. They still get an actual input hash here.
        freeze_file(frozen, path, previous.get(str(path), external.get(str(path))))
    for directory in (OLD / "evaluation/retention", BASE / "training-fit-cases"):
        for name in ("math", "reasoning", "chat", "essay", "cot", "tools"):
            path = directory / f"{name}.generalization.jsonl"
            freeze_file(frozen, path, previous.get(str(path), external.get(str(path))))
    for path in (BASE / "package/manifest.training.json", OLD / "baseline-final-v2/report.json"):
        freeze_file(frozen, path, previous.get(str(path), external.get(str(path))))
    fit_manifest = load(BASE / "package/manifest.training.json")
    for key in ("dialogue.new", "essay.new", "knowledge.new", "math.new", "poetry.new",
                "reading.new", "reasoning.new", "user_state.new", "tools.new", "reading.long.new",
                "user_state.long.new"):
        desc = fit_manifest["pools"][key]
        path = (BASE / "package" / desc["path"]).resolve()
        freeze_file(frozen, path, desc["sha256"])

    # Resolve documented Python paths in exactly the order of the old evaluator.
    search = [str(OLD / "reference/eval-tools"), str(BASE / "scripts"), str(PREVIOUS / "source")]
    for name in ("diagnostic_scoring_v2", "rolling_evaluation", "validate_rule_expansion",
                 "prompt_contract", "train_comprehensive_course", "eval_units_contract", "torch_gpt"):
        spec = PathFinder.find_spec(name, search)
        require(spec and spec.origin, f"historical evaluator import missing: {name}")
        freeze_file(frozen, spec.origin, external.get(spec.origin))

    cases = {
        "memory-rules": (PREVIOUS / "memory-rule-cases-v4", "memory-rule-candidate"),
        "natural": (PREVIOUS / "natural-reading-dialogue-cases-v1", "natural-candidate"),
        "new-names": (PARENT / "repaired-format-cases-v2", "repaired-formats-candidate"),
        "poetry-all": (COMPARATOR / "poetry-memory-all-v2", "poetry-all-candidate"),
    }
    for folder, _ in cases.values():
        path, spec = folder / "cases.jsonl", folder / "manifest.json"
        validate_case_file(frozen, path, spec, previous[str(path)], previous[str(spec)])
    planning = PARENT / "additional-evaluation/planning-closedloop-v1"
    spec = planning / "manifest.json"
    freeze_file(frozen, spec, previous.get(str(spec)))
    planning_files = load(spec)["files"]
    require({"cases.jsonl", "worlds.jsonl"} <= set(planning_files), "planning fixture incomplete")
    for relative, digest in planning_files.items():
        path = (planning / relative).resolve()
        require(path.is_relative_to(planning), "planning fixture path escapes the snapshot")
        require(previous.get(str(path), digest) == digest, f"legacy planning SHA differs: {path}")
        freeze_file(frozen, path, digest)
    return cases, planning


def collect_course_inputs(frozen, manifest):
    core = manifest["core_optimization"]
    require(core["schema"] == "elementary-core-optimization-v1" and core["deployment"] is False and
            core["standalone_math_training"] is False and core["ancestral_init_unchanged"] is True and
            core["existing_row_exposure_caps_unchanged"] is True,
            "core optimization must preserve the admitted joint curriculum")
    for name, expected in TRAINING_SETTINGS.items():
        require(core[name] == expected, f"frozen training setting differs: {name}")
    objective = manifest["learning_unit_objective"]
    require(manifest["gates_passed"] is True and manifest["formal_execution_authorized"] is True and
            manifest["deployment"] is False and objective["approved"] is True and
            objective["deployment"] is False and objective["extra_epochs_authorized"] is False,
            "explicit finite joint experiment approval required")
    require(manifest["experiment"] == ROOT.name, "manifest belongs to a different experiment")
    require(core["internal_transfers"] == SOURCES, "declared new source transfers differ")
    source_admission = Path(core["source_admission"])
    require(source_admission == ROOT / "reference/source-admission.json", "wrong source admission path")
    admission, source_manifests = validate_source_admission(
        frozen, source_admission, core["source_admission_sha256"], core["sources"]
    )
    rewrites = validate_tool_rewrites(frozen, core["tool_protocol_rewrite"])

    ancestor = ROOT.parent / LEARNING_UNIT.name / "package/manifest.training.json"
    freeze_file(frozen, ancestor, LEGACY_MANIFEST_SHA)
    legacy = load(ancestor)
    init = Path(manifest["required_init"]["path"])
    freeze_file(frozen, init, manifest["required_init"]["sha256"])
    require(objective["comparison_init"] == manifest["required_init"], "baseline init differs")
    require(set(manifest["pools"]) == set(manifest["prior_exposures"]),
            "pool and prior inventory differ")
    prior = {}
    for name, desc in manifest["pools"].items():
        freeze_file(frozen, desc["path"], desc["sha256"])
        scale = desc["objective_scales"]
        require(scale["rows"] == desc["rows"] and scale["dtype"] == "float64-le",
                f"scale descriptor differs: {name}")
        freeze_file(frozen, scale["path"], scale["sha256"])
        prior_spec = manifest["prior_exposures"][name]
        freeze_file(frozen, prior_spec["path"], prior_spec["sha256"])
        prior[name] = Path(prior_spec["path"]).read_bytes()
    reviewed = {name: reviewed_row_digests(ROOT / "reference/reviewed-sources" / name / "train.jsonl")
                for name in source_manifests}
    received_source_lines = {name: set() for name in source_manifests}
    for name, approved in source_manifests.items():
        require(len(reviewed[name]) == approved["files"]["train.jsonl"]["rows"],
                f"reviewed training row count differs: {name}")
    for name, spec in SOURCES.items():
        desc = manifest["pools"][name]
        kind = spec["source"]
        source = core["sources"][kind]
        digest = source["sha256"]
        require(manifest["source_registry"][digest]["replay_class"] == "new",
                f"new source replay provenance differs: {name}")
        with Path(desc["path"]).open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                origin = row["package_source"]
                source_line = origin["line"]
                require(type(source_line) is int and 1 <= source_line <= len(reviewed[kind]),
                        f"invalid admitted source line: {name}")
                selector = row["metadata"]
                require(origin["sha256"] == digest and origin["path"] == source["path"] and
                        row["capability"] == desc["capability"] and
                        (selector["view"] == spec["view"] if kind == "math"
                         else selector["offline_family"] == spec["family"]),
                        f"new package row does not bind admitted source: {name}")
                verify_reviewed_row(row, reviewed[kind][source_line - 1])
                require(source_line not in received_source_lines[kind],
                        f"admitted source row appears in multiple pools: {name}")
                received_source_lines[kind].add(source_line)
    for kind, approved in source_manifests.items():
        require(received_source_lines[kind] == set(range(1, approved["files"]["train.jsonl"]["rows"] + 1)),
                f"prepared pools do not cover every admitted {kind} row exactly once")
    plan = derive_plan(manifest, legacy, prior, rewrites)
    require(plan == manifest["plan"] and objective["new_student_visits"] == plan["total_visits"],
            "declared manifest schedule differs from recomputed finite plan")
    return core, init, prior, plan, admission


def validate_encoded_plan(encoded, manifest_path, manifest, plan, frozen, settings):
    require(encoded["deployment"] is False and
            encoded["init"] == manifest["required_init"] and
            encoded["manifest"]["sha256"] == frozen[str(manifest_path)] and
            encoded["persona"]["sha256"] == frozen[str(PERSONA)],
            "real encoder used a different manifest, persona or initialization")
    require(set(encoded["sources"]) == set(manifest["pools"]), "encoder skipped one or more pools")
    for key, desc in manifest["pools"].items():
        require(all(encoded["sources"][key][field] == desc[field] for field in ("sha256", "rows")),
                f"encoded source SHA256/count differs: {key}")
    for field in ("pools", "pool_weights", "row_coefficients", "eligible_indices",
                  "batch", "steps", "total_visits", "last_batch_rows"):
        require(encoded["plan"][field] == plan[field], f"encoder schedule differs: {field}")
    require(encoded["content_budget"]["gate_semantic_content_characters"]
            >= encoded["student_budget"]["minimum_semantic_content_characters"],
            "real encoder content budget gate failed")
    expected = train_arguments(settings, plan)
    require(all(encoded["configuration"][k] == v for k, v in expected.items()),
            "real trainer configuration differs from frozen recipe")


def train_arguments(settings, plan):
    return {
        "steps": plan["steps"],
        "batch": plan["batch"],
        "microbatch": settings["microbatch"],
        "max_microbatch_attention": settings["max_microbatch_attention"],
        "seed": settings["seed"],
        "lr": settings["lr"],
        "answer_aux_weight": settings["answer_aux_weight"],
        "critical_aux_weight": settings["critical_aux_weight"],
        "stop_aux_weight": settings["stop_aux_weight"],
        "log_every": settings["log_every"],
        "save_every": settings["observer_every"],
    }


def audit_exposure(training, plan, prior, meta):
    steps = plan["steps"]
    sizes = {str(plan["batch"]): steps - 1}
    tail = str(plan["last_batch_rows"])
    sizes[tail] = sizes.get(tail, 0) + 1
    sizes = {size: count for size, count in sizes.items() if count}
    require(meta["update_rows_distribution"] == sizes, "committed partial tail differs")
    statistics, weights = meta["pool_statistics"], plan["pool_weights"]
    require(set(statistics) == set(weights), "committed statistics pool inventory differs")
    mass = {}
    for name, desc in plan["pools"].items():
        own = (training / f"{name}.exposure.u8").read_bytes()
        cumulative = (training / f"{name}.cumulative-exposure.u8").read_bytes()
        expected = bytearray(desc["rows"])
        for index in plan["eligible_indices"][name]:
            expected[index] = desc["additional_passes"]
        require(own == expected and sum(own) == desc["visits"],
                f"actual committed visits differ: {name}")
        require(len(cumulative) == len(own) and len(prior[name]) == len(own) and
                cumulative == bytes(a + b for a, b in zip(prior[name], own)) and
                max(cumulative) <= desc["cumulative_ceiling"],
                f"actual cumulative exposure differs or exceeds limit: {name}")
        require(statistics[name]["rows"] == desc["visits"], f"pool statistic row count differs: {name}")
        mass[name] = statistics[name]["objective_coefficient_sum"] / steps
        require(math.isclose(mass[name], weights[name], rel_tol=0, abs_tol=1e-8),
                f"actual source coefficient mass differs: {name}")
    replay = meta["actual_replay_accounting"]
    require(math.isclose(math.fsum(mass.values()), 1., rel_tol=0, abs_tol=1e-8) and
            math.isclose(replay["total_objective_coefficient_mass"] / steps, 1.,
                         rel_tol=0, abs_tol=1e-8) and
            math.isclose(replay["weighted_old_replay_share"], .4, rel_tol=0, abs_tol=1e-8)
            and replay["total_visits"] == plan["total_visits"]
            and replay["unknown_objective_coefficient_mass"] == 0,
            "actual total, replay or provenance coefficient accounting differs")
    return dict(
        actual_visits=replay["total_visits"],
        source_coefficient_mass_per_update=mass,
        actual_weighted_old_replay_share=replay["weighted_old_replay_share"],
        source_mass_and_cumulative_caps_verified=True,
    )


def materialize_checkpoint(training, plan, prior, manifest, settings, frozen):
    done = load(training / "completed.json")
    meta = load(training / "run.meta.json")
    generic = training / done["checkpoint"]
    require(generic.parent == training, "invalid generic checkpoint path")
    require(meta["status"] == "finished" and meta["steps"] == plan["steps"] and
            meta["dtype"] == settings["dtype"] and meta["deployment"] is False and
            done["deployment"] is False and meta["finished_at"] and
            sha(generic) == done["sha256"], "expected a completed, experimental checkpoint")
    validate_encoded_plan(meta, ROOT / "package/manifest.training.json", manifest, plan, frozen,
                          settings)
    audit = audit_exposure(training, plan, prior, meta)
    order = training / "sample-order.u32pairs"
    require(order.stat().st_size == 8 * plan["total_visits"] and
            sha(order) == meta["sample_order_sha256"], "committed sample order identity differs")
    verify_frozen(frozen)
    stamp = datetime.datetime.fromisoformat(meta["finished_at"]).strftime("%Y-%m-%d-%H%M%S")
    model = training / f"mixed-{stamp}-core-algorithms-state-b32-finite.json"
    os.link(generic, model)
    write(model.with_suffix(".json.meta.json"), dict(
        load(generic.with_suffix(".json.meta.json")),
        description="Comprehensive elementary course with integrated algorithm and context "
                    "representations and finite batch-32 updates; joint review pending",
        batch=plan["batch"], lr=settings["lr"], init=manifest["required_init"],
        data=meta["manifest"], evals={"status": "pending"}, deployment=False,
    ))
    write(ROOT / "reports/completion-audit.json", dict(
        audit, checkpoint=str(model), checkpoint_sha256=done["sha256"],
        steps=plan["steps"], batch=plan["batch"], tail=plan["last_batch_rows"],
        sample_order_sha256=meta["sample_order_sha256"], started_at=meta["started_at"],
        finished_at=meta["finished_at"], deployment=False,
    ))
    return model, done["sha256"]


def memory_command(cases, model, output):
    return [PY, "-u", str(PREVIOUS / "source/evaluate_memory_rules_v2.py"),
            "--cases", str(cases), "--model", str(model), "--out", str(output)]


def run_additional(stage, panels, model, model_sha, role):
    evidence = {}
    for name, (cases, cases_sha, count) in panels.items():
        label = f"{name}-{role}"
        target = ROOT / label
        summary = target / "summary.json"
        stage(label, memory_command(cases, model, target), summary)
        report = load(summary)
        raw = target / "raw.jsonl"
        require(report["status"] == "finished" and report["model_sha256"] == model_sha and
                report["cases_sha256"] == cases_sha and report["raw_sha256"] == sha(raw)
                and sum(cell["rows"] for cell in report["cells"].values()) == count
                and report["semantic_release_gate"] is False and report["student_updates"] == 0
                and report["deployment"] is False,
                f"additional evaluation identity or completion differs: {label}")
        evidence[label] = dict(
            summary=str(summary), summary_sha256=sha(summary), cases_sha256=cases_sha,
            model_sha256=model_sha, raw_sha256=report["raw_sha256"],
            raw_turns_sha256=sha(target / "turns.raw.jsonl"), semantic_review="pending",
        )
    return evidence


def run_legacy(stage, cases, planning, model, model_sha):
    six = ROOT / "post-eval-v1"
    stage("six-capabilities", [PY, "-u", str(OLD / "scripts/evaluate_candidate.py"),
          "--model", str(model), "--out", str(six)], six / "review-required.json")
    conditional = ROOT / "conditional-candidate"
    stage("conditional-fit", [PY, "-u", str(DIAG / "conditional_probe.py"),
          "--course", str(BASE), "--old", str(OLD), "--model", str(model),
          "--out", str(conditional)], conditional / "summary.json")
    require(sum(group["rows"] for group in load(conditional / "summary.json")["groups"].values())
            == 1552, "historical conditional panel is incomplete")
    summaries = {"six-capabilities": six / "six/summary.json",
                 "conditional-fit": conditional / "summary.json"}
    for name, (folder, output) in cases.items():
        target = ROOT / output
        summary = target / "summary.json"
        stage(name, memory_command(folder / "cases.jsonl", model, target), summary)
        report = load(summary)
        require(report["status"] == "finished" and report["cases_sha256"] == sha(folder / "cases.jsonl"),
                f"historical evaluation incomplete or running different cases: {name}")
        if name == "poetry-all":
            require({key: cell["rows"] for key, cell in report["cells"].items()} ==
                    {"poetry_all_trained": 306, "poetry_all_new_prompt": 306},
                    "full-poem panel is incomplete")
        summaries[name] = summary
    for name, data, worlds in (
        ("tools-canonical-candidate", PARENT / "package/evaluation/tools.canonical.opened100.jsonl", None),
        ("planning-canonical-candidate", planning / "cases.jsonl", planning / "worlds.jsonl"),
    ):
        target = ROOT / name
        command = [PY, "-u", str(OLD / "scripts/eval_tools_inputschema.py"), "--model", str(model),
                   "--data", str(data), "--persona", str(PERSONA), "--out", str(target),
                   "--tools-dir", str(OLD / "tools"), "--device", "cuda", "--limit", "100",
                   "--tokens", "192"]
        if worlds:
            command.extend(["--worlds", str(worlds)])
        stage(name, command, target / "meta.json")
        summaries[name] = target / "meta.json"
    long = ROOT / "long-eval-candidate"
    stage("long-controls", [PY, "-u", str(BASE / "scripts/eval_long_context.py"),
          "--model", str(model), "--out", str(long)], long / "summary.json")
    summaries["long-controls"] = long / "summary.json"
    results = {}
    identity_reports = {
        **summaries,
        "historical-tool-wire": six / "tools/meta.json",
        "strict-answer-position": six / "answer-ce-groups/summary.json",
    }
    for name, summary in identity_reports.items():
        report = load(summary)
        actual = report.get("model_sha256") or report.get("input_sha256", {}).get(str(model))
        require(actual == model_sha, f"historical evaluation used a different checkpoint: {name}")
        if name == "six-capabilities":
            require(report["task_labels"] == "strip", "historical six-capability run used task markers")
        result = dict(summary=str(summary), summary_sha256=sha(summary), model_sha256=actual)
        if summary.name == "meta.json":
            raw = summary.parent / "episodes.raw.jsonl"
            require(report["status"] == "finished" and report["rows"] == 100 and
                    report["raw_sha256"] == sha(raw), f"historical tool result incomplete: {name}")
            result["raw_sha256"] = report["raw_sha256"]
        elif name == "strict-answer-position":
            for filename in ("answer-ce.raw.jsonl", "groups.raw.jsonl"):
                result[filename] = sha(summary.parent / filename)
        else:
            result["raw_sha256"] = sha(summary.parent / "raw.jsonl")
            require(report.get("raw_sha256", result["raw_sha256"]) == result["raw_sha256"],
                    f"historical raw report SHA256 differs: {name}")
        results[name] = result
    return results


def finish_candidate(model, compression_exit, frozen, evaluations, clock=now):
    if compression_exit:
        raise RuntimeError(f"checkpoint compression failed, exit={compression_exit}")
    archive = model.with_suffix(".json.xz")
    require(archive.stat().st_size > 0, "empty compressed checkpoint")
    model_sha = sha(model)
    write(ROOT / "reports/compression.finished.json", dict(
        finished_at=clock(), exit_code=0, checkpoint_sha256=model_sha, archive_sha256=sha(archive),
        deployment=False,
    ))
    verify_frozen(frozen)
    write(ROOT / "reports/evaluation-index.json", dict(evaluations=evaluations,
          finished_at=clock(), checkpoint_sha256=model_sha, semantic_release_gate=False,
          deployment=False))
    return dict(status="evaluations_finished_pending_semantic_review", checkpoint=str(model),
                checkpoint_sha256=model_sha, finished_at=clock(), semantic_release_gate=False,
                deployment=False)


def execute(common, admission_sha):
    frozen = {}
    manifest_path = ROOT / "package/manifest.training.json"
    freeze_runtime_admission(frozen, manifest_path, admission_sha)
    freeze_file(frozen, Path(PY).resolve())
    freeze_file(frozen, Path(common.__file__).resolve(), COMMON_SHA)
    freeze_file(frozen, ROOT / "reference/AGENTS.at-authorization.md")
    manifest = load(manifest_path)
    settings, init, prior, plan, admission = collect_course_inputs(frozen, manifest)
    cases, planning = collect_legacy_inputs(frozen)
    panels = validate_additional_cases(frozen, manifest["additional_acceptance"])
    write(ROOT / "frozen-inputs.training.json", dict(
        files=frozen, started_at=now(), deployment=False,
        runtime_admission_sha256=admission_sha,
        source_admission_scope=admission["source_scope"],
        source_admission_paths="Original workstation paths are provenance. Each added package row "
                               "is checked against its line in the frozen reviewed train mirror.",
        finite_schedule={field: plan[field] for field in ("batch", "steps", "total_visits",
                                                           "last_batch_rows", "row_coefficients")},
    ))
    require_idle_gpu()
    args = [PY, "-u", str(ROOT / "scripts/train_learning_units.py"), "--manifest",
            str(manifest_path), "--init", str(init), "--persona", str(PERSONA)]
    for flag, value in train_arguments(settings, plan).items():
        args.extend(["--" + flag.replace("_", "-"), str(value)])
    encoding = ROOT / "encoding-plan-v1"
    common.stage("encoding-plan", args + ["--device", "cpu", "--out", str(encoding), "--plan-only"],
                 encoding / "frozen.json")
    validate_encoded_plan(load(encoding / "frozen.json"), manifest_path, manifest, plan, frozen,
                          settings)
    write(ROOT / "reports/preflight.finished.json", dict(
        finished_at=now(), encoder_all_rows=plan["total_inventory_rows"],
        frozen_plan_sha256=sha(encoding / "frozen.json"), body_mask_checked=True, deployment=False,
    ))
    require_idle_gpu()
    baseline = run_additional(common.stage, panels, init, manifest["required_init"]["sha256"], "init")
    verify_frozen(frozen)
    require_idle_gpu()
    training = ROOT / "student-training-v1"
    common.stage("student-training-v1", args + ["--device", "cuda", "--out", str(training)],
                 training / "completed.json")
    model, model_sha = materialize_checkpoint(training, plan, prior, manifest, settings, frozen)
    archive = model.with_suffix(".json.xz")
    temporary = archive.with_suffix(".xz.partial")
    with temporary.open("xb") as zipped, (ROOT / "reports/compress.log").open("xb") as log:
        compressor = subprocess.Popen(["xz", "-T2", "-6", "-c", str(model)], stdout=zipped, stderr=log)
    try:
        legacy = run_legacy(common.stage, cases, planning, model, model_sha)
        additional = run_additional(common.stage, panels, model, model_sha, "candidate")
    finally:
        result = compressor.wait()
        if result == 0:
            os.replace(temporary, archive)
        else:
            write(ROOT / "reports/compression.failed.json",
                  dict(finished_at=now(), exit_code=result, deployment=False))
    status = finish_candidate(model, result, frozen, dict(baseline, **legacy, **additional))
    require(status["checkpoint_sha256"] == model_sha, "candidate SHA256 changed during evaluation")
    common.state(**status)
    print(f"finished_at={status['finished_at']} {status['status']}", flush=True)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-admission-sha256", required=True)
    args = parser.parse_args()
    require(re.fullmatch(r"[0-9a-f]{64}", args.runtime_admission_sha256),
            "expected lowercase runtime admission SHA256")
    # This exclusive marker prevents a second controller from writing status or
    # starting work in an already-used snapshot.
    write(ROOT / "reports/controller.started.json",
          dict(pid=os.getpid(), started_at=now(), deployment=False))
    common_path = PARENT / "source/continue_repair.py"
    try:
        freeze_file({}, common_path, COMMON_SHA)
        spec = importlib.util.spec_from_file_location("continue_repair", common_path)
        common = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(common)
        common.ROOT = ROOT
        common.state(status="validating_frozen_inputs", deployment=False)
        print(f"started_at={now()} status=validating_frozen_inputs", flush=True)
        execute(common, args.runtime_admission_sha256)
    except BaseException as error:
        failure = dict(status="failed", finished_at=now(), error_type=type(error).__name__,
                       error=str(error), deployment=False)
        write(ROOT / "reports/controller.failed.json", failure)
        if "common" in locals() and hasattr(common, "state"):
            common.state(**failure)
        print(f"finished_at={failure['finished_at']} status=failed", flush=True)
        raise


if __name__ == "__main__":
    main()
