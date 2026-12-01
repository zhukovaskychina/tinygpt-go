#!/usr/bin/env python3
"""离线核验分支课程：协议、答案、分支前提、显式中间量、切分泄漏、词表覆盖。

不训练、不推理，只读数据；失败返回非零，作为上 GPU 前的门禁。

与 D1–D3 核验器的区别：这里**必须**检查"十位相等 / 十位不同"这句判断是否写出来，
因为这条课程的全部意义就是把分支依据显式化。缺了它，课程退化成原来的形状。
"""

import argparse
import json
import re
from pathlib import Path

TARGET = re.compile(r"^推导：(?P<chain>.+)；答案：(?P<answer>[^。.；;：:!?！？,， \t]+)。$")


def rel(a, b):
    return "大于" if a > b else "小于" if a < b else "相等"


def expected(a, b):
    """返回 (分支, 必须出现的片段列表, 链尾结论)。"""
    ta, ua = divmod(a, 10)
    tb, ub = divmod(b, 10)
    if ta == tb and ua == ub:
        return "equal", [
            f"{a}和{b}的十位都是{ta}", "十位相等",
            f"个位都是{ua}", "两个数完全一样",
        ], f"所以{a}等于{b}"
    if ta == tb:
        return "same-tens", [
            f"{a}和{b}的十位都是{ta}", "十位相等",
            f"{a}的个位是{ua}", f"{b}的个位是{ub}", f"{ua}{rel(ua, ub)}{ub}",
        ], f"所以{a}{rel(a, b)}{b}"
    return "diff-tens", [
        f"{a}的十位是{ta}", f"{b}的十位是{tb}", "十位不同",
        f"{ta}{rel(ta, tb)}{tb}", "十位大的数大",
    ], f"所以{a}{rel(a, b)}{b}"


def check_row(row, name, line_no, problems):
    def bad(msg):
        problems.append(f"{name}:{line_no} {msg}")

    a, b = row.get("num_a"), row.get("num_b")
    if not isinstance(a, int) or not isinstance(b, int) or not (10 <= a < 100 and 10 <= b < 100):
        return bad("num_a/num_b 必须是 10–99 的整数")

    if row.get("task") != "numeric-branch" or row.get("category") != "numeric-branch":
        bad("task/category 应为 numeric-branch")
    if row.get("group") != f"nb-{min(a, b)}-{max(a, b)}":
        bad("group 不是按无序数字对生成")
    question = f"请比较 {a} 和 {b} 的大小。"
    if row.get("messages", [{}])[0].get("content") != question:
        bad(f"question 应为 {question}")

    label = "相等" if a == b else rel(a, b)
    if row.get("answer") != label:
        bad(f"answer={row.get('answer')!r} 与重算结果 {label!r} 不符")

    text = row["messages"][1]["content"]
    m = TARGET.match(text)
    if not m:
        return bad(f"目标不符合 proof 协议：{text!r}")
    chain, got = m.group("chain"), m.group("answer")
    if got != label:
        bad(f"答案字段 {got!r} 与重算结果 {label!r} 不符")

    branch, frags, tail = expected(a, b)
    if row.get("branch") != branch:
        bad(f"branch={row.get('branch')!r} 应为 {branch!r}")
    if row.get("difficulty") != branch:
        bad("difficulty 应等于 branch")
    for frag in frags:
        if frag not in chain:
            bad(f"缺少片段 {frag!r}")
    if not chain.endswith(tail):
        bad(f"链尾结论不是 {tail!r}：{chain[-20:]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/numeric-branch/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, pairs, ids, report = [], {}, set(), {}

    for split in ("train", "dev"):
        path = root / f"{split}.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        seen, oov = {}, set()
        for i, row in enumerate(rows, 1):
            check_row(row, path.name, i, problems)
            if row.get("id") in ids:
                problems.append(f"{path.name}:{i} 重复 id {row.get('id')}")
            ids.add(row.get("id"))
            key = (min(row["num_a"], row["num_b"]), max(row["num_a"], row["num_b"]))
            seen[key] = seen.get(key, 0) + 1
            for msg in row["messages"]:
                oov.update(ch for ch in msg["content"] if ch not in vocab)
        expect = {k: 1 if k[0] == k[1] else 2 for k in seen}
        wrong = [k for k, v in seen.items() if v != expect[k]]
        if wrong:
            problems.append(f"{path.name} 有 {len(wrong)} 个数字对条数不对（相等 1 条、不等 2 条）")
        if oov:
            problems.append(f"{path.name} 有 {len(oov)} 个词表外字符：{''.join(sorted(oov))}")
        pairs[split] = set(seen)
        branches, labels = {}, {}
        for row in rows:
            branches[row["branch"]] = branches.get(row["branch"], 0) + 1
            labels[row["answer"]] = labels.get(row["answer"], 0) + 1
        report[path.name] = {"rows": len(rows), "pairs": len(seen),
                             "branches": branches, "answers": labels}

    leak = pairs["train"] & pairs["dev"]
    if leak:
        problems.append(f"训练/开发共享 {len(leak)} 个数字对（泄漏）")

    for name, r in report.items():
        print(f"{name:<22} rows={r['rows']:<6} pairs={r['pairs']:<5} "
              f"branches={r['branches']} answers={r['answers']}")

    if problems:
        print(f"\nFAIL: {len(problems)} 处问题")
        for p in problems[:40]:
            print("  -", p)
        return 1
    print("\nOK: 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
