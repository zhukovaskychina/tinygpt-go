#!/usr/bin/env python3
"""汇总 L0 copy-expand 的逐题报告，按 README 的 gate 输出摘要。

输入目录由 eval-l0-copy-expand.ps1 生成，文件名形如 t00-dev-seen.json。
只做离线汇总；不调用模型，不改任何权重。
"""

import argparse
import json
from pathlib import Path

TASKS = ("t00", "t01", "t02", "t04v")
SPLITS = ("train", "dev-same", "dev-seen", "dev-unseen")
GATES = {
    "t00": {"train": .99, "dev-same": .95, "dev-seen": .90, "dev-unseen": .90},
    "t01": {"train": .99, "dev-same": .95, "dev-seen": .90, "dev-unseen": .80},
    "t02": {"train": .99, "dev-same": .95, "dev-seen": .90, "dev-unseen": .80},
    "t04v": {"train": .99, "dev-same": .95, "dev-seen": .90, "dev-unseen": .80},
}


def read_report(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    scores = d.get("scores", {})
    if not scores:
        raise ValueError(f"{path}: no scores")
    score_key = sorted(scores)[0]
    s = scores[score_key]
    task_key = score_key.split("/", 1)[0]
    g = d.get("scene_consistency", {}).get(task_key, {})
    return {
        "model": d.get("model"),
        "correct": int(s.get("correct", 0)),
        "total": int(s.get("total", 0)),
        "format": int(s.get("format", 0)),
        "unknown_chars": int(s.get("unknown_chars", 0)),
        "correct_groups": int(g.get("correct_groups", 0)),
        "total_groups": int(g.get("total_groups", 0)),
        "partial_groups": int(g.get("partial_groups", 0)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", required=True, help="directory containing t00-dev-seen.json ...")
    ap.add_argument("--train-limit", type=int, default=0, help="sample size used for train; 0=full")
    args = ap.parse_args()
    root = Path(args.reports)
    manifest_path = Path("data/l0-copy-expand/v1/manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    full_rows = manifest.get("rows", {})

    rows = []
    missing = []
    for task in TASKS:
        for split in SPLITS:
            path = root / f"{task}-{split}.json"
            if not path.exists():
                missing.append(str(path))
                rows.append({
                    "task": task, "split": split, "missing": True,
                    "correct": 0, "total": 0, "format": 0,
                    "correct_groups": 0, "total_groups": 0, "partial_groups": 0,
                    "sampled": False, "format_ok": False, "gate": GATES[task][split], "pass": False,
                })
                continue
            r = read_report(path)
            full = int(full_rows.get(f"{task}-{split}.jsonl", r["total"]))
            sampled = r["total"] < full
            ratio = r["correct"] / r["total"] if r["total"] else 0.0
            format_ok = r["format"] == r["total"]
            dev = split != "train"
            group_ok = (not dev) or r["partial_groups"] == 0
            passed = ratio >= GATES[task][split] and format_ok and group_ok
            rows.append({
                "task": task, "split": split, "missing": False,
                **r, "full_rows": full, "sampled": sampled,
                "ratio": round(ratio, 4), "format_ok": format_ok,
                "gate": GATES[task][split], "pass": passed,
            })

    overall = not missing and all(r["pass"] for r in rows)
    summary = {
        "reports": str(root),
        "train_limit": args.train_limit,
        "model": next((r["model"] for r in rows if not r["missing"]), None),
        "missing": missing,
        "overall_pass": overall,
        "rows": rows,
    }
    (root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# L0 copy-expand 评测摘要",
        "",
        f"- reports: `{root}`",
        f"- model: `{summary['model']}`",
        f"- train_limit: {args.train_limit}",
        f"- overall_pass: **{overall}**",
        "",
        "| task | split | correct | format | groups | sampled | gate | pass |",
        "|---|---|---:|---:|---:|---|---:|---|",
    ]
    for r in rows:
        if r["missing"]:
            lines.append(f"| {r['task']} | {r['split']} | missing | | | | {r['gate']:.2f} | no |")
            continue
        lines.append(
            f"| {r['task']} | {r['split']} | {r['correct']}/{r['total']} | "
            f"{r['format']}/{r['total']} | {r['correct_groups']}/{r['total_groups']} | "
            f"{'yes' if r['sampled'] else 'no'} | {r['gate']:.2f} | {'PASS' if r['pass'] else 'FAIL'} |"
        )
    if missing:
        lines += ["", "缺失报告：", *[f"- `{m}`" for m in missing]]
    (root / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    print(f"\nsummary={root / 'summary.md'}")
    if not any(not r["missing"] for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
