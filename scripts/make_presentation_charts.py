#!/usr/bin/env python3
"""Build slide-sized figures from saved experiment data; no inference runs.

Requires matplotlib, numpy and Pillow. Run from any working directory:
    MPLCONFIGDIR=/tmp/llama-pager-mpl python3 scripts/make_presentation_charts.py

Writes PNG/SVG figures, a PDF, source CSVs, captions, and a ZIP under
results/presentation/. Historical charts and measurements are left untouched.
"""
from __future__ import annotations

import csv
import json
import re
import statistics as st
import zipfile
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = RESULTS / "presentation"
BG, INK, MUTED, GRID = "#FCFCFB", "#172B3A", "#566574", "#DFE5EA"
BLUE, ORANGE, GREEN, PURPLE = "#2475C5", "#C85B28", "#15856B", "#8763AD"
COLORS = {"pager": BLUE, "normal": ORANGE, "swap": GREEN, "anon": PURPLE}
NAMES = {"pager": "Pager", "normal": "Unmodified", "swap": "Swap", "anon": "Anonymous load"}
MODELS = [("3b", "3B model"), ("8b", "8B model")]
FIGURES, RAW, SUMMARY = [], [], []

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 17,
    "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.edgecolor": GRID, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.axisbelow": True,
    "grid.color": GRID, "grid.linewidth": 1, "svg.fonttype": "none",
    "pdf.fonttype": 42, "axes.labelpad": 12,
})


def rel(path):
    return str(path.relative_to(ROOT))


def parse_done(path):
    text = path.read_text()
    assert "exit=0" in text and "output=IDENTICAL" in text, path
    match = re.search(r'eval="([\d.]+) ms per token"', text)
    assert match, path
    row = {"source": rel(path), "ms": float(match[1])}
    for key in ("read_MB", "peak_KB"):
        m = re.search(rf"\b{key}=(\d+)", text)
        if m:
            row[key] = float(m[1])
    return row


def done_runs(folder, pattern, count):
    paths = sorted((RESULTS / folder).glob(pattern))
    assert len(paths) == count, (folder, pattern, len(paths), count)
    return [parse_done(p) for p in paths]


def measure(chart, series, rows, key="ms", scale=1, unit="ms/token", median=False):
    vals = [r[key] * scale for r in rows]
    assert len(vals) > 0 and all(np.isfinite(v) and v >= 0 for v in vals)
    for r, v in zip(rows, vals):
        RAW.append(dict(chart=chart, series=series, metric=key, unit=unit,
                        value=v, source=r["source"]))
    avg, sd = st.mean(vals), st.stdev(vals) if len(vals) > 1 else 0
    SUMMARY.append(dict(chart=chart, series=series, metric=key, unit=unit,
                        n=len(vals), mean=avg, sd=sd, median=st.median(vals),
                        minimum=min(vals), maximum=max(vals)))
    return (st.median(vals) if median else avg), sd, vals


def canvas(title, subtitle, panels=2, left=.105, right=.96, bottom=.13, top=.78):
    fig, axes = plt.subplots(1, panels, figsize=(16, 9), squeeze=False)
    fig.subplots_adjust(left=left, right=right, bottom=bottom, top=top, wspace=.27)
    fig.text(.055, .95, title, fontsize=30, weight="bold", va="top")
    # Keep context and sources in exported notes rather than on the slide.
    fig._presentation_context = subtitle
    fig._presentation_title = title
    for ax in axes[0]:
        ax.grid(axis="y")
        ax.tick_params(length=0, pad=9)
    return fig, axes[0]


def legend(fig, systems):
    fig.legend(handles=[Patch(color=COLORS[s], label=NAMES[s]) for s in systems],
               loc="upper center", bbox_to_anchor=(.53, .89), ncol=len(systems),
               frameon=False, fontsize=17)


def finish(fig, slug, takeaway, footnote, caption, sources, role="main"):
    FIGURES.append(dict(fig=fig, slug=slug, caption=caption, sources=sources, role=role,
                        takeaway=takeaway, measurement_notes=footnote,
                        context=fig._presentation_context, title=fig._presentation_title))


