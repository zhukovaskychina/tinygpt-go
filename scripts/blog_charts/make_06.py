"""Generate figures for blog post 06 (evaluation pitfalls).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_06.py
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
GRAY = "#a0aec0"
RED = "#c53030"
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


def fig_format_vs_content() -> None:
    rows = read_csv("06-format-vs-content.csv")
    labels = ["Size", "Information"]
    format_rate = [100 * int(r["format_valid"]) / int(r["format_total"]) for r in rows]
    content_rate = [100 * int(r["content_correct"]) / int(r["content_total"]) for r in rows]
    format_counts = [f'{r["format_valid"]}/{r["format_total"]}' for r in rows]
    content_counts = [f'{r["content_correct"]}/{r["content_total"]}' for r in rows]

    x = np.arange(len(rows))
    width = 0.34
    fig, ax = plt.subplots(figsize=(8.8, 4.7), constrained_layout=True)
    bars1 = ax.bar(x - width / 2, format_rate, width, color=GRAY, label="Legal format")
    bars2 = ax.bar(x + width / 2, content_rate, width, color=ORANGE, label="Correct content")
    for bars, rates, counts in ((bars1, format_rate, format_counts), (bars2, content_rate, content_counts)):
        for bar, rate, count in zip(bars, rates, counts):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                rate + 2.0,
                f"{rate:.1f}%\n{count}",
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold",
            )

    ax.axhline(33.3, color=RED, linestyle="--", linewidth=1.1)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 116)
    ax.set_ylabel("Rate (%)")
    ax.set_title("Legal format is not correct content")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    handles, legend_labels = ax.get_legend_handles_labels()
    handles.append(Line2D([0], [0], color=RED, linestyle="--", linewidth=1.1))
    legend_labels.append("3-class chance 33.3%")
    ax.legend(
        handles,
        legend_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=3,
        frameon=False,
        fontsize=8.5,
    )
    save(fig, "06-format-vs-content")


def fig_total_vs_group() -> None:
    rows = read_csv("06-total-vs-group.csv")
    labels = [
        "192 train\n14/16 groups",
        "4032 train\n175/336 groups",
        "Size dev\n0/32 groups\nbest 9/12",
        "Info dev\n0/32 groups\nbest 11/12",
    ]
    question = [100 * int(r["question_correct"]) / int(r["question_total"]) for r in rows]
    group = [100 * int(r["groups_correct"]) / int(r["groups_total"]) for r in rows]

    x = np.arange(len(rows))
    width = 0.34
    fig, ax = plt.subplots(figsize=(9.8, 4.9), constrained_layout=True)
    bars1 = ax.bar(x - width / 2, question, width, color=BLUE, label="Question accuracy")
    bars2 = ax.bar(x + width / 2, group, width, color=ORANGE, label="Complete groups all correct")
    for bars, values in ((bars1, question), (bars2, group)):
        for bar, value in zip(bars, values):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                value + 2.0,
                f"{value:.1f}%",
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold",
            )

    ax.set_xticks(x, labels)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Rate (%)")
    ax.set_title("Question accuracy hides complete-group failure")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    save(fig, "06-total-vs-group")


def main() -> None:
    fig_format_vs_content()
    fig_total_vs_group()


if __name__ == "__main__":
    main()
