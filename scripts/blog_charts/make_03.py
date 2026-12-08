"""Generate figures for blog post 03 (memorization vs rules).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_03.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "blog" / "training-pitfalls"
DATA = BASE / "data"
OUT = BASE / "assets"

BLUE = "#2b6cb0"
ORANGE = "#dd6b20"
GREEN = "#2f855a"
GRAY = "#718096"
GRID = "#e2e8f0"
TEXT = "#1a202c"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.edgecolor": "#cbd5e0",
        "axes.labelcolor": TEXT,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "xtick.color": TEXT,
        "ytick.color": TEXT,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    }
)


def read_csv(name: str) -> list[dict[str, str]]:
    with open(DATA / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def save(fig: plt.Figure, stem: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def style_axis(ax: plt.Axes) -> None:
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)


def fig_train_vs_dev() -> None:
    rows = read_csv("03-train-vs-dev.csv")
    labels = [f'{r["stage"]}\n{r["label"]}' for r in rows]
    train = [float(r["training"]) for r in rows]
    size_dev = [float(r["size_dev"]) for r in rows]
    info_dev = [float(r["information_dev"]) for r in rows]

    x = np.arange(len(rows))
    width = 0.26
    fig, ax = plt.subplots(figsize=(8.8, 4.5))
    bars = [
        ax.bar(x - width, train, width, color=BLUE, label="Training rows"),
        ax.bar(x, size_dev, width, color=ORANGE, label="Size dev"),
        ax.bar(x + width, info_dev, width, color=GREEN, label="Information dev"),
    ]
    for group in bars:
        for bar in group:
            value = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                value + 1.5,
                f"{value:.1f}%",
                ha="center",
                va="bottom",
                fontsize=8.5,
                color=TEXT,
            )
    ax.axhline(100 / 3, color=GRAY, linestyle="--", linewidth=1.2)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Accuracy (%)")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    handles = [
        Line2D([0], [0], color=BLUE, linewidth=6, label="Training rows"),
        Line2D([0], [0], color=ORANGE, linewidth=6, label="Size dev"),
        Line2D([0], [0], color=GREEN, linewidth=6, label="Information dev"),
        Line2D([0], [0], color=GRAY, linestyle="--", linewidth=1.2, label="Chance (33.3%)"),
    ]
    ax.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(0, 1.01),
        ncol=4,
        frameon=False,
        fontsize=8.8,
    )
    ax.set_title("Training accuracy does not travel to new questions", pad=26)
    fig.tight_layout()
    save(fig, "03-train-vs-dev")


def fig_groups() -> None:
    rows = read_csv("03-groups.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4), constrained_layout=True)

    # Panel A: 192-row subset, train vs dev.
    a_rows = [r for r in rows if r["stage"].startswith("192 rows")]
    labels_a = ["Training groups", "Dev size groups", "Dev info groups"]
    values_a = [100 * int(r["correct"]) / int(r["total"]) for r in a_rows]
    counts_a = [f'{r["correct"]}/{r["total"]}' for r in a_rows]
    colors_a = [BLUE, ORANGE, GREEN]
    bars_a = axes[0].bar(labels_a, values_a, color=colors_a, width=0.58)
    for bar, value, count in zip(bars_a, values_a, counts_a):
        axes[0].text(
            bar.get_x() + bar.get_width() / 2,
            value + 2,
            f"{count}  ({value:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Complete groups all correct (%)")
    axes[0].set_title("192-row subset: train vs dev")
    axes[0].grid(axis="y", color=GRID, linewidth=0.8)
    axes[0].set_axisbelow(True)
    style_axis(axes[0])

    # Panel B: 4032-row course at 32 vs 127 epochs, train and dev groups.
    stages = ["4032 rows 32 epochs", "4032 rows 127 epochs"]
    subsets = ["train_all", "train_information", "train_size", "dev_information", "dev_size"]
    subset_labels = ["Train\nall", "Train\ninfo", "Train\nsize", "Dev\ninfo", "Dev\nsize"]
    colors = {stages[0]: "#a0aec0", stages[1]: BLUE}
    x = np.arange(len(subsets))
    width = 0.34
    for offset, stage in [(-width / 2, stages[0]), (width / 2, stages[1])]:
        vals = []
        counts = []
        for subset in subsets:
            row = next(r for r in rows if r["stage"] == stage and r["subset"] == subset)
            vals.append(100 * int(row["correct"]) / int(row["total"]))
            counts.append(f'{row["correct"]}/{row["total"]}')
        bars = axes[1].bar(x + offset, vals, width, color=colors[stage], label=stage)
        for bar, value, count in zip(bars, vals, counts):
            axes[1].text(
                bar.get_x() + bar.get_width() / 2,
                value + 2,
                count,
                ha="center",
                va="bottom",
                fontsize=7.8,
                rotation=0,
            )
    axes[1].set_xticks(x, subset_labels)
    axes[1].set_ylim(0, 105)
    axes[1].set_title("4032-row course: 32 vs 127 epochs")
    axes[1].grid(axis="y", color=GRID, linewidth=0.8)
    axes[1].set_axisbelow(True)
    style_axis(axes[1])
    axes[1].legend(loc="upper left", frameon=False, fontsize=8.5)

    fig.suptitle("Complete-group accuracy: every question in the scene must be correct", fontsize=13, fontweight="bold")
    save(fig, "03-groups")


def main() -> None:
    fig_train_vs_dev()
    fig_groups()


if __name__ == "__main__":
    main()
