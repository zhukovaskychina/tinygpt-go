"""Generate figures for blog post 07 (capability forgetting).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_07.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize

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


def ability_label(name: str, baseline: str) -> str:
    if name == "chat_mt":
        return f"Chat-MT ({baseline}, diag)"
    return f"{name.capitalize()} ({baseline})"


def fig_six_ability() -> None:
    rows = read_csv("07-six-ability.csv")
    baseline = np.array([float(r["baseline"]) for r in rows])
    copy = [None if not r["copy_mix_15k"] else float(r["copy_mix_15k"]) - b for r, b in zip(rows, baseline)]
    replay = [float(r["replay_only_3k"]) - b for r, b in zip(rows, baseline)]

    data = np.full((len(rows), 2), np.nan)
    for i, (c, rp) in enumerate(zip(copy, replay)):
        if c is not None:
            data[i, 0] = c
        data[i, 1] = rp

    masked = np.ma.masked_invalid(data)
    cmap = plt.get_cmap("RdYlGn").copy()
    cmap.set_bad("#e2e8f0")

    fig, ax = plt.subplots(figsize=(8.8, 5.2), constrained_layout=True)
    im = ax.imshow(masked, aspect="auto", cmap=cmap, norm=Normalize(vmin=-50, vmax=0))

    ax.set_xticks([0, 1], ["Copy mix\n15k updates\ncopy 0%", "Replay only\n3k updates\ncopy n/a"])
    ax.set_yticks(range(len(rows)), [ability_label(r["ability"], r["baseline"]) for r in rows])
    ax.tick_params(axis="x", length=0, pad=6)
    ax.tick_params(axis="y", length=0)

    for i in range(len(rows)):
        for j in range(2):
            value = data[i, j]
            if np.isnan(value):
                ax.text(j, i, "n/a", ha="center", va="center", fontsize=9, color="#4a5568")
            else:
                weight = "bold" if value < -5 else "normal"
                ax.text(j, i, f"{value:+.1f}", ha="center", va="center", fontsize=9,
                        fontweight=weight, color="#1a202c")

    # Chat-MT is a diagnostic, not one of the six ability gates.
    ax.axhline(2.5, color="white", linewidth=2)
    ax.axhline(3.5, color="white", linewidth=2)

    cbar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.03)
    cbar.set_label("Δ points vs baseline")
    ax.set_title("Same weight, new skill: old abilities pay")
    fig.text(
        0.5,
        -0.03,
        "Row label = baseline score. Bold = drop > 5 points. Chat-MT is diagnostic, not one of the six.",
        ha="center",
        fontsize=8.5,
        color="#4a5568",
    )
    save(fig, "07-six-ability")


def fig_updates() -> None:
    rows = read_csv("07-updates.csv")
    labels = []
    for r in rows:
        if r["copy_status"] == "not_evaluated":
            copy_text = "copy n/a"
        else:
            copy_text = f"copy {float(r['copy_select']):g}%"
        labels.append(f"{r['config']}\n{int(r['updates']):,} updates · {copy_text}")

    values = [float(r["max_drop"]) for r in rows]
    colors = [
        BLUE if r["copy_status"] == "measured" and float(r["copy_select"]) > 0 else GRAY
        for r in rows
    ]

    fig, ax = plt.subplots(figsize=(10.2, 5.4), constrained_layout=True)
    y = np.arange(len(rows))
    ax.axvspan(0, 5, color=GREEN, alpha=0.08)
    ax.axvspan(5, 92, color=RED, alpha=0.04)
    bars = ax.barh(y, values, color=colors, height=0.65)
    for bar, value in zip(bars, values):
        ax.text(value + 1.2, bar.get_y() + bar.get_height() / 2, f"{value:g}",
                va="center", fontsize=8.5, fontweight="bold")

    ax.axvline(5, color=RED, linestyle="--", linewidth=1.2)
    ax.text(6.5, -0.42, "5-point regression threshold", color=RED, fontsize=8.5, va="top")
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 92)
    ax.set_xlabel("Max drop among six abilities (points)")
    ax.set_title("Copy and six-ability retention never coexist")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=BLUE),
        plt.Rectangle((0, 0), 1, 1, color=GRAY),
    ]
    ax.legend(handles, ["Copy > 0", "Copy 0 / not evaluated"], loc="lower right",
              frameon=False, fontsize=8.5)
    save(fig, "07-updates")


def main() -> None:
    fig_six_ability()
    fig_updates()


if __name__ == "__main__":
    main()
