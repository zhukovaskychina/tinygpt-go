#!/usr/bin/env python3
"""只读盘点权重文件，输出归档候选清单；不移动、不删除任何文件。

分类依据：
- out/cohort-preservation-check.json 的受保护模型；
- docs/.superpowers/scripts/README 中出现的精确路径引用；
- SHA256 精确重复；
- 文件名中的 step 号与同 run 的最终快照；
- .adam.json 优化器状态。

用法：
    python -I scripts/inventory_weights.py
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(".")
PROTECTED_CHECK = Path("out/cohort-preservation-check.json")
TEXT_ROOTS = ["docs", ".superpowers", "scripts"]
TEXT_FILES = ["README.md", "AGENTS.md"]
TEXT_SUFFIXES = {".md", ".txt", ".py", ".ps1", ".go"}
PATH_RE = re.compile(r"(?:out|weights)[\\/][^\s\"'`)\]}，。；、]+\.(?:json|tgpt)(?![A-Za-z0-9_])")
STEP_RE = re.compile(r"(?:^|[-_.])step[_-]?(\d+)", re.IGNORECASE)
CONFIG_RE = re.compile(r'"config"\s*:\s*\{([^{}]*)\}')
NUM_RE = re.compile(r'"(vocab_size|context|dim|layers)"\s*:\s*(\d+)')


def norm(p):
    return os.path.normpath(str(p)).replace("\\", "/")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def is_weight(path):
    name = path.name
    if name.endswith(".adam.json"):
        return "adam"
    if name.endswith(".tgpt"):
        return "tgpt"
    if not name.endswith(".json"):
        return None
    try:
        with open(path, "rb") as fh:
            head = fh.read(16384).decode("utf-8", "ignore")
    except OSError:
        return None
    if '"weights"' in head:
        return "weights-json"
    if '"config"' in head and '"vocabulary"' in head:
        return "weights-json"
    return None


def config_params(path):
    try:
        with open(path, "rb") as fh:
            head = fh.read(16384).decode("utf-8", "ignore")
    except OSError:
        return None
    m = CONFIG_RE.search(head)
    if not m:
        return None
    cfg = {k: int(v) for k, v in NUM_RE.findall(m.group(1))}
    if not all(k in cfg for k in ("vocab_size", "context", "dim", "layers")):
        return None
    v, c, d, l = cfg["vocab_size"], cfg["context"], cfg["dim"], cfg["layers"]
    return 2 * v * d + c * d + 12 * l * d * d + 4 * l * d + 2 * d


def collect_references():
    refs = defaultdict(set)
    files = []
    for root in TEXT_ROOTS:
        base = ROOT / root
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES:
                files.append(p)
    for name in TEXT_FILES:
        p = ROOT / name
        if p.is_file():
            files.append(p)
    for p in files:
        # 排除清单自身，否则清单里列出的每个路径都会被当成"被引用"。
        if p.name.startswith("weights-archive-inventory-"):
            continue
        try:
            if p.stat().st_size > 5 * 1024 * 1024:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for raw in PATH_RE.findall(text):
            refs[norm(raw.rstrip(".,;:"))].add(norm(p))
    return refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="out/weights-archive-inventory.csv")
    ap.add_argument("--md", default="docs/weights-archive-inventory-2026-11-30.md")
    args = ap.parse_args()

    protected = {}
    if PROTECTED_CHECK.exists():
        d = json.loads(PROTECTED_CHECK.read_text(encoding="utf-8"))
        for m in d.get("protected_models", []):
            protected[norm(m["path"])] = m.get("expected_sha256", "")
        live = d.get("live_models", {}).get("data", [])
    else:
        live = []

    refs = collect_references()

    rows = []
    for base in ("out", "weights"):
        b = ROOT / base
        if not b.exists():
            continue
        for p in b.rglob("*"):
            if not p.is_file():
                continue
            kind = is_weight(p)
            if not kind:
                continue
            rel = norm(p)
            size = p.stat().st_size
            found = STEP_RE.findall(p.name)
            step = int(found[-1]) if found else None
            rows.append({
                "path": rel,
                "bytes": size,
                "mib": round(size / 1024 / 1024, 3),
                "sha256": sha256(p),
                "kind": kind,
                "protected": rel in protected,
                "referenced": rel in refs,
                "refs": ";".join(sorted(refs.get(rel, []))[:5]),
                "step": step,
                "params": config_params(p) if kind == "weights-json" else None,
            })

    # 同 run 的 step 快照：run_key = 父目录 + 文件名去掉 step 后的前缀。
    for r in rows:
        name = os.path.basename(r["path"])
        stem = name
        for suffix in (".adam.json", ".json", ".tgpt"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        m = re.search(r"[-_.]step[_-]?\d+", stem, re.IGNORECASE)
        prefix = stem[:m.start()] if m else stem
        r["run_key"] = f"{os.path.dirname(r['path'])}/{prefix}" if os.path.dirname(r["path"]) else prefix
    by_run = defaultdict(list)
    for r in rows:
        by_run[r["run_key"]].append(r)
    for run, items in by_run.items():
        steps = [x["step"] for x in items if x["step"] is not None]
        max_step = max(steps) if steps else None
        for x in items:
            x["is_final"] = x["step"] is not None and x["step"] == max_step

    # 精确重复组。
    by_sha = defaultdict(list)
    for r in rows:
        by_sha[r["sha256"]].append(r)
    for sha, items in by_sha.items():
        for r in items:
            r["duplicate_group"] = sha[:16] if len(items) > 1 else ""
            r["duplicate_count"] = len(items) if len(items) > 1 else 0

    # 动作建议：保守；受保护/被引用优先保留。
    for r in rows:
        twins = [x for x in by_sha[r["sha256"]] if x is not r] if r["duplicate_count"] else []
        twin_keep = any(x["protected"] or x["referenced"] for x in twins)
        if r["protected"]:
            action, reason = "KEEP-PROTECTED", "preservation-check protected"
        elif r["kind"] == "tgpt":
            action, reason = "KEEP", "binary delivery format"
        elif r["referenced"]:
            action, reason = "KEEP-CITED", "path referenced in docs/scripts"
        elif r["duplicate_count"]:
            action = "DEDUPE-CANDIDATE" if twin_keep else "DEDUPE-REVIEW"
            reason = f"exact duplicate of {r['duplicate_count'] - 1} file(s)"
        elif r["kind"] == "adam":
            action, reason = "REVIEW-ADAM", "optimizer state; only needed to resume"
        elif r["step"] is not None and not r["is_final"]:
            action, reason = "ARCHIVE-CANDIDATE", "intermediate step snapshot"
        elif r["step"] is not None and r["is_final"]:
            action, reason = "KEEP-FINAL", "last step snapshot in run"
        else:
            action, reason = "REVIEW", "no rule matched"
        r["action"] = action
        r["reason"] = reason
        if r["params"]:
            r["est_tgpt_f32_mib"] = round((r["params"] * 4 + 1024) / 1024 / 1024, 3)
            r["est_tgpt_f64_mib"] = round((r["params"] * 8 + 1024) / 1024 / 1024, 3)
        else:
            r["est_tgpt_f32_mib"] = ""
            r["est_tgpt_f64_mib"] = ""

    rows.sort(key=lambda x: (-x["bytes"], x["path"]))
    fieldnames = [
        "path", "bytes", "mib", "sha256", "kind", "protected", "referenced", "refs",
        "duplicate_group", "duplicate_count", "run_key", "step", "is_final",
        "action", "reason", "params", "est_tgpt_f32_mib", "est_tgpt_f64_mib",
    ]
    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})

    # Markdown 摘要。
    total = sum(r["bytes"] for r in rows)
    by_action = defaultdict(lambda: [0, 0])
    for r in rows:
        by_action[r["action"]][0] += 1
        by_action[r["action"]][1] += r["bytes"]
    dup_groups = []
    for sha, items in by_sha.items():
        if len(items) > 1:
            dup_groups.append((items[0]["bytes"] * (len(items) - 1), sha, items))
    dup_groups.sort(reverse=True)

    protected_rows = []
    for path, expected in sorted(protected.items()):
        p = Path(path)
        if p.exists():
            got = sha256(p)
            protected_rows.append((path, p.stat().st_size, expected, got, got == expected))
        else:
            protected_rows.append((path, 0, expected, "MISSING", False))

    l0 = [r for r in rows if r["path"].startswith("out/l0-entities/")]

    lines = []
    lines.append("# 权重归档清单（2026-11-30）\n")
    lines.append("**只读盘点，没有移动或删除任何文件。**\n")
    lines.append(f"- 权重文件：**{len(rows)}** 个，合计 **{total / 1024 / 1024 / 1024:.2f} GiB**")
    lines.append(f"- 机器可读清单：`{args.csv}`（含每个文件的 SHA256、引用、重复组、动作建议）\n")
    lines.append("## 动作汇总\n")
    lines.append("| 动作 | 文件数 | 容量 GiB | 含义 |")
    lines.append("|---|---:|---:|---|")
    meanings = {
        "KEEP-PROTECTED": "preservation-check 受保护，不能删",
        "KEEP": ".tgpt 二进制交付格式",
        "KEEP-CITED": "docs/scripts 里有精确路径引用",
        "KEEP-FINAL": "同 run 的最后一个 step 快照",
        "DEDUPE-CANDIDATE": "精确重复，且另有一份受保护/被引用，可考虑去重",
        "DEDUPE-REVIEW": "精确重复，但没有受保护/被引用副本，需人工选保留哪份",
        "ARCHIVE-CANDIDATE": "中间 step 快照，未被引用，可考虑归档",
        "REVIEW-ADAM": "Adam 优化器状态，只有续训需要",
        "REVIEW": "未命中规则，人工判断",
    }
    for action, (n, size) in sorted(by_action.items(), key=lambda x: -x[1][1]):
        lines.append(f"| `{action}` | {n} | {size / 1024 / 1024 / 1024:.2f} | {meanings.get(action, '')} |")
    lines.append("")

    lines.append("## 受保护模型（必须保留）\n")
    lines.append("| 路径 | MiB | 当前 SHA 与登记一致 |")
    lines.append("|---|---:|---|")
    for path, size, expected, got, ok in protected_rows:
        lines.append(f"| `{path}` | {size / 1024 / 1024:.2f} | {'是' if ok else '**否**'} |")
    lines.append("")
    if live:
        lines.append(f"服务当前模型列表：`{', '.join(m.get('id', '') for m in live)}`。\n")

    lines.append("## 最大的 20 个权重文件\n")
    lines.append("| 路径 | MiB | 类型 | 动作 |")
    lines.append("|---|---:|---|---|")
    for r in rows[:20]:
        lines.append(f"| `{r['path']}` | {r['mib']:.2f} | {r['kind']} | `{r['action']}` |")
    lines.append("")

    lines.append("## 精确重复组（按可回收容量排序）\n")
    lines.append("| 重复 SHA | 份数 | 单份 MiB | 可回收 GiB | 路径 |")
    lines.append("|---|---:|---:|---:|---|")
    for recover, sha, items in dup_groups[:20]:
        paths = "<br>".join(f"`{x['path']}`" for x in items)
        lines.append(f"| `{sha[:16]}` | {len(items)} | {items[0]['mib']:.2f} | {recover / 1024 / 1024 / 1024:.2f} | {paths} |")
    lines.append("")

    lines.append("## L0 相关\n")
    lines.append("| 路径 | MiB | step | 最终 | 动作 |")
    lines.append("|---|---:|---:|---|---|")
    for r in sorted(l0, key=lambda x: x["path"]):
        lines.append(f"| `{r['path']}` | {r['mib']:.2f} | {r['step'] or ''} | {'是' if r['is_final'] else ''} | `{r['action']}` |")
    lines.append("")

    lines.append("## Go 直接读取权重的入口\n")
    lines.append("底层只有两个读取器：")
    lines.append("- `internal/training/checkpoint.go:82` `LoadCheckpoint` / `:90` `LoadCheckpointBytes`：先识别 `.tgpt` magic，命中走 `weights.Decode`，否则按 JSON 解析（2026-11-30 接入）。")
    lines.append("- `internal/weights/tgpt.go:120` `Decode`：**只解析 `.tgpt`**；`Encode` 只写 `.tgpt`。\n")
    lines.append("| 入口 | 文件:行 | 读取 | 默认路径 |")
    lines.append("|---|---|---|---|")
    lines.append("| `serve` | `internal/server/server_cli.go:106` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |")
    lines.append("| `chat` | `internal/cli/chat_cli.go:669` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |")
    lines.append("| `eval-chat` | `internal/eval/eval_chat.go:37` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |")
    lines.append("| `eval-reasoning` | `internal/eval/eval_reasoning.go:113` | JSON / `.tgpt` | `out/reasoning-4k.json` |")
    lines.append("| `generate` | `internal/cli/commands.go:179` | JSON / `.tgpt` | `out/model.json` |")
    lines.append("| `train-chat -init` | `internal/cli/chat_cli.go:252` | JSON / `.tgpt` | 用户路径 |")
    lines.append("| `model-init -template` | `internal/cli/model_init.go:31` | JSON / `.tgpt` | 用户路径 |")
    lines.append("| `inspect-protocol` | `internal/cli/protocol_io.go:133` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |")
    lines.append("| `generate-protocol` | `internal/cli/protocol_io.go:179` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |")
    lines.append("| `extend-vocab` | `internal/cli/protocol_vocab.go:153` | JSON / `.tgpt` | `out/rabbit-chat-4k.json` |")
    lines.append("| `weights -in` | `internal/cli/weights.go:45/51/60` | `.tgpt`→`weights.Decode`；JSON→`LoadCheckpoint` | 用户路径 |")
    lines.append("")
    lines.append("测试/探针（`internal/training/*_probe_test.go`、`internal/eval/*_test.go`、`internal/cli/*_test.go`）多数由环境变量开启；运行时默认入口都经 `LoadCheckpoint`，JSON 与 `.tgpt` 都支持。`internal/data/defaults.go:3` 把 `DefaultChatCheckpoint` 固定为 `out/rabbit-ascii-4k.json`。\n")

    lines.append("## 建议的下一步\n")
    lines.append("1. 先看 CSV 的 `action` 与 `refs` 两列；`KEEP-PROTECTED` / `KEEP-CITED` / `KEEP-FINAL` 不要动。")
    lines.append("2. `DEDUPE-CANDIDATE` 去重前，确认被删除路径没有被 contract/manifest 以外的脚本硬编码；CSV 的 `referenced` 只覆盖 docs/scripts，不覆盖运行时配置。")
    lines.append("3. `ARCHIVE-CANDIDATE` 与 `REVIEW-ADAM` 建议移动到 `out/archive/` 并保留原相对路径，写一份 `archive-manifest.json` 记录原路径/SHA/大小；不要直接 `rm`。")
    lines.append("4. 若要转 `.tgpt`：f32 约省 80%，f64 约省 62%；Adam 状态不能转。转换前先核对 `est_tgpt_*` 列和引用。")
    lines.append("5. **`training.LoadCheckpoint` 已识别 `.tgpt` magic（2026-11-30 接入）**；`weights` 子命令仍可 `-inspect`/`-verify-against`。`weights` 和 Python `convert` 仍只写 `.tgpt`，没有 `.tgpt`→JSON 的反向命令。\n")
    lines.append("本清单不改变任何文件；归档/删除需要另行确认。\n")

    Path(args.md).write_text("\n".join(lines), encoding="utf-8")
    print(f"weights={len(rows)} total={total / 1024 / 1024 / 1024:.2f} GiB")
    for action, (n, size) in sorted(by_action.items(), key=lambda x: -x[1][1]):
        print(f"  {action}: {n} files {size / 1024 / 1024 / 1024:.2f} GiB")
    print(f"csv={args.csv}")
    print(f"md={args.md}")


if __name__ == "__main__":
    main()
