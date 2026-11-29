"""Strict offline paired comparison of opened v2 questions; never selects a model."""
import collections
import hashlib
import json
from pathlib import Path
from score_counterfactual import direct_answer


def answer(text, mode, stop):
    if stop != "stop":
        return ""
    if mode == "direct":
        return direct_answer(text)
    if mode != "proof":
        raise ValueError("unsupported protocol")
    if any(c in text for c in "\r\n") or not text.startswith("推导：") or text.count("推导：") != 1 or text.count("；答案：") != 1 or text.count("答案：") != 1:
        return ""
    reason, value = text.split("；答案：")
    if not reason.removeprefix("推导：").strip():
        return ""
    value = value.strip()
    if value.endswith(("。", ".")):
        value = value[:-1]
    value = value.strip()
    if not value or any(c in value for c in "。.；;：:!?！？,， \t"):
        return ""
    return value


def validate(rows, report, mode):
    source = {r["id"]: r for r in rows}
    if len(source) != len(rows) or report["answer_format"] != mode:
        raise ValueError("source/protocol mismatch")
    results = {}
    for result in report["results"]:
        case = result["case"]
        identity = case["id"]
        if identity not in source or identity in results:
            raise ValueError("unknown/duplicate prediction")
        row = source[identity]
        if case["question"] != row["question"] or case["answer"] != row["answer"]:
            raise ValueError("case changed")
        parsed = answer(result["generated"], mode, result["stop_reason"])
        if parsed != result["predicted"] or (parsed == row["answer"]) != result["correct"]:
            raise ValueError("strict parser disagrees with Go")
        results[identity] = result
    if set(results) != set(source):
        raise ValueError("incomplete predictions")
    return results


def summarize(rows, results):
    labels = {"是", "否", "无法确定"}
    parents = collections.defaultdict(list)
    queries = collections.defaultdict(list)
    confusion = collections.defaultdict(collections.Counter)
    for row in rows:
        result = results[row["id"]]
        parents[row["group"]].append(result["correct"])
        key = row["group"], row["query_a"], row["query_b"], row["query_negated"]
        queries[key].append((row["fact_scene"], result["correct"]))
        confusion[row["answer"]][result["predicted"] if result["predicted"] in labels else "<invalid-class>"] += 1
    paired = [v for v in queries.values() if len({world for world, _ in v}) > 1]
    return dict(accuracy=[sum(r["correct"] for r in results.values()), len(rows)],
                valid_fields=sum(bool(r["predicted"]) for r in results.values()),
                valid_classes=sum(r["predicted"] in labels for r in results.values()),
                parents_all_correct=[sum(all(v) for v in parents.values()), len(parents)],
                same_query_multiple_worlds_all_correct=[sum(all(correct for _, correct in v) for v in paired), len(paired)],
                query_groups_excluded_single_world=len(queries)-len(paired),
                confusion={k: dict(v) for k, v in confusion.items()})


def main():
    root = Path("out/reasoning-expansion/original-public-regression-v1")
    out = root / "summary.json"
    if out.exists():
        raise ValueError("preserve existing summary")
    record = json.loads((root / "evaluation.json").read_text(encoding="utf-8-sig"))
    if record["status"] != "completed":
        raise ValueError("evaluation incomplete")
    tasks = {}
    for job in record["jobs"]:
        for field in ("selection", "model", "cases", "training", "persona", "baseline"):
            if hashlib.sha256(Path(job[field]).read_bytes()).hexdigest() != job[field+"_sha256"]:
                raise ValueError("frozen input changed")
        rows = [json.loads(x) for x in Path(job["cases"]).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
        task = job["task"]
        old_report = json.loads(Path(job["baseline"]).read_text(encoding="utf-8-sig"))
        new_report = json.loads(Path(job["report"]).read_text(encoding="utf-8-sig"))
        if len(rows) != job["expected_rows"] or new_report["model"] != job["model"]:
            raise ValueError("denominator/model mismatch")
        old = validate(rows, old_report, job["format"])
        new = validate(rows, new_report, job["format"])
        metrics = dict(old=summarize(rows, old), new=summarize(rows, new))
        for label, report in (("old", old_report), ("new", new_report)):
            native = report["scene_consistency"][task]
            if metrics[label]["parents_all_correct"] != [native["correct_groups"], native["total_groups"]]:
                raise ValueError("group score disagrees with Go")
        transitions = collections.Counter()
        for identity in old:
            key = "both_correct" if old[identity]["correct"] and new[identity]["correct"] else "old_only" if old[identity]["correct"] else "new_only" if new[identity]["correct"] else "neither"
            transitions[key] += 1
        metrics.update(paired_transitions=dict(transitions), format=job["format"], tokens=job["tokens"],
                       model_sha256=job["model_sha256"], new_report_sha256=hashlib.sha256(Path(job["report"]).read_bytes()).hexdigest())
        tasks[task] = metrics
    summary = dict(purpose="opened original v2 public regression; not new blind accuracy; not used for model selection", tasks=tasks,
                   script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
