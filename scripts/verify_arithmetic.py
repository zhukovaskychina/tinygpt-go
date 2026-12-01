#!/usr/bin/env python3
"""离线核验算术课程 A0/A1/A2/S0/S1/S2：答案、竖式链路、分档前提、切分与词表。

不训练、不推理，只读数据；有问题返回非零退出码，可直接当训练前门禁。
"""

import argparse
import json
import re
from pathlib import Path

TARGET = re.compile(r"^推导：(?P<chain>.+)；答案：(?P<answer>[^。.；;：:!?！？,， \t]+)。$")


def expected_chain(tier, a, b):
    """按小学竖式顺序返回必须出现的片段列表，最后一项是结论。"""
    u, t = a % 10, a // 10
    if tier == "a0":
        return [f"个位{u}加{b}等于{u + b}", "没有进位", f"十位{t}不变"]
    if tier == "a1":
        s = u + b
        return [f"个位{u}加{b}等于{s}", "满十进一", f"写{s % 10}", f"十位{t}加1等于{t + 1}"]
    if tier == "a2":
        ub, tb = b % 10, b // 10
        s = u + ub
        return [f"个位{u}加{ub}等于{s}", "满十进一", f"写{s % 10}", f"十位{t}加{tb}再加1等于{t + tb + 1}"]
    if tier == "s0":
        return [f"个位{u}减{b}等于{u - b}", "不退位", f"十位{t}不变"]
    if tier == "s1":
        return [f"个位{u}减{b}不够减", "从十位借1", f"{u + 10}减{b}等于{u + 10 - b}", f"十位{t}借走1剩{t - 1}"]
    if tier == "s2":
        ub, tb = b % 10, b // 10
        return [
            f"个位{u}减{ub}不够减",
            "从十位借1",
            f"{u + 10}减{ub}等于{u + 10 - ub}",
            f"十位{t}借走1剩{t - 1}",
            f"{t - 1}减{tb}等于{t - tb - 1}",
        ]
    raise AssertionError(tier)


def precondition(tier, a, b):
    """分档前提：A1 必须进位、S1 必须退位，否则档位名不副实。"""
    u = a % 10
    ub = b % 10
    return {
        "a0": u + b < 10,
        "a1": u + b >= 10,
        "a2": u + ub >= 10,
        "s0": a > b and u >= b,
        "s1": a > b and u < b,
        "s2": a > b and u < ub,
    }[tier]


def check_row(row, tier, path, line_no, problems):
    def bad(msg):
        problems.append(f"{path}:{line_no} {tier}: {msg}")

    a, b, op = row.get("num_a"), row.get("num_b"), row.get("op")
    if not isinstance(a, int) or not isinstance(b, int) or op not in ("+", "-"):
        return bad("num_a/num_b/op 缺失或非法")
    word = "加" if op == "+" else "减"
    result = a + b if op == "+" else a - b
    if result < 0:
        return bad(f"结果为负：{a}{op}{b}")

    if row.get("task") != f"arith-{tier}" or row.get("category") != f"arith-{tier}":
        bad(f"task/category 应为 arith-{tier}")
    if not precondition(tier, a, b):
        bad("不满足本档的进位/退位前提")
    if row.get("group") != f"{tier}-{min(a, b)}-{max(a, b)}":
        bad("group 与操作数不一致")
    question = f"请计算{a}{word}{b}。"
    if row.get("messages", [{}])[0].get("content") != question:
        bad(f"question 应为 {question}")
    if row.get("answer") != str(result):
        bad(f"answer={row.get('answer')!r}，重算为 {result}")

    text = row["messages"][1]["content"]
    m = TARGET.match(text)
    if not m:
        return bad(f"目标不符合 proof 协议：{text!r}")
    chain, got = m.group("chain"), m.group("answer")
    if got != str(result):
        bad(f"答案字段 {got!r}，重算为 {result}")
    for frag in expected_chain(tier, a, b):
        if frag not in chain:
            bad(f"链路缺少片段 {frag!r}")
    if not chain.endswith(f"所以{a}{word}{b}等于{result}"):
        bad(f"链尾结论应为 '所以{a}{word}{b}等于{result}'：{chain[-20:]!r}")


