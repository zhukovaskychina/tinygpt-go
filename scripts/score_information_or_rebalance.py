"""Strict scoring for the OR-inside/outside sampler reallocation diagnostic."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

import score_cohort_balance as cohort
import score_counterfactual as kernel

ROOT = Path(__file__).resolve().parents[1]
BOOST = ROOT / "data/reasoning-information-or-rebalance/v1"
SOURCE = ROOT / "data/reasoning-information-or-focus/v1"
MANIFEST_SHA256 = "5fd160ec94548441e86a51c4f27507d8077378883e342d758283e6e4cccb4432"
GENERATOR_SHA256 = "ae6ad604340edd20668aa02586907faea35a7829f571af33594c9bf331a3a023"
KERNEL_SHA256 = "945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd"
COHORT_SCORER_SHA256 = "03d44c6e9944b99432533d3468ed493d86da6f17a0b83e503bf6fc3c09caa32f"
LABELS = {"是", "否", "无法确定"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def score(manifest_path: Path, cases_path: Path, training_path: Path, report_path: Path) -> dict:
    if digest(manifest_path) != MANIFEST_SHA256:
        raise ValueError("boost manifest changed")
    if digest(Path(kernel.__file__)) != KERNEL_SHA256 or digest(Path(cohort.__file__)) != COHORT_SCORER_SHA256:
        raise ValueError("strict scoring dependency changed")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if manifest["schema"] != "information-or-inside-outside-rebalance-v1" or manifest["generator_sha256"] != GENERATOR_SHA256:
        raise ValueError("unexpected boost data generation contract")
    if digest(SOURCE / "manifest.json") != manifest["source_manifest_sha256"]:
        raise ValueError("source data manifest changed")
    source_train = SOURCE / "information/train.direct.jsonl"
    source_dev = SOURCE / "information/dev.direct.jsonl"
    if digest(source_train) != manifest["source_train_sha256"] or digest(source_dev) != manifest["source_dev_sha256"]:
        raise ValueError("source split changed")
    if digest(training_path) != manifest["files"]["train.direct.jsonl"]["sha256"] or training_path.resolve() != (BOOST / "train.direct.jsonl").resolve():
        raise ValueError("boosted sampler source mismatch")
    dev_path = BOOST / "dev.direct.jsonl"
    if digest(dev_path) != manifest["files"]["dev.direct.jsonl"]["sha256"] or dev_path.read_bytes() != source_dev.read_bytes():
        raise ValueError("development source must remain the byte-identical 640-row source file")
    source_dev_path = SOURCE / "information/dev.direct.jsonl"
    allowed_case_paths = {dev_path.resolve(), source_dev_path.resolve(), source_train.resolve()}
    if cases_path.resolve() not in allowed_case_paths:
        raise ValueError("only the fixed public dev640 or unique source train1792 may be scored")

    train_rows = read_rows(training_path)
    source_rows = read_rows(source_train)
    if len(train_rows) != 3136 or len({r["id"] for r in train_rows}) != 3136:
        raise ValueError("incomplete sampler view or duplicated row IDs")
    if len(source_rows) != 1792 or len({r["id"] for r in source_rows}) != 1792:
        raise ValueError("unique source training denominator changed")
    counts = collections.Counter(r["category"] for r in train_rows)
    expected_categories = {
        "semantic-in-outside": 448,
        "semantic-in-inside": 64,

        "semantic-not-outside": 448,
        "semantic-not-inside": 64,
        **{f"semantic-or-outside-{polarity}-sampler-copy-{i}": 288 for polarity in ("positive", "negative") for i in range(3)},
        **{f"semantic-or-inside-{position}-sampler-copy-{i}": 96 for position in ("first", "second") for i in range(2)},
    }
    if dict(counts) != expected_categories:
        raise ValueError("sampler category counts changed")
    source_by_id = {r["id"]: r for r in source_rows}
    copies = collections.defaultdict(list)
    for row in train_rows:
        origin = row.get("sampling_source_id", row["id"])
        copies[origin].append(row)
    if set(copies) != set(source_by_id):
        raise ValueError("source lineage is incomplete")
    allowed = {"id", "category", "sampling_copy", "sampling_source_id"}
    for origin, original in source_by_id.items():
        target_copies = {"semantic-or-outside-positive":3,"semantic-or-outside-negative":3,"semantic-or-inside-first":2,"semantic-or-inside-second":2}
        expected_copies = target_copies.get(original["category"], 1)
        if len(copies[origin]) != expected_copies:
            raise ValueError("incorrect sampler copy multiplicity")
        canonical = {k: v for k, v in original.items() if k not in allowed}
        for clone in copies[origin]:
            if {k: v for k, v in clone.items() if k not in allowed} != canonical:
                raise ValueError("question, answer, or source semantics changed")

    raw = json.loads(report_path.read_text(encoding="utf-8-sig"))
    case_rows = read_rows(cases_path)
    expected_rows = 1792 if cases_path.resolve() == source_train.resolve() else 640
    if len(case_rows) != expected_rows or len(raw.get("results", [])) != expected_rows:
        raise ValueError("incomplete fixed case denominator")
    if raw.get("random_baseline") is not False or raw.get("answer_format") != "direct":
        raise ValueError("expected actual deterministic direct generation")
    if Path(raw.get("cases", "")).resolve() != cases_path.resolve():
        raise ValueError("native report case path does not match scorer arguments")
    input_hashes = raw.get("sha256", {})
    def source_digest(path: Path) -> str | None:
        matches = [value for name, value in input_hashes.items() if Path(name).resolve() == path.resolve()]
        return matches[0] if len(matches) == 1 else None

    model_path = Path(raw.get("model", ""))
    if not model_path.is_absolute():
        model_path = ROOT / model_path
    if not model_path.is_file() or source_digest(model_path) != digest(model_path):
        raise ValueError("checkpoint digest mismatch")
    if source_digest(cases_path) != digest(cases_path) or source_digest(training_path) != digest(training_path):
        raise ValueError("native report source digest mismatch")
    persona = SOURCE / "persona.json"
    if source_digest(persona) != digest(persona):
        raise ValueError("persona digest mismatch")
    if len(input_hashes) != 4:
        raise ValueError("unexpected native input digest set")
    config = raw.get("config", {})
    if any(config.get(k) != v for k, v in {"vocab_size": 649, "context": 4096, "dim": 64, "heads": 4, "layers": 3, "fused": True}.items()) or config.get("alibi", False):
        raise ValueError("model architecture differs from frozen C7 profile")

    rows_by_id = {r["id"]: r for r in case_rows}
    if len(rows_by_id) != expected_rows:
        raise ValueError("case IDs are not unique")
    results = {}
    for result in raw["results"]:
        case = result.get("case", {})
        ident = case.get("id")
        source = rows_by_id.get(ident)
        if source is None or ident in results or case.get("question") != source["question"] or case.get("answer") != source["answer"]:
            raise ValueError("native prediction case mismatch/duplicate")
        parsed = kernel.direct_answer(result["generated"]) if result["stop_reason"] == "stop" else ""
        if parsed != result.get("predicted") or (parsed == source["answer"]) != bool(result.get("correct")):
            raise ValueError("strict direct parser disagrees with native Go result")
        results[ident] = result
    if set(results) != set(rows_by_id):
        raise ValueError("case coverage mismatch")

    summary = cohort.summarize(case_rows, raw)
    counts_by_label = collections.Counter(r["answer"] for r in case_rows)
    confusion = summary["confusion"]
    class_recall = {label: confusion.get(label, {}).get(label, 0) / count for label, count in counts_by_label.items()}
    summary.update(
        class_recall=class_recall,
        minimum_class_recall=min(class_recall.values()),
        macro_recall=sum(class_recall.values()) / len(class_recall),
        raw_majority_baseline=max(counts_by_label.values()) / len(case_rows),
        expected_rows=expected_rows,
        sampled_source_rows=len({r.get("sampling_source_id", r["id"]) for r in train_rows}),
        or_outside_category_draw_share=6/14,
        or_inside_category_draw_share=4/14,
        model=raw["model"],
        model_sha256=digest(model_path),
        cases=str(cases_path),
        cases_sha256=digest(cases_path),
        training=str(training_path),
        training_sha256=digest(training_path),
        predictions=str(report_path),
        predictions_sha256=digest(report_path),
        manifest_sha256=digest(manifest_path),
        scorer_sha256=digest(Path(__file__)),
        scope="public single-fact internal diagnostic; no heldout, no blind generalization claim",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    for key in ("manifest", "cases", "training", "report", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("preserve existing score")
    score_data = score(args.manifest, args.cases, args.training, args.report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(score_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(score_data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
