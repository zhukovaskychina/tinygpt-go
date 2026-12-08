"""Generate figures for blog post 01 (33% misdiagnosis).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_01.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "blog" / "training-pitfalls"
DATA = BASE / "data"
OUT = BASE / "assets"

SIZE_COLOR = "#2b6cb0"
INFO_COLOR = "#dd6b20"
GRID_COLOR = "#e2e8f0"
TEXT_COLOR = "#1a202c"
MUTED_COLOR = "#a0aec0"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.edgecolor": "#cbd5e0",
        "axes.labelcolor": TEXT_COLOR,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "xtick.color": TEXT_COLOR,
        "ytick.color": TEXT_COLOR,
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


def fig_controls() -> None:
    rows = read_csv("01-controls.csv")
    probes = [
        ("original_training", "Original training set (n=96)"),
        ("renamed_entities", "Renamed entities (n=96)"),
        ("neutral_prefix", "+12-char neutral prefix (n=96)"),
        ("public_holdout", "Public holdout (n=528 / 816)"),
    ]
    values = {task: {} for task in ("size", "information")}
    for row in rows:
        values[row["task"]][row["probe"]] = row

    fig, ax = plt.subplots(figsize=(8.4, 4.6))
    y = np.arange(len(probes))
    height = 0.36

    for offset, task, color, label in (
        (-height / 2, "size", SIZE_COLOR, "Size comparison"),
        (height / 2, "information", INFO_COLOR, "Information insufficiency"),
    ):
        acc = [float(values[task][key]["accuracy"]) * 100 for key, _ in probes]
        bars = ax.barh(y + offset, acc, height=height, color=color, label=label)
        for bar, (key, _) in zip(bars, probes):
            row = values[task][key]
            ax.text(
                bar.get_width() + 1.2,
                bar.get_y() + bar.get_height() / 2,
                f'{row["correct"]}/{row["total"]}',
                va="center",
                ha="left",
                fontsize=8.5,
                color=TEXT_COLOR,
            )

    ax.set_yticks(y, [label for _, label in probes])
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.xaxis.set_major_locator(MultipleLocator(20))
    ax.set_xlabel("Accuracy (%)")
    ax.axvline(100 / 3, color="#718096", linestyle="--", linewidth=1.2)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    handles = [
        Line2D([0], [0], color=SIZE_COLOR, linewidth=6, label="Size comparison"),
        Line2D([0], [0], color=INFO_COLOR, linewidth=6, label="Information insufficiency"),
        Line2D([0], [0], color="#718096", linestyle="--", linewidth=1.2, label="Chance (33.3%)"),
    ]
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=9)
    ax.set_title("Accuracy collapses when surface form changes")
    fig.tight_layout()
    save(fig, "01-controls")


def read_confusion(name: str) -> np.ndarray:
    rows = read_csv(name)
    order = {"yes": 0, "no": 1, "unknown": 2}
    grid = np.zeros((3, 4), dtype=int)
    for row in rows:
        grid[order[row["gold"]]] = [
            int(row["pred_yes"]),
            int(row["pred_no"]),
            int(row["pred_unknown"]),
            int(row["pred_invalid"]),
        ]
    return grid


def fig_confusion() -> None:
    panels = [
        ("Size comparison (n=528)", read_confusion("01-confusion-size.csv")),
        ("Information insufficiency (n=816)", read_confusion("01-confusion-information.csv")),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6), constrained_layout=True)
    vmax = 272
    cmap = plt.get_cmap("Blues")

    for ax, (title, grid) in zip(axes, panels):
        image = ax.imshow(grid, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        ax.set_xticks(range(4), ["Yes", "No", "Unknown", "Invalid"])
        ax.set_yticks(range(3), ["Yes", "No", "Unknown"])
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Gold")
        ax.set_title(title)
        for i in range(3):
            for j in range(4):
                value = grid[i, j]
                color = "white" if value > vmax * 0.55 else "#2d3748"
                if value == 0:
                    color = MUTED_COLOR
                ax.text(j, i, str(value), ha="center", va="center", fontsize=10, color=color)
        ax.set_xticks(np.arange(-0.5, 4, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 3, 1), minor=True)
        ax.grid(which="minor", color="white", linewidth=1.5)
        ax.tick_params(which="minor", length=0)

    fig.colorbar(image, ax=axes, fraction=0.025, pad=0.02, label="Questions")
    fig.suptitle("Predictions barely follow the gold label", fontsize=13, fontweight="bold")
    save(fig, "01-confusion")


def main() -> None:
    fig_controls()
    fig_confusion()


if __name__ == "__main__":
    main()
