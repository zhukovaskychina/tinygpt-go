"""Generate figures for blog post 10 (long context: capacity vs coverage).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_10.py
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
GRAY = "#a0aec0"
DARK_GRAY = "#718096"
GREEN = "#2f855a"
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


def fig_coverage() -> None:
    rows = read_csv("10-coverage.csv")
    trained = next(r for r in rows if r["segment"] == "trained")
    never = next(r for r in rows if r["segment"] == "never_trained")
    t_end = float(trained["end"])
    n_end = float(never["end"])

    fig, ax = plt.subplots(figsize=(10.4, 3.9), constrained_layout=True)
    ax.barh([1], [t_end], left=0, height=0.46, color=BLUE,
            edgecolor="white", linewidth=0.8)
    ax.barh([1], [n_end - t_end], left=t_end, height=0.46, color="#edf2f7",
            edgecolor=GRAY, linewidth=1.0, hatch="//")
    ax.axvline(t_end, color=RED, linestyle="--", linewidth=1.2)
    ax.text(t_end + 90, 1.34, "training text ends ~800;\npositions 1,000+ never received gradient",
            fontsize=8.6, color=RED, va="center")

    ax.text(t_end / 2, 1, "trained\n0 – ~800", ha="center", va="center",
            fontsize=10, color="white", fontweight="bold")
    ax.text((t_end + n_end) / 2 + 250, 1, "never trained\n~800 – 8,192", ha="center",
            va="center", fontsize=10.5, color=DARK_GRAY, fontweight="bold")

    ax.annotate(
        "", xy=(n_end, 0.62), xytext=(0, 0.62),
        arrowprops=dict(arrowstyle="<|-|>", color="#4a5568", linewidth=1.2),
    )
    ax.text(n_end / 2, 0.42, "context = 8,192 positions allocated",
            ha="center", va="top", fontsize=9.2, color="#4a5568")

    ax.set_xlim(0, 8600)
    ax.set_ylim(0.15, 1.55)
    ax.set_yticks([])
    ax.set_xlabel("Token position")
    ax.set_xticks([0, 800, 2048, 4096, 6144, 8192])
    ax.set_xticklabels(["0", "800", "2,048", "4,096", "6,144", "8,192"])
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    fig.suptitle("8,192 positions allocated, ~800 ever trained",
                 fontsize=13, fontweight="bold")
    fig.text(
        0.5, -0.06,
        "39M model: position table 8,192 × 384 = 3.15M params (8% of 39M); "
        "training text max ~800 chars.\n"
        "Coverage diagram from the long-context diagnosis, not a measured gradient histogram.",
        ha="center", fontsize=8.3, color="#4a5568", linespacing=1.45,
    )
    save(fig, "10-coverage")


def fig_long_eval() -> None:
    rows = read_csv("10-long-eval.csv")
    buckets = [r["bucket"] for r in rows]
    reading = [100.0 * int(r["reading_correct"]) / int(r["reading_total"]) for r in rows]
    memory = [100.0 * int(r["memory_correct"]) / int(r["memory_total"]) for r in rows]
    x = np.arange(len(rows))
    width = 0.36

    fig, ax = plt.subplots(figsize=(9.6, 4.9), constrained_layout=True)
    bars1 = ax.bar(x - width / 2, reading, width, label="long reading",
                   color=BLUE, edgecolor="white")
    bars2 = ax.bar(x + width / 2, memory, width, label="long memory",
                   color=GREEN, edgecolor="white")

    for bars, values, totals in (
        (bars1, [r["reading_correct"] for r in rows], [r["reading_total"] for r in rows]),
        (bars2, [r["memory_correct"] for r in rows], [r["memory_total"] for r in rows]),
    ):
        for bar, correct, total in zip(bars, values, totals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.35,
                    f"{correct}/{total}", ha="center", va="bottom",
                    fontsize=8.2, color=TEXT)

    ax.set_xticks(x, [f"{b}\ntokens" for b in buckets])
    ax.set_xlabel("Prompt length bucket")
    ax.set_ylabel("Strict field match (%)")
    ax.set_ylim(0, 10)
    ax.set_yticks([0, 2.5, 5, 7.5, 10])
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(frameon=False, loc="upper right", fontsize=9)
    ax.text(
        0.015, 0.94,
        "Totals: reading 3/64 · memory 1/64 · tool first call 0/8\n"
        "Initialization: reading 0/64 · memory 0/64 · tool 0/8",
        transform=ax.transAxes, fontsize=8.6, color="#4a5568", va="top",
        linespacing=1.5,
    )

    fig.suptitle("Trained on 8K buckets, still near zero at every length",
                 fontsize=13, fontweight="bold")
    fig.text(
        0.5, -0.07,
        "23M model, 546,544 rows, 512 steps, ~1 epoch. Long rows padded to gold answer length; "
        "eval prompt length fixed to\nthe bucket ceiling minus 32 (tool: minus 192). "
        "Small programmatic control set, not a natural long-dialogue test.",
        ha="center", fontsize=8.1, color="#4a5568", linespacing=1.45,
    )
    save(fig, "10-long-eval")


def main() -> None:
    fig_coverage()
    fig_long_eval()


if __name__ == "__main__":
    main()
