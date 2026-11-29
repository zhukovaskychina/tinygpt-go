"""Strict offline scorer for the numeric-size pair-generalization course."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

from score_original_regression import answer as parse_answer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/numeric-size-joint/v4"
FILES = {"train.jsonl", "dev.jsonl", "numeric-holdout.jsonl"}
EXPECTED_CONFIG = {"vocab_size": 649, "context": 4096, "dim": 64, "layers": 3, "heads": 4, "fused": True}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def pair_key(group: str) -> str:
    return group


def score(manifest_path: Path, cases_path: Path, training_path: Path, report_path: Path) -> dict:
    if manifest_path.resolve() != (DATA / "manifest.json").resolve():
        raise ValueError("unexpected numeric course manifest")
    if cases_path.resolve().parent != DATA.resolve() or cases_path.name not in FILES:
        raise ValueError("cases must be one frozen numeric-course view")
    if training_path.resolve() != (DATA / "train.jsonl").resolve():
        raise ValueError("training must be the frozen combined course")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if manifest.get("schema") != "numeric-size-relation-balanced-v1":
        raise ValueError("course schema changed")
    if sha(ROOT / "data/reasoning/vocabulary.txt") != manifest["source_files"]["vocabulary_sha256"]:
        raise ValueError("vocabulary changed")
    if sha(training_path) != manifest["files"]["train.jsonl"]["sha256"]:
        raise ValueError("training digest differs from manifest")
    if sha(cases_path) != manifest["files"][cases_path.name]["sha256"]:
        raise ValueError("case digest differs from manifest")
    rows, train_rows = read(cases_path), read(training_path)
    if len(rows) != manifest["files"][cases_path.name]["rows"] or len(train_rows) != manifest["files"]["train.jsonl"]["rows"]:
        raise ValueError("row count differs from manifest")
    train_pairs = {r["group"] for r in train_rows if r.get("difficulty") == "numeric"}
    case_pairs = {r["group"] for r in rows if r.get("difficulty") == "numeric"}
    if cases_path.name in {"dev.jsonl", "numeric-holdout.jsonl"} and train_pairs & case_pairs:
        raise ValueError("numeric pair/equality group leaked from train to evaluation")

    raw = json.loads(report_path.read_text(encoding="utf-8-sig"))
    if raw.get("answer_format") != "proof" or raw.get("random_baseline") is not False:
        raise ValueError("expected deterministic proof generation")
    if Path(raw.get("cases", "")).resolve() != cases_path.resolve() or len(raw.get("results", [])) != len(rows):
        raise ValueError("native report path or denominator mismatch")
    if any(raw.get("config", {}).get(k) != v for k, v in EXPECTED_CONFIG.items()):
        raise ValueError("unexpected model architecture/vocabulary/context")
    model = Path(raw["model"])
    if not model.is_absolute():
        model = ROOT / model
    if not model.is_file():
        raise ValueError("model checkpoint is missing")
    bound = raw.get("sha256", {})
    for path in (model, cases_path, training_path):
        matching = [value for name, value in bound.items() if Path(name).resolve() == path.resolve()]
        if matching != [sha(path)]:
            raise ValueError(f"native SHA binding mismatch: {path}")

    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError("duplicate source IDs")
    seen = {}
    stops = collections.Counter()
    category = collections.defaultdict(lambda: [0, 0])
    base_cells = collections.defaultdict(lambda: [0, 0])
    numeric_groups = collections.defaultdict(list)
    numeric_length = collections.defaultdict(lambda: [0, 0])
    numeric_class = collections.defaultdict(collections.Counter)
    hard_pairs = set(tuple(x) for x in manifest["numeric_policy"]["heldout_lexicographic_traps"])
    hard_result = collections.defaultdict(list)
    for result in raw["results"]:
        case = result.get("case", {})
        ident = case.get("id")
        source = by_id.get(ident)
        if source is None or ident in seen or case.get("question") != source["question"] or case.get("answer") != source["answer"]:
            raise ValueError("native result does not bind exactly to one source case")
        prediction = parse_answer(result.get("generated", ""), "proof", result.get("stop_reason", ""))
        if prediction != result.get("predicted") or bool(result.get("correct")) != (prediction == source["answer"]):
            raise ValueError("strict parser disagrees with native correct flag")
        ok = prediction == source["answer"]
        seen[ident] = (source, prediction, ok)
        stops[result.get("stop_reason", "<missing>")] += 1
        if source.get("difficulty") == "numeric":
            cell = category[source["category"]]
            cell[1] += 1
            cell[0] += ok
            numeric_groups[pair_key(source["group"])].append(ok)
            numeric_class[source["category"]][source["answer"]] += 1
            numeric_class[source["category"]]["correct:" + source["answer"]] += int(ok)
            g = source["group"]
            if g.startswith("number-pair/"):
                _, a, b = g.split("/")
                lengths = (len(a.lstrip("0")) or 1, len(b.lstrip("0")) or 1)
                label = "1-digit-vs-1-digit" if lengths == (1, 1) else "1-digit-vs-2-digit" if lengths == (1, 2) else "2-digit-vs-2-digit"
                numeric_length[label][1] += 1
                numeric_length[label][0] += ok
                pair = (int(a), int(b))
                if pair in hard_pairs:
                    hard_result[str(pair)].append(ok)
        else:
            cell = base_cells[f"{source['task']}/{source['difficulty']}"]
            cell[1] += 1
            cell[0] += ok
    if set(seen) != set(by_id):
        raise ValueError("native report omitted source rows")

    accuracy = [sum(v[2] for v in seen.values()), len(rows)]
    base_cell_rates = {k: v[0] / v[1] for k, v in base_cells.items()}
    number_cell_rates = {k: v[0] / v[1] for k, v in category.items()}
    if cases_path.name == "dev.jsonl" and (len(base_cell_rates) != 8 or len(number_cell_rates) != 6):
        raise ValueError("dev course is missing one or more frozen categories")
    macro_cells = list(base_cell_rates.values()) + list(number_cell_rates.values())
    numeric_exact_groups = [all(v) for v in numeric_groups.values()]
    return {
        "split": cases_path.name, "rows": len(rows), "accuracy": accuracy,
        "valid_fields": sum(bool(v[1]) for v in seen.values()),
        "normal_stop": stops.get("stop", 0), "stop_counts": dict(stops),
        "base_task_difficulty": {k: v for k, v in base_cells.items()},
        "base_task_difficulty_macro_accuracy": sum(base_cell_rates.values()) / len(base_cell_rates) if base_cell_rates else None,
        "numeric_category": {k: {"correct": v[0], "total": v[1], "accuracy": v[0] / v[1]} for k, v in category.items()},
        "numeric_category_macro_accuracy": sum(number_cell_rates.values()) / len(number_cell_rates) if number_cell_rates else None,
        "combined_cell_macro_accuracy": sum(macro_cells) / len(macro_cells) if macro_cells else None,
        "balanced_scope_macro_accuracy": (
            0.5 * (sum(base_cell_rates.values()) / len(base_cell_rates) + sum(number_cell_rates.values()) / len(number_cell_rates))
            if base_cell_rates and number_cell_rates else None
        ),
        "numeric_pair_groups_all_correct": [sum(numeric_exact_groups), len(numeric_exact_groups)],
        "numeric_pair_groups_partial": sum(0 < sum(v) < len(v) for v in numeric_groups.values()),
        "numeric_by_digit_width": {k: v for k, v in numeric_length.items()},
        "heldout_lexicographic_traps": {k: [sum(v), len(v)] for k, v in hard_result.items()},
        "numeric_category_answer_counts": {k: dict(v) for k, v in numeric_class.items()},
        "model": str(model), "model_sha256": sha(model), "cases_sha256": sha(cases_path),
        "training_sha256": sha(training_path), "manifest_sha256": sha(manifest_path),
        "predictions": str(report_path), "predictions_sha256": sha(report_path),
        "scope": "numeric pair groups are disjoint; dev may select only; holdout is one-shot after selection",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("manifest", "cases", "training", "report", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("preserve existing score artifact")
    result = score(args.manifest, args.cases, args.training, args.report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


