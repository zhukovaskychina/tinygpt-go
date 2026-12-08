"""Generate figures for blog post 08 (training performance).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_08.py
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
LIGHT_BLUE = "#63b3ed"
GRAY = "#a0aec0"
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


def fig_kernel() -> None:
    rows = read_csv("08-kernel.csv")
    panels = ["64d", "128d"]
    titles = {"64d": "64-dim model (943k params)", "128d": "128-dim model (2.18M params)"}

    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.9), constrained_layout=True)
    for ax, panel in zip(axes, panels):
        subset = [r for r in rows if r["panel"] == panel]
        labels = [r["config"] for r in subset]
        values = [float(r["seconds"]) for r in subset]
        colors = []
        for r in subset:
            if r["config"].startswith("Value"):
                colors.append(GRAY)
            elif "8w" in r["config"]:
                colors.append(LIGHT_BLUE)
            else:
                colors.append(BLUE)
        x = np.arange(len(subset))
        bars = ax.bar(x, values, color=colors, width=0.62)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value * 1.025,
                    f"{value:g}s", ha="center", va="bottom", fontsize=9, fontweight="bold")

        for r in subset:
            if r["speedup"]:
                idx = labels.index(r["config"])
                value = float(r["seconds"])
                ax.text(idx - 0.5, value * 0.55, f"{float(r['speedup']):g}×",
                        ha="center", va="center", fontsize=12, fontweight="bold", color=GREEN)

        ax.set_xticks(x, labels)
        ax.set_title(titles[panel], fontsize=11)
        ax.set_ylim(0, max(values) * 1.18)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axis(ax)
        if panel == "64d":
            ax.set_ylabel("Seconds for 100 update steps")

    fig.suptitle("Same 100 steps, same batch: flat kernel 5.6–8.2× faster",
                 fontsize=12, fontweight="bold")
    fig.text(
        0.5,
        -0.035,
        "i5-13500H, batch 8, identical random sequence. Value with 8 workers was not measured.",
        ha="center",
        fontsize=8.5,
        color="#4a5568",
    )
    save(fig, "08-kernel")


def fig_dim_scaling() -> None:
    rows = read_csv("08-dim-scaling.csv")
    pairs = [r["pair"] for r in rows]
    ratios = [float(r["ratio"]) for r in rows]
    d64 = [float(r["dim64_sec"]) for r in rows]
    d128 = [float(r["dim128_sec"]) for r in rows]

    fig, ax = plt.subplots(figsize=(7.6, 4.6), constrained_layout=True)
    x = np.arange(len(rows))
    width = 0.34

    bars64 = ax.bar(x - width / 2, [1.0] * len(rows), width, color=GRAY, label="64-dim (1.0×)")
    bars128 = ax.bar(x + width / 2, ratios, width, color=BLUE, label="128-dim relative cost")

    for bar, sec in zip(bars64, d64):
        ax.text(bar.get_x() + bar.get_width() / 2, 1.05, f"{sec:g}s",
                ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    for bar, sec, ratio in zip(bars128, d128, ratios):
        ax.text(bar.get_x() + bar.get_width() / 2, ratio + 0.12, f"{ratio:g}×",
                ha="center", va="bottom", fontsize=10, fontweight="bold", color=BLUE)
        ax.text(bar.get_x() + bar.get_width() / 2, ratio / 2, f"{sec:g}s",
                ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")

    ax.set_xticks(x, ["Value path\n(fit diagnostic)", "Flat kernel\n(100-step bench)"])
    ax.set_ylabel("Per-step cost relative to 64-dim")
    ax.set_ylim(0, 8.0)
    ax.axhline(1.0, color="#4a5568", linewidth=0.8, linestyle=":")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(loc="upper right", frameon=False, fontsize=8.5)
    ax.set_title("Flat kernel cuts the 128-dim penalty from 6.9× to 3.1×")
    fig.text(
        0.5,
        -0.04,
        "Each pair is a within-run comparison. Value: 192 rows, batch 8, workers 8, 1,000 steps. "
        "Flat: 100 steps, batch 8, workers 4. Absolute seconds are not comparable across pairs.",
        ha="center",
        fontsize=8,
        color="#4a5568",
    )
    save(fig, "08-dim-scaling")


def main() -> None:
    fig_kernel()
    fig_dim_scaling()


if __name__ == "__main__":
    main()