def bars(ax, xs, means, sds, color, width=.34, labels=True, fmt="{:,.0f}", offset=None, fontsize=17):
    ax.bar(xs, means, width=width, color=color, yerr=sds if any(sds) else None,
           error_kw=dict(ecolor=INK, capsize=5, elinewidth=1.5))
    pad = offset if offset is not None else max(np.array(means) + np.array(sds)) * .04
    if labels:
        for x, y, sd in zip(xs, means, sds):
            ax.text(x, y + sd + pad, fmt.format(y), ha="center", va="bottom", fontsize=fontsize)


def load_grid():
    path = RESULTS / "grid/grid.csv"
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 108
    groups = defaultdict(list)
    for r in rows:
        assert r["status"] == "ok" and r["exit"] == "0", r
        # Independently verify the recorded output comparison, where outputs are saved.
        base = RESULTS / "grid" / r["model"]
        actual = base / r["limit"] / f'{r["system"]}_r{r["run"]}.out'
        ref = base / "nolimit/normal_r1.out"
        assert actual.read_bytes() == ref.read_bytes() and ref.stat().st_size > 0, actual
        r = dict(r, source=rel(path) + f' [model={r["model"]},limit={r["limit"]},system={r["system"]},run={r["run"]}]',
                 ms=float(r["ms_per_token"]), read_MB=float(r["read_mb"]),
                 peak_MiB=float(r["peak_mb"]))
        groups[r["model"], r["limit"], r["system"]].append(r)
    return groups


def grid_plot(groups, disk=False):
    slug = "11_backup_disk_reads_grid" if disk else "01_performance_memory"
    title = "More memory means fewer rereads" if disk else "At a 50% weight budget, 8B runs 2.68× faster"
    fig, axes = canvas(title, "Both models • 4 compute threads • same memory limit for all systems")
    legend(fig, ["normal", "swap", "pager"])
    limits = ["25", "50", "75", "100", "nolimit"]
    for ax, (model, name) in zip(axes, MODELS):
        for system, marker, style in [("normal", "s", "--"), ("swap", "^", ":"), ("pager", "o", "-")]:
            xs, ys, sds = [], [], []
            for i, limit in enumerate(limits):
                rows = groups.get((model, limit, system))
                if not rows:
                    continue
                m, sd, _ = measure(slug, f"{model}/{limit}/{system}", rows,
                                   "read_MB" if disk else "ms", 1/1024 if disk else 1,
                                   "GiB/run" if disk else "ms/token")
                xs.append(i); ys.append(m); sds.append(sd)
            ax.errorbar(xs, ys, yerr=sds, color=COLORS[system], marker=marker,
                        linestyle=style, linewidth=3, markersize=9, capsize=4)
        ax.set_title(name, loc="left", fontsize=20, pad=18)
        ax.set_xticks(range(5), ["25%", "50%", "75%", "100%", "No limit"])
        ax.set_xlabel("Weight budget (% of model)")
        if disk:
            ax.set_ylim(bottom=0)
        else:
            ax.set_yscale("log")
            ax.set_ylim(40, 40000)
            ax.set_yticks([100, 1000, 10000], ["100", "1,000", "10,000"])
        if not disk:
            n = st.mean(r["ms"] for r in groups[model, "50", "normal"])
            p = st.mean(r["ms"] for r in groups[model, "50", "pager"])
            ax.annotate(f"{n/p:.2f}× faster\nat 50%", xy=(1, p), xytext=(.9, p*.22),
                        ha="center", fontsize=18, color=BLUE,
                        arrowprops=dict(arrowstyle="-", color=BLUE))
    axes[0].set_ylabel("Disk reads per run (GiB)" if disk else "Decode ms/token (log scale ↓)")
    finish(fig, slug,
           "Pinning more layers reduces repeated disk traffic." if disk else "8B at 50%: 2.68× faster with the same compute-thread count.",
           "Source: grid, 108 runs; mean ± 1 sample SD; n=3, or 6 at 100% / no limit for baseline and pager.\n"
           "64 requested tokens; cold guest cache; swap enabled only for the swap system; no unlimited swap measurement.",
           "The shared logarithmic time axis shows baseline, swap and pager across budgets. The total cgroup limit also includes runtime memory."
           if not disk else "Whole-run disk reads, including loading and prefill; binary units (GiB). Error bars are one sample SD.",
           ["results/grid/grid.csv", "scripts/run_grid.sh"], "backup" if disk else "main")


