#!/usr/bin/env python3
"""Summarize E19 (runs/*.done) into summary.txt and summary.csv. Every cell shows n,
the number of runs it is based on (5 planned, 3 for swap)."""
import csv
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
rows = defaultdict(list)
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    m, lim, s, t, r = re.match(r"(\w\w)_(\w+)_(\w+)_t(\d)_r(\d)", f.stem).groups()
    rows[(m, lim, s, int(t))].append(dict(
        r=int(r), ms=float(re.search(r'eval="([0-9.]+)', l).group(1)),
        read=int(re.search(r"read_MB=(\d+)", l).group(1)) / 1024,
        swapin=int(re.search(r"swapin=(\d+)", l).group(1)),
        peak=int(re.search(r"peak_KB=(\d+)", l).group(1)) / 1024,
        out=re.search(r"output=(\w+)", l).group(1), exit=int(re.search(r"exit=(\d+)", l).group(1))))

systems = [("normal", 4), ("swap", 4), ("sequential", 4), ("stream", 3), ("pager", 4), ("pager", 3)]
limits = ["25", "50", "75", "100", "nolimit"]
n_all = sum(len(v) for v in rows.values())
rounds = sorted({x["r"] for v in rows.values() for x in v})


def mean(k, field="ms"):
    v = rows.get(k)
    return st.mean(x[field] for x in v) if v else None


L = ["E19: the final grid (D-77, rerun as D-81): 6 systems x 5 limits x 2 models, one machine, final code (D-78, D-79)",
     "Machine: VCL-7 vclvm177-150 (2026-12-01 on). Code: runs/llama-pager.{h,cpp} (copied by e19.sh at the start).",
     "Limits = non-weight memory (3B 166 MB, 8B 179 MB) + 25/50/75/100% of the file; budget = that % of the file.",
     "Systems: unmodified -t 4, swap (--load-mode none, swap allowed) -t 4, LLAMA_HINTS=sequential -t 4,",
     "LLAMA_HINTS=stream -t 3 (full hints baseline), pager -t 4, pager -t 3. \"Hello\", 64 tokens, via sudo systemd-run --uid.",
     "",
     f"Planned: 5 rounds (swap 3), 264 runs. Done: {n_all} runs, rounds {rounds}.",
     f"All {n_all} exit 0: {all(x['exit'] == 0 for v in rows.values() for x in v)}; "
     f"all IDENTICAL: {all(x['out'] == 'IDENTICAL' for v in rows.values() for x in v)}.",
     "Means over the runs (n per cell, shown). '-' = not run by design.",
     ""]
for m in ("8b", "3b"):
    L.append(f"{m.upper()}: ms per token (n)")
    L.append(f"  {'limit':8s}" + "".join(f"{s + ' -t' + str(t):>15s}" for s, t in systems)
             + "   pager best vs unmod.   vs best other")
    for lim in limits:
        cells = []
        for s, t in systems:
            v = rows.get((m, lim, s, t))
            cells.append(f"{st.mean(x['ms'] for x in v):10.0f} ({len(v)})" if v else f"{'-':>15s}")
        base = mean((m, lim, "normal", 4))
        best_p = min(mean((m, lim, "pager", t)) for t in (3, 4))
        others = [mean((m, lim, s, t)) for s, t in systems if s != "pager" and mean((m, lim, s, t))]
        L.append(f"  {lim:8s}" + "".join(cells) + f"   {base / best_p:15.2f}x   {min(others) / best_p:12.2f}x")
    L.append(f"{m.upper()}: GB read per run (swap: pages swapped in, thousands)")
    for lim in limits:
        cells = []
        for s, t in systems:
            v = rows.get((m, lim, s, t))
            if not v:
                cells.append(f"{'-':>15s}")
            elif s == "swap":
                cells.append(f"{mean((m, lim, s, t), 'read'):7.1f} ({mean((m, lim, s, t), 'swapin') / 1000:5.0f}k)")
            else:
                cells.append(f"{mean((m, lim, s, t), 'read'):15.1f}")
        L.append(f"  {lim:8s}" + "".join(cells))
    L.append("")

# Findings written from the VCL-7 rerun's numbers (D-81), all 264 runs, 2026-12-01.
L += ["Findings (VCL-7, 2026-12-01 10:14-14:28 EST, all 264 runs):",
      "1. Every run exits 0 and gives exactly the unmodified text, at every limit, for all six systems.",
      "2. Below 100%, pager -t3 is the fastest system at every limit on both models. Over unmodified it is",
      "   8B 2.34x / 3.19x / 4.59x and 3B 2.54x / 3.27x / 5.10x at 25 / 50 / 75%. Over the best other system",
      "   (always the full hints baseline, stream -t3) it is 1.52x to 1.60x.",
      "3. Unmodified llama.cpp gains nothing from more memory until the whole model fits: 8B 2.1-2.4 s and",
      "   3B 1.08-1.10 s per token at 25, 50 and 75%, reading 168-203 GB (8B) and 123-124 GB (3B) per run.",
      "   The pager uses the extra memory for pinned layers: 8B 984 -> 738 -> 456 ms, reads 174 -> 126 -> 70 GB.",
      "4. The sequential hint reads less than the pager at 50% (8B 101 vs 126 GB, 3B 68 vs 74 GB) but is",
      "   1.60x (8B) and 1.70x (3B) slower. So at 50% the pager's lead comes from how it reads, not from",
      "   reading fewer bytes. At 75% the sequential hint loses most of its gain (8B 1749 ms, 154 GB).",
      "5. Swap is the slowest system everywhere below 100%: 8B 16.4 s per token at 25% and 15.3 s at 50%",
      "   (6.5x slower than unmodified at 50%, 21x slower than the pager), 3B 2.0 s at 25% and 50%.",
      "6. With pressure, 3 compute threads beat 4 for the pager by 1.16x to 1.23x (a core is left for the",
      "   workers). Without pressure (100% and no limit), -t4 is the right choice: it is within 2% of",
      "   unmodified on 8B and on 3B at 100% (3B no limit: 68.3 vs 64.5 ms, sd 6.1), while -t3 is 34-38% slower.",
      "7. The numbers agree with E20, run earlier the same day on the same VM: 8B 50% pager 738 vs 751 ms,",
      "   unmodified 2352 vs 2374 ms. 3B 331 vs 329 ms, 1081 vs 1099 ms. And with E14 (VCL-6, older code,",
      "   3 runs): pager 760 / 338 ms, stream 1096 / 525 ms, sequential 1171 / 556 ms at 50%.",
      "Caveats: one VM whose disk is served from host memory (12-25 GB/s), so reads are cheap. Speedups use",
      "each system's mean. Swap has 3 rounds, the rest 5. GB are 1024 MB."]

(D / "summary.txt").write_text("\n".join(L) + "\n")
with open(D / "summary.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["model", "limit", "system", "threads", "n", "ms_per_token_mean", "ms_per_token_sd",
                "read_GB_mean", "swapin_pages_mean", "peak_MB_max"])
    for (m, lim, s, t), v in sorted(rows.items()):
        ms = [x["ms"] for x in v]
        w.writerow([m, lim, s, t, len(v), round(st.mean(ms), 1), round(st.stdev(ms), 1) if len(v) > 1 else "",
                    round(st.mean(x["read"] for x in v), 1), round(st.mean(x["swapin"] for x in v)),
                    round(max(x["peak"] for x in v))])
print("\n".join(L))
