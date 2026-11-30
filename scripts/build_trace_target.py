#!/usr/bin/env python3
"""把大小题的 assistant 目标从空壳换成可核验的推导链路。

原目标对所有题都是同一句"推导：根据已知信息判断；答案：X。"，不含任何信息。
这里按每条样本的 support 事实与查询方向生成具体推导，并区分单跳与多跳：

- 单跳、方向一致  -> "事实说甲比乙大，问甲比乙大吗，方向一致，所以是"
- 单跳、方向相反  -> "事实说甲比乙大，问乙比甲大吗，方向相反，所以否"
- 多跳            -> "事实说甲比乙大，乙比丙大，因此甲比丙大，问甲比丙大吗，方向一致，所以是"
- 事实里没有这一对 -> "已知信息里没有甲和乙的大小关系，所以无法确定"

只改 assistant 文本，question / answer / facts / support / 分组等元数据逐字保留。
"""

import argparse
import json
import re
from pathlib import Path

FACT = re.compile(r"^([一-龥]{1,3}球)比([一-龥]{1,3}球)大。$")


def chain_of(row):
    """按 support 顺序还原事实链，返回 (起点, 终点, 事实文本列表) 或 None。"""
    facts = row.get("facts") or []
    support = row.get("support") or []
    if not support:
        return None
    seq, texts, seen = [], [], set()
    for ref in support:
        try:
            index = int(ref[1:]) - 1
            fact = facts[index]
        except (ValueError, IndexError):
            return None
        m = FACT.match(fact)
        if not m or index in seen:
            return None
        seen.add(index)
        seq.append((m.group(1), m.group(2)))
        texts.append(fact)
    for i in range(len(seq) - 1):
        if seq[i][1] != seq[i + 1][0]:
            return None
    return seq[0][0], seq[-1][1], texts


def build_rationale(row):
    qa, qb, answer = row.get("query_a"), row.get("query_b"), row.get("answer")
    if answer == "无法确定":
        return f"推导：已知信息里没有{qa}和{qb}的大小关系，所以无法确定；答案：无法确定。"
    chain = chain_of(row)
    if chain is None:
        return f"推导：已知信息里没有{qa}和{qb}的大小关系，所以无法确定；答案：无法确定。"
    start, end, texts = chain
    premise = "事实说" + "，".join(t.rstrip("。").lstrip() for t in texts)
    conclusion = f"因此{start}比{end}大"
    if start == qa and end == qb:
        return f"推导：{premise}，{conclusion}，问{qa}比{qb}大吗，方向一致，所以是；答案：是。"
    if start == qb and end == qa:
        return f"推导：{premise}，{conclusion}，问{qa}比{qb}大吗，方向相反，所以否；答案：否。"
    return f"推导：已知信息里没有{qa}和{qb}的大小关系，所以无法确定；答案：无法确定。"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/reasoning-expansion/v4-all-kinds-v2/size-train.proof.jsonl")
    ap.add_argument("--out", default="data/reasoning-trace-target/v1/size-train.proof.jsonl")
    args = ap.parse_args()

    rows = [json.loads(line) for line in Path(args.src).read_text(encoding="utf-8").splitlines() if line.strip()]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stats = {"single": 0, "multi": 0, "unknown": 0, "mismatch": 0}
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            rationale = build_rationale(row)
            row["messages"][1]["content"] = rationale
            if row["answer"] == "无法确定":
                stats["unknown"] += 1
            elif "方向一致" in rationale or "方向相反" in rationale:
                stats["multi" if rationale.count("比") > 4 else "single"] += 1
            else:
                stats["mismatch"] += 1
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({"rows": len(rows), **stats, "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