def e9_rows(model, system, threads):
    return done_runs("e9_headline/runs", f"{model}_{system}_t{threads}_r*.done", 3 if model == "3b" else 5)


def traffic():
    slug = "02_disk_traffic_e9"
    fig, axes = canvas("At a 50% budget, the pager reads 35–40% less", "E9 • 50% weight budget • baseline: 4 compute threads; pager: 3")
    reductions = []
    for ax, (model, name) in zip(axes, MODELS):
        means, sds = [], []
        for s, t in [("normal", 4), ("pager", 3)]:
            m, sd, _ = measure(slug, f"{model}/{s}/t{t}", e9_rows(model, s, t), "read_MB", 1/1024, "GiB/run")
            means.append(m); sds.append(sd)
        for i, s in enumerate(["normal", "pager"]):
            bars(ax, [i], [means[i]], [sds[i]], COLORS[s], width=.55, fmt="{:.1f}")
        reduction = 100 * (1 - means[1]/means[0]); reductions.append(reduction)
        ax.set_title(f"{name}  ·  {reduction:.0f}% fewer reads", loc="left", fontsize=20, pad=18)
        ax.set_xticks([0, 1], ["Unmodified", "Pager"])
        ax.set_ylim(0, max(means)*1.28)
    axes[0].set_ylabel("Disk reads per run (GiB ↓)")
    finish(fig, slug, "Keeping layers resident eliminates a substantial share of rereads.",
           "Source: E9 final session only; mean ± 1 SD; n=3 for 3B, n=5 for 8B.\n"
           "Whole-run reads, including load and prefill; 64 requested tokens. read_MB logs store MiB; plotted as GiB.",
           "Disk traffic for the same E9 configurations used in the tuned comparison. Values are whole-run system-wide pgpgin deltas, not isolated steady-state device I/O.",
           ["results/e9_headline/runs/*.done", "results/e9_headline/e9.sh"])


def ablation():
    slug = "03_feature_ablation"
    fig, axes = canvas("Large reads and prefetching speed up 3B at 50%", "E2 • 3B • 50% weight budget • features enabled cumulatively", 1, left=.32, top=.82)
    ax = axes[0]
    keys = ["unmodified", "first", "direct_8mb", "workers_3", "ahead"]
    labels = ["Unmodified llama.cpp", "Basic pager",
              "+ Direct I/O + 8 MiB reads", "+ 3 workers", "+ Prefetching"]
    means, sds = [], []
    for k in keys:
        m, sd, _ = measure(slug, k, done_runs("e2_versions", f"{k}_r*.done", 3))
        means.append(m); sds.append(sd)
    ys = np.arange(5)
    ax.barh(ys, means, xerr=sds, height=.57, color=[ORANGE, "#A7B4C0", BLUE, BLUE, GREEN],
            error_kw=dict(ecolor=INK, capsize=4))
    ax.set_yticks(ys, labels, fontsize=17); ax.invert_yaxis()
    ax.grid(axis="y", visible=False); ax.grid(axis="x")
    for y, m, sd in zip(ys, means, sds):
        ax.text(m+sd+45, y, f"{m:,.0f} ms  ·  {means[0]/m:.2f}×", va="center", fontsize=17)
    ax.set_xlim(0, max(means)*1.38); ax.set_xlabel("Decode time (ms/token ↓)")
    finish(fig, slug, "Direct / larger reads and loading ahead deliver the main gains.",
           "Source: E2, one session; mean ± 1 SD; n=3 per configuration. Speedup = baseline mean / configuration mean.\n"
           "Direct I/O and read size change together. The basic configuration is a feature-disabled reconstruction.",
           "The basic configuration is slower than baseline. Extra workers alone do not improve E2; prefetching lowers mean decode time to about 697 ms/token.",
           ["results/e2_versions/*.done", "results/e2_versions/e2.sh"])


