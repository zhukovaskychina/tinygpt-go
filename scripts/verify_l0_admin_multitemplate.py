#!/usr/bin/env python3
"""校验 v4 多模板数据：每实体 2 训练问法、2 留出、4 新实体问法，边界格式。"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_l0_admin_paraphrases import TEMPLATES, read, sha
from prepare_l0_admin_sections import sections

ROOT = Path("data/l0-admin-entities/v4-multitemplate")
V1 = Path("data/l0-admin-entities/v1")
V2 = Path("data/l0-admin-entities/v2-paraphrase")
V3 = Path("data/l0-admin-entities/v3-sections")
VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
LAYOUT = "原文：{fact}\n问题：{instruction}"
EXPECTED = {"train": 314, "dev-same": 314, "dev-new": 164}
TASK_COUNTS = {
    "train": {"l0-t10": 66, "l0-t11": 66, "l0-t12": 50, "l0-t13": 50, "l0-t14": 16, "l0-t15": 66},
    "dev-same": {"l0-t10": 66, "l0-t11": 66, "l0-t12": 50, "l0-t13": 50, "l0-t14": 16, "l0-t15": 66},
    "dev-new": {"l0-t10": 36, "l0-t11": 36, "l0-t12": 28, "l0-t13": 28, "l0-t15": 36},
}
errors = []


def err(msg):
    errors.append(msg)


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    if sha(V1 / "manifest.json") != manifest["source_manifest_sha256"]: err("v1 source sha")
    if sha(V2 / "manifest.json") != manifest["source_v2_manifest_sha256"]: err("v2 source sha")
    if sha(V3 / "manifest.json") != manifest["source_v3_manifest_sha256"]: err("v3 source sha")
    if manifest.get("layout") != LAYOUT: err("layout")
    if manifest.get("templates") != TEMPLATES: err("templates")

    for name, meta in manifest["files"].items():
        p = ROOT / name
        if not p.exists(): err(f"missing {name}"); continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != meta["sha256"]: err(f"{name}: sha")
        rows = read(p)
        if len(rows) != meta["rows"]: err(f"{name}: rows")
        if dict(Counter(r["task"] for r in rows)) != meta["tasks"]: err(f"{name}: tasks")

    for style in ("plain", "marked"):
        by_split = {}
        for split in ("train", "dev-same", "dev-new"):
            rows = read(ROOT / style / f"{split}-all.jsonl")
            if len(rows) != EXPECTED[split]: err(f"{style}/{split}: count")
            if dict(Counter(r["task"] for r in rows)) != TASK_COUNTS[split]:
                err(f"{style}/{split}: task counts")
            base_map = defaultdict(list)
            ids = set()
            questions = set()
            for r in rows:
                if r["id"] in ids: err(f"{r['id']}: duplicate id")
                ids.add(r["id"])
                if r["style"] != style: err(f"{r['id']}: style")
                if r["difficulty"] != split: err(f"{r['id']}: difficulty")
                if r["question"] in questions: err(f"{r['id']}: duplicate question")
                questions.add(r["question"])
                if not r["question"].startswith("原文：") or "\n问题：" not in r["question"]:
                    err(f"{r['id']}: layout"); continue
                fact, instruction = r["question"][len("原文："):].split("\n问题：", 1)
                task = r["task"]
                if task in ("l0-t14", "l0-t15"):
                    if fact != "": err(f"{r['id']}: expected empty source")
                else:
                    if not fact or not instruction: err(f"{r['id']}: empty fact/instruction")
                tid = r["template"]
                if split == "train" and tid not in (0, 1, 2, 3): err(f"{r['id']}: train template")
                if split == "dev-same" and tid not in (4, 5): err(f"{r['id']}: dev-same template")
                if split == "dev-new" and tid not in (0, 1, 2, 3): err(f"{r['id']}: dev-new template")
                if not r["id"].endswith(f"-v4-t{tid}"): err(f"{r['id']}: id/template")
                base = r["id"].rsplit("-v4-t", 1)[0]
                base_map[base].append(tid)
                source_rows = {x["id"]: x for x in read(V1 / style / f"{task.replace('l0-','')}-{split}.jsonl")
                               if x["id"] == base}
                if base not in source_rows:
                    err(f"{r['id']}: source row missing"); continue
                source = source_rows[base]
                for key in ("task", "answer", "support", "group", "style", "category"):
                    if r.get(key) != source.get(key): err(f"{r['id']}: source {key}")
                patterns = TEMPLATES[task.replace("l0-", "")]
                f = source["support"][0]
                fields = source["group"].split("-")[2:]
                n = fields[0]
                b = fields[-1]
                m = f"【{n}】" if style == "marked" else n
                raw = patterns[tid].format(f=f, n=n, m=m, a=n, b=b)
                probe = dict(source)
                probe["question"] = raw
                fact2, instr2 = sections(probe)
                want = LAYOUT.format(fact=fact2, instruction=instr2)
                if r["question"] != want: err(f"{r['id']}: template question mismatch")
                if r["messages"] != [
                    {"role": "user", "content": r["question"]},
                    {"role": "assistant", "content": f"答案：{r['answer']}。"},
                ]:
                    err(f"{r['id']}: messages")
                for ch in r["question"] + r["answer"]:
                    if ch not in VOCAB and ch != "\n": err(f"{r['id']}: OOV {ch!r}")
            # 每个源实体/对：train 2、dev-same 2、dev-new 4 个模板
            want = {"train": 2, "dev-same": 2, "dev-new": 4}[split]
            for base, tids in base_map.items():
                if len(tids) != want or len(set(tids)) != want:
                    err(f"{style}/{split}/{base}: template ids {tids}")
            by_split[split] = questions
        for dev in ("dev-same", "dev-new"):
            overlap = by_split["train"] & by_split[dev]
            if overlap:
                err(f"{style}: train/{dev} exact question overlap {len(overlap)}")

    if errors:
        for e in errors:
            print("FAIL:", e)
        raise SystemExit(1)
    print("PASS")
    for name in sorted(manifest["files"]):
        print(f"  {name}  rows={manifest['files'][name]['rows']}")


if __name__ == "__main__":
    main()
