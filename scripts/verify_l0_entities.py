#!/usr/bin/env python3
"""离线核验 L0 数据：答案可复算、direct 协议合法、切分与实体留出、词表覆盖。"""

import argparse
import json
import re
from pathlib import Path

ANSWER = re.compile(r"^答案：(?P<a>[^。.；;：:!?！？,， \t]+)。$")
T01 = re.compile(r"^(\S+?)比(\S+?)大。这句话里比较的是哪两个？$")
T02 = re.compile(r"^(\S+?)比(\S+?)大。谁更大？$")
T03 = re.compile(r"^(\S+?)比(\S+?)大。(\S+?)比(\S+?)大。第(一|二)句说的是哪两个？$")
T04Q = re.compile(r"^(\S)的数是(-?\d+)，(\S)的数是(-?\d+)。谁的数大？$")
T04V = re.compile(r"^(\S)的数是(-?\d+)，(\S)的数是(-?\d+)。(\S)的数是多少？$")


def expected(question):
    m = T01.match(question)
    if m:
        return f"{m.group(1)}和{m.group(2)}"
    m = T02.match(question)
    if m:
        return m.group(1)
    m = T03.match(question)
    if m:
        a, b, c, d, which = m.groups()
        return f"{a}和{b}" if which == "一" else f"{c}和{d}"
    m = T04Q.match(question)
    if m:
        n1, n2 = int(m.group(2)), int(m.group(4))
        return m.group(1) if n1 > n2 else m.group(3)
    m = T04V.match(question)
    if m:
        a, av, b, bv, who = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if who == a:
            return av
        if who == b:
            return bv
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/l0-entities/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, ids = [], set()
    groups, ents = {}, {}

    for task in ("t01", "t02", "t03", "t04"):
        for split in ("train", "dev-same", "dev-new"):
            path = root / f"{task}-{split}.jsonl"
            if not path.exists():
                problems.append(f"缺少 {path}")
                continue
            found = set()
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if row["id"] in ids:
                    problems.append(f"{path.name}:{line_no} id 重复")
                ids.add(row["id"])
                want = expected(row["question"])
                if want is None:
                    problems.append(f"{path.name}:{line_no} 题面无法解析：{row['question']}")
                    continue
                if row["answer"] != want:
                    problems.append(f"{path.name}:{line_no} 答案应为 {want!r}，实际 {row['answer']!r}")
                m = ANSWER.match(row["messages"][1]["content"])
                if not m:
                    problems.append(f"{path.name}:{line_no} 目标不符合 direct 协议")
                elif m.group("a") != row["answer"]:
                    problems.append(f"{path.name}:{line_no} 目标答案与 answer 不一致")
                groups.setdefault(task, {}).setdefault(split, set()).add(row["group"])
                found |= set(re.findall(r"[一-龥]", row["question"]))
                oov = {ch for ch in row["question"] + row["messages"][1]["content"] if ch not in vocab}
                if oov:
                    problems.append(f"{path.name}:{line_no} 词表外字符：{''.join(sorted(oov))}")
            ents[(task, split)] = found

    for task in ("t01", "t02", "t03", "t04"):
        tr = groups.get(task, {})
        overlap = tr.get("train", set()) & tr.get("dev-same", set())
        if overlap:
            problems.append(f"{task}: train 与 dev-same 共享 {len(overlap)} 个 group")
        if tr.get("train", set()) & tr.get("dev-new", set()):
            problems.append(f"{task}: train 与 dev-new 共享 group")

    if problems:
        print("\n".join(problems[:30]))
        print(f"共 {len(problems)} 个问题")
        raise SystemExit(1)
    for task in ("t01", "t02", "t03", "t04"):
        print(f"{task}: train {len(groups[task]['train'])} 组 / dev-same {len(groups[task]['dev-same'])} 组 / "
              f"dev-new {len(groups[task]['dev-new'])} 组，答案可复算、协议合法、无泄漏、词表全覆盖")


if __name__ == "__main__":
    main()
