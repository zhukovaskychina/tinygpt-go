#!/usr/bin/env python3
"""v4 多模板版：每个训练实体见 2 种问法，dev-same 用 2 种留出问法，dev-new 用 4 种训练问法。

保持 v3 的 `原文：{fact}\n问题：{instruction}` 边界；不修改 v1/v2/v3。
"""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_l0_admin_paraphrases import TEMPLATES, read, sha
from prepare_l0_admin_sections import sections

V1 = Path("data/l0-admin-entities/v1")
V1_SHA = "6299f0dc8c3a6d343ed0f57ad367d6477947ba5915a597c505750edca6a30b8c"
V2 = Path("data/l0-admin-entities/v2-paraphrase")
V3 = Path("data/l0-admin-entities/v3-sections")
LAYOUT = "原文：{fact}\n问题：{instruction}"


def build(source_row, style, split, template_ids):
    rows = []
    task = source_row["task"]
    patterns = TEMPLATES[task.replace("l0-", "")]
    f = source_row["support"][0]
    fields = source_row["group"].split("-")[2:]
    n = fields[0]
    b = fields[-1]
    m = f"【{n}】" if style == "marked" else n
    for tid in template_ids:
        raw = patterns[tid].format(f=f, n=n, m=m, a=n, b=b)
        probe = dict(source_row)
        probe["question"] = raw
        fact, instruction = sections(probe)
        question = LAYOUT.format(fact=fact, instruction=instruction)
        r = dict(source_row)
        r["id"] = f"{source_row['id']}-v4-t{tid}"
        r["template"] = tid
        r["question"] = question
        r["messages"] = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"答案：{source_row['answer']}。"},
        ]
        r["source_version"] = "l0-admin-entities-v4-multitemplate"
        r["difficulty"] = split
        rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-admin-entities/v4-multitemplate")
    args = ap.parse_args()
    if sha(V1 / "manifest.json") != V1_SHA:
        raise SystemExit("v1 manifest SHA mismatch")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    files = {}
    for style in ("plain", "marked"):
        for split in ("train", "dev-same", "dev-new"):
            rows = []
            for task in ("t10", "t11", "t12", "t13", "t14", "t15"):
                if (task, split) == ("t14", "dev-new"):
                    continue
                src = read(V1 / style / f"{task}-{split}.jsonl")
                for i, row in enumerate(src):
                    if split == "train":
                        ids = [i % 4, (i + 1) % 4]
                    elif split == "dev-same":
                        ids = [4, 5]
                    else:
                        ids = [0, 1, 2, 3]
                    rows += build(row, style, split, ids)
            random.Random(42 if split == "train" else 43).shuffle(rows)
            files[f"{style}/{split}-all.jsonl"] = rows

    manifest = {
        "deployment": False,
        "source_manifest_sha256": V1_SHA,
        "source_v2_manifest_sha256": sha(V2 / "manifest.json"),
        "source_v3_manifest_sha256": sha(V3 / "manifest.json"),
        "seed": 42,
        "templates": TEMPLATES,
        "train_template_ids": [0, 1, 2, 3],
        "dev_same_template_ids": [4, 5],
        "dev_new_template_ids": [0, 1, 2, 3],
        "assignment": {
            "train": "2 per source row: i%4 and (i+1)%4",
            "dev-same": "4,5",
            "dev-new": "0,1,2,3",
        },
        "layout": LAYOUT,
        "empty_source_tasks": ["l0-t14", "l0-t15"],
        "files": {},
    }
    for name, rows in files.items():
        path = out / name
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        manifest["files"][name] = {
            "sha256": sha(path),
            "rows": len(rows),
            "tasks": dict(Counter(r["task"] for r in rows)),
        }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    for name in sorted(manifest["files"]):
        print(f"{name} rows={manifest['files'][name]['rows']}")


if __name__ == "__main__":
    main()