def threads():
    slug = "04_compute_threads"
    fig, axes = canvas("Thread tuning lifts the 8B speedup to 3.15×", "E9 • 50% weight budget • same session • pager has 3 I/O workers")
    legend(fig, ["normal", "pager"])
    for ax, (model, name) in zip(axes, MODELS):
        data = {}
        for s, offset in [("normal", -.19), ("pager", .19)]:
            means, sds = [], []
            for t in [3, 4]:
                m, sd, _ = measure(slug, f"{model}/{s}/t{t}", e9_rows(model, s, t))
                data[s, t] = m; means.append(m); sds.append(sd)
            bars(ax, np.arange(2)+offset, means, sds, COLORS[s], width=.34)
        ax.set_xticks([0, 1], ["3 compute threads", "4 compute threads"], fontsize=16)
        ax.set_title(f"{name} · 50% budget", loc="left", fontsize=20, pad=18)
        ax.set_ylim(0, max(data.values())*1.3)
        ax.text(.5, .92, f"Best tested: {data['normal',4]/data['pager',3]:.2f}× speedup",
                transform=ax.transAxes, ha="center", fontsize=17, color=BLUE)
    axes[0].set_ylabel("Decode time (ms/token ↓)")
    finish(fig, slug, "8B: 2.68× with equal threads → 3.15× with each system tuned.",
           "Source: E9 final session; mean ± 1 SD; 3B n=3, 8B n=5 per setting; 4-vCPU VM.\n"
           "Best tested = unmodified at 4 compute threads / pager at 3; only 3 and 4 were tested here.",
           "The baseline favors four compute threads; the pager favors three. The tuned comparison does not change the CPU allocation of the VM.",
           ["results/e9_headline/runs/*.done", "results/e9_headline/e9.sh"])


def storage():
    slug = "05_storage_bandwidth"
    fig, axes = canvas("At 500 MB/s, the speedup falls to 1.4–1.6×", "50% weight budget • throughput speedup compared with the ratio of bytes read")
    fig.legend(handles=[Line2D([], [], color=BLUE, marker="o", lw=3, label="Decode speedup"),
                        Line2D([], [], color=PURPLE, marker="s", ls="--", lw=2, label="Disk-read ratio")],
               loc="upper center", bbox_to_anchor=(.53, .89), ncol=2, frameon=False)
    for ax, (model, name), exp, caps in zip(axes, MODELS, ["e5_slow_disk", "e6_8b_slow_disk"],
                                            [["none", "2000", "500"], ["none", "1000", "500"]]):
        speeds, ratios, rounds = [], [], []
        for cap in caps:
            rows = {s: done_runs(exp, f"{s}_{cap}_r*.done", 3) for s in ["normal", "pager"]}
            mt = {}; mr = {}
            for s in rows:
                mt[s], _, _ = measure(slug, f"{model}/{cap}/{s}/time", rows[s])
                mr[s], _, _ = measure(slug, f"{model}/{cap}/{s}/reads", rows[s], "read_MB", 1/1024, "GiB/run")
            speeds.append(mt["normal"]/mt["pager"]); ratios.append(mr["normal"]/mr["pager"])
            rounds.append([n["ms"]/p["ms"] for n, p in zip(rows["normal"], rows["pager"])])
        ax.plot(range(3), speeds, "o-", color=BLUE, lw=3, markersize=10)
        ax.plot(range(3), ratios, "s--", color=PURPLE, lw=2, markersize=8)
        for i, (speed, points) in enumerate(zip(speeds, rounds)):
            ax.scatter(np.array([i]*3)+np.linspace(-.05,.05,3), points, s=28, color=BLUE, alpha=.4)
            ax.text(i, max(speed, max(points))+.10, f"{speed:.2f}×", ha="center", color=BLUE, weight="bold")
        ax.set_title(f"{name} · 50% budget", loc="left", fontsize=20, pad=18)
        ax.set_xticks(range(3), ["Uncapped", f"{int(caps[1]):,} MB/s", "500 MB/s"], fontsize=16)
        ax.set_xlabel("Configured read-bandwidth cap")
        ax.axhline(1, color=MUTED, lw=1); ax.set_ylim(.9, 3.2)
        ax.set_xlim(-.25, 2.25)
    axes[0].set_ylabel("Baseline / pager (ratio ↑)")
    finish(fig, slug, "At 500 MB/s, the speedup is close to the reduction in bytes read.",
           "Sources: E5 (3B) and E6 (8B); n=3 per system/cap. Lines = ratios of means; faint dots = paired-round speedups.\n"
           "Bandwidth caps do not reproduce all physical SSD behavior. Read ratio uses whole-run traffic; speedup uses decode time.",
           "At 500 MB/s the measured speedup is 1.63× on 3B and 1.42× on 8B. Uncapped reads on this VM were unusually fast. Ratios have no fabricated error bars; round variation is shown explicitly.",
           ["results/e5_slow_disk/*.done", "results/e6_8b_slow_disk/*.done"])