MUL_QUESTION = re.compile(r"^请计算(\d+)乘(\d+)。$")


def check_m1(row, path, line_no, problems):
    """九九表档位由并行会话加入，schema 与 A/S 档不同：没有 num_a/num_b，
    操作数只能从题面解析，推导只有一句 "a乘b等于r"。"""
    def bad(msg):
        problems.append(f"{path}:{line_no} m1: {msg}")

    q = row.get("messages", [{}])[0].get("content", "")
    m = MUL_QUESTION.match(q)
    if not m:
        return bad(f"题面不是 '请计算a乘b。'：{q!r}")
    a, b = int(m.group(1)), int(m.group(2))
    if row.get("answer") != str(a * b):
        bad(f"answer={row.get('answer')!r}，重算为 {a * b}")
    text = row["messages"][1]["content"]
    t = TARGET.match(text)
    if not t:
        return bad(f"目标不符合 proof 协议：{text!r}")
    if t.group("answer") != str(a * b):
        bad(f"答案字段 {t.group('answer')!r}，重算为 {a * b}")
    if f"{a}乘{b}等于{a * b}" not in t.group("chain"):
        bad(f"链路没有写出 {a}乘{b}等于{a * b}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/arithmetic-two-digit/v1")
    ap.add_argument("--m1-root", default="data/arithmetic/v1",
                    help="九九表档位所在目录（一位数课程与两位数课程分开存放）")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, keys, ids, report = [], {}, set(), {}

    for tier in ("a0", "a1", "a2", "s0", "s1", "s2"):
        for split in ("train", "dev"):
            path = root / f"{tier}-{split}.proof.jsonl"
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
            seen, oov = set(), set()
            for i, row in enumerate(rows, 1):
                check_row(row, tier, path.name, i, problems)
                if row.get("id") in ids:
                    problems.append(f"{path.name}:{i} 重复 id {row.get('id')}")
                ids.add(row.get("id"))
                seen.add((min(row["num_a"], row["num_b"]), max(row["num_a"], row["num_b"])))
                for msg in row["messages"]:
                    oov.update(ch for ch in msg["content"] if ch not in vocab)
            if oov:
                problems.append(f"{path.name} 有 {len(oov)} 个词表外字符：{''.join(sorted(oov))}")
            keys[(tier, split)] = seen
            report[path.name] = (len(rows), len(seen))

    tiers = ["a0", "a1", "a2", "s0", "s1", "s2"]
    m1_root = Path(args.m1_root)
    if (m1_root / "m1-train.proof.jsonl").exists():
        tiers.append("m1")
        for split in ("train", "dev"):
            path = m1_root / f"m1-{split}.proof.jsonl"
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
            seen, oov = set(), set()
            for i, row in enumerate(rows, 1):
                check_m1(row, path.name, i, problems)
                if row.get("id") in ids:
                    problems.append(f"{path.name}:{i} 重复 id {row.get('id')}")
                ids.add(row.get("id"))
                m = MUL_QUESTION.match(row["messages"][0]["content"])
                if m:
                    a, b = int(m.group(1)), int(m.group(2))
                    seen.add((min(a, b), max(a, b)))
                for msg in row["messages"]:
                    oov.update(ch for ch in msg["content"] if ch not in vocab)
            if oov:
                problems.append(f"{path.name} 有 {len(oov)} 个词表外字符：{''.join(sorted(oov))}")
            keys[("m1", split)] = seen
            report[path.name] = (len(rows), len(seen))

    for tier in tiers:
        leak = keys[(tier, "train")] & keys[(tier, "dev")]
        if leak:
            problems.append(f"{tier} 训练/开发共享 {len(leak)} 个操作数对（泄漏）")

    for name, (rows, pairs) in report.items():
        print(f"{name:<26} rows={rows:<6} unordered_pairs={pairs}")

    if problems:
        print(f"\nFAIL: {len(problems)} 处问题")
        for p in problems[:40]:
            print("  -", p)
        return 1
    print("\nOK: 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
