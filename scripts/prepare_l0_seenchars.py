#!/usr/bin/env python3
"""L0 的中间档：**已见字符组成的新名字**。

现有的三档把两件事混在一起了：

| 档 | 名字是训练里的吗 | 字符是训练里的吗 |
|---|---|---|
| train | 是 | 是 |
| dev-same | 是（新组合） | 是 |
| dev-new | 否 | **否**（紫橙灰黑从没出现过） |

所以 dev-new 的 0% 可能来自"字符没学过"，也可能来自"名字没学过"。这一档把它们分开：
名字是新字符串，但每个字符都在训练实体的名字里出现过。

- 训练实体：`甲球`…`黄球`（单字 + 球，12 个）
- 本档实体：`甲乙球`、`丙丁球`…（双字 + 球，8 个），字符串全新，字符全部见过

零样本评测即可，不需要重新训练：如果这一档明显高于 dev-new，说明模型学的是"球前面那个位置
是实体名"这个槽位，之前 0% 是字符没覆盖；如果也接近 0，说明它记的是完整字符串，
下一步要改的是实体表示，不是数据。
"""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

SEEN_CHARS = "甲乙丙丁戊己庚辛红蓝绿黄"
NEW_NAMES = ["甲乙", "丙丁", "戊己", "庚辛", "红蓝", "绿黄", "甲红", "乙蓝"]


def ball(n):
    return n + "球"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-entities/v1")
    args = ap.parse_args()
    root = Path(args.out)
    vocab = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))

    pairs = list(itertools.combinations(NEW_NAMES, 2))
    files = {}

    t01, t02 = [], []
    for a, b in pairs:
        x, y = ball(a), ball(b)
        for first, second in ((x, y), (y, x)):
            q = f"{first}比{second}大。这句话里比较的是哪两个？"
            t01.append({
                "id": f"l0-t01-seenchars-{first}-{second}",
                "category": "l0-t01", "task": "l0-t01", "difficulty": "seen-chars",
                "question": q, "answer": f"{first}和{second}",
                "group": f"l0-t01-seenchars-{a}-{b}", "scene_group": f"l0-t01-seenchars-{a}-{b}",
                "source": "project-original", "source_version": "l0-entities-v1",
                "license": "project-original; generated for the entity/relation curriculum",
                "messages": [{"role": "user", "content": q},
                             {"role": "assistant", "content": f"答案：{first}和{second}。"}],
            })
        for fact_a, fact_b in ((x, y), (y, x)):
            q = f"{fact_a}比{fact_b}大。谁更大？"
            t02.append({
                "id": f"l0-t02-seenchars-{fact_a}-{fact_b}",
                "category": "l0-t02", "task": "l0-t02", "difficulty": "seen-chars",
                "question": q, "answer": fact_a,
                "group": f"l0-t02-seenchars-{a}-{b}", "scene_group": f"l0-t02-seenchars-{a}-{b}",
                "source": "project-original", "source_version": "l0-entities-v1",
                "license": "project-original; generated for the entity/relation curriculum",
                "messages": [{"role": "user", "content": q},
                             {"role": "assistant", "content": f"答案：{fact_a}。"}],
            })

    oov = set()
    for name, rows in (("t01-dev-seenchars", t01), ("t02-dev-seenchars", t02)):
        path = root / f"{name}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                oov |= {ch for ch in r["question"] + r["messages"][1]["content"] if ch not in vocab}
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        files[name] = {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        print(f"{path}  rows={len(rows)}")

    # 自检：所有名字的字符都必须来自训练实体
    all_chars = set()
    for n in NEW_NAMES:
        all_chars |= set(n)
    extra = all_chars - set(SEEN_CHARS)
    print("名字用到的字符:", "".join(sorted(all_chars)), "| 训练未出现过:", "".join(sorted(extra)) or "无")
    print("OOV:", "".join(sorted(oov)) if oov else 0)
    if extra or oov:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
