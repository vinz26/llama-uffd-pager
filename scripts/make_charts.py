#!/usr/bin/env python3
"""Draw the report's two charts.

    python3 scripts/make_charts.py              our results, into results/charts/
    python3 scripts/make_charts.py ~/reproduced  results you reproduced with reproduce.sh

Figure 5 comes from final_grid/summary.csv (written by final_grid/summarize.py).
Figure 6 comes from the ideas_one_at_a_time runs (*.done). A chart whose data is
missing is skipped.
"""
import csv
import sys
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

REPO = Path(__file__).resolve().parent.parent
RESULTS = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else REPO / "results"
OUT = RESULTS / "charts"

# Default dataviz palette: the first three categorical slots, which pass the
# colorblind checks as a set. Each system also gets its own marker and line style.
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SYSTEMS = [  # key, label, color, marker, line style
    ("pager", "Pager", "#2a78d6", "o", "-"),
    ("normal", "Unmodified llama.cpp", "#eb6834", "s", "--"),
    ("swap", "Swap (weights in ordinary memory)", "#1baf7a", "^", ":"),
]
LIMITS = ["25", "50", "75", "100", "nolimit"]
LIMIT_LABELS = ["25%", "50%", "75%", "100%", "No limit"]
MODELS = [("3b", "Llama 3.2 3B"), ("8b", "Llama 3.1 8B")]

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK_2,
    "xtick.color": INK_2, "ytick.color": INK_2, "axes.edgecolor": GRID,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
})


def figure6():
    order = [("unmodified", "Unmodified llama.cpp"),
             ("first", "First pager: page cache, 256 KB reads, 1 worker"),
             ("direct_8mb", "+ direct reads (O_DIRECT), 8 MB"),
             ("workers_3", "+ 3 worker threads"),
             ("ahead", "+ loading ahead with tripwires")]
    runs = defaultdict(list)
    for f in (RESULTS / "ideas_one_at_a_time").rglob("*.done"):
        text = f.read_text()
        m = re.search(r" (\w+)_r\d+ .*eval=\"([0-9.]+) ms per token\" output=IDENTICAL", text)
        if m:
            runs[m.group(1)].append(float(m.group(2)))
    means = [statistics.mean(runs[k]) for k, _ in order]
    sds = [statistics.stdev(runs[k]) for k, _ in order]
    base = means[0]

    fig, ax = plt.subplots(figsize=(10, 3.8))
    ys = list(range(len(order)))[::-1]
    colors = ["#a8a7a1"] + ["#2a78d6"] * (len(order) - 1)
    ax.barh(ys, means, height=0.55, color=colors, xerr=sds,
            error_kw=dict(ecolor=INK_2, elinewidth=1, capsize=3))
    for y, mean, sd in zip(ys, means, sds):
        ax.text(mean + sd + 40, y, f"{mean:,.0f} ms  ({base / mean:.2f}x)", va="center", color=INK, fontsize=9)
    ax.set_yticks(ys, [label for _, label in order])
    ax.set_xlabel("Milliseconds per generated token (lower is better)")
    ax.set_xlim(0, max(means) * 1.35)
    ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    fig.suptitle("What each idea gained: Llama 3.2 3B at the 50% memory limit, mean of 3 runs",
                 x=0.01, y=0.98, ha="left", fontsize=12, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(OUT / "figure6_ideas_one_at_a_time.png", dpi=200)
    plt.close(fig)


def figure5():
    """Final grid: time per token at each limit, five systems, both models (E19)."""
    systems = [  # (system, threads), label, color, marker, line style
        (("pager", "best"), "Pager (3 threads, or 4 when the model fits)", "#257de0", "o", "-"),
        (("normal", "4"), "Unmodified llama.cpp", "#f47230", "s", "--"),
        (("swap", "4"), "Swap", "#00b894", "^", ":"),
        (("sequential", "4"), "Kernel hint MADV_SEQUENTIAL", "#f2a600", "D", "-."),
        (("stream", "3"), "Full kernel hints (pin, prefetch, drop)", "#ee7fac", "v", (0, (5, 2, 1, 2))),
    ]
    cells = {}
    with open(RESULTS / "final_grid" / "summary.csv") as f:
        for row in csv.DictReader(f):
            cells[row["model"], row["limit"], row["system"], row["threads"]] = row

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True)
    for ax, (model, name) in zip(axes, MODELS):
        for (system, threads), label, color, marker, style in systems:
            xs, means, sds = [], [], []
            for i, limit in enumerate(LIMITS):
                if threads == "best":  # the pager's faster thread count at this limit
                    options = [cells[model, limit, system, t] for t in ("3", "4")]
                    row = min(options, key=lambda r: float(r["ms_per_token_mean"]))
                else:
                    row = cells.get((model, limit, system, threads))
                if row:
                    xs.append(i)
                    means.append(float(row["ms_per_token_mean"]))
                    sds.append(float(row["ms_per_token_sd"]))
            ax.errorbar(xs, means, yerr=sds, color=color, marker=marker, linestyle=style,
                        linewidth=2, markersize=7, markeredgecolor=SURFACE, markeredgewidth=1.5,
                        capsize=3, elinewidth=1, label=label)
        pager = float(cells[model, "50", "pager", "3"]["ms_per_token_mean"])
        normal = float(cells[model, "50", "normal", "4"]["ms_per_token_mean"])
        ax.annotate(f"{normal / pager:.2f}x faster\nthan unmodified", xy=(1, pager * 0.9),
                    xytext=(1, pager * 0.4), ha="center", va="top", color=INK, fontsize=9,
                    arrowprops=dict(arrowstyle="-", color=INK_2, lw=0.8))
        ax.set_title(name, loc="left", fontsize=11, color=INK)
        ax.set_xticks(range(len(LIMITS)), LIMIT_LABELS)
        ax.set_xlabel("Memory limit (share of the model that fits)")
        ax.grid(axis="x", visible=False)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    axes[0].set_ylabel("Milliseconds per token (log scale, lower is better)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 0.93))
    fig.suptitle("Final grid: time per generated token, mean of 5 runs (swap 3), error bars = 1 standard deviation",
                 x=0.01, y=0.995, ha="left", fontsize=12, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.83))
    fig.savefig(OUT / "figure5_time_per_token.png", dpi=200)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if (RESULTS / "final_grid" / "summary.csv").exists():
        figure5()
        print("wrote", OUT / "figure5_time_per_token.png")
    else:
        print("skipped Figure 5: no", RESULTS / "final_grid" / "summary.csv")
    if any((RESULTS / "ideas_one_at_a_time").rglob("*.done")):
        figure6()
        print("wrote", OUT / "figure6_ideas_one_at_a_time.png")
    else:
        print("skipped Figure 6: no runs in", RESULTS / "ideas_one_at_a_time")


if __name__ == "__main__":
    main()
