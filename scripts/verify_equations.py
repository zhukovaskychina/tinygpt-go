#!/usr/bin/env python3
"""离线核验方程课程 E1–E5，并可对模型生成结果做逐步验算。

两种用法：

1. 默认（无参数）：核验 `data/equations/v1/` 的数据——重算解、核验每一步中间等式、
   核验代回值、核验 answer 字段与方程协议的 `x=N` 形式、检查切分与词表。

2. `--score <raw.json>`：给 `eval-reasoning -answer-format equation` 的原始输出打分。
   不只比字符串，还做两件额外的事：
     - 把预测解代回原方程，验算是否成立；
     - 把生成文本里每一个 "…等于…" 中间等式代入预测解求值，逐步验算。
   最终"正确"要求 **答案正确且每一步都成立**，避免"答案蒙对但步骤错"被算对。

   分档报告：逐题答案正确率、代回成立率、步骤全对率、答案且步骤全对率。
"""

import argparse
import json
import re
from pathlib import Path

PROTOCOL = re.compile(r"^推导：(?P<chain>.+)；答案：x=(?P<x>-?\d+)。$")
ALLOWED = set("0123456789x加减()")


class ExprError(ValueError):
    pass


class Parser:
    """只认 [数字][x]、括号、加/减 的极小表达式解析器，避免对生成文本用 eval。"""

    def __init__(self, text, x):
        self.s = text.replace(" ", "")
        self.i = 0
        self.x = x

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def expr(self):
        v = self.term()
        while self.peek() in ("加", "减"):
            op = self.s[self.i]
            self.i += 1
            r = self.term()
            v = v + r if op == "加" else v - r
        return v

    def term(self):
        c = self.peek()
        if c == "(":
            self.i += 1
            v = self.expr()
            if self.peek() != ")":
                raise ExprError("缺少右括号")
            self.i += 1
            return v
        if c == "x":
            self.i += 1
            return self.x
        start = self.i
        while self.peek().isdigit():
            self.i += 1
        if start == self.i:
            raise ExprError(f"意外字符 {c!r}")
        n = int(self.s[start:self.i])
        if self.peek() == "x":
            self.i += 1
            return n * self.x
        if self.peek() == "(":
            self.i += 1
            v = self.expr()
            if self.peek() != ")":
                raise ExprError("缺少右括号")
            self.i += 1
            return n * v
        return n


def evaluate(text, x):
    if not text or any(ch not in ALLOWED for ch in text):
        raise ExprError(f"非法字符：{text!r}")
    p = Parser(text, x)
    v = p.expr()
    if p.i != len(p.s):
        raise ExprError(f"未解析完：{text!r}")
    return v


def step_statements(chain):
    """把链路拆成一个个 "左等于右" 的等式，跳过没有等号的步骤描述。"""
    out = []
    for sentence in chain.split("。"):
        if "：" in sentence:
            sentence = sentence.split("：")[-1]
        if sentence.count("等于") != 1:
            continue
        lhs, rhs = sentence.split("等于")
        out.append((lhs, rhs))
    return out


def check_steps(chain, x):
    """返回 (是否全部成立, 失败明细)。"""
    for lhs, rhs in step_statements(chain):
        try:
            if evaluate(lhs, x) != evaluate(rhs, x):
                return False, f"{lhs}等于{rhs}"
        except ExprError as exc:
            return False, f"{lhs}等于{rhs}（{exc}）"
    return True, ""


def expected(tier, params):
    """由参数独立重算解与代回左右值。"""
    if tier == "e1":
        a, b = params
        return b - a, (b, b)
    if tier == "e2":
        a, x = params
        return x, (a * x, a * x)
    if tier == "e3":
        a, x, c = params
        return x, (a * x + c, a * x + c)
    if tier == "e4":
        a, x, c = params
        return x, (a * (x + c), a * (x + c))
    if tier == "e5":
        a, c, x, b = params
        return x, (a * x + b, c * x + (a - c) * x + b)
    raise AssertionError(tier)


def verify_dataset(root, vocab):
    problems, ids, fails = [], set(), []
    for tier in ("e1", "e2", "e3", "e4", "e5"):
        keys = {}
        for split in ("train", "dev"):
            path = root / f"{tier}-{split}.equation.jsonl"
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
            seen, oov = set(), set()
            for i, row in enumerate(rows, 1):
                tag = f"{path.name}:{i}"
                if row["id"] in ids:
                    fails.append(f"{tag} 重复 id")
                ids.add(row["id"])
                x, (lhs, rhs) = expected(tier, row["params"])
                if lhs != rhs:
                    fails.append(f"{tag} 代回不成立 {lhs}!={rhs}")
                if row["verify"] != {"lhs": lhs, "rhs": rhs}:
                    fails.append(f"{tag} verify 字段与重算不符")
                if row["answer"] != f"x={x}":
                    fails.append(f"{tag} answer 应为 x={x}")
                m = PROTOCOL.match(row["messages"][1]["content"])
                if not m:
                    fails.append(f"{tag} 目标不符合方程协议")
                    continue
                if int(m.group("x")) != x:
                    fails.append(f"{tag} 答案字段 x 值不对")
                ok, detail = check_steps(m.group("chain"), x)
                if not ok:
                    fails.append(f"{tag} 步骤验算失败：{detail}")
                seen.add(tuple(row["params"]))
                for msg in row["messages"]:
                    oov.update(ch for ch in msg["content"] if ch not in vocab)
            if oov:
                fails.append(f"{path.name} 词表外字符：{''.join(sorted(oov))}")
            keys[split] = seen
        leak = keys["train"] & keys["dev"]
        if leak:
            fails.append(f"{tier} 训练/开发共享 {len(leak)} 个参数组")
        problems.append((tier, len(keys["train"]), len(keys["dev"])))

    for tier, n_train, n_dev in problems:
        print(f"{tier}  train={n_train:<5} dev={n_dev}")
    if fails:
        print(f"\nFAIL: {len(fails)} 处问题")
        for f in fails[:40]:
            print("  -", f)
        return 1
    print("\nOK: 全部通过")
    return 0


def score(raw_path):
    data = json.loads(Path(raw_path).read_text(encoding="utf-8"))
    buckets = {}
    for r in data["results"]:
        case = r["case"]
        tier = case["task"].split("/")[-1].removeprefix("equation-")
        b = buckets.setdefault(tier, {"n": 0, "answer": 0, "sub": 0, "steps": 0, "both": 0})
        b["n"] += 1
        text = r.get("generated", "")
        m = PROTOCOL.match(text)
        if not m:
            continue
        x = int(m.group("x"))
        answer_ok = r.get("predicted") == case["answer"]
        sub_ok = check_steps(case["question"].replace("，求x。", ""), x)[0]
        steps_ok = check_steps(m.group("chain"), x)[0]
        b["answer"] += answer_ok
        b["sub"] += sub_ok
        b["steps"] += steps_ok
        b["both"] += answer_ok and steps_ok
    print(f"{'档':<6}{'题数':>6}{'答案正确':>10}{'代回成立':>10}{'步骤全对':>10}{'两者都对':>10}")
    for tier in sorted(buckets):
        b = buckets[tier]
        print(
            f"{tier:<6}{b['n']:>6}{b['answer']:>10}{b['sub']:>10}{b['steps']:>10}{b['both']:>10}"
        )
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/equations/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    ap.add_argument("--score", default="", help="eval-reasoning 的 raw.json；给定时只做打分")
    args = ap.parse_args()
    if args.score:
        return score(args.score)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    return verify_dataset(Path(args.root), vocab)


if __name__ == "__main__":
    raise SystemExit(main())
