#!/usr/bin/env python3
"""Summarize E19 (runs/*.done) into summary.txt and summary.csv. Every cell shows n,
the number of runs it is based on (5 planned, 3 for swap)."""
import csv
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

D = Path(__file__).parent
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

# Findings are written from the rerun's numbers once it has finished (D-81).
L += ["Findings: not written yet.",
      "Caveats: one VM whose disk is served from host memory. Speedups use each system's mean."]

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
