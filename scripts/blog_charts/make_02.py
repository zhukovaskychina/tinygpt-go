"""Generate figures for blog post 02 (epoch budget).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_02.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "blog" / "training-pitfalls"
DATA = BASE / "data"
OUT = BASE / "assets"

BLUE = "#2b6cb0"
ORANGE = "#dd6b20"
RED = "#c53030"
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


def fig_fit_192() -> None:
    rows = read_csv("02-fit-192.csv")
    epoch = [float(r["epoch"]) for r in rows]
    acc = [float(r["accuracy_percent"]) for r in rows]

    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    ax.plot(epoch, acc, color=BLUE, linewidth=2.2, marker="o", markersize=6)
    for r in rows:
        is_first = float(r["epoch"]) == 0
        ax.annotate(
            f'{r["accuracy_percent"]}%  ·  groups {r["groups_correct"]}/{r["groups_total"]}',
            (float(r["epoch"]), float(r["accuracy_percent"])),
            textcoords="offset points",
            xytext=(14, 6) if is_first else (0, 10),
            ha="left" if is_first else "center",
            fontsize=8.5,
            color=TEXT,
        )
    ax.axhline(100 / 3, color=GRAY, linestyle="--", linewidth=1.2)
    ax.text(105, 35.4, "chance (33.3%)", color=GRAY, fontsize=8.5)
    ax.set_xlim(-5, 180)
    ax.set_ylim(0, 108)
    ax.set_xlabel("Training epoch  (steps × batch ÷ 192 rows)")
    ax.set_ylabel("Training accuracy (%)")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.set_title("192 rows: it can fit, but it needs ~167 epochs")
    fig.tight_layout()
    save(fig, "02-fit-192")


def fig_fit_4032() -> None:
    rows = read_csv("02-fit-4032.csv")
    epoch = [float(r["epoch"]) for r in rows]
    acc = [float(r["accuracy_percent"]) for r in rows]
    ce = [float(r["answer_ce"]) for r in rows]

    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    ax.plot(epoch, acc, color=BLUE, linewidth=2.2, marker="o", markersize=6, label="Training accuracy")
    ax.set_xlabel("Training epoch  (steps × batch ÷ 4032 rows)")
    ax.set_ylabel("Training accuracy (%)", color=BLUE)
    ax.tick_params(axis="y", labelcolor=BLUE)
    ax.set_ylim(40, 70)
    ax.set_xlim(0, 36)

    ax2 = ax.twinx()
    ax2.plot(epoch, ce, color=ORANGE, linewidth=2.2, marker="s", markersize=5.5, label="Answer-position CE")
    ax2.set_ylabel("Answer-position CE", color=ORANGE)
    ax2.tick_params(axis="y", labelcolor=ORANGE)
    ax2.set_ylim(0.55, 1.0)

    for i, r in enumerate(rows):
        ax.annotate(
            f'{r["accuracy_percent"]}%',
            (epoch[i], acc[i]),
            textcoords="offset points",
            xytext=(-6, 12),
            ha="right",
            fontsize=8.5,
            color=TEXT,
        )
        ax2.annotate(
            f'{float(r["answer_ce"]):.3f}',
            (epoch[i], ce[i]),
            textcoords="offset points",
            xytext=(8, -14),
            ha="left",
            fontsize=8.5,
            color=ORANGE,
        )
    ax.text(
        1.0,
        68.5,
        "gain per 8 epochs: +5.6  →  +5.1  →  +2.2",
        fontsize=9,
        color=RED,
        fontweight="bold",
    )

    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    handles = [
        Line2D([0], [0], color=BLUE, marker="o", linewidth=2.2, label="Training accuracy (%)"),
        Line2D([0], [0], color=ORANGE, marker="s", linewidth=2.2, label="Answer-position CE"),
    ]
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=9)
    ax.set_title("4032 rows: still improving at 32 epochs, and slowing down")
    fig.tight_layout()
    save(fig, "02-fit-4032")


def fig_steps_epoch() -> None:
    rows = read_csv("02-steps-epoch.csv")
    groups: dict[int, list[dict[str, str]]] = {}
    for r in rows:
        groups.setdefault(int(r["rows"]), []).append(r)

    fig, ax = plt.subplots(figsize=(8.4, 4.5))
    colors = {4032: BLUE, 192: ORANGE}
    labels = {4032: "4032-row course", 192: "192-row subset"}

    for row_count, items in groups.items():
        items.sort(key=lambda r: int(r["steps"]))
        x = [int(r["steps"]) for r in items]
        y = [float(r["epoch"]) for r in items]
        ax.plot(x, y, color=colors[row_count], linewidth=2.2, marker="o", markersize=6, label=labels[row_count])

    ax.axhspan(1, 4, color=RED, alpha=0.12, linewidth=0)
    ax.text(4300, 2.15, "historical range: 1–4 epochs", color=RED, fontsize=9, va="center")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([500, 1000, 2000, 4000, 16000, 64000])
    ax.set_xticklabels(["500", "1k", "2k", "4k", "16k", "64k"])
    ax.yaxis.set_major_locator(FixedLocator([1, 2, 4, 8, 16, 32, 64, 128, 167]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlabel("Adam updates (steps)")
    ax.set_ylabel("Epochs over the training rows")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.set_title("The same step count is a different epoch count per dataset")
    fig.tight_layout()
    save(fig, "02-steps-epoch")


def fig_width() -> None:
    rows = read_csv("02-width.csv")
    epoch = [float(r["epoch"]) for r in rows]
    steps = [int(r["steps"]) for r in rows]
    acc64 = [float(r["accuracy_64"]) for r in rows]
    acc128 = [float(r["accuracy_128"]) for r in rows]
    min64 = [float(r["seconds_64"]) / 60 for r in rows]
    min128 = [float(r["seconds_128"]) / 60 for r in rows]

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), constrained_layout=True)
    for ax, x64, x128, xlabel, title in (
        (axes[0], epoch, epoch, "Training epoch  (192 rows)", "By epoch: 128 dim keeps climbing"),
        (axes[1], min64, min128, "Wall-clock minutes", "By wall-clock: 64 dim wins early"),
    ):
        ax.plot(x64, acc64, color=BLUE, linewidth=2.2, marker="o", markersize=5.5, label="64 dim")
        ax.plot(x128, acc128, color=ORANGE, linewidth=2.2, marker="s", markersize=5.5, label="128 dim")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Training accuracy (%)")
        ax.set_ylim(32, 76)
        ax.grid(color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axis(ax)
        ax.set_title(title)

    axes[0].axvspan(0, 1.5, color=RED, alpha=0.10, linewidth=0)
    axes[0].text(1.8, 35, "old width test:\n1 epoch", color=RED, fontsize=8.5, va="center")
    axes[0].annotate("71.9%", (41.7, 71.9), textcoords="offset points", xytext=(4, -14), fontsize=8.5, color=ORANGE)
    axes[0].annotate("40.6%", (41.7, 40.6), textcoords="offset points", xytext=(4, -14), fontsize=8.5, color=BLUE)

    axes[1].annotate("9.5 min", (min64[-1], acc64[-1]), textcoords="offset points", xytext=(-8, -16), fontsize=8.5, color=BLUE)
    axes[1].annotate("65 min", (min128[-1], acc128[-1]), textcoords="offset points", xytext=(-20, -16), fontsize=8.5, color=ORANGE)
    axes[0].legend(loc="upper left", frameon=False, fontsize=9)
    fig.suptitle("Width helps by epoch, but costs 6.9× per step", fontsize=13, fontweight="bold")
    save(fig, "02-width")


def main() -> None:
    fig_fit_192()
    fig_fit_4032()
    fig_steps_epoch()
    fig_width()


if __name__ == "__main__":
    main()
