"""Generate figures for blog post 11 (MCP negative result and copy tradeoff).

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_11.py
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
GREEN = "#2f855a"
RED = "#c53030"
ORANGE = "#b7791f"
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


def fig_mcp_gap() -> None:
    rows = read_csv("11-mcp-gap.csv")
    labels = [r["label"] for r in rows]
    rates = [float(r["rate"]) for r in rows]
    fractions = [f"{r['correct']}/{r['total']}" for r in rows]
    y = np.arange(len(rows))

    fig, ax = plt.subplots(figsize=(9.4, 4.9), constrained_layout=True)
    colors = [BLUE if r["metric"] in ("read_return", "read_error") else RED for r in rows]
    ax.barh(y, rates, color=colors, height=0.58)
    for i, (rate, fraction) in enumerate(zip(rates, fractions)):
        text = f"{rate:g}%  ({fraction})" if rate > 0 else f"0%  ({fraction})"
        ax.text(max(rate, 0) + 1.2, i, text, va="center", fontsize=9.4,
                color=TEXT, fontweight="bold" if rate == 0 else "normal")

    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xlabel("Strict held-out accuracy (%)")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    fig.suptitle("Reads the protocol, cannot write the tool name",
                 fontsize=13, fontweight="bold")
    fig.text(
        0.5, -0.07,
        "v12 (Stage P), strict held-out. Other format families: limit 100%, date 90%, csv 86%, "
        "yaml 80%, table 78%,\nnumbered 72%, xml 56%, bullets 50%, sorted 34%. "
        "json/kv/template each 0/50, grouped here as 0/150.",
        ha="center", fontsize=8.2, color="#4a5568", linespacing=1.45,
    )
    save(fig, "11-mcp-gap")


def fig_copy_tradeoff() -> None:
    rows = read_csv("11-copy-tradeoff.csv")
    measured = [r for r in rows if r["measured"] == "true"]
    diagnostic = next(r for r in rows if r["measured"] != "true")

    fig, ax = plt.subplots(figsize=(10.0, 5.4), constrained_layout=True)
    ax.axhspan(0, 5, color=GREEN, alpha=0.12, zorder=0)
    ax.axhline(5, color=RED, linestyle="--", linewidth=1.2, zorder=1)
    ax.text(52, 2.5, "safe zone: max drop ≤ 5 points", color=GREEN,
            fontsize=9, va="center", ha="center")

    offsets = {
        "1": (3.0, 2.2),
        "2": (3.0, -4.0),
        "3": (3.0, -4.5),
        "4": (3.0, 6.5),
        "5": (3.0, 2.0),
        "6": (3.0, -4.0),
        "8": (8.0, -5.5),
    }
    for r in measured:
        x = float(r["copy_select"])
        y = float(r["max_drop"])
        color = ORANGE if r["run"] == "8" else BLUE
        ax.scatter(x, y, s=78, color=color, edgecolor="white", linewidth=0.9,
                   zorder=3)
        dx, dy = offsets.get(r["run"], (3.0, 1.6))
        label = f"#{r['run']}\n{x:g}% copy · {y:g} drop"
        ax.text(x + dx, y + dy, label, fontsize=8.2, color=TEXT,
                va="center", ha="left", linespacing=1.25)

    ax.set_xlim(-3, 103)
    ax.set_ylim(0, 92)
    ax.set_xlabel("Copy select accuracy on held-out set (%)")
    ax.set_ylabel("Max six-ability drop (points)")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axis(ax)

    diag_text = (
        f"#{diagnostic['run']} full-parameter diagnostic\n"
        f"select {diagnostic['copy_select']}% · name {diagnostic['name_copy']}% · "
        f"params {diagnostic['param_copy']}%\n"
        "six abilities: not evaluated\n"
        "→ not a delivery candidate"
    )
    ax.text(41, 67, diag_text, fontsize=8.4, color="#4a5568",
            va="center", ha="left", linespacing=1.5,
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#f7fafc",
                      edgecolor="#cbd5e0", linewidth=0.9))

    fig.suptitle("Every copy run with six-ability data is outside the safe zone",
                 fontsize=13, fontweight="bold")
    fig.text(
        0.5, -0.08,
        "Max drop is against the v12 baseline over math, reasoning, chat, essay, tools and cot; "
        "chat_mt is excluded.\n"
        "The only high-copy run (#7) has no six-ability measurement, so it cannot be counted as a delivery candidate.",
        ha="center", fontsize=8.2, color="#4a5568", linespacing=1.45,
    )
    save(fig, "11-copy-tradeoff")


def main() -> None:
    fig_mcp_gap()
    fig_copy_tradeoff()


if __name__ == "__main__":
    main()
