"""Rewrite v1 questions in place within the sampling budget, into a fresh dataset."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

# IDs 0..3 train, 4..5 dev-same. dev-new reuses IDs 0..3.
TEMPLATES = {
    "t10": [
        "{f}这句话里的实体是什么？", "请写出实体名称：{f}",
        "{f}句中提到的是哪个地方？", "找出文中的地名：{f}",
        "{f}文中写的是哪一个地方？", "请找出句子里的实体：{f}",
    ],
    "t11": [
        "{f}{n}是什么级别？", "请判断{n}的级别：{f}",
        "{f}{n}属于哪种行政级别？", "请写出{n}所属的类别：{f}",
        "{f}{n}的级别是什么？", "从句中找出{n}所属的行政级别：{f}",
    ],
    "t12": [
        "{f}这句话里有哪两个实体？", "请按顺序写出两个地名：{f}",
        "{f}句中先后提到了哪两个地方？", "找出文中前后两个实体：{f}",
        "{f}依次出现的两个地名是什么？", "请找出句子里的两个实体：{f}",
    ],
    "t13": [
        "{f}{n}属于哪里？", "请写出{n}的上一级：{f}",
        "{f}{n}归哪个地方管理？", "请找出{n}所属的上级：{f}",
        "{f}{n}的上一级是什么？", "根据这句话，哪里是{n}的上级？{f}",
    ],
    "t14": [
        "{a}和{b}，哪个级别更高？", "请选出级别较高的一个：{a}和{b}。",
        "{a}与{b}相比，哪一级更高？", "请从{a}和{b}中找出较高的级别。",
        "请比较：{a}和{b}，哪个级别更高？", "{a}和{b}之中，级别较高的是哪一个？",
    ],
    "t15": [
        "{m}是什么级别？", "请写出{m}的行政级别。", "{m}属于什么类别？",
        "请判断{m}属于哪一级。", "{m}属于哪一级？", "哪个行政级别对应{m}？",
    ],
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/l0-admin-entities/v1"))
    parser.add_argument("--out", type=Path, default=Path("data/l0-admin-entities/v2-paraphrase"))
    args = parser.parse_args()
    original = json.loads((args.source / "manifest.json").read_text(encoding="utf-8"))
    vocab = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
    files = {}
    manifest = {"deployment": False, "source_manifest_sha256": sha(args.source / "manifest.json"),
                "seed": 42, "templates": TEMPLATES, "train_template_ids": [0, 1, 2, 3],
                "dev_same_template_ids": [4, 5], "dev_new_template_ids": [0, 1, 2, 3]}
    for style in ("plain", "marked"):
        train_questions = set()
        for split in ("train", "dev-same", "dev-new"):
            output = []
            for task, patterns in TEMPLATES.items():
                if (task, split) == ("t14", "dev-new"):
                    continue
                source = args.source / style / f"{task}-{split}.jsonl"
                assert sha(source) == original["files"][f"{style}/{source.name}"]
                rows = read(source)
                # Interleave templates through the source's level-ordered entities.
                ids = [4, 5] if split == "dev-same" else [0, 1, 2, 3]
                for index, r in enumerate(rows):
                    template = ids[index % len(ids)]
                    f = r["support"][0]
                    fields = r["group"].split("-")[2:]
                    n = fields[0]
                    m = f"【{n}】" if style == "marked" else n
                    question = patterns[template].format(f=f, n=n, m=m, a=n, b=fields[-1])
                    missing = set(question) - vocab
                    if missing:
                        raise ValueError(f"{task}: unknown characters {missing}")
                    r.update(template=template, question=question, source_version="l0-admin-entities-v2-paraphrase",
                             difficulty=split)
                    r["messages"][0]["content"] = question
                    assert r["messages"][1]["content"] == f"答案：{r['answer']}。"
                    output.append(r)
                assert set(ids) == {r["template"] for r in rows}
            assert len(output) == {"train": 157, "dev-same": 157, "dev-new": 41}[split]
            questions = {r["question"] for r in output}
            assert len(questions) == len(output) and not questions.intersection(train_questions)
            if split == "train":
                train_questions = questions
                random.Random(42).shuffle(output)
                base = read(args.source / style / "train-all.jsonl")
                assert [(r["id"], r["answer"]) for r in output] == [(r["id"], r["answer"]) for r in base]
            files[f"{style}/{split}-all.jsonl"] = output

    args.out.mkdir(parents=True, exist_ok=False)
    manifest["files"] = {}
    for name, rows in files.items():
        path = args.out / name
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        manifest["files"][name] = {"sha256": sha(path), "rows": len(rows),
                                   "tasks": dict(Counter(r["task"] for r in rows))}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

