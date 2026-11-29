"""Plot recorded free-generation scores; never trains or calls a model.

Optional plotting client: matplotlib==3.10.7 in out/plot-site.
"""
import argparse
import csv
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib import font_manager


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="out/reasoning-expansion/v2")
    args = parser.parse_args()
    root = Path(args.root)
    font = Path("C:/Windows/Fonts/msyh.ttc")
    chinese = font.exists()
    if chinese:
        font_manager.fontManager.addfont(str(font))
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    colors = {("direct", 42): "#1675A9", ("proof", 42): "#C76E00", ("direct", 43): "#278449"}
    figure, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    all_rows = []
    for axis, task, title in zip(axes, ("size", "information"), ("大小比较", "信息判断")):
        for path in sorted(root.glob("*/summary.json")):
            match = re.fullmatch(r"(size|information)-(direct|proof)-s(\d+)", path.parent.name)
            if not match or match[1] != task:
                continue
            report = json.loads(path.read_text(encoding="utf-8-sig"))
            snapshots = report.get("snapshots") or []
            if not snapshots:
                continue
            mode, seed = match[2], int(match[3])
            color = colors.get((mode, seed), "#555555")
            mode_label = {"direct": "直答", "proof": "中性包装"}[mode] if chinese else mode
            for split, style, marker in (("train", "-", "o"), ("dev", "--", "s")):
                x, y = [], []
                for snapshot in snapshots:
                    score = snapshot[split]
                    accuracy = score["correct"] / score["total"] * 100
                    x.append(snapshot["step"])
                    y.append(accuracy)
                    all_rows.append(dict(task=task, format=mode, seed=seed, split=split,
                                         step=snapshot["step"], correct=score["correct"],
                                         total=score["total"], accuracy=accuracy,
                                         run_status=report["status"]))
                split_label = {"train": "训练", "dev": "开发"}[split] if chinese else split
                axis.plot(x, y, style, marker=marker, markersize=4, linewidth=1.7, color=color,
                          label=f"{mode_label} {seed} {split_label}")
        axis.axhline(100 / 3, color="#777777", linestyle=":", linewidth=1)
        axis.set_title(title if chinese else task)
        axis.set_ylim(0, 104)
        axis.set_xlim(left=0)
        axis.set_xlabel("Adam 更新次数" if chinese else "Adam updates")
        axis.grid(axis="y", alpha=0.18)
        if axis.lines:
            axis.legend(loc="lower right", fontsize=8, ncol=2, frameon=False)
    axes[0].set_ylabel("自由生成准确率（%）" if chinese else "Free-generation accuracy (%)")
    title = "96题诊断：训练拟合与未见场景" if chinese else "96-case diagnostics: fitting versus unseen scenes"
    figure.suptitle(title, fontsize=14)
    footnote = "实线：训练；虚线：开发；灰点线：1/3。曲线只记录已完成分段，不代表封存集成绩。" if chinese else "Solid: train; dashed: dev; dotted: 1/3. Recorded checkpoints only; not sealed-test accuracy."
    figure.text(0.5, 0.01, footnote, ha="center", fontsize=9, color="#555555")
    figure.tight_layout(rect=(0, 0.05, 1, 0.94))
    for extension in ("png", "svg"):
        figure.savefig(root / f"learning-curves.{extension}", dpi=160)
    with (root / "learning-curves.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("task", "format", "seed", "split", "step", "correct", "total", "accuracy", "run_status"))
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"Wrote {len(all_rows)} observed points to {root}")


if __name__ == "__main__":
    main()
