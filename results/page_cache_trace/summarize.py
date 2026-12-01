#!/usr/bin/env python3
"""plot_e13.py - turn E13's page-cache traces into a picture and numbers.

For each traced run (runs/<name>.bt) it maps every 2 MiB bucket of the model
file to a layer with the independent layer map, then:
  - draws reads (pages added) and evictions (pages deleted) over time, with
    layers in execution order on the y axis: <name>.png
  - for each layer, finds each time it is read again and measures how much of
    it had been evicted since the previous read, and how long before the new
    read the eviction finished: <name>_summary.txt

Run on the Mac with a Python that has matplotlib:
  python3 results/page_cache_trace/plot_e13.py results/page_cache_trace/runs
"""
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[2]
MAPS = {"3b": REPO / "results/layer_map_3b/layer_map_3B_python.txt",
        "8b": REPO / "results/layer_map_8b/py_map.txt"}
BUCKET_S = 0.05            # 50 ms time buckets (as in e13.sh)
BUCKET_B = 512 * 4096      # 2 MiB file buckets
PAGE = 4096


def load_map(path):
    """Return (layers, others): layers[n] = list of (start, end) pieces."""
    layers, others = {}, []
    for line in path.read_text().split("\n"):
        p = line.split()
        if not p:
            continue
        if p[0].startswith("blk."):
            n = int(p[0][4:])
            layers[n] = [tuple(int(x) for x in r.split("-")) for r in p[3:]]
        elif p[0] == "other":
            start, size = int(p[2]), int(p[3])
            others.append((p[1], start, start + size))
    return layers, others


def bucket_owner(layers, others, nbuckets):
    """For each 2 MiB bucket: (row, y) where row is a layer number or -1 for
    non-layer tensors, and y is the bucket's position inside that row (0..1)."""
    size = {n: sum(e - s for s, e in pcs) for n, pcs in layers.items()}
    out = []
    for b in range(nbuckets):
        lo, hi = b * BUCKET_B, (b + 1) * BUCKET_B
        best, best_ov, best_y = None, 0, 0.0
        for n, pcs in layers.items():
            done = 0
            for s, e in pcs:
                ov = min(hi, e) - max(lo, s)
                if ov > best_ov:
                    best, best_ov = n, ov
                    best_y = (done + max(lo, s) - s) / size[n]
                done += e - s
        for name, s, e in others:
            ov = min(hi, e) - max(lo, s)
            if ov > best_ov:
                best, best_ov, best_y = -1, ov, 0.5
        if best is None:          # the GGUF header, or past the end: no tensor
            best, best_y = -1, 0.1
        out.append((best, best_y))
    return out


def parse_bt(path):
    t0 = None
    add, dele = defaultdict(int), defaultdict(int)
    pat = re.compile(r"^@([ad])\[(\d+), (\d+)\]: (\d+)")
    for line in path.read_text().split("\n"):
        if line.startswith("TRACING T0_NS"):
            t0 = int(line.split()[-1]) / 1e9
            continue
        m = pat.match(line)
        if m:
            (add if m.group(1) == "a" else dele)[(int(m.group(2)), int(m.group(3)))] += int(m.group(4))
    return t0, add, dele


def bursts(series, min_pages, gap_bins=4):
    """Runs of time bins where series[t] >= min_pages, merging gaps of up to gap_bins."""
    ts = sorted(t for t, v in series.items() if v >= min_pages)
    out = []
    for t in ts:
        if out and t - out[-1][1] <= gap_bins:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (sx * sy)


