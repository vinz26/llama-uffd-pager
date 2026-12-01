#!/usr/bin/env python3
"""Summarize E14 (runs/*.done) into summary.txt."""
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
rows = defaultdict(list)
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    m, s, t, r = re.match(r"(\w\w)_(\w+)_t(\d)_r(\d)", f.stem).groups()
    rows[(m, s, t)].append((float(re.search(r'eval="([0-9.]+)', l).group(1)),
                            int(re.search(r"read_MB=(\d+)", l).group(1)),
                            re.search(r"output=(\w+)", l).group(1)))
order = ["normal:4", "cb:4", "random:4", "sequential:4", "pin:4", "pin:3", "stream:4", "stream:3", "pager:4", "pager:3"]
L = ["E14: hints baseline (D-73) vs unmodified vs pager, 50% limit, 3 shuffled rounds, \"Hello\", 64 tokens",
     "Machine: VCL-6 vclvm176-216, 2026-11-17 16:16-17:37 EST. Code: llama-pager.{h,cpp} in this folder.",
     "All runs via sudo systemd-run --uid, MemoryMax 1128M (3B) / 2525M (8B), MemorySwapMax=0, LimitMEMLOCK=infinity.",
     "ms per token, mean +- sd; GB read per run; speedup over unmodified -t 4", ""]
for m in ("8b", "3b"):
    base = st.mean(x[0] for x in rows[(m, "normal", "4")])
    for k in order:
        s, t = k.split(":")
        v = rows[(m, s, t)]
        ms = [x[0] for x in v]
        L.append(f"  {m} {s:10s} -t {t}: {st.mean(ms):7.1f} +- {st.stdev(ms):5.1f}  read {st.mean(x[1] for x in v) / 1024:6.1f} GB"
                 f"  {base / st.mean(ms):.2f}x  outputs {sorted(set(x[2] for x in v))} n={len(v)}")
    pg = st.mean(x[0] for x in rows[(m, "pager", "3")])
    best = min(("sequential", "4"), ("stream", "3"), ("stream", "4"), key=lambda k: st.mean(x[0] for x in rows[(m,) + k]))
    bh = st.mean(x[0] for x in rows[(m,) + best])
    L.append(f"  {m} pager -t 3 vs the best hint ({best[0]} -t {best[1]}): {bh / pg:.2f}x faster")
    L.append("")
L += ["Findings:",
      "1. One hint, MADV_SEQUENTIAL, makes unmodified llama.cpp about 2x faster (8B 2.01x, 3B 1.97x) and halves its reads,",
      "   less than the pager reads (8B 101 vs 135 GB). E13 shows why: Linux then keeps a fixed half of the file.",
      "2. The full hints baseline the proposal planned (pin + stream, -t 3) reaches 2.15x (8B) and 2.08x (3B): about the",
      "   same as the one-line hint, with the same reads as the pager.",
      "3. The pager is still about 1.4-1.6x faster than the best hint (3.10x and 3.23x over unmodified), while reading as",
      "   much or more. Against the best kernel hint, its gain is reading better (big O_DIRECT reads, workers, loading",
      "   ahead with tripwires), not reading less.",
      "4. The layer callback costs nothing measurable (cb: 1.03x, 0.98x). MADV_RANDOM reads as little as sequential",
      "   but is 3x slower than unmodified (no readahead). pin is faster with -t 4 than -t 3 (no helper threads to feed).",
      "Caveat: 3 rounds; VM disk served from host memory (12-25 GB/s), so 'reads better' may count for less on an SSD."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L[-14:-11] + [x for x in L if "best hint" in x]))
