#!/usr/bin/env python3
"""Summarize E12 (runs/*.done) into summary.txt: means, spread, speedups, old vs new."""
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

D = Path(__file__).parent
rows = defaultdict(list)
part1 = []
for f in sorted((D / "runs").glob("*.done")):
    line = f.read_text().strip()
    name = line.split()[1]
    ms = float(re.search(r'eval="([0-9.]+) ms', line).group(1))
    read = int(re.search(r"read_MB=(\d+)", line).group(1))
    peak = int(re.search(r"peak_KB=(\d+)", line).group(1))
    out = re.search(r"output=(\w+)", line).group(1)
    grid = re.search(r"grid_ref=(\w+)", line).group(1)
    if name.endswith("_none"):
        part1.append((name, ms, read, out, grid))
        continue
    m, sys_, t, r = re.match(r"(\w+?)_(\w+)_t(\d)_r(\d)", name).groups()
    rows[(m, sys_, t)].append((int(r), ms, read, peak, out, grid))


def welch_t(a, b):
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    return (st.mean(a) - st.mean(b)) / (va + vb) ** 0.5


L = ["E12: split source (D-70) vs the code behind every earlier result, one machine, one session",
     "Machine: vclvm176-216 (results/environment_vcl_152.7.176.216.txt), 2026-11-17 15:35-16:02 EST",
     "old = E9's header-only llama-pager.h (results/e12_split_check/old_e9_header/)",
     "new = split llama-pager.h + llama-pager.cpp (results/e12_split_check/), built by setup.sh",
     "",
     "Part 1: no limit, -t 4, \"Hello\", 64 tokens (one run each)"]
for name, ms, read, out, grid in part1:
    L.append(f"  {name:16s} {ms:7.1f} ms/token  read {read:5d} MB  output {out}  vs grid reference: {grid}")
L += ["", "Part 2: 50% limit (3B 1128M / budget 962; 8B 2525M / budget 2346), 5 shuffled rounds",
      "  ms per token, mean +- sd (min-max); GB read per run; peak RSS"]
for m in ("8b", "3b"):
    for s, t in (("normal", "4"), ("old", "3"), ("new", "3")):
        v = rows[(m, s, t)]
        ms = [x[1] for x in v]
        L.append(f"  {m} {s:6s} -t {t}: {st.mean(ms):7.1f} +- {st.stdev(ms):5.1f} ({min(ms):.1f}-{max(ms):.1f})  "
                 f"read {st.mean([x[2] for x in v]) / 1024:6.1f} GB  peak {st.mean([x[3] for x in v]) / 1024:6.0f} MiB  "
                 f"outputs {sorted(set(x[4] for x in v))} grid_ref {sorted(set(x[5] for x in v))}  n={len(v)}")
    n = [x[1] for x in rows[(m, "normal", "4")]]
    o = [x[1] for x in rows[(m, "old", "3")]]
    w = [x[1] for x in rows[(m, "new", "3")]]
    L.append(f"  {m} speedup over unmodified -t 4: old {st.mean(n) / st.mean(o):.2f}x, new {st.mean(n) / st.mean(w):.2f}x")
    L.append(f"  {m} new vs old: {100 * (st.mean(w) / st.mean(o) - 1):+.1f}% time per token "
             f"(Welch t = {welch_t(w, o):.2f}; |t| < 2 means no clear difference with 5 runs each)")
    by_round = {x[0]: x[1] for x in rows[(m, "old", "3")]}
    diffs = [x[1] - by_round[x[0]] for x in rows[(m, "new", "3")]]
    L.append(f"  {m} new minus old, same round: " + ", ".join(f"{d:+.1f}" for d in diffs) + " ms")
    L.append("")
L += ["Conclusion: see results/README.md row for E12."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
