"""Generate figures for blog post 09 (Go <-> PyTorch parity).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_09.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "blog" / "training-pitfalls"
DATA = BASE / "data"
OUT = BASE / "assets"

BLUE = "#2b6cb0"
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


def fig_pipeline() -> None:
    fig, ax = plt.subplots(figsize=(10.6, 4.4), constrained_layout=True)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    boxes = [
        (
            0.02,
            "Go model\ninternal/model/gpt.go\n*autograd.Value",
            "#ebf4ff",
            BLUE,
        ),
        (
            0.38,
            "checkpoint.json\nversion 1 / 2 / 3 / 4\nconfig · vocabulary · weights",
            "#f7fafc",
            "#4a5568",
        ),
        (
            0.74,
            "PyTorch model\ntools/torch_gpt.py\nnn.Module · GPU train",
            "#f0fff4",
            GREEN,
        ),
    ]
    width, height, y0 = 0.24, 0.34, 0.40
    for x, label, face, edge in boxes:
        ax.add_patch(
            FancyBboxPatch(
                (x, y0), width, height,
                boxstyle="round,pad=0.012,rounding_size=0.02",
                facecolor=face, edgecolor=edge, linewidth=1.4,
            )
        )
        ax.text(x + width / 2, y0 + height / 2, label, ha="center", va="center",
                fontsize=9.5, color=TEXT, linespacing=1.5)

    def arrow(x1, x2, y, label):
        ax.add_patch(
            FancyArrowPatch(
                (x1, y), (x2, y),
                arrowstyle="<|-|>", mutation_scale=13,
                color="#4a5568", linewidth=1.3,
            )
        )
        ax.text((x1 + x2) / 2, y + 0.035, label, ha="center", va="bottom",
                fontsize=8.0, color="#4a5568", linespacing=1.35)

    arrow(0.26, 0.38, 0.57, "transpose\nweights")
    arrow(0.62, 0.74, 0.57, "version\ngate")

    ax.text(
        0.5, 0.235,
        "Parameter order: token, position, [q, k, v, out, fc, proj, γ1, β1, γ2, β2] × layers, final γ/β, head",
        ha="center", va="center", fontsize=8.8, color=TEXT,
    )
    ax.text(
        0.5, 0.165,
        "Version: 1 default · 2 byte fallback · 3 ALiBi · 4 GELU — a wrong version is rejected by Go",
        ha="center", va="center", fontsize=8.8, color=RED,
    )
    ax.text(
        0.5, 0.085,
        "Same weights → greedy output byte-identical, including the model's known errors",
        ha="center", va="center", fontsize=9.2, color=GREEN, fontweight="bold",
    )
    ax.set_title("One checkpoint, two stacks: the conversion path")
    save(fig, "09-pipeline")


def fig_batch() -> None:
    rows = read_csv("09-batch.csv")
    batches = [int(r["batch"]) for r in rows]
    step = [float(r["step_ms"]) for r in rows]
    per_sample = [float(r["per_sample_ms"]) for r in rows]
    vram = [float(r["vram_gb"]) for r in rows]
    x = np.arange(len(rows))

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.0, 4.6), constrained_layout=True,
        gridspec_kw={"width_ratios": [1.65, 1.0]},
    )

    ax1.plot(x, step, marker="o", color=BLUE, linewidth=2, label="ms per step")
    ax1.set_xticks(x, [str(b) for b in batches])
    ax1.set_xlabel("Batch size")
    ax1.set_ylabel("ms per step", color=BLUE)
    ax1.tick_params(axis="y", labelcolor=BLUE)
    ax1.grid(axis="y", color=GRID, linewidth=0.8)
    ax1.set_axisbelow(True)
    style_axis(ax1)
    ax1.set_ylim(0, 130)

    ax1b = ax1.twinx()
    ax1b.plot(x, per_sample, marker="s", color=GREEN, linewidth=2, label="ms per sample")
    ax1b.set_ylabel("ms per sample", color=GREEN)
    ax1b.tick_params(axis="y", labelcolor=GREEN)
    ax1b.set_ylim(0, 2.0)

    ax1.axvline(2, color=RED, linestyle="--", linewidth=1.1)
    ax1.text(2.12, 105, "batch 256\n15.5 ms/step\n32× samples vs 8",
             fontsize=8.5, color=RED, va="top")
    for i, value in enumerate(step):
        ax1.text(i, value + 3.5, f"{value:g}", ha="center", fontsize=8, color=BLUE)
    for i, value in enumerate(per_sample):
        ax1b.text(i, value + 0.06, f"{value:g}", ha="center", fontsize=7.5, color=GREEN)

    ax2.bar(x, vram, color=[GREEN if i == 2 else (RED if i == 5 else GRAY) for i in range(len(rows))],
            width=0.62)
    ax2.axhline(24, color=RED, linestyle="--", linewidth=1.1)
    ax2.text(len(rows) - 0.55, 22.4, "24 GB card limit", ha="right", fontsize=8.5, color=RED)
    for i, value in enumerate(vram):
        ax2.text(i, value + 0.6, f"{value:g}", ha="center", va="bottom", fontsize=7.8)
    ax2.set_xticks(x, [str(b) for b in batches])
    ax2.set_xlabel("Batch size")
    ax2.set_ylabel("VRAM (GB)")
    ax2.set_ylim(0, 26)
    ax2.grid(axis="y", color=GRID, linewidth=0.8)
    ax2.set_axisbelow(True)
    style_axis(ax2)

    fig.suptitle("Batch 256: 32× the samples per step, same step time",
                 fontsize=12, fontweight="bold")
    fig.text(
        0.5,
        -0.04,
        "RTX 4090 D 24 GB, 3 layers / 64 dim / vocab 4,161 / seq 140. "
        "Batch 2,048 uses 20.8 GB — too close to the limit.",
        ha="center",
        fontsize=8.3,
        color="#4a5568",
    )
    save(fig, "09-batch")


def main() -> None:
    fig_pipeline()
    fig_batch()


if __name__ == "__main__":
    main()
