#!/usr/bin/env python3
"""Summarize the page-layout benchmark (bench.log) into summary.txt.

    python3 results/huge_pages/summarize.py [folder]

Each round prints, for every page layout, the best and the median memory read
speed in GB/s with 1 thread and with 4 threads. Table 16 in the report shows the
median of the five rounds' medians. The llama.cpp runs with huge pages (p6b.sh
and p6c.sh) are summarized with scripts/summarize_log.py on p6b.log and p6c.log.
"""
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent
NAMES = {"4k_seq": "4 KB pages, filled in order", "4k_scatter": "4 KB pages, filled in random order",
         "2m_thp": "2 MB huge pages", "uffd": "UFFDIO_COPY in 8 MB pieces", "uffd_coll": "UFFDIO_COPY, then MADV_COLLAPSE"}
medians = defaultdict(list)   # (layout, threads) -> one median per round
layout = None
for line in (D / "bench.log").read_text().splitlines():
    m = re.match(r"== round \d+ (\S+)", line)
    if m:
        layout = m.group(1)
        continue
    m = re.match(r"\s+(\d) threads? ?:\s+([\d.]+) /\s+([\d.]+)", line)
    if m and layout:
        medians[layout, m.group(1)].append(float(m.group(3)))
L = ["Memory read speed of each page layout, GB/s: the median of the medians of each round",
     f"{'Layout':40} {'1 thread':>9} {'4 threads':>10} {'rounds':>7}"]
for key, name in NAMES.items():
    one, four = medians.get((key, "1"), []), medians.get((key, "4"), [])
    if one:
        L.append(f"{name:40} {statistics.median(one):9.2f} {statistics.median(four):10.1f} {len(one):7d}")
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
