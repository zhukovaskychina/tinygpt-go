#!/usr/bin/env python3
"""生成大小题的最小反事实对与方向对照数据。

每个"组"固定一对实体、一组干扰事实，包含四条成对出现的样本：

  W1: A比B大  ── 问 A比B大吗 → 是
                问 B比A大吗 → 否
  W2: B比A大  ── 问 A比B大吗 → 否
                问 B比A大吗 → 是

同一问句在不同事实下答案相反（最小反事实），同一事实在不同问句下答案相反
（方向对照）。因为四条互为一组，模型无法靠"实体名→答案"或"整组事实→答案"过关，
只能在训练内学到"读事实、判方向"。

另加一条无法确定样本：查询一对在这组事实中没有直接关系的实体。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

ENTITIES = ["甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球"]
PREFIX = "请根据已知信息回答。"
ANSWER = "推导：根据已知信息判断；答案：{}。"


def build_row(scene, suffix, question, answer, facts, support, depth, qa, qb):
    # group 必须是 5 行一组的场景键；世界/未知只是该场景内的子行，写进 id。
    return {
        "id": f"{scene}-{suffix}-{hashlib.sha256((scene + suffix + '|' + question).encode()).hexdigest()[:16]}",
        "category": "cf-size",
        "task": "cf-size",
        "difficulty": "basic",
        "question": question,
        "answer": answer,
        "group": scene,
        "scene_group": scene,
        "source": "project-original",
        "source_version": "counterfactual-pairs-v1",
        "license": "project-original; generated for the minimal-counterfactual diagnostic",
        "facts": facts,
        "rules": [],
        "support": support,
        "proof_depth": depth,
        "distractor_count": max(0, len(facts) - 1) if support else len(facts),
        "template": 0,
        "template_family": "question-0",
        "query_a": qa,
        "query_b": qb,
        "query_negated": False,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(answer)},
        ],
    }


def scene_rows(rng, group, a, b, distractors):
    names = [x for x in ENTITIES if x not in (a, b)]
    others = rng.sample(names, 2)
    facts_plain = [f"{x}比{y}大。" for x, y in distractors]
    rows = []
    for world, (x, y, ans_q1, ans_q2) in enumerate(
        [(a, b, "是", "否"), (b, a, "否", "是")]
    ):
        facts = [f"{x}比{y}大。"] + facts_plain
        support = ["f1"]
        q1 = f"{a}比{b}大吗？"
        q2 = f"{b}比{a}大吗？"
        base = PREFIX + "".join(facts)
        rows.append(build_row(group, f"w{world}", base + q1, ans_q1, facts, support, 1, a, b))
        rows.append(build_row(group, f"w{world}", base + q2, ans_q2, facts, support, 1, b, a))
    # 无法确定：查询一对只在干扰事实里出现、且彼此没有直接关系的实体。
    facts = [f"{a}比{b}大。"] + facts_plain
    base = PREFIX + "".join(facts)
    u = f"{others[0]}比{others[1]}大吗？"
    rows.append(build_row(group, "u", base + u, "无法确定", facts, None, 0, others[0], others[1]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/reasoning-counterfactual/v1")
    ap.add_argument("--variants", type=int, default=18)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    pairs = [(a, b) for i, a in enumerate(ENTITIES) for b in ENTITIES[i + 1 :]]
    rng.shuffle(pairs)
    split_at = int(len(pairs) * 0.8)
    splits = {"train": pairs[:split_at], "dev": pairs[split_at:]}

    manifest = {"seed": args.seed, "variants": args.variants, "splits": {}}
    for name, group_pairs in splits.items():
        rows = []
        for a, b in group_pairs:
            for v in range(args.variants):
                cand = [(x, y) for x, y in pairs if x not in (a, b) and y not in (a, b)]
                if len(cand) < 2:
                    continue
                distract = rng.sample(cand, 2)
                rows.extend(scene_rows(rng, f"cf-{name}-{a}-{b}-{v:02d}", a, b, distract))
        path = root / f"{name}.proof.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        answers = {}
        groups = set()
        for row in rows:
            answers[row["answer"]] = answers.get(row["answer"], 0) + 1
            groups.add(row["group"])
        manifest["splits"][path.name] = {
            "rows": len(rows),
            "groups": len(groups),
            "answers": answers,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(path, len(rows), answers, "groups", len(groups))

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
