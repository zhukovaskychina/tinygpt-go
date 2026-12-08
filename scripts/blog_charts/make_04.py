"""Generate figures for blog post 04 (answer-position loss).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_04.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "blog" / "training-pitfalls"
DATA = BASE / "data"
OUT = BASE / "assets"

BLUE = "#2b6cb0"
ORANGE = "#dd6b20"
GRAY = "#a0aec0"
GREEN = "#2f855a"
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


def fig_answer_ce() -> None:
    rows = read_csv("04-answer-ce.csv")
    methods = [
        ("baseline", "Sample-normalized", GRAY),
        ("fixed_divisor_7", "Fixed divisor 7", ORANGE),
        ("answer_equal_weight", "Answer equal weight 0.5", BLUE),
    ]
    classes = ["yes", "no", "unknown"]
    class_labels = ["Yes", "No", "Unknown"]

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), constrained_layout=True)
    x = np.arange(len(classes))
    width = 0.26

    for offset, (method, label, color) in zip((-width, 0, width), methods):
        ce = [float(next(r for r in rows if r["method"] == method and r["class"] == c)["ce"]) for c in classes]
        argmax = [
            int(next(r for r in rows if r["method"] == method and r["class"] == c)["argmax_correct"])
            for c in classes
        ]
        bars1 = axes[0].bar(x + offset, ce, width, color=color, label=label)
        bars2 = axes[1].bar(x + offset, argmax, width, color=color, label=label)
        for bar, value in zip(bars1, ce):
            axes[0].text(bar.get_x() + bar.get_width() / 2, value + 0.03, f"{value:.2f}", ha="center", fontsize=8)
        for bar, value in zip(bars2, argmax):
            axes[1].text(bar.get_x() + bar.get_width() / 2, value + 2, str(value), ha="center", fontsize=8)

    axes[0].set_xticks(x, class_labels)
    axes[0].set_ylim(0, 1.55)
    axes[0].set_ylabel("Answer-position CE")
    axes[0].set_title("Lower is better")
    axes[1].set_xticks(x, class_labels)
    axes[1].set_ylim(0, 105)
    axes[1].set_ylabel("Answer argmax correct / 100")
    axes[1].set_title("Higher is better")
    for ax in axes:
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axis(ax)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.5)
    fig.suptitle("Equal weight on the answer position lifts all three classes", fontsize=13, fontweight="bold")
    save(fig, "04-answer-ce")


def fig_panel() -> None:
    rows = read_csv("04-panel.csv")
    labels = ["Total", "Yes", "No", "Unknown"]
    keys = ["total", "yes", "no", "unknown"]
    baseline = [float(next(r for r in rows if r["metric"] == k)["baseline"]) for k in keys]
    improved = [float(next(r for r in rows if r["metric"] == k)["answer_equal_weight"]) for k in keys]

    x = np.arange(len(keys))
    width = 0.36
    fig, ax = plt.subplots(figsize=(8.6, 4.5))
    bars1 = ax.bar(x - width / 2, baseline, width, color=GRAY, label="Baseline")
    bars2 = ax.bar(x + width / 2, improved, width, color=BLUE, label="Answer equal weight 0.5")
    for group in (bars1, bars2):
        for bar in group:
            value = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                value + 1.5,
                f"{value:.1f}%",
                ha="center",
                va="bottom",
                fontsize=9,
            )
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Accuracy (%)")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.set_title("Official two-hop panel: unknown goes from 0% to 54.7%")
    fig.tight_layout()
    save(fig, "04-panel")


def main() -> None:
    fig_answer_ce()
    fig_panel()


if __name__ == "__main__":
    main()