def micro_data():
    path = RESULTS / "p6_page_layout/bench.log"
    rows = defaultdict(list)
    mode = run = None
    for line in path.read_text().splitlines():
        m = re.match(r"== round (\d+) (\w+)", line)
        if m:
            run, mode = m[1], m[2]
        m = re.match(r"\s*(1|4) threads?\s*:\s*([\d.]+) /\s*([\d.]+)", line)
        if m:
            rows[mode, int(m[1])].append({"bandwidth": float(m[3]), "source": rel(path)+f" [round={run},mode={mode},threads={m[1]}]"})
    assert len(rows) == 10 and all(len(v) == 5 for v in rows.values())
    return rows


def huge_pages():
    slug = "06_huge_pages"
    fig, axes = canvas("Huge pages did not improve inference on this VM", "Professor’s page-layout question • P6 microbenchmark and P6c application measurements")
    micro = micro_data()
    ax = axes[0]
    for i, (mode, color) in enumerate([("4k_seq", BLUE), ("2m_thp", PURPLE)]):
        med, _, vals = measure(slug, "sweep/"+mode, micro[mode, 1], "bandwidth", unit="GB/s", median=True)
        bars(ax, [i], [med], [0], color, width=.55, fmt="{:.2f}", offset=.25)
        ax.scatter(i+np.linspace(-.12,.12,5), vals, facecolor=BG, edgecolor=INK, s=40, zorder=3)
    ax.set_title("Single-thread memory sweep", loc="left", fontsize=20, pad=18)
    ax.set_xticks([0, 1], ["4 KiB pages", "2 MiB huge pages"])
    ax.set_ylabel("Median read bandwidth (GB/s ↑)"); ax.set_ylim(0, 10)
    ax = axes[1]
    for s, offset, color in [("pager", -.18, BLUE), ("huge", .18, PURPLE)]:
        means, sds = [], []
        for model, _ in MODELS:
            m, sd, _ = measure(slug, f"inference/{model}/{s}",
                               done_runs("p6_page_layout/p6c", f"{model}_50_t3_{s}_r*.done", 5))
            means.append(m); sds.append(sd)
        bars(ax, np.arange(2)+offset, means, sds, color, width=.32)
    ax.set_title("Inference at 50% weight budget", loc="left", fontsize=20, pad=18)
    ax.set_xticks([0, 1], ["3B", "8B"]); ax.set_ylim(0, 1750)
    ax.set_ylabel("Decode time (ms/token ↓)")
    ax.legend(handles=[Patch(color=BLUE, label="Pager"), Patch(color=PURPLE, label="Pager + huge pages")],
              loc="upper left", fontsize=14, frameon=False)
    finish(fig, slug, "A microbenchmark improvement did not translate into an inference gain.",
           "Left: P6, 2 GiB sweep; median of 5 round medians; dots show each round. Right: P6c, mean ± 1 SD, n=5.\n"
           "P6c uses 3 compute threads; huge-page promotion covers eligible resident regions, not the streamed layers.",
           "The sequential sweep gains about 11% with huge pages. Actual inference is approximately unchanged on 3B and slower on average on 8B. These are guest-VM results, not a claim about all hardware.",
           ["results/p6_page_layout/bench.log", "results/p6_page_layout/p6c/*.done", "tests/page_layout_bench.c"])


