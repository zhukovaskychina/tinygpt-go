"""Plot only completed snapshot measurements from the frozen position control."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt, font_manager


def main():
    root = Path("out/reasoning-expansion/position-v1")
    font = Path("C:/Windows/Fonts/msyh.ttc")
    if font.exists():
        font_manager.fontManager.addfont(str(font))
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    arms = [
        (Path("out/reasoning-expansion/babi-v5-symbolic-step1"), "旧暖启动·绝对位置", "#777777"),
        (root / "learned", "新随机初始化·绝对位置", "#c27520"),
        (root / "alibi", "新随机初始化·ALiBi", "#157ca5"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.6), sharey=True)
    measurements, running = [], False
    for directory, label, color in arms:
        trial = directory / "information-direct-s42"
        path = trial / "summary.json"
        if not path.exists():
            continue
        summary = json.loads(path.read_text(encoding="utf-8-sig"))
        running |= summary["status"] == "running"
        rows = []
        for snapshot in summary["snapshots"]:
            step = snapshot["step"]
            paired_path = trial / f"step{step:06d}.dev.paired.json"
            if not paired_path.exists():
                continue
            paired = json.loads(paired_path.read_text(encoding="utf-8-sig"))
            numerator, denominator = paired["same_query_different_facts_all_correct"]
            if snapshot["dev"]["total"] != 384 or denominator != 128:
                raise ValueError("unexpected common development denominator")
            row = dict(arm=label, step=step,
                       train=[snapshot["train"]["correct"], snapshot["train"]["total"]],
                       dev=[snapshot["dev"]["correct"], snapshot["dev"]["total"]],
                       dev_all_three=[numerator, denominator])
            rows.append(row)
            measurements.append(row)
        for axis, key in zip(axes, ("train", "dev", "dev_all_three")):
            axis.plot([r["step"] for r in rows],
                      [100 * r[key][0] / r[key][1] for r in rows],
                      "-o", color=color, label=label, markersize=4)
    for axis, title in zip(axes, ("训练单题正确率", "共同开发单题正确率", "开发：同问三种事实全部答对")):
        axis.set_title(title)
        axis.set_xlabel("Adam更新数")
        axis.set_ylim(-2, 102)
        axis.grid(axis="y", alpha=.2)
    for axis in axes[:2]:
        axis.axhline(200/3, ls=":", color="#9b4e4e", label="句式粗分类基准 2/3")
        axis.axhline(100/3, ls=":", color="#bbbbbb")
    axes[0].set_ylabel("%")
    axes[0].legend(fontsize=8, loc="upper left")
    fig.suptitle("信息判断：初始化 / 位置表示实测控制" + ("（进行中）" if running else ""))
    fig.text(.5, .015, "同数据与预算；两随机臂所有初始存储权重一致。ALiBi位置表未参与计算，活跃参数较少。未使用留出集。", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .045, 1, .94))
    fig.savefig(root / "learning-curves.png", dpi=150)
    fig.savefig(root / "learning-curves.svg")
    (root / "learning-curves.json").write_text(json.dumps(measurements, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"Plotted {len(measurements)} completed measurements")


if __name__ == "__main__":
    main()
