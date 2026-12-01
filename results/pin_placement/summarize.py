#!/usr/bin/env python3
"""Summarize E18 (runs/*.done) into summary.txt."""
import math
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
rows = defaultdict(list)
plans = {}
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    m, lim, place, r = re.match(r"(\w\w)_l(\d+)_(\w+)_r(\d)", f.stem).groups()
    rows[(m, lim, place)].append((float(re.search(r'eval="([0-9.]+)', l).group(1)),
                                  int(re.search(r"read_MB=(\d+)", l).group(1)),
                                  re.search(r"output=(\w+)", l).group(1),
                                  int(re.search(r"exit=(\d+)", l).group(1))))
    plans[(m, lim, place)] = re.search(r'plan="([^"]*)"', l).group(1)


def welch(a, b):
    """Welch's t statistic for mean(a) - mean(b)."""
    return (st.mean(a) - st.mean(b)) / math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))


n_all = sum(len(v) for v in rows.values())
L = ["E18: pinned layers spread evenly (default) vs bunched at the front or back (D-74), same budget",
     "Machine: VCL-6 vclvm176-216, 2026-11-17 20:05-20:31 EST. Code: llama-pager.{h,cpp} in this folder.",
     "Pager -t 3, LLAMA_PAGER_PIN=spread|front|back, 5 shuffled rounds, \"Hello\", 64 tokens, via sudo systemd-run --uid,",
     "MemorySwapMax=0. Limits as the grid: 3B 50% 1128M (budget 962), 75% 1609M (1443); 8B 50% 2525M (2346), 75% 3698M (3519).",
     f"Runs: {n_all}, exit 0: {sum(x[3] == 0 for v in rows.values() for x in v)}, "
     f"IDENTICAL: {sum(x[2] == 'IDENTICAL' for v in rows.values() for x in v)}.",
     "ms per token, mean +- sd; GB read per run", ""]
for m, lim in (("8b", "50"), ("8b", "75"), ("3b", "50"), ("3b", "75")):
    for p in ("spread", "front", "back"):
        v = rows[(m, lim, p)]
        ms = [x[0] for x in v]
        L.append(f"  {m} {lim}% {p:6s}: {st.mean(ms):6.1f} +- {st.stdev(ms):5.1f}  read {st.mean(x[1] for x in v) / 1024:5.1f} GB"
                 f"  n={len(v)}  {plans[(m, lim, p)]}")
    sp = [x[0] for x in rows[(m, lim, "spread")]]
    best = min(("front", "back"), key=lambda p: st.mean(x[0] for x in rows[(m, lim, p)]))
    bb = [x[0] for x in rows[(m, lim, best)]]
    L.append(f"  {m} {lim}%: spread vs the better bunched ({best}): {st.mean(bb) / st.mean(sp):.2f}x "
             f"(Welch t {welch(bb, sp):.2f})")
    L.append("")
L += ["Findings:",
      "1. At 75%, spreading is clearly faster than either bunched placement: 8B 1.11x (Welch t 5.5) and 3B 1.07x",
      "   (t 4.1) over the better one. The usual explanation (the O-5 simulation's, inferred, not measured here):",
      "   a pinned layer between two streamed ones gives loading ahead that layer's compute time to catch up, while",
      "   a bunched plan streams its layers back to back.",
      "2. At 50%, the gain is small or none: 8B 1.04x (t 3.0), 3B 1.01x (t 0.5, no difference). With 8-10 of the",
      "   28-32 layers pinned, most streamed layers sit next to other streamed layers whatever the placement.",
      "3. Bunched plans read more although they pin about the same bytes (8B 75%: 77.3-77.8 vs 71.9 GB; 8B 50%: 137.3-137.6",
      "   vs 135.1 GB). Probably ranges read twice (O-12): when loading ahead falls behind, faults read ranges that",
      "   are still queued. Inferred; the fix for that (D-78) came later and wasn't in this code.",
      "4. Spreading was never worse. The default (D-42) stands.",
      "Caveat: 5 rounds on one VM; at 25% the budget pins 0 or 1 layer, so placement wasn't tested there."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