def analyse(name, bt, clock, model):
    layers, others = load_map(MAPS[model])
    t0, add, dele = parse_bt(bt)
    start = float(clock.read_text().split()[1])
    shift = start - t0                      # seconds from bpftrace start to run start
    nb = max(b for _, b in list(add) + list(dele)) + 1
    owner = bucket_owner(layers, others, nb)
    lsize = {n: sum(e - s for s, e in pcs) // PAGE for n, pcs in layers.items()}
    N = len(layers)

    # per-layer time series
    A, Dl = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int))
    for (t, b), v in add.items():
        A[owner[b][0]][t] += v
    for (t, b), v in dele.items():
        Dl[owner[b][0]][t] += v

    # --- numbers ---
    lines = [f"E13 {name}: model {model}, {N} layers; times from the start of the run"]
    tot_add = sum(add.values()); tot_del = sum(dele.values())
    file_pages = sum(lsize.values()) + sum((e - s) // PAGE for _, s, e in others)
    lines.append(f"pages read in: {tot_add:,} ({tot_add * PAGE / 2**30:.1f} GiB) = {tot_add / file_pages:.1f} x the weights")
    lines.append(f"pages evicted: {tot_del:,} ({tot_del * PAGE / 2**30:.1f} GiB)")
    per_layer = [sum(A[n].values()) / lsize[n] for n in range(N)]
    other_pages = sum((e - s) // PAGE for _, s, e in others)
    lines.append("times each layer was read in (layer 0 first): " + " ".join(f"{x:.1f}" for x in per_layer))
    lines.append(f"times the non-layer tensors were read in: {sum(A[-1].values()) / other_pages:.1f}")
    stay = [n for n, x in enumerate(per_layer) if x < 1.5]
    lines.append(f"layers read only once (stayed in memory after the first pass): {len(stay)} {stay}")
    evfrac, lead, period, pairs = [], [], [], []
    for n in range(N):
        bs = bursts(A[n], max(1, lsize[n] // 20))
        for i in range(1, len(bs)):
            prev_end, cur_start = bs[i - 1][1], bs[i][0]
            between = {t: v for t, v in Dl[n].items() if prev_end < t < cur_start}
            ev = sum(between.values())
            evfrac.append(min(1.0, ev / lsize[n]))
            if ev:
                acc, t50, t90 = 0, None, None
                for t in sorted(between):
                    acc += between[t]
                    if t50 is None and acc >= 0.5 * ev:
                        t50 = t
                    if acc >= 0.9 * ev:
                        t90 = t
                        break
                lead.append((cur_start - t90) * BUCKET_S)
                # (when the layer was read, when it was evicted): if eviction order
                # follows read order, the layer evicted first is the one read
                # longest ago, which in a loop is the one needed soonest.
                pairs.append((bs[i - 1][0], t50))
            period.append((cur_start - bs[i - 1][0]) * BUCKET_S)
    if evfrac:
        q = statistics.quantiles(evfrac, n=10)
        lines.append(f"layer re-reads analysed: {len(evfrac)} (each layer, every pass after its first read)")
        lines.append(f"share of the layer evicted since its previous read: median {statistics.median(evfrac):.0%}, 10th percentile {q[0]:.0%}")
    if lead:
        lines.append(f"time between 90% of that eviction and the re-read: median {statistics.median(lead) * 1000:.0f} ms "
                     f"(10th-90th percentile {statistics.quantiles(lead, n=10)[0] * 1000:.0f}-{statistics.quantiles(lead, n=10)[-1] * 1000:.0f} ms)")
    if period:
        lines.append(f"time between two reads of the same layer (about one token): median {statistics.median(period) * 1000:.0f} ms")
    if len(pairs) > 2:
        rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
        lines.append(f"eviction order vs read order (Spearman rank correlation over all re-reads): {rho:.3f} "
                     f"(1 = evicted exactly in the order read, oldest first, so the layer needed soonest goes first)")
    lines.append(f"resolution: {BUCKET_S * 1000:.0f} ms x {BUCKET_B // 2**20} MiB buckets")

    # --- picture ---
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for data, colour, label, z in ((add, "#3E6FC6", "read into the page cache", 2),
                                   (dele, "#C2412F", "evicted", 3)):
        xs, ys, ss = [], [], []
        for (t, b), v in data.items():
            row, y = owner[b]
            xs.append(t * BUCKET_S - shift)
            ys.append((row if row >= 0 else -1.5) + y)
            ss.append(min(6.0, 0.4 + v / 128))
        ax.scatter(xs, ys, s=ss, c=colour, label=label, linewidths=0, alpha=0.6, zorder=z)
    ax.set_xlabel("seconds since the run started")
    ax.set_ylabel("layer (execution order); bottom row: non-layer tensors")
    ax.set_ylim(-2, N + 0.5)
    ax.set_yticks(list(range(0, N, 4)))
    hint = name.split("_")[2] if name.count("_") >= 3 else "none"
    who = "unmodified llama.cpp" + ("" if hint == "none" else f" with LLAMA_HINTS={hint}")
    ax.set_title(f"E13 {name}: what Linux reads and evicts ({who})")
    ax.legend(loc="upper right", markerscale=4)
    ax.grid(axis="y", color="#D3DAE3", linewidth=0.5)
    fig.tight_layout()
    fig.savefig(bt.with_suffix(".png"), dpi=150)
    plt.close(fig)
    return "\n".join(lines)


def main():
    d = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "runs")
    out = []
    for bt in sorted(d.glob("*_trace.bt")):
        name = bt.stem
        if not bt.with_suffix(".done").exists():
            print(f"{name}: not finished, skipped")
            continue
        txt = analyse(name, bt, bt.with_suffix(".clock"), name[:2])
        (d / f"{name}_summary.txt").write_text(txt + "\n")
        out.append(txt)
    print("\n\n".join(out))


if __name__ == "__main__":
    main()
