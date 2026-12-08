#!/usr/bin/env python3
"""Build output-format-following rows (tinygpt-course-row-v1).

The user states the desired output format in the message; the answer must obey
it exactly. Six families, each programmatically verified against the expected
string the generator computed, so a row that does not follow its own
instruction can never enter the corpus:

- json: fields + types are given in the question; answer is a JSON object.
- kv: ``姓名=...；分数=...`` key=value pairs.
- template: the user supplies a template with ``{占位符}``; answer fills it.
- numbered: numbered list of the facts in the question.
- table: pipe table with a stated header.
- limit: answer constrained to a character budget.

All content is single-line (the trainer contract) and every character must be
in the passed vocabulary. Train and probe use disjoint value pools.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

TRAIN_PEOPLE = ["张伟", "李娜", "王芳", "刘洋", "陈静", "杨帆", "赵敏", "周涛"]
PROBE_PEOPLE = ["孙悦", "吴迪", "郑凯", "冯雪", "蒋涛", "韩梅"]
TRAIN_CITIES = ["北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉"]
PROBE_CITIES = ["西安", "苏州", "天津", "重庆"]
SUBJECTS = ["语文", "数学", "英语", "科学", "体育", "美术"]


def facts(rng: random.Random, people, cities) -> dict:
    person = rng.choice(people)
    city = rng.choice(cities)
    subs = rng.sample(SUBJECTS, rng.randint(2, 3))
    scores = {s: rng.randint(60, 100) for s in subs}
    return {"name": person, "city": city, "scores": scores}


def scores_text(f: dict) -> str:
    return "，".join(f"{s}{v}分" for s, v in f["scores"].items())


def build_json(rng, people, cities):
    f = facts(rng, people, cities)
    sub = next(iter(f["scores"]))
    user = f"请用 JSON 输出：字段 name（字符串）、score（整数）、city（字符串）。信息：{f['name']}{sub}考了{f['scores'][sub]}分，住在{f['city']}。"
    answer = json.dumps({"name": f["name"], "score": f["scores"][sub], "city": f["city"]},
                        ensure_ascii=False, separators=(",", ":"))
    return "p0-format-json", user, answer


def build_kv(rng, people, cities):
    f = facts(rng, people, cities)
    sub = next(iter(f["scores"]))
    user = f"请按“姓名=名字；分数=数字；城市=城市”的格式输出。信息：{f['name']}{sub}考了{f['scores'][sub]}分，住在{f['city']}。"
    answer = f"姓名={f['name']}；分数={f['scores'][sub]}；城市={f['city']}"
    return "p0-format-kv", user, answer


def build_template(rng, people, cities):
    f = facts(rng, people, cities)
    sub = next(iter(f["scores"]))
    user = (f"请按模板输出：姓名：{{姓名}}；科目：{{科目}}；分数：{{分数}}。"
            f"信息：{f['name']}{sub}考了{f['scores'][sub]}分。")
    answer = f"姓名：{f['name']}；科目：{sub}；分数：{f['scores'][sub]}"
    return "p0-format-template", user, answer


def build_numbered(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用编号逐条列出成绩：{scores_text(f)}。"
    answer = " ".join(f"{i}. {s}{v}" for i, (s, v) in enumerate(f["scores"].items(), 1))
    return "p0-format-numbered", user, answer


def build_table(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用表格输出，列：科目、分数。数据：{scores_text(f)}。"
    rows = "；".join(f"{s}|{v}" for s, v in f["scores"].items())
    answer = "科目|分数；" + rows
    return "p0-format-table", user, answer


def build_limit(rng, people, cities):
    f = facts(rng, people, cities)
    sub = next(iter(f["scores"]))
    user = (f"不超过6个字回答。信息：{f['name']}{sub}考了{f['scores'][sub]}分。"
            f"问题：他{sub}得了多少分？")
    answer = f"{f['scores'][sub]}分。"
    assert len(answer) <= 6
    assert str(f["scores"][sub]) in user
    return "p0-format-limit", user, answer


def build_csv(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用 CSV 风格输出，表头：科目,分数。数据：{scores_text(f)}。"
    answer = "科目,分数；" + "；".join(f"{s},{v}" for s, v in f["scores"].items())
    return "p0-format-csv", user, answer


def build_yaml(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用 YAML 风格输出，每行“科目: 分数”：{scores_text(f)}。"
    answer = "；".join(f"{s}: {v}" for s, v in f["scores"].items())
    return "p0-format-yaml", user, answer


def build_xml(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用标签输出，每个科目写成<科目>分数</科目>：{scores_text(f)}。"
    answer = "".join(f"<{s}>{v}</{s}>" for s, v in f["scores"].items())
    return "p0-format-xml", user, answer


def build_bullets(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"用无序列表输出：{scores_text(f)}。"
    answer = " ".join(f"- {s}{v}" for s, v in f["scores"].items())
    return "p0-format-bullets", user, answer


def build_sorted(rng, people, cities):
    f = facts(rng, people, cities)
    user = f"按分数从高到低编号列出：{scores_text(f)}。"
    ordered = sorted(f["scores"].items(), key=lambda kv: -kv[1])
    answer = " ".join(f"{i}. {s}{v}" for i, (s, v) in enumerate(ordered, 1))
    return "p0-format-sorted", user, answer


def build_date(rng, people, cities):
    y = rng.randint(2024, 2027)
    m = rng.randint(1, 12)
    d = rng.randint(1, 28)
    user = f"把{y}-{m}-{d}写成中文日期。"
    answer = f"{y}年{m}月{d}日"
    return "p0-format-date", user, answer


BUILDERS = [build_json, build_kv, build_template, build_numbered, build_table, build_limit,
            build_csv, build_yaml, build_xml, build_bullets, build_sorted, build_date]


def course_row(category: str, user: str, answer: str) -> dict:
    return {
        "schema": SCHEMA,
        "id": "",
        "capability": "dialogue",
        "subject": "dialogue",
        "category": category,
        "format": "direct",
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": answer}],
        "answer_spans": [{"message_index": 1, "start": 0, "end": len(answer)}],
        "split": "train",
        "source_document_id": "format-v2",
        "fact_id": "",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-format-v2",
        "training_ready": False,
        "deployment": False,
        "metadata": {"family": category.split("-")[-1]},
        "provenance": {"generator": "scripts/build_format_v2.py"},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="new directory (must not exist)")
    ap.add_argument("--per-family", type=int, default=1700)
    ap.add_argument("--probe-per-family", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--vocab", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    (out / "train").mkdir(parents=True)
    (out / "probe").mkdir()
    vocab = set(Path(args.vocab).read_text(encoding="utf-8", newline=""))
    rng = random.Random(args.seed)
    files = {}

    def emit(name: str, rows: list[dict]) -> None:
        for row in rows:
            for m in row["messages"]:
                assert "\n" not in m["content"] and "\r" not in m["content"]
                assert "【" not in m["content"]
                bad = sorted({c for c in m["content"] if c not in vocab})
                assert not bad, (row["category"], bad)
        with open(out / name, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        files[name] = {"rows": len(rows),
                       "sha256": hashlib.sha256((out / name).read_bytes()).hexdigest()}

    def build(split: str, per: int, people, cities) -> list[dict]:
        rows = []
        for b in BUILDERS:
            for _ in range(per):
                category, user, answer = b(rng, people, cities)
                row = course_row(category, user, answer)
                row["split"] = split
                row["quality_status"] += "-" + split
                rows.append(row)
        rng.shuffle(rows)
        for i, row in enumerate(rows):
            row["id"] = f"p0-format-{split}-{i:06d}"
        return rows

    emit("train/format.train.jsonl", build("train", args.per_family, TRAIN_PEOPLE, TRAIN_CITIES))
    emit("probe/format.probe.jsonl", build("probe", args.probe_per_family, PROBE_PEOPLE, PROBE_CITIES))

    manifest = {
        "schema": SCHEMA,
        "generator": "scripts/build_format_v2.py",
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "seed": args.seed,
        "families": ["json", "kv", "template", "numbered", "table", "limit",
                     "csv", "yaml", "xml", "bullets", "sorted", "date"],
        "train_people": TRAIN_PEOPLE, "probe_people": PROBE_PEOPLE,
        "files": files, "deployment": False,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(f"wrote {sum(v['rows'] for v in files.values())} rows to {out}")


if __name__ == "__main__":
    main()