def overhead():
    slug = "07_no_limit_variability"
    fig, axes = canvas("When weights fit, overhead is hard to isolate", "E8 • no memory limit • 4 compute threads • every measured run is shown")
    fig.legend(handles=[Line2D([], [], color=MUTED, marker="o", ls="none", label="Individual run"),
                        Line2D([], [], color=INK, lw=3, label="Median")],
               loc="upper center", bbox_to_anchor=(.53, .89), ncol=2, frameon=False)
    all_values = []
    for ax, (model, name) in zip(axes, MODELS):
        for i, s in enumerate(["normal", "anon", "pager"]):
            med, _, vals = measure(slug, f"{model}/{s}", done_runs("e8_overhead", f"{model}_{s}_r*.done", 5), median=True)
            all_values.extend(vals)
            ax.scatter(i+np.linspace(-.13,.13,5), vals, s=85, color=COLORS[s], alpha=.85, zorder=3)
            ax.plot([i-.27,i+.27], [med,med], color=INK, lw=3)
            ax.text(i+.29, med, f"{med:.0f}", fontsize=15, va="center")
        ax.set_title(name, loc="left", fontsize=20, pad=18)
        ax.set_xticks([0,1,2], ["Unmodified", "Anonymous\nload", "Pager"], fontsize=16)
        ax.set_xlim(-.5, 2.65)
    for ax in axes:
        ax.set_ylim(0, np.ceil(max(all_values)*1.08/100)*100)
    axes[0].set_ylabel("Decode time (ms/token ↓)")
    finish(fig, slug, "These runs do not support a precise, universal overhead percentage.",
           "Source: E8; n=5 per system/model; dots = individual runs; black bars and numbers = medians.\n"
           "Anonymous load uses --load-mode none. No runs discarded; best-run comparisons are not overhead estimates.",
           "All five runs are shown, including slow observations. The original approximately 11% 3B overhead statement compared best runs; the distribution is too variable to present that as a stable overhead.",
           ["results/e8_overhead/*.done", "results/e8_overhead/e8.sh"])


def correctness_memory(groups):
    slug = "08_correctness_memory"
    fig, axes = canvas("All tested outputs matched the reference", "Correctness checks across prompts and budgets • memory evidence from the grid")
    done_runs("e3_correctness", "*_p*.done", 8)
    e10path = RESULTS / "e10_prompts/e10.log"
    e10 = [line for line in e10path.read_text().splitlines() if re.search(r"\b[38]b_\w+_p(?:25|50)\b", line)]
    assert len(e10) == 12 and all("exit=0" in r and "output=IDENTICAL" in r for r in e10)
    assert sum(len(v) for (m, lim, s), v in groups.items() if s == "pager") == 42
    ax = axes[0]; ax.axis("off")
    ax.set_title("Output equality", loc="left", fontsize=20, pad=18)
    table = ax.table(cellText=[["Main grid", "108 / 108"],
                              ["Longer prompts", "8 / 8"], ["New prompts", "12 / 12"]],
                     colLabels=["Test set", "Matched"], colWidths=[.68,.32], cellLoc="left", bbox=[0,.12,1,.81])
    table.auto_set_font_size(False); table.set_fontsize(21)
    for (r,c), cell in table.get_celld().items():
        cell.set_edgecolor(GRID); cell.set_facecolor("#EAF1F7" if r == 0 else BG)
        if r == 0: cell.set_text_props(weight="bold")
    ax = axes[1]
    for model, color, offset in [("3b", BLUE, -.18), ("8b", PURPLE, .18)]:
        vals = []
        for limit in ["25","50","75","100"]:
            rows = groups[model, limit, "pager"]
            ratios = [dict(source=r["source"], rss_pct=100*r["peak_MiB"]/float(r["memory_limit"].rstrip("M"))) for r in rows]
            _, _, v = measure(slug, f"{model}/{limit}/rss", ratios, "rss_pct", unit="% of cgroup cap")
            vals.append(max(v))
        bars(ax, np.arange(4)+offset, vals, [0]*4, color, width=.32, fmt="{:.1f}%", offset=2, fontsize=14)
    ax.axhline(100, color=ORANGE, ls="--", lw=2)
    ax.set_ylim(0, 124); ax.set_xticks(range(4), ["25%","50%","75%","100%"])
    ax.set_xlabel("Weight budget"); ax.set_ylabel("Peak process RSS / cap (%)")
    ax.set_title("Pager process memory", loc="left", fontsize=20, pad=18)
    ax.legend(handles=[Patch(color=BLUE,label="3B"), Patch(color=PURPLE,label="8B")],
              loc="upper left", ncol=2, frameon=False, fontsize=14)
    finish(fig, slug, "Evidence covers the tested workloads; it is not a proof for every input.",
           "Sources: grid CSV + output files; E3 completion records; E10 log. The 108 grid runs include 42 pager runs.\n"
           "RSS bars are the maximum across repetitions, not cgroup memory. All grid runs exited successfully; cgroup peak was not recorded.",
           "Grid outputs were re-compared against saved references when generating this figure. E3/E10 success is taken from saved completion records. Process RSS is not total cgroup usage, so this figure does not claim a measured cgroup peak.",
           ["results/grid/grid.csv", "results/grid/**/*.out", "results/e3_correctness/*_p*.done", "results/e10_prompts/e10.log"])


