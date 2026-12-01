#!/usr/bin/env python3
"""离线核验 data/sorting/v1 的 O1–O4：答案自洽、链路可复算、协议合法、切分无泄漏。

不训练、不推理，只读数据。核验失败返回非零退出码，可直接当作训练前的门禁。

O1/O2（本脚本生成的那两档）逐行检查三对比较；O3/O4 由另一份脚本生成、结构不同，
这里只做通用的协议、答案非空、词表与切分检查。
"""

import argparse
import json
import re
from pathlib import Path

TARGET = re.compile(r"^推导：(?P<chain>.+)；答案：(?P<answer>[^。.；;：:!?！？,， \t]+)。$")
QUESTION = re.compile(r"^请把(\d+)、(\d+)、(\d+)(从小到大|从大到小)排序。$")
PAIR = re.compile(r"(先比|再比|最后比)(\d+)和(\d+)，")
CLAIM = re.compile(r"(\d+)(大于|小于)(\d+)")
SEP = "、"
FORBIDDEN = set("。.；;：:!?！？,， \t")


def check_sorting_row(row, level, name, line_no, problems):
    def bad(msg):
        problems.append(f"{name}:{line_no} {level}: {msg}")

    nums = row.get("nums")
    if not isinstance(nums, list) or len(nums) != 3 or len(set(nums)) != 3:
        return bad("nums 缺失或不是三个互不相同的数")
    if level == "o1" and any(n > 9 for n in nums):
        bad("O1 的数字必须都是一位数")
    if level == "o2" and max(nums) < 10:
        bad("O2 至少要有一个两位数")

    triple = sorted(nums)
    if row.get("group") != f"{level}-" + "-".join(map(str, triple)):
        bad("group 不是按无序三元组生成")

    question = row["messages"][0]["content"]
    m = QUESTION.match(question)
    if not m:
        return bad(f"question 不符合模板：{question!r}")
    qnums = [int(m.group(i)) for i in (1, 2, 3)]
    direction = m.group(4)
    if sorted(qnums) != triple:
        bad(f"question 里的数字 {qnums} 与 nums {nums} 不是同一组")

    want = SEP.join(map(str, triple if direction == "从小到大" else triple[::-1]))
    if row.get("answer") != want:
        bad(f"answer={row.get('answer')!r} 与重算 {want!r} 不符")

    text = row["messages"][1]["content"]
    m = TARGET.match(text)
    if not m:
        return bad(f"目标不符合 proof 协议：{text!r}")
    chain, got = m.group("chain"), m.group("answer")
    if got != want:
        bad(f"答案字段 {got!r} 与重算 {want!r} 不符")
    if set(got) & FORBIDDEN:
        bad("答案字段含解析器禁止的字符")
    if want not in chain:
        bad(f"链尾没有写出排序结果 {want}")

    ordered = triple if direction == "从小到大" else triple[::-1]
    a, b, c = ordered
    want_pairs = [("先比", a, b), ("再比", a, c), ("最后比", b, c)]
    got_pairs = [(k, int(x), int(y)) for k, x, y in PAIR.findall(chain)]
    if got_pairs != want_pairs:
        bad(f"三对比较不对：{got_pairs}，应为 {want_pairs}")

    for x, op, y in CLAIM.findall(chain):
        x, y = int(x), int(y)
        real = "大于" if x > y else "小于" if x < y else "相等"
        if op != real:
            bad(f"链路里有不成立的比较 {x}{op}{y}")


def check_any_row(row, name, line_no, problems):
    text = row["messages"][1]["content"]
    m = TARGET.match(text)
    if not m:
        problems.append(f"{name}:{line_no} 目标不符合 proof 协议")
        return
    if not row.get("answer"):
        problems.append(f"{name}:{line_no} answer 为空")
    if m.group("answer") != row["answer"]:
        problems.append(f"{name}:{line_no} 答案字段与 answer 不一致")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/sorting/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, seen_ids, groups = [], set(), {}

    for path in sorted(root.glob("*-*.sorting.jsonl")):
        level, split = path.name[: -len(".sorting.jsonl")].split("-", 1)
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if row["id"] in seen_ids:
                problems.append(f"{path.name}:{line_no} id 重复：{row['id']}")
            seen_ids.add(row["id"])
            if level in ("o1", "o2"):
                check_sorting_row(row, level, path.name, line_no, problems)
            else:
                check_any_row(row, path.name, line_no, problems)
            groups.setdefault(level, {}).setdefault(split, set()).add(row.get("group"))
            oov = set()
            for msg in row["messages"]:
                oov.update(ch for ch in msg["content"] if ch not in vocab)
            if oov:
                problems.append(f"{path.name}:{line_no} 词表外字符：{''.join(sorted(oov))}")

    for level, splits in groups.items():
        overlap = splits.get("train", set()) & splits.get("dev", set())
        if overlap:
            problems.append(f"{level} 训练与开发共享 {len(overlap)} 组")

    if problems:
        print("\n".join(problems[:30]))
        print(f"共 {len(problems)} 个问题")
        raise SystemExit(1)
    for level, splits in sorted(groups.items()):
        print(
            f"{level}: train {len(splits.get('train', []))} 组 / dev {len(splits.get('dev', []))} 组，"
            "无泄漏，词表全覆盖"
        )


if __name__ == "__main__":
    main()
