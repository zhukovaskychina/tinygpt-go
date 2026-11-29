"""Strictly score actual bAbI stage-1/2 Go generations and grounded proof fields."""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def parse(text: str, stop: str) -> tuple[str, str]:
    if stop != "stop" or "\n" in text or "\r" in text or text.count("推导：") != 1 or text.count("；答案：") != 1 or text.count("答案：") != 1:
        return "", ""
    prefix, answer = text.split("；答案：")
    if not prefix.startswith("推导：") or not prefix[len("推导："):].strip():
        return "", ""
    answer = answer.strip()
    if answer.endswith(("。", ".")):
        answer = answer[:-1].strip()
    # Mirror Go parseReasonAnswer exactly: the Go evaluator accepts arbitrary
    # non-empty labels, but rejects separators/punctuation inside the field.
    if not answer or any(ch in answer for ch in "。.；;：:!?！？,， \t"):
        return "", ""
    return prefix[len("推导："):].strip(), answer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--training", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"Preserve existing score: {args.out}")
    rows, training = read_rows(args.cases), read_rows(args.training)
    report = json.loads(args.report.read_text(encoding="utf-8-sig"))
    if report.get("answer_format") != "proof":
        raise ValueError("expected actual proof-format generation report")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate source ID")
    train_ids = {r["id"] for r in training}
    train_groups = {r.get("scene_group", r.get("group", r["id"])) for r in training}
    case_groups = {r.get("scene_group", r.get("group", r["id"])) for r in rows}
    if train_ids & {r["id"] for r in rows} or train_groups & case_groups:
        raise ValueError("training and evaluation examples share IDs or semantic scene groups")
    source = {r["id"]: r for r in rows}
    results = {}
    for item in report.get("results", []):
        case, identity = item.get("case", {}), item.get("case", {}).get("id")
        if identity not in source or identity in results:
            raise ValueError(f"unknown or duplicate generated row: {identity}")
        row = source[identity]
        if case.get("question") != row["question"] or case.get("answer") != row["answer"]:
            raise ValueError(f"generation report does not match source: {identity}")
        trace, answer = parse(item.get("generated", ""), item.get("stop_reason", ""))
        field_valid = bool(answer)
        valid_class = answer in {"是", "否", "无法确定"}
        correct = field_valid and answer == row["answer"]
        if answer != item.get("predicted", "") or correct != item.get("correct"):
            raise ValueError(f"strict parser disagrees with Go report: {identity}")
        expected = row["messages"][1]["content"].split("；答案：", 1)[0].removeprefix("推导：").strip()
        results[identity] = {
            "answer": answer,
            "correct": correct,
            "field_valid": field_valid,
            "valid": valid_class,
            "trace_exact": bool(trace) and trace == expected,
            "trace_contains_support": bool(row.get("support")) and all(
                fact.strip().rstrip("。.") in trace for fact in row["support"]
            ),
        }
    if set(results) != set(source):
        raise ValueError(f"incomplete generation: got {len(results)} expected {len(source)}")

    by_cell = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # correct, rows, parseable, canonical class, exact trace
    by_label = collections.defaultdict(lambda: [0, 0])
    groups = collections.defaultdict(list)
    exact_support = 0
    contains_support = 0
    for identity, row in source.items():
        score = results[identity]
        cell = f"{row['task']}/{row['category']}"
        by_cell[cell][0] += score["correct"]
        by_cell[cell][1] += 1
        by_cell[cell][2] += score["field_valid"]
        by_cell[cell][3] += score["valid"]
        by_cell[cell][4] += score["trace_exact"]
        by_label[f"{row['task']}/{row['difficulty']}/{row['answer']}"][0] += score["correct"]
        by_label[f"{row['task']}/{row['difficulty']}/{row['answer']}"][1] += 1
        groups[row.get("scene_group", row.get("group", identity))].append(score["correct"])
        exact_support += score["trace_exact"]
        contains_support += score["trace_contains_support"]

    total = len(rows)
    valid_classes = sum(v["valid"] for v in results.values())
    valid_fields = sum(v["field_valid"] for v in results.values())
    stops = collections.Counter(item.get("stop_reason", "") for item in report["results"])
    out = {
        "split": args.cases.name,
        "rows": total,
        "correct": sum(v["correct"] for v in results.values()),
        "accuracy": sum(v["correct"] for v in results.values()) / total,
        "valid_answer_fields": valid_fields,
        "canonical_answer_classes": valid_classes,
        "normal_stop": stops.get("stop", 0),
        "stop_counts": dict(stops),
        "support_exact": exact_support,
        "support_contains_all": contains_support,
        "scene_groups_all_correct": [sum(all(v) for v in groups.values()), len(groups)],
        "category": {k: {"correct": v[0], "total": v[1], "valid_fields": v[2], "canonical_classes": v[3], "exact_trace": v[4]} for k, v in sorted(by_cell.items())},
        "label": {k: {"correct": v[0], "total": v[1]} for k, v in sorted(by_label.items())},
        "model": report.get("model"),
        "model_sha256": digest(Path(report["model"])),
        "cases_sha256": digest(args.cases),
        "training_sha256": digest(args.training),
        "manifest_sha256": digest(args.manifest),
        "predictions_sha256": digest(args.report),
        "scorer_sha256": digest(Path(__file__)),
        "scope": "free generation; strict answer parser; support-text metrics are exact diagnostic matches, not a proof-validity oracle",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
