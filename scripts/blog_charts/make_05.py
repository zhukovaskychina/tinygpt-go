"""Generate figures for blog post 05 (scale vs repetition).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_05.py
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
DARK_BLUE = "#1a365d"
LIGHT_BLUE = "#63b3ed"
ORANGE = "#dd6b20"
GRAY = "#a0aec0"
GREEN = "#2f855a"
PURPLE = "#6b46c1"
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


def fig_scale_repeat() -> None:
    rows = read_csv("05-scale-repeat.csv")
    values = {(r["setup"], r["split"]): float(r["accuracy"]) for r in rows}

    bars = [
        ("15k rows x 128 epochs", "train", GRAY, "Train (15k x128)"),
        ("15k rows x 128 epochs", "new", BLUE, "New (15k x128)"),
        ("600k rows x 1 epoch", "train", GRAY, "Train (600k x1)"),
        ("600k rows x 1 epoch", "new familiar", LIGHT_BLUE, "New, familiar names"),
        ("600k rows x 1 epoch", "new novel", DARK_BLUE, "New, novel names"),
    ]
    tick_labels = [
        "15k rows\nx128 epochs",
        "15k rows\nx128 epochs",
        "600k rows\nx1 epoch",
        "600k rows\nx1 epoch",
        "600k rows\nx1 epoch",
    ]
    positions = [0, 1, 3, 4, 5]
    heights = [values[(s, k)] for s, k, _, _ in bars]
    colors = [c for _, _, c, _ in bars]

    fig, ax = plt.subplots(figsize=(10.4, 4.8), constrained_layout=True)
    drawn = ax.bar(positions, heights, width=0.78, color=colors)
    for bar, value in zip(drawn, heights):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + 1.8,
            f"{value:.1f}%" if value % 1 else f"{value:.0f}%",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )

    ax.axhline(33.3, color=RED, linestyle="--", linewidth=1.2)
    ax.text(2.15, 35.2, "3-class chance 33.3%", color=RED, fontsize=8.5, ha="left")
    ax.axvline(2.0, color="#cbd5e0", linewidth=1.0, linestyle=":")

    ax.set_xticks(positions, tick_labels)
    ax.set_ylim(0, 135)
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Same model, same task: repetition produces a memorizer")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    handles = [
        plt.Rectangle((0, 0), 1, 1, color=GRAY),
        plt.Rectangle((0, 0), 1, 1, color=BLUE),
        plt.Rectangle((0, 0), 1, 1, color=LIGHT_BLUE),
        plt.Rectangle((0, 0), 1, 1, color=DARK_BLUE),
    ]
    ax.legend(handles, ["Train rows", "New (15k)", "New familiar (600k)", "New novel (600k)"],
              loc="upper left", frameon=False, fontsize=8.5, ncol=2)
    save(fig, "05-scale-repeat")


def fig_exposure_cap() -> None:
    rows = read_csv("05-exposure-cap.csv")
    rows = sorted(rows, key=lambda r: (-int(r["cap"]), r["ability"]))
    color_of = {"memory": PURPLE, "language": GREEN, "rule": BLUE, "context": ORANGE}

    fig, ax = plt.subplots(figsize=(8.8, 4.8))
    y = np.arange(len(rows))
    caps = [int(r["cap"]) for r in rows]
    colors = [color_of[r["kind"]] for r in rows]
    bars = ax.barh(y, caps, color=colors, height=0.68)
    for bar, cap in zip(bars, caps):
        ax.text(cap + 0.08, bar.get_y() + bar.get_height() / 2, f"{cap}x",
                va="center", fontsize=9, fontweight="bold")

    ax.set_yticks(y, [r["ability"] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 6)
    ax.set_xlabel("Cumulative row exposure cap (includes prior runs)")
    ax.set_title("One repetition budget for every ability is the wrong budget")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    handles = [
        plt.Rectangle((0, 0), 1, 1, color=PURPLE),
        plt.Rectangle((0, 0), 1, 1, color=GREEN),
        plt.Rectangle((0, 0), 1, 1, color=BLUE),
        plt.Rectangle((0, 0), 1, 1, color=ORANGE),
    ]
    ax.legend(handles, ["Exact memory", "Language", "Rule transfer", "Context process"],
              loc="lower right", frameon=False, fontsize=8.5)
    fig.tight_layout()
    save(fig, "05-exposure-cap")


def fig_category_weights() -> None:
    rows = read_csv("05-category-weights.csv")
    rows = sorted(rows, key=lambda r: -float(r["weight"]))
    group_color = {"core": BLUE, "generation": GREEN, "replay": GRAY}
    totals = {}
    for r in rows:
        totals[r["group"]] = totals.get(r["group"], 0) + float(r["weight"])

    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    y = np.arange(len(rows))
    weights = [float(r["weight"]) for r in rows]
    colors = [group_color[r["group"]] for r in rows]
    bars = ax.barh(y, weights, color=colors, height=0.7)
    for bar, weight in zip(bars, weights):
        ax.text(weight + 0.25, bar.get_y() + bar.get_height() / 2, f"{weight:.0f}%",
                va="center", fontsize=8.5)

    ax.set_yticks(y, [r["category"] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 20)
    ax.set_xlabel("Share of sampled training batches (%)")
    ax.set_title("A real 15-pool mix: weights sum to 100, replay is explicit")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    handles = [
        plt.Rectangle((0, 0), 1, 1, color=BLUE),
        plt.Rectangle((0, 0), 1, 1, color=GREEN),
        plt.Rectangle((0, 0), 1, 1, color=GRAY),
    ]
    ax.legend(
        handles,
        [
            f"Core tasks {totals['core']:.0f}%",
            f"Generation {totals['generation']:.0f}%",
            f"Replay {totals['replay']:.0f}%",
        ],
        loc="lower right",
        frameon=False,
        fontsize=8.5,
    )
    fig.tight_layout()
    save(fig, "05-category-weights")


def fig_dag() -> None:
    rows = read_csv("05-dag.csv")
    labels = ["Train rows", "New, familiar", "New, novel", "Official panel"]
    keys = ["train", "new familiar", "new novel", "official"]
    colors = [GRAY, LIGHT_BLUE, BLUE, RED]

    x = np.arange(len(rows))
    width = 0.19
    fig, ax = plt.subplots(figsize=(9.2, 4.8), constrained_layout=True)
    for offset, key, label, color in zip((-1.5 * width, -0.5 * width, 0.5 * width, 1.5 * width),
                                        keys, labels, colors):
        vals = [float(r[key]) for r in rows]
        bars = ax.bar(x + offset, vals, width, color=color, label=label)
        for bar, value in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, value + 1.2, f"{value:.1f}",
                    ha="center", fontsize=8)

    ax.axhline(33.3, color=RED, linestyle="--", linewidth=1.1)
    ax.text(1.47, 34.0, "chance", color=RED, fontsize=8.5, ha="right")
    ax.set_xticks(x, [r["training"] for r in rows])
    ax.set_ylim(0, 82)
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Random DAG: more epochs lift train rows, not the official panel")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(loc="upper right", frameon=False, fontsize=8.5, ncol=2)
    save(fig, "05-dag")


def main() -> None:
    fig_scale_repeat()
    fig_exposure_cap()
    fig_category_weights()
    fig_dag()


if __name__ == "__main__":
    main()
