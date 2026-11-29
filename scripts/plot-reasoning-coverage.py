"""Optional report plotting; reads only completed train/dev measurements."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt, font_manager

font = Path("C:/Windows/Fonts/msyh.ttc")
if font.exists():
    font_manager.fontManager.addfont(str(font))
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(font)).get_name()
plt.rcParams["axes.unicode_minus"] = False
fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
rows = []
for axis, task, title in zip(axes, ("size", "information"), ("大小比较", "信息判断")):
    for variant, color, count in (("small", "#BA671B", 8), ("wide", "#1675A9", 64)):
        root = Path("out/reasoning-expansion") / ("v3-" + variant)
        for path in sorted(root.glob("*/summary.json")):
            report = json.loads(path.read_text(encoding="utf-8-sig"))
            if report["configuration"]["task"] != task:
                continue
            snapshots = report.get("snapshots") or []
            for split, style in (("train", "-o"), ("dev", "--s")):
                x, y = [], []
                for snapshot in snapshots:
                    s = snapshot[split]
                    x.append(snapshot["step"])
                    y.append(100*s["correct"]/s["total"])
                    rows.append(dict(task=task, cohorts=count, split=split, step=snapshot["step"],
                                     correct=s["correct"], total=s["total"], run_status=report["status"]))
                if x:
                    axis.plot(x, y, style, color=color, linewidth=1.8, markersize=5,
                              label=f"{count}组 " + ("训练" if split == "train" else "共同开发"))
    axis.axhline(100/3, color="#888", linestyle=":", linewidth=1)
    axis.set(title=title, xlabel="Adam更新数", ylim=(0, 104), xlim=(0, 1100))
    axis.grid(axis="y", alpha=.2)
    if axis.get_legend_handles_labels()[0]:
        axis.legend(fontsize=9, loc="lower right")
axes[0].set_ylabel("自由生成正确率（%）")
fig.suptitle("固定模型与预算：8组和64组独立场景的覆盖对照", fontsize=14)
fig.text(.5, .015, "实线为各自训练集，虚线为相同384题开发集；只画实测点，不含封存题。", ha="center", fontsize=9)
fig.tight_layout(rect=(0,.05,1,.93))
out = Path("out/reasoning-expansion/v3-analysis")
out.mkdir(parents=True, exist_ok=True)
fig.savefig(out/"coverage-curves.png", dpi=160)
fig.savefig(out/"coverage-curves.svg")
with (out/"coverage-curves.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=("task","cohorts","split","step","correct","total","run_status"))
    writer.writeheader()
    writer.writerows(rows)
print(f"Wrote {len(rows)} observed points")
