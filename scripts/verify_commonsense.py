#!/usr/bin/env python3
"""离线核验常识问答课程：格式、去重、切分、词表覆盖、开发集类别覆盖。

不训练、不推理，只读数据。核验失败返回非零退出码。
"""

import argparse
import json
from pathlib import Path


def norm(text):
    return "".join(ch for ch in text if ch not in " \t　")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/commonsense/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, seen = [], {}
    cats = {}

    for split in ("train", "dev"):
        path = root / f"{split}.jsonl"
        if not path.exists():
            problems.append(f"缺少 {path}")
            continue
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            msgs = row.get("messages") or []
            if len(msgs) != 2 or [m["role"] for m in msgs] != ["user", "assistant"]:
                problems.append(f"{path.name}:{line_no} messages 不是一问一答")
                continue
            q, a = msgs[0]["content"], msgs[1]["content"]
            if not q.strip() or not a.strip():
                problems.append(f"{path.name}:{line_no} 问题或答案为空")
            if row.get("question") != q or row.get("answer") != a:
                problems.append(f"{path.name}:{line_no} question/answer 与 messages 不一致")
            if not a.endswith("。"):
                problems.append(f"{path.name}:{line_no} 答案没有以句号结尾")
            key = norm(q)
            if key in seen:
                problems.append(f"{path.name}:{line_no} 问题与 {seen[key]} 重复：{q}")
            seen[key] = f"{path.name}:{line_no}"
            cats.setdefault(row["category"], {}).setdefault(split, 0)
            cats[row["category"]][split] += 1
            oov = {ch for ch in q + a if ch not in vocab}
            if oov:
                problems.append(f"{path.name}:{line_no} 词表外字符：{''.join(sorted(oov))}")

    train_q = set()
    dev_q = set()
    for split, target in (("train", train_q), ("dev", dev_q)):
        path = root / f"{split}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                target.add(norm(json.loads(line)["question"]))
    overlap = train_q & dev_q
    if overlap:
        problems.append(f"训练与开发共享 {len(overlap)} 个问题")

    for cat, splits in cats.items():
        if splits.get("dev", 0) < 2:
            problems.append(f"{cat} 在开发集里不足 2 条，无法评测该类别")

    if problems:
        print("\n".join(problems[:30]))
        print(f"共 {len(problems)} 个问题")
        raise SystemExit(1)
    print(f"train {len(train_q)} 条 / dev {len(dev_q)} 条，无重复、无泄漏、词表全覆盖")
    for cat, splits in sorted(cats.items()):
        print(f"  {cat}: train {splits.get('train', 0)} / dev {splits.get('dev', 0)}")


if __name__ == "__main__":
    main()
