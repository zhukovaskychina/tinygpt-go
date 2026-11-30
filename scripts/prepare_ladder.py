#!/usr/bin/env python3
"""生成能力阶梯数据：L1 单实体匹配、L2 双实体顺序无关、L3 顺序敏感。

三级共用同一套实体名、同一问句模板、同一 proof 目标和同样的三分类比例，
唯一变化的是"需要同时绑定几个实体、是否区分顺序"：

  L1  一条事实一个实体，问该实体的属性       -> 只需单实体查找
  L2  一条事实两个实体，问两者是否同组       -> 需双实体绑定，顺序无关
  L3  一条事实两个实体，问大小方向           -> 需双实体绑定且区分顺序

训练/开发按场景隔离、实体完全共享。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

ENTITIES = ["甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球"]
COLORS = ["红色", "蓝色", "绿色", "黄色", "白色", "黑色"]
PREFIX = "请根据已知信息回答。"
ANSWER = "推导：根据已知信息判断；答案：{}。"


def row(scene_id, task, question, answer, facts, support, depth, query):
    return {
        "id": f"{scene_id}-{hashlib.sha256((scene_id + '|' + question).encode()).hexdigest()[:16]}",
        "category": task,
        "task": task,
        "difficulty": "basic",
        "question": question,
        "answer": answer,
        "group": scene_id,
        "scene_group": scene_id,
        "source": "project-original",
        "source_version": "ladder-v1",
        "license": "project-original; generated for the capability ladder diagnostic",
        "facts": facts,
        "rules": [],
        "support": support,
        "proof_depth": depth,
        "distractor_count": max(0, len(facts) - len(support or [])),
        "template": 0,
        "template_family": "question-0",
        "split": "train" if "train" in scene_id else "dev",
        "query_a": query[0],
        "query_b": query[1],
        "query_negated": False,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(answer)},
        ],
    }


def l1_scene(rng, scene_id):
    e1, e2, e3 = rng.sample(ENTITIES, 3)
    p1, p2 = rng.sample(COLORS, 2)
    facts = [f"{e1}是{p1}。", f"{e2}是{p2}。"]
    rule = "每个球只有一个色。"
    base = f"{PREFIX}{rule}" + "".join(facts)
    out = [
        (f"{base}{e1}是{p1}吗？", "是", ["f1"], 1, (e1, p1)),
        (f"{base}{e2}是{p2}吗？", "是", ["f2"], 1, (e2, p2)),
        (f"{base}{e1}是{p2}吗？", "否", ["f1"], 1, (e1, p2)),
        (f"{base}{e2}是{p1}吗？", "否", ["f2"], 1, (e2, p1)),
        (f"{base}{e3}是{p1}吗？", "无法确定", None, 0, (e3, p1)),
        (f"{base}{e3}是{p2}吗？", "无法确定", None, 0, (e3, p2)),
    ]
    return [row(scene_id, "ladder-l1", q, a, facts, s, d, query) for q, a, s, d, query in out]


def l2_scene(rng, scene_id):
    e1, e2, e3, e4 = rng.sample(ENTITIES, 4)
    facts = [f"{e1}和{e2}在同一个地方。", f"{e1}和{e3}不在同一个地方。"]
    base = PREFIX + "".join(facts)
    out = [
        (f"{base}{e2}和{e1}在同一个地方吗？", "是", ["f1"], 1, (e2, e1)),
        (f"{base}{e1}和{e2}在同一个地方吗？", "是", ["f1"], 1, (e1, e2)),
        (f"{base}{e3}和{e1}在同一个地方吗？", "否", ["f2"], 1, (e3, e1)),
        (f"{base}{e1}和{e3}在同一个地方吗？", "否", ["f2"], 1, (e1, e3)),
        (f"{base}{e2}和{e4}在同一个地方吗？", "无法确定", None, 0, (e2, e4)),
        (f"{base}{e4}和{e3}在同一个地方吗？", "无法确定", None, 0, (e4, e3)),
    ]
    return [row(scene_id, "ladder-l2", q, a, facts, s, d, query) for q, a, s, d, query in out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/reasoning-ladder/v1")
    ap.add_argument("--train-scenes", type=int, default=200)
    ap.add_argument("--dev-scenes", type=int, default=64)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "entities": ENTITIES, "splits": {}}

    for level, gen in (("l1", l1_scene), ("l2", l2_scene)):
        for split, count in (("train", args.train_scenes), ("dev", args.dev_scenes)):
            rows = []
            for i in range(count):
                rows.extend(gen(rng, f"ladder-{level}-{split}-{i:04d}"))
            path = root / f"{level}-{split}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for item in rows:
                    fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            answers = {}
            for item in rows:
                answers[item["answer"]] = answers.get(item["answer"], 0) + 1
            manifest["splits"][path.name] = {
                "rows": len(rows),
                "scenes": count,
                "answers": answers,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(path, len(rows), answers)

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
