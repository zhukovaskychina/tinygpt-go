#!/usr/bin/env python3
"""离线核验数字比较课程 D1–D3：答案自洽、推导链路可复算、协议合法、切分无泄漏。

不训练、不推理，只读数据。核验失败时返回非零退出码，可直接当作训练前的门禁。

逐行检查：
  1. 元数据：task/category/group/question 与 num_a、num_b 一致
  2. 答案：由 num_a、num_b 独立重算，必须等于 answer 字段
  3. 协议：assistant 目标必须是 "推导：<链>；答案：<标签>。"，且 "；答案：" 恰好一次
     （训练器的 final-answer-weight 与评测端 ParseReasonAnswer 都依赖这个分隔符）
  4. 链路：链尾结论必须是 "<a><关系><b>"；分档再核验各自的推导前提
       D1 两个都是一位数；D2 数位多的那位是两位数、另一位是一位数；
       D3 十位不同时须写明两数十位并比较方向，十位相同时须转为比较个位
  5. 切分：train 与 dev 不共享任何无序数字对；id 不重复
  6. 词表：user/assistant 文本的每个字符都在统一词表内
"""

import argparse
import json
import re
from pathlib import Path

TARGET = re.compile(r"^推导：(?P<chain>.+)；答案：(?P<answer>[^。.；;：:!?！？,， \t]+)。$")


def rel(a, b):
    return "大于" if a > b else "小于" if a < b else "相等"


def check_row(row, level, path, line_no, problems):
    def bad(msg):
        problems.append(f"{path}:{line_no} {level}: {msg}")

    a, b = row.get("num_a"), row.get("num_b")
    if not isinstance(a, int) or not isinstance(b, int):
        return bad("num_a/num_b 缺失或不是整数")

    if row.get("task") != f"numeric-{level}" or row.get("category") != f"numeric-{level}":
        bad(f"task/category 应为 numeric-{level}")
    if row.get("group") != f"{level}-{min(a, b)}-{max(a, b)}":
        bad("group 不是按无序数字对生成")
    question = f"请比较{a}和{b}的大小。"
    if row.get("messages", [{}])[0].get("content") != question:
        bad(f"question 应为 {question}")

    want = rel(a, b)
    if row.get("answer") != want:
        bad(f"answer={row.get('answer')!r} 与重算结果 {want!r} 不符")

    text = row["messages"][1]["content"]
    m = TARGET.match(text)
    if not m:
        return bad(f"目标不符合 proof 协议：{text!r}")
    chain, got = m.group("chain"), m.group("answer")
    if got != want:
        bad(f"答案字段 {got!r} 与重算结果 {want!r} 不符")
    # 相等题的结论写的是"两个数相等"，大小题才写"<a><关系><b>"。
    tail = "两个数相等" if want == "相等" else f"{a}{want}{b}"
    if not chain.endswith(tail):
        bad(f"链尾结论不是 {tail}：{chain[-16:]!r}")

    if level == "d1":
        if not (0 <= a < 10 and 0 <= b < 10):
            bad("D1 数字超出 0–9")
        if "一位数" not in chain:
            bad("D1 未说明两者都是一位数")
        if a == b and "两个数相等" not in chain:
            bad("D1 相等题未写'两个数相等'")
    elif level == "d2":
        big, small = max(a, b), min(a, b)
        if not (10 <= big < 100 and 0 <= small < 10):
            bad("D2 必须恰好一个两位数、一个一位数")
        if not chain.startswith(f"{big}是两位数，{small}是一位数"):
            bad(f"D2 数位说明有误，应为 '{big}是两位数，{small}是一位数…'")
    elif level == "d3":
        if not (10 <= a < 100 and 10 <= b < 100):
            bad("D3 数字超出 10–99")
        ta, ua = divmod(a, 10)
        tb, ub = divmod(b, 10)
        if a == b:
            if f"十位都是{ta}" not in chain or "两个数相等" not in chain:
                bad("D3 相等题未写明十位相同且两数相等")
        elif ta != tb:
            for frag in (f"{a}的十位是{ta}", f"{b}的十位是{tb}", f"{ta}{rel(ta, tb)}{tb}"):
                if frag not in chain:
                    bad(f"D3 十位比较缺少片段 {frag!r}")
        else:
            if f"十位都是{ta}" not in chain or f"比个位：{ua}{rel(ua, ub)}{ub}" not in chain:
                bad("D3 十位相同但未写明'比个位'步骤")
    else:
        bad(f"未知档位 {level}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/numeric-compare/v1")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    problems, pairs, ids, report = [], {}, set(), {}

    for level in ("d1", "d2", "d3"):
        for split in ("train", "dev"):
            path = root / f"{level}-{split}.proof.jsonl"
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
            seen = {}
            oov = set()
            for i, row in enumerate(rows, 1):
                check_row(row, level, path.name, i, problems)
                if row.get("id") in ids:
                    problems.append(f"{path.name}:{i} 重复 id {row.get('id')}")
                ids.add(row.get("id"))
                key = (min(row["num_a"], row["num_b"]), max(row["num_a"], row["num_b"]))
                seen[key] = seen.get(key, 0) + 1
                for msg in row["messages"]:
                    oov.update(ch for ch in msg["content"] if ch not in vocab)
            # 不等对必须有正反两个问法；相等对只出一条，否则就是逐字重复样本。
            expect = {k: 1 if k[0] == k[1] else 2 for k in seen}
            wrong = [k for k, v in seen.items() if v != expect[k]]
            if wrong:
                problems.append(f"{path.name} 有 {len(wrong)} 个数字对条数不对（相等 1 条、不等 2 条）")
            if oov:
                problems.append(f"{path.name} 有 {len(oov)} 个词表外字符：{''.join(sorted(oov))}")
            pairs[(level, split)] = set(seen)
            counts = {}
            for row in rows:
                counts[row["answer"]] = counts.get(row["answer"], 0) + 1
            report[path.name] = {"rows": len(rows), "pairs": len(seen), "answers": counts}

    for level in ("d1", "d2", "d3"):
        leak = pairs[(level, "train")] & pairs[(level, "dev")]
        if leak:
            problems.append(f"{level} 训练/开发共享 {len(leak)} 个数字对（泄漏）")

    for name, r in report.items():
        print(f"{name:<28} rows={r['rows']:<6} pairs={r['pairs']:<5} {r['answers']}")

    if problems:
        print(f"\nFAIL: {len(problems)} 处问题")
        for p in problems[:40]:
            print("  -", p)
        return 1
    print("\nOK: 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
