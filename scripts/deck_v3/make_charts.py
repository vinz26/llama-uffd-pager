#!/usr/bin/env python3
"""Draw the deck's charts from results/presentation/deck_v3/data.json (made by prep_data.py).

Each PNG is drawn at the exact size it has on its slide (inches), so font sizes are true point
sizes on the slide. Same data, chart types and colors as presentation_graphs.pdf, larger text.
Images, not native PowerPoint charts: Keynote 13 shows pptxgenjs bar and line charts blank.

    MPLCONFIGDIR=/tmp/mpl python3 scripts/deck_v3/make_charts.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter, NullLocator, FixedLocator

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "presentation" / "deck_v3"
CH = OUT / "assets"
D = json.loads((OUT / "data.json").read_text())

INK, MUTED, GRID, AXIS = "#172B3A", "#566574", "#DFE5EA", "#B8C2CC"
BLUE, ORANGE, GREEN, PURPLE, GREY = "#2475C5", "#C85B28", "#15856B", "#8763AD", "#A7B4C0"
DPI = 220

plt.rcParams.update({
    "font.family": "Arial", "font.size": 14, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": MUTED, "axes.labelsize": 13, "axes.titlesize": 16,
    "axes.titleweight": "bold", "axes.titlecolor": INK, "axes.titlepad": 10,
    "xtick.color": INK, "ytick.color": MUTED, "xtick.labelsize": 14, "ytick.labelsize": 13,
    "xtick.major.size": 0, "ytick.major.size": 0, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.9,
    "axes.axisbelow": True, "legend.frameon": False, "legend.fontsize": 14, "figure.facecolor": "white",
    "savefig.facecolor": "white",
})
ERR = dict(ecolor=INK, elinewidth=1.4, capsize=5, capthick=1.4)
comma = FuncFormatter(lambda v, _: f"{v:,.0f}")


def save(fig, name):
    CH.mkdir(parents=True, exist_ok=True)
    fig.savefig(CH / f"{name}.png", dpi=DPI)
    plt.close(fig)


def bar_labels(ax, bars, fmt, pad=4, size=14, errs=None):
    for i, b in enumerate(bars):
        top = b.get_height() + (errs[i] if errs is not None else 0)
        ax.annotate(fmt(b.get_height()), (b.get_x() + b.get_width() / 2, top), xytext=(0, pad),
                    textcoords="offset points", ha="center", va="bottom", fontsize=size, color=INK)


def simple_bars(name, size, labels, stats, colors, ylim, step, ylabel):
    fig, ax = plt.subplots(figsize=size, layout="constrained")
    m = [s["mean"] for s in stats]
    e = [s["sd"] for s in stats]
    bars = ax.bar(labels, m, color=colors, width=0.62, yerr=e, error_kw=ERR)
    bar_labels(ax, bars, lambda v: f"{v:,.0f}", errs=e)
    ax.set_ylim(0, ylim)
    ax.yaxis.set_major_locator(FixedLocator(np.arange(0, ylim + 1, step)))
    ax.yaxis.set_major_formatter(comma)
    ax.set_ylabel(ylabel)
    save(fig, name)


def e14_speed():
    """E14: ms per token at a 50% budget, unmodified vs Linux hints vs pager, each at its best thread count."""
    e = D["e14"]
    keys = [("normal_t4", "Unmodified", ORANGE), ("sequential_t4", "Sequential\nhint", PURPLE),
            ("stream_t3", "Full\nhints", "#B9A3D3"), ("pager_t3", "Pager", BLUE)]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 5.0), layout="constrained")
    for ax, m in zip(axes, ["3b", "8b"]):
        st_ = [e[m][k]["ms"] for k, _, _ in keys]
        mean = [s["mean"] for s in st_]
        sd = [s["sd"] for s in st_]
        bars = ax.bar(range(4), mean, color=[c for _, _, c in keys], width=0.66, yerr=sd, error_kw=ERR)
        for i, b in enumerate(bars):
            ax.annotate(f"{mean[i]:,.0f}", (b.get_x() + b.get_width() / 2, mean[i] + sd[i]), xytext=(0, 4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=13, color=INK,
                        fontweight="bold" if keys[i][0] == "pager_t3" else "normal", linespacing=1.15)
        ax.set_xticks(range(4), [lab for _, lab, _ in keys])
        ax.tick_params(axis="x", labelsize=12)
        top, step = (1600, 400) if m == "3b" else (3200, 800)
        ax.set_ylim(0, top)
        ax.yaxis.set_major_locator(FixedLocator(np.arange(0, top + 1, step)))
        ax.yaxis.set_major_formatter(comma)
        ax.set_title("3B model" if m == "3b" else "8B model")
    axes[0].set_ylabel("ms per token (lower is better)")
    save(fig, "c24_hints_speed")


def main():
    # Read size (slide 7) and worker count (slide 8). Unmodified's read size is inferred, not measured:
    # read_ahead_kb=128 on the VMs, doubled to 256 KB for the model file by llama.cpp's
    # posix_fadvise(SEQUENTIAL), and a fault on a mapped file reads at most that window around the page.
    f = D["fig09"]
    simple_bars("c09_read_size", (8.1, 5.3), ["Unmodified\nup to 256 KB reads", "4 MB reads", "8 MB reads", "16 MB reads"],
                [f[k] for k in ["normal", "dio4096", "dio8192", "dio16384"]], [ORANGE, BLUE, BLUE, BLUE],
                1200, 200, "ms per token (lower is better)")
    f = D["fig10"]
    simple_bars("c10_workers", (8.1, 5.3), ["Unmodified\nno workers", "1 worker", "2 workers", "3 workers", "4 workers"],
                [f[k] for k in ["normal", "w1", "w2", "w3", "w4"]], [ORANGE, BLUE, BLUE, BLUE, BLUE],
                1200, 200, "ms per token (lower is better)")

    # 03 ablation (horizontal)
    f = D["fig03"]
    keys = ["unmodified", "first", "direct_8mb", "workers_3", "ahead"]
    names = ["Unmodified llama.cpp", "First pager\n(page cache, 256 KB reads)", "+ O_DIRECT, 8 MB reads",
             "+ 3 workers", "+ Loading ahead\n(tripwires)"]
    base = f["unmodified"]["mean"]
    fig, ax = plt.subplots(figsize=(8.9, 5.3), layout="constrained")
    y = np.arange(len(keys))[::-1]
    m = [f[k]["mean"] for k in keys]
    e = [f[k]["sd"] for k in keys]
    ax.barh(y, m, xerr=e, color=[ORANGE, GREY, BLUE, BLUE, GREEN], height=0.6, error_kw=ERR)
    for yi, mi, ei in zip(y, m, e):
        ax.annotate(f"{mi:,.0f} ms  ·  {base / mi:.2f}×", (mi + ei, yi), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=15, color=INK, fontweight="bold" if mi == m[-1] else "normal")
    ax.set_yticks(y, names)
    ax.tick_params(axis="y", colors=INK, labelsize=14)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.spines["left"].set_visible(True)
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, 3300)
    ax.xaxis.set_major_locator(FixedLocator(np.arange(0, 3001, 500)))
    ax.xaxis.set_major_formatter(comma)
    ax.tick_params(axis="x", colors=MUTED, labelsize=13)
    ax.set_xlabel("Time per token in ms (lower is better)")
    save(fig, "c13_ablation")

    cats = ["25%", "50%", "75%", "100%", "No\nlimit"]
    styles = {"normal": (ORANGE, "--", "Unmodified"), "swap": (GREEN, ":", "Swap"), "pager": (BLUE, "-", "Pager")}

    def lines(ax, f, keys):
        x = np.arange(5)
        for k in keys:
            c, ls, lab = styles[k]
            m = np.array([v["mean"] if v else np.nan for v in f[k]])
            e = np.array([v["sd"] if v else np.nan for v in f[k]])
            ok = ~np.isnan(m)
            ax.errorbar(x[ok], m[ok], yerr=e[ok], color=c, ls=ls, lw=3, marker="o", ms=8, label=lab,
                        ecolor=c, elinewidth=1.4, capsize=4)
        ax.set_xticks(x, cats)
        ax.set_xlim(-0.35, 4.35)
        ax.set_xlabel("Weight budget")

    # 01 decode time across budgets (log)
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 5.0), layout="constrained", sharey=True)
    for ax, m in zip(axes, ["3b", "8b"]):
        f = D["fig01"][m]
        lines(ax, f, ["normal", "swap", "pager"])
        ax.set_yscale("log")
        ax.set_ylim(100, 30000)
        ax.yaxis.set_major_locator(FixedLocator([100, 1000, 10000]))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_formatter(comma)
        ax.set_title("3B model" if m == "3b" else "8B model")
        p = f["pager"][1]["mean"]
        ax.annotate(f"{f['speedup50']:.2f}× faster\nat 50%", (1, p), xytext=(1.1, p / 3.2), ha="left", va="center",
                    fontsize=14, color=BLUE, fontweight="bold",
                    arrowprops=dict(arrowstyle="-", color=BLUE, lw=1.2))
    axes[0].set_ylabel("ms per token (log scale, lower is better)")
    save(fig, "c16_time_budgets")

    # 11 reads across budgets
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 5.0), layout="constrained")
    for ax, m in zip(axes, ["3b", "8b"]):
        lines(ax, D["fig11"][m], ["normal", "swap", "pager"])
        top, step = (140, 20) if m == "3b" else (260, 50)
        ax.set_ylim(0, top)
        ax.yaxis.set_major_locator(FixedLocator(np.arange(0, top + 1, step)))
        ax.set_title("3B model" if m == "3b" else "8B model")
    axes[0].set_ylabel("GB read from disk per run")
    save(fig, "c19_reads_budgets")

    # 04 compute threads
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.1), layout="constrained")
    for ax, m in zip(axes, ["3b", "8b"]):
        f = D["fig04"][m]
        x = np.arange(2)
        nm = [f["normal_t3"], f["normal_t4"]]
        pg = [f["pager_t3"], f["pager_t4"]]
        b1 = ax.bar(x - 0.2, [s["mean"] for s in nm], 0.38, color=ORANGE, yerr=[s["sd"] for s in nm], error_kw=ERR)
        b2 = ax.bar(x + 0.2, [s["mean"] for s in pg], 0.38, color=BLUE, yerr=[s["sd"] for s in pg], error_kw=ERR)
        bar_labels(ax, b1, lambda v: f"{v:,.0f}", errs=[s["sd"] for s in nm])
        bar_labels(ax, b2, lambda v: f"{v:,.0f}", errs=[s["sd"] for s in pg])
        # Fade the two bars that aren't each system's best (unmodified at 3, pager at 4), so the
        # comparison the slide states (unmodified at 4 vs pager at 3) stands out.
        for bar, label in ((b1[0], ax.texts[0]), (b2[1], ax.texts[3])):
            bar.set_alpha(0.3)
            label.set_color(MUTED)
        ax.set_xticks(x, ["3 compute threads", "4 compute threads"])
        top, step = (2500, 500) if m == "3b" else (6000, 1000)
        ax.set_ylim(0, top * 1.08)
        ax.yaxis.set_major_locator(FixedLocator(np.arange(0, top + 1, step)))
        ax.yaxis.set_major_formatter(comma)
        ax.set_title("3B model" if m == "3b" else "8B model")
    axes[0].set_ylabel("ms per token (lower is better)")
    save(fig, "c17_threads")

    # 02 reads at 50% (E9)
    f = D["fig02"]
    fig, ax = plt.subplots(figsize=(7.6, 5.3), layout="constrained")
    x = np.arange(2)
    nm = [f["3b"]["normal"], f["8b"]["normal"]]
    pg = [f["3b"]["pager"], f["8b"]["pager"]]
    b1 = ax.bar(x - 0.2, [s["mean"] for s in nm], 0.38, color=ORANGE, label="Unmodified", yerr=[s["sd"] for s in nm], error_kw=ERR)
    b2 = ax.bar(x + 0.2, [s["mean"] for s in pg], 0.38, color=BLUE, label="Pager", yerr=[s["sd"] for s in pg], error_kw=ERR)
    bar_labels(ax, b1, lambda v: f"{v:.1f}")
    bar_labels(ax, b2, lambda v: f"{v:.1f}")
    ax.set_xticks(x, ["3B model", "8B model"])
    ax.set_ylim(0, 250)
    ax.yaxis.set_major_locator(FixedLocator(np.arange(0, 251, 50)))
    ax.set_ylabel("GB read from disk per run (lower is better)")
    ax.legend(loc="upper left", ncol=2)
    save(fig, "c18_reads_50")

    # 05 slow disk
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 5.0), layout="constrained", sharey=True)
    for ax, m in zip(axes, ["3b", "8b"]):
        rows = D["fig05"][m]
        x = np.arange(len(rows))
        sp = np.array([r["speedup"] for r in rows])
        rr = np.array([r["read_ratio"] for r in rows])
        lo = sp - np.array([r["paired_min"] for r in rows])
        hi = np.array([r["paired_max"] for r in rows]) - sp
        ax.errorbar(x, sp, yerr=[lo, hi], color=BLUE, lw=3, marker="o", ms=8, ecolor=BLUE, elinewidth=1.4, capsize=4)
        ax.plot(x, rr, color=PURPLE, lw=2.5, ls="--", marker="s", ms=7)
        for xi, s, r in zip(x, sp, rr):
            ax.annotate(f"{s:.2f}×", (xi, s + hi[xi]), xytext=(0, 6), textcoords="offset points", ha="center",
                        fontsize=14, color=BLUE, fontweight="bold")
            ax.annotate(f"{r:.2f}×", (xi, r), xytext=(0, -10), textcoords="offset points", ha="center", va="top",
                        fontsize=13, color=PURPLE)
        ax.set_xticks(x, [("Uncapped" if r["cap"] == "none" else f"{int(r['cap']):,} MB/s") for r in rows])
        ax.set_xlim(-0.4, len(rows) - 0.6)
        ax.set_ylim(1.0, 3.2)
        ax.yaxis.set_major_locator(FixedLocator(np.arange(1.0, 3.01, 0.5)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.1f}×"))
        ax.set_xlabel("Disk read bandwidth cap")
        ax.set_title("3B model" if m == "3b" else "8B model")
    save(fig, "c20_slow_disk")

    # 07 no limit: every run
    sys_ = [("normal", "Unmodified", ORANGE), ("anon", "Anonymous\nload", PURPLE), ("pager", "Pager", BLUE)]
    jit = [-0.16, -0.08, 0, 0.08, 0.16]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.4), layout="constrained", sharey=True)
    for ax, m in zip(axes, ["3b", "8b"]):
        f = D["fig07"][m]
        for j, (k, lab, c) in enumerate(sys_):
            v = f[k]["values"]
            ax.scatter([j + jit[r] for r in range(len(v))], v, s=85, color=c, alpha=0.9, zorder=3, edgecolor="white", lw=0.8)
            med = f[k]["median"]
            ax.plot([j - 0.28, j + 0.28], [med, med], color=INK, lw=2.5, zorder=4)
            ax.annotate(f"{med:,.0f} ms", (j + 0.3, med), xytext=(4, 0), textcoords="offset points", va="center",
                        fontsize=13, color=INK)
        ax.set_xticks(range(3), [s[1] for s in sys_])
        ax.set_xlim(-0.5, 2.85)
        ax.set_ylim(0, 1000)
        ax.yaxis.set_major_locator(FixedLocator(np.arange(0, 1001, 200)))
        ax.yaxis.set_major_formatter(comma)
        ax.set_title("3B model" if m == "3b" else "8B model")
    axes[0].set_ylabel("ms per token")
    save(fig, "c21_no_limit")

    # 06 huge pages
    sw, inf = D["fig06"]["sweep"], D["fig06"]["inference"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.15, 4.3), layout="constrained", gridspec_kw={"width_ratios": [1, 1.55]})
    med = [sw["4k_seq"]["median"], sw["2m_thp"]["median"]]
    lo = [med[0] - sw["4k_seq"]["min"], med[1] - sw["2m_thp"]["min"]]
    hi = [sw["4k_seq"]["max"] - med[0], sw["2m_thp"]["max"] - med[1]]
    b = a1.bar(["4 KB pages", "2 MB huge pages"], med, color=[BLUE, PURPLE], width=0.6, yerr=[lo, hi], error_kw=ERR)
    bar_labels(a1, b, lambda v: f"{v:.2f}", errs=hi)
    a1.set_ylim(0, 10.5)
    a1.yaxis.set_major_locator(FixedLocator(np.arange(0, 10.1, 2)))
    a1.set_ylabel("GB/s (higher is better)")
    a1.set_title("Memory sweep, 1 thread", loc="left")
    x = np.arange(2)
    pg = [inf["3b"]["pager"], inf["8b"]["pager"]]
    hg = [inf["3b"]["huge"], inf["8b"]["huge"]]
    b1 = a2.bar(x - 0.2, [s["mean"] for s in pg], 0.38, color=BLUE, label="Pager", yerr=[s["sd"] for s in pg], error_kw=ERR)
    b2 = a2.bar(x + 0.2, [s["mean"] for s in hg], 0.38, color=PURPLE, label="Pager + huge pages",
                yerr=[s["sd"] for s in hg], error_kw=ERR)
    bar_labels(a2, b1, lambda v: f"{v:,.0f}", errs=[s["sd"] for s in pg])
    bar_labels(a2, b2, lambda v: f"{v:,.0f}", errs=[s["sd"] for s in hg])
    a2.set_xticks(x, ["3B model", "8B model"])
    a2.set_ylim(0, 1750)
    a2.yaxis.set_major_locator(FixedLocator(np.arange(0, 1601, 400)))
    a2.yaxis.set_major_formatter(comma)
    a2.set_ylabel("ms per token (lower is better)")
    a2.set_title("Inference at a 50% budget", loc="left")
    a2.legend(loc="upper left", ncol=2)
    save(fig, "c22_huge_pages")

    # E13 hints: the share of the model read from disk per token, with and without MADV_SEQUENTIAL.
    # E13 counted the total read over a traced run of 18 passes over the model (16 tokens, plus the
    # warm-up and the prompt), so total / 18 is the average share per pass. Shown as a percent with a
    # "whole model" line, because "model size read in 18 passes" (17.9x) was unclear to Smruthi.
    e = D["e13"]
    fig, ax = plt.subplots(figsize=(6.4, 5.3), layout="constrained")
    x = np.arange(2)
    dflt = [100 * e[m]["default"] / 18 for m in ("3b", "8b")]
    seq = [100 * e[m]["sequential"] / 18 for m in ("3b", "8b")]
    ax.axhline(100, color=MUTED, lw=1.4, ls="--", zorder=1)
    ax.text(1.62, 102, "the whole model", color=MUTED, fontsize=13, ha="right", va="bottom")
    b1 = ax.bar(x - 0.2, dflt, 0.38, color=ORANGE, label="No hint", zorder=2)
    b2 = ax.bar(x + 0.2, seq, 0.38, color=PURPLE, label="Sequential hint", zorder=2)
    for b in list(b1) + list(b2):  # labels inside the bar tops, clear of the 100% line
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v - 3, f"{v:.0f}%", ha="center", va="top",
                fontsize=15, color="white", fontweight="bold")
    ax.set_xticks(x, ["3B model", "8B model"])
    ax.set_xlim(-0.6, 1.65)
    ax.set_ylim(0, 112)
    ax.yaxis.set_major_locator(FixedLocator(np.arange(0, 101, 25)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_ylabel("Share of the model read from disk per token")
    ax.legend(loc="lower left", ncol=2, bbox_to_anchor=(0, 1.0), borderaxespad=0.2, fontsize=13)
    save(fig, "c23_hints")

    e14_speed()

    print("charts written to", CH)


if __name__ == "__main__":
    main()
