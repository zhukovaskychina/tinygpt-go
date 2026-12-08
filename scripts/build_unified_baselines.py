#!/usr/bin/env python3
"""把各能力单独训练模型的评测结果汇总成阶段 3 验收用的基线文件。

`scripts/_archive/2026-11-29-go-trainer/train-unified-resume.ps1 -Baselines <file>` 需要一份形如
{"reasoning-size": 0.37, "reasoning-information": 0.72, "elementary": 0.9, "persona": 1.0}
的 JSON，用它算"不低于单独训练基线 90%"的地板。仓库里此前没有这份文件，
阶段 3.3 的验收因此跑不起来。

本脚本只读已有的 raw 评测输出，不训练、不推理，并记录每个数字的来源
（检查点、用例集、输出文件、SHA256），便于复核。

用法：
  python -I scripts/build_unified_baselines.py \
      --spec out/capability-plan-v1/baselines-v1/spec.json \
      --out  out/capability-plan-v1/baselines-v1/baselines.json
"""

import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_scores(raw):
    """兼容两种 raw：eval-reasoning 用 correct/total，eval-chat 用 passed/total。"""
    d = json.loads(Path(raw).read_text(encoding="utf-8"))
    correct = total = fmt = 0
    for value in (d.get("scores") or {}).values():
        total += value.get("total", 0)
        correct += value.get("correct", value.get("passed", 0))
        fmt += value.get("format", value.get("total", 0))
    return d, correct, total, fmt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="能力→raw 的映射与来源说明")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    baselines, provenance, rows = {}, [], []
    for capability, item in spec["capabilities"].items():
        raw = item["raw"]
        d, correct, total, fmt = read_scores(raw)
        if total == 0:
            raise SystemExit(f"{capability}: {raw} 没有任何计分条目")
        rate = correct / total
        baselines[capability] = round(rate, 4)
        provenance.append({
            "capability": capability,
            "model": item["model"],
            "model_sha256": digest(item["model"]),
            "cases": item["cases"],
            "cases_sha256": digest(item["cases"]),
            "raw": raw,
            "raw_sha256": digest(raw),
            "answer_format": d.get("answer_format"),
            "correct": correct,
            "total": total,
            "format": fmt,
            "rate": round(rate, 4),
            "note": item.get("note", ""),
        })
        rows.append((capability, correct, total, fmt, rate))

    payload = dict(baselines)
    payload["_provenance"] = {
        "definition": spec["definition"],
        "generated_from": "existing per-capability evaluations; no training performed",
        "excluded": spec.get("excluded", {}),
        "entries": provenance,
    }
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refuse to overwrite existing baselines: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{'capability':<24}{'correct':>9}{'total':>8}{'format':>8}{'rate':>9}{'floor(90%)':>12}")
    for capability, correct, total, fmt, rate in rows:
        print(f"{capability:<24}{correct:>9}{total:>8}{fmt:>8}{rate:>9.4f}{rate * 0.9:>12.4f}")
    print(f"\nwritten: {out}")


if __name__ == "__main__":
    main()
