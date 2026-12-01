#!/usr/bin/env python3
"""离线核验最小可学性数据：四行一组、标签自洽、切分与实体留出、词表覆盖。"""

import argparse
import json
import re
from pathlib import Path

PREFIX = "请根据已知信息回答。"
TARGET = re.compile(r"^推导：根据已知信息判断；答案：(是|否)。$")


def parse(question, style):
    body = question[len(PREFIX):] if question.startswith(PREFIX) else question
    if style == "sentence":
        m = re.match(r"^(\S+?)比(\S+?)大。(\S+?)比(\S+?)大吗？$", body)
    else:
        m = re.match(r"^(\S+) > (\S+)。(\S+) > (\S+)？$", body)
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3), m.group(4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/size-minimal/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems = []
    entities = {}

    for style in ("sentence", "structured"):
        seen_groups = {}
        for name in ("train", "dev-same", "dev-new"):
            path = root / style / f"{name}.jsonl"
            if not path.exists():
                problems.append(f"缺少 {path}")
                continue
            groups = {}
            ents = set()
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                parsed = parse(row["question"], style)
                if not parsed:
                    problems.append(f"{path.name}:{line_no} 问句无法解析：{row['question']}")
                    continue
                fa, fb, qa, qb = parsed
                ents |= {fa, fb, qa, qb}
                want = "是" if (fa, fb) == (qa, qb) else "否"
                if row["answer"] != want:
                    problems.append(f"{path.name}:{line_no} 答案应为 {want}，实际 {row['answer']}")
                if not TARGET.match(row["messages"][1]["content"]):
                    problems.append(f"{path.name}:{line_no} 目标不符合协议")
                if row["group"] not in groups and row["group"] in seen_groups:
                    problems.append(f"{path.name}:{line_no} group 跨切分出现：{row['group']}")
                groups.setdefault(row["group"], []).append((want, row["support"]))
                oov = {ch for ch in row["question"] + row["messages"][1]["content"] if ch not in vocab}
                if oov:
                    problems.append(f"{path.name}:{line_no} 词表外字符：{''.join(sorted(oov))}")
            for g, items in groups.items():
                seen_groups[g] = name
                if len(items) != 4:
                    problems.append(f"{path.name} group {g} 只有 {len(items)} 行，应为 4")
                if sorted(a for a, _ in items).count("是") != 2:
                    problems.append(f"{path.name} group {g} 的 是/否 不是 2/2")
                if any(sup != ["f1"] for _, sup in items):
                    problems.append(f"{path.name} group {g} 的 support 不是单条 f1")
            entities[(style, name)] = ents

        train_ents = entities.get((style, "train"), set())
        new_ents = entities.get((style, "dev-new"), set())
        if train_ents & new_ents:
            problems.append(f"{style}: dev-new 与 train 共享实体 {sorted(train_ents & new_ents)}")
        if not new_ents:
            problems.append(f"{style}: dev-new 为空")
        same_ents = entities.get((style, "dev-same"), set())
        if not same_ents <= train_ents:
            problems.append(f"{style}: dev-same 出现了训练集没有的实体 {sorted(same_ents - train_ents)}")

    if problems:
        print("\n".join(problems[:30]))
        print(f"共 {len(problems)} 个问题")
        raise SystemExit(1)
    for style in ("sentence", "structured"):
        print(f"{style}: train {len(entities[(style,'train')])} 实体 / "
              f"dev-new {len(entities[(style,'dev-new')])} 实体，四行一组、标签自洽、无泄漏、词表全覆盖")


if __name__ == "__main__":
    main()
