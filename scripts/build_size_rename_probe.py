#!/usr/bin/env python3
"""阶段 2 诊断探针：结构不变，只把实体名换成互不包含的颜色名。

起因：size 开发集上连"问句与某条事实逐字相同"的题都只有 43.8%（32 题里 14 题），
说明模型连"把问句里的两个名字对到事实里的两个位置"这一步都没做成。
现有实体是 8 个基础名 + 8 个"小X球"（`甲球` 与 `小甲球` 是两个实体，只差一个前缀字），
对字符级模型来说这是最难的一种命名。

本脚本做单变量对照：事实条数、干扰项、support、答案、分组、切分全部逐字保留，
只把 16 个实体名按固定双射换成 16 个颜色名（红球/蓝球/…），任何名称都不包含另一个。

产物用于"同一任务、同一预算、只换命名"的对照。若换名后开发集明显上升，
说明瓶颈是实体绑定而不是方向推理，阶段 2 的课程应该先改命名方案。
"""

import argparse
import json
import re
from pathlib import Path

OLD = [
    "甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球",
    "小甲球", "小乙球", "小丙球", "小丁球", "小戊球", "小己球", "小庚球", "小辛球",
]
NEW = [
    "红球", "蓝球", "绿球", "黄球", "紫球", "橙球", "灰球", "黑球",
    "青球", "白球", "金球", "银球", "棕球", "粉球", "褐球", "彩球",
]
MAP = dict(zip(OLD, NEW))
# 长的先替换，避免"小甲球"被"甲球"的规则先吃掉
ORDERED = sorted(MAP, key=len, reverse=True)
RESIDUAL = re.compile("|".join(ORDERED))


def rename(text):
    if not text:
        return text
    for old in ORDERED:
        text = text.replace(old, MAP[old])
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/reasoning-expansion/v4-all-kinds-v2")
    ap.add_argument("--out", default="data/size-rename/v1")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "dev"):
        src = Path(args.src) / f"size-{split}.proof.jsonl"
        rows = [json.loads(line) for line in src.read_text(encoding="utf-8").splitlines() if line.strip()]
        renamed = 0
        for row in rows:
            for key in ("question", "query_a", "query_b"):
                if isinstance(row.get(key), str) and RESIDUAL.search(row[key]):
                    row[key] = rename(row[key])
                    renamed += 1
            if row.get("facts"):
                row["facts"] = [rename(f) for f in row["facts"]]
            for msg in row.get("messages") or []:
                if RESIDUAL.search(msg["content"]):
                    msg["content"] = rename(msg["content"])
            row["source_version"] = "size-rename-v1"
        dest = out / f"size-{split}.proof.jsonl"
        with open(dest, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{dest}  rows={len(rows)} renamed_fields={renamed}")


if __name__ == "__main__":
    main()