def tuning(exp, slug, title, keys, labels, takeaway):
    fig, axes = canvas(title, "3B • 50% weight budget • direct I/O • before loading-ahead optimization", 1, left=.10, top=.82)
    ax = axes[0]; means, sds = [], []
    log_path = RESULTS / exp / ("a1.log" if exp == "a1_chunk" else "a2.log")
    text = log_path.read_text()
    for key in keys:
        rows = []
        for run in range(1,4):
            path = RESULTS / exp / f"err_{key}_r{run}.txt"
            lines = [s for s in path.read_text().splitlines() if " eval time" in s and "prompt" not in s]
            assert len(lines) == 1, path
            m = re.search(r"([\d.]+) ms per token", lines[0]); assert m, path
            record = next((s for s in text.splitlines() if s.startswith(f"{key}_r{run} ")), None)
            assert record and "exit=0" in record and "output=IDENTICAL" in record, (key,run)
            rows.append(dict(ms=float(m[1]), source=rel(path)))
        mean, sd, _ = measure(slug, key, rows); means.append(mean); sds.append(sd)
    for i, (m, sd) in enumerate(zip(means,sds)):
        bars(ax, [i], [m], [sd], ORANGE if i == 0 else BLUE, width=.58)
    ax.set_xticks(range(len(labels)), labels); ax.set_ylabel("Decode time (ms/token ↓)")
    ax.set_ylim(0,max(np.array(means)+np.array(sds))*1.25)
    finish(fig, slug, takeaway,
           f"Source: {exp}; mean ± 1 SD; n=3 per setting; 4 compute threads; cgroup cap 1105 MiB; weight budget 962 MiB.\n"
           "Historical configuration: compare within this experiment, not against absolute times from later VM sessions.",
           "Historical tuning result. Three repetitions and overlapping variability do not establish a universal optimum; the selected default reflects these measurements and resource costs.",
           [f"results/{exp}/err_*.txt", rel(log_path)], "backup")


