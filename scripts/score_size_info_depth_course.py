"""Strict offline scorer for the filtered size/information multi-depth course."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

from score_original_regression import answer as parse_answer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-size-information-multidepth/v1"
ALLOWED = {"train.proof.jsonl", "dev.proof.jsonl"}
PROOF_PARSER_SHA256 = "253f90f63fc68e241d75656f79e2742aee b428b87bb1fed205c983b469e50a21".replace(" ", "")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]


def score(manifest_path: Path, cases_path: Path, training_path: Path, report_path: Path) -> dict:
    parser_path = ROOT / "scripts/score_original_regression.py"
    if PROOF_PARSER_SHA256 and sha(parser_path) != PROOF_PARSER_SHA256:
        raise ValueError("frozen proof parser changed")
    if manifest_path.resolve() != (DATA / "manifest.json").resolve():
        raise ValueError("unexpected frozen course manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if manifest.get("schema") != "size-information-multidepth-course-v1":
        raise ValueError("course schema changed")
    if training_path.resolve() != (DATA / "train.proof.jsonl").resolve():
        raise ValueError("only the frozen course train file may be used")
    if cases_path.name not in ALLOWED or cases_path.resolve().parent != DATA.resolve():
        raise ValueError("only frozen train/dev views are scoreable")
    train_hash = manifest["files"]["train.proof.jsonl"]["sha256"]
    case_hash = manifest["files"][cases_path.name]["sha256"]
    if sha(training_path) != train_hash or sha(cases_path) != case_hash:
        raise ValueError("case/training file hash mismatch")
    if sha(ROOT / "data/reasoning/vocabulary.txt") != manifest["source_files"]["vocabulary_sha256"]:
        raise ValueError("frozen course vocabulary changed")
    rows = read(cases_path)
    train_rows = read(training_path)
    expected = manifest["files"][cases_path.name]["rows"]
    if len(rows) != expected or len({r["id"] for r in rows}) != expected:
        raise ValueError("case count or IDs changed")
    raw = json.loads(report_path.read_text(encoding="utf-8-sig"))
    if raw.get("answer_format") != "proof" or raw.get("random_baseline") is not False:
        raise ValueError("expected deterministic proof-format generation")
    if Path(raw.get("cases", "")).resolve() != cases_path.resolve() or len(raw.get("results", [])) != expected:
        raise ValueError("native report case path/count mismatch")
    config = raw.get("config", {})
    if any(config.get(k) != v for k, v in {"vocab_size": 649, "context": 4096, "dim": 64, "layers": 3, "heads": 4, "fused": True}.items()):
        raise ValueError("model architecture differs from frozen 3L64/4K course")
    model = Path(raw["model"])
    if not model.is_absolute():
        model = ROOT / model
    if not model.is_file():
        raise ValueError("checkpoint missing")
    input_hashes = raw.get("sha256", {})
    def has_hash(path: Path) -> bool:
        found = [value for name, value in input_hashes.items() if Path(name).resolve() == path.resolve()]
        return found == [sha(path)]
    if not has_hash(model) or not has_hash(cases_path) or not has_hash(training_path):
        raise ValueError("native input SHA set mismatch")
    by_id = {r["id"]: r for r in rows}
    seen = {}
    conf = collections.defaultdict(collections.Counter)
    cells = collections.defaultdict(lambda: [0, 0])
    groups = collections.defaultdict(list)
    stops = collections.Counter()
    for result in raw["results"]:
        case = result.get("case", {})
        ident = case.get("id")
        source = by_id.get(ident)
        if source is None or ident in seen or case.get("question") != source["question"] or case.get("answer") != source["answer"]:
            raise ValueError("native result does not bind exactly to the source row")
        prediction = parse_answer(result.get("generated", ""), "proof", result.get("stop_reason", ""))
        if prediction != result.get("predicted") or bool(result.get("correct")) != (prediction == source["answer"]):
            raise ValueError("strict proof parser disagrees with native score")
        ok = prediction == source["answer"]
        seen[ident] = (source, result, prediction, ok)
        conf[f"{source['task']}/{source['answer']}"][prediction or "<invalid>"] += 1
        cell = cells[f"{source['task']}/{source['difficulty']}"]
        cell[1] += 1
        cell[0] += ok
        groups[source["group"]].append(ok)
        stops[result.get("stop_reason", "<missing>")] += 1
    if set(seen) != set(by_id):
        raise ValueError("missing rows in native results")
    cell_rates = {key: value[0] / value[1] for key, value in cells.items()}
    per_task = {}
    for task in ("size", "information"):
        selected = [r for r in rows if r["task"] == task]
        correct = sum(seen[r["id"]][3] for r in selected)
        labels = collections.Counter(r["answer"] for r in selected)
        recalls = {label: conf[f"{task}/{label}"].get(label, 0) / count for label, count in labels.items()}
        per_task[task] = {"accuracy": [correct, len(selected)], "class_counts": dict(labels),
                          "class_recall": recalls, "minimum_class_recall": min(recalls.values())}
    group_rates = [all(values) for values in groups.values()]
    result = {
        "split": cases_path.stem.removesuffix(".proof"), "rows": expected,
        "accuracy": [sum(v[3] for v in seen.values()), expected],
        "valid_fields": sum(bool(v[2]) for v in seen.values()),
        "valid_classes": sum(v[2] in {"是", "否", "无法确定"} for v in seen.values()),
        "normal_stop": stops.get("stop", 0), "stop_counts": dict(stops),
        "by_task": per_task, "by_task_difficulty": {k: [v[0], v[1]] for k, v in cells.items()},
        "difficulty_cell_macro_accuracy": sum(cell_rates.values()) / len(cell_rates),
        "minimum_difficulty_cell_accuracy": min(cell_rates.values()),
        "complete_source_groups": [sum(group_rates), len(group_rates)],
        "confusion": {k: dict(v) for k, v in conf.items()},
        "model": str(model), "model_sha256": sha(model),
        "cases": str(cases_path), "cases_sha256": sha(cases_path),
        "training": str(training_path), "training_sha256": sha(training_path),
        "manifest_sha256": sha(manifest_path), "predictions": str(report_path),
        "predictions_sha256": sha(report_path),
        "scope": "filtered project train/dev only; public diagnostic, no sealed or source test read",
    }
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    for name in ("manifest", "cases", "training", "report", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError("preserve existing score output")
    result = score(a.manifest, a.cases, a.training, a.report)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