def write_artifacts():
    OUT.mkdir(parents=True, exist_ok=True)
    with PdfPages(OUT / "presentation_graphs.pdf") as pdf:
        for item in FIGURES:
            fig = item["fig"]
            fig.savefig(OUT / (item["slug"]+".png"), dpi=160)
            fig.savefig(OUT / (item["slug"]+".svg"))
            pdf.savefig(fig)
            plt.close(fig)
    for name, rows in [("plotted_data.csv",RAW), ("summary_statistics.csv",SUMMARY)]:
        with (OUT/name).open("w",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    thumb_w, thumb_h = 640, 360
    sheet = Image.new("RGB", (thumb_w*3, (thumb_h+35)*4), BG)
    draw = ImageDraw.Draw(sheet)
    for i, item in enumerate(FIGURES):
        with Image.open(OUT/(item["slug"]+".png")) as im:
            im = im.convert("RGB").resize((thumb_w,thumb_h),Image.Resampling.LANCZOS)
        x,y = (i%3)*thumb_w, (i//3)*(thumb_h+35)
        sheet.paste(im,(x,y)); draw.text((x+10,y+thumb_h+8),item["slug"],fill=INK)
    sheet.save(OUT/"overview.png")
    lines = ["# Presentation graphs", "", "11 slide-sized figures: 8 main, 3 backup. Each PNG is 2560 × 1440 (16:9); SVGs are scalable. The PDF contains every figure. No new inference experiments were run.",
             "", "## Suggested slide order", "", "For the evaluation section: 08 (validation), 01 (performance), 02 (reads), 03 (ablation), 04 (threads), 05 (storage), 06 (professor’s question), 07 (no limit), then your conclusion. Figures 09–11 are backups.",
             "", "## Reading the figures", "", "- Times are decode ms/token, excluding prompt processing and loading. Lower is better.",
             "- Mean error bars are ±1 sample standard deviation, not confidence intervals. Measurement details and repetition counts are retained in these notes, not on slides.",
             "- Disk reads come from system-wide pgpgin deltas, include the whole run, and may include other activity. The saved read_MB values are MiB, so charts use GiB. Old prose often called these GB.",
             "- Speedups are ratios of means, not means of run ratios. Storage charts also show paired-round speedups as individual points.",
             "- A 50% weight budget means half the GGUF file size; the total cgroup cap adds measured runtime headroom. These are VM experiments, not bare-metal measurements.",
             "- No-limit charts retain all runs. Do not interpret a best-run comparison as a stable overhead estimate.",
             "- No cgroup peak-memory counter was saved in the grid: RSS is shown and labeled as process RSS. Do not equate it with cgroup memory usage.",
             "- Only final E9 runs are used; vm178_partial is excluded. Absolute timings from different experiments should not be merged.",
             "- Historical snapshots were used for these measurements; these graphs do not benchmark the current refactored source.",
             "", "## Figures and speaker notes", ""]
    for item in FIGURES:
        s = item["slug"]
        lines += [f"### {s} ({item['role']})", "", f"[PNG]({s}.png) · [SVG]({s}.svg)", "",
                  f"**Slide heading:** {item['title']}", "", f"**Takeaway:** {item['takeaway']}", "", item["caption"], "",
                  "Context: " + item["context"], "", item["measurement_notes"], "",
                  "Sources: " + "; ".join(f"`{p}`" for p in item["sources"]), ""]
    lines += ["## Reproduce", "", "Requires Python with matplotlib, numpy, and Pillow (validated with matplotlib 3.10.8).", "", "```bash",
              "MPLCONFIGDIR=/tmp/llama-pager-mpl python3 scripts/make_presentation_charts.py", "```", "",
              "The generator checks expected counts, successful exits, and recorded output matches. It also compares the 108 grid outputs with saved references. plotted_data.csv links every plotted observation to its source; summary_statistics.csv records the aggregate values. PNG/SVG/PDF assets and these notes are included in presentation_graphs.zip."]
    (OUT/"README.md").write_text("\n".join(lines)+"\n")
    metadata = {item["slug"]: {k:v for k,v in item.items() if k != "fig"} for item in FIGURES}
    (OUT/"figure_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+"\n")
    archive_names = ["README.md","overview.png","presentation_graphs.pdf","plotted_data.csv","summary_statistics.csv","figure_metadata.json"]
    archive_names += [r["slug"]+ext for r in FIGURES for ext in [".png",".svg"]]
    with zipfile.ZipFile(OUT/"presentation_graphs.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in archive_names: z.write(OUT/name,arcname="presentation/"+name)
    print(f"Wrote {len(FIGURES)} figures (PNG + SVG), PDF, overview, source CSVs, notes, ZIP to {OUT}")


def main():
    groups = load_grid()
    grid_plot(groups)
    traffic()
    ablation()
    threads()
    storage()
    huge_pages()
    overhead()
    correctness_memory(groups)
    tuning("a1_chunk", "09_backup_read_size", "For 3B at 50%, 8 MiB reads had the lowest mean",
           ["normal","dio4096","dio8192","dio16384"], ["Unmodified","4 MiB reads","8 MiB reads","16 MiB reads"],
           "8 MiB had the lowest mean; 16 MiB used more buffer space without a gain.")
    tuning("a2_workers", "10_backup_worker_count", "For 3B at 50%, extra workers give modest gains",
           ["normal","w1","w2","w3","w4"], ["Unmodified","1 worker","2 workers","3 workers","4 workers"],
           "Three workers had the lowest mean; differences among 2–4 were small.")
    grid_plot(groups, disk=True)
    write_artifacts()


if __name__ == "__main__":
    main()
