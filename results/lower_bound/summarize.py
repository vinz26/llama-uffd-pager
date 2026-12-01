#!/usr/bin/env python3
"""E16: the proposal's lower bound per token, max(compute, streamed bytes / read speed), vs the pager (E14)."""
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
R = D.parent
fio = {k: json.loads((D / "runs" / f"fio_{k}.json").read_text())["jobs"][0]["read"]["bw_bytes"] / 1e9
       for k in ("direct_1job", "direct_3jobs", "buffered_1job")}
comp = defaultdict(list)
for f in (D / "runs").glob("*_t*_r*.done"):
    m, t = re.match(r"(\w\w)_t(\d)_r\d", f.stem).groups()
    comp[(m, t)].append(float(re.search(r'eval="([0-9.]+)', f.read_text()).group(1)))


def pager_runs(m):
    """Per E14 pager -t 3 run: (ms per token, MiB installed per pass)."""
    out = []
    for f in sorted((R / "kernel_hints" / "runs" if (R / "kernel_hints" / "runs").is_dir() else Path(__file__).parent.parent / "kernel_hints" / "runs").glob(f"{m}_pager_t3_r*.err")):
        s = f.read_text()
        ms = float(re.search(r"eval time =\s+[\d.]+ ms /\s+\d+ runs\s+\(\s+([\d.]+) ms per token", s).group(1))
        runs = int(re.search(r"eval time =\s+[\d.]+ ms /\s+(\d+) runs", s).group(1))
        mb = int(re.search(r"MB installed: (\d+)", s).group(1))
        out.append((ms, mb / (runs + 2)))   # passes = warm-up + prompt + decode runs
    return out


L = ["E16: inputs to the proposal's lower bound, and the bound vs the pager (D-75)",
     "Machine: VCL-6 vclvm176-216, 2026-11-17 18:44-18:48 EST. Bound per token = max(compute, streamed / read speed).",
     "",
     "Read speed of the 8B model file, fio, 8 MiB reads, cache cleared, 20 s each:"]
for k, v in fio.items():
    L.append(f"  {k:14s} {v:6.2f} GB/s")
L += ["", "Compute time with no limit (unmodified, \"Hello\", 64 tokens, 5 rounds), ms per token:"]
for m in ("3b", "8b"):
    for t in ("3", "4"):
        v = comp[(m, t)]
        L.append(f"  {m} -t {t}: median {st.median(v):6.1f}, min {min(v):6.1f}, max {max(v):6.1f}  (n={len(v)})")
L += ["", "Bound at the 50% budget, for the pager's setting (-t 3 compute, 3 workers = fio with 3 jobs):"]
for m in ("3b", "8b"):
    pr = pager_runs(m)
    streamed_gb = st.mean(x[1] for x in pr) * 1048576 / 1e9
    io_ms = streamed_gb / fio["direct_3jobs"] * 1000
    io1_ms = streamed_gb / fio["direct_1job"] * 1000
    c = st.median(comp[(m, "3")])
    bound = max(c, io_ms)
    pager = st.mean(x[0] for x in pr)
    L.append(f"  {m}: streamed {streamed_gb:.2f} GB per pass (pager's own counter, E14); read time {io_ms:.0f} ms at "
             f"{fio['direct_3jobs']:.1f} GB/s ({io1_ms:.0f} ms at 1 job); compute {c:.0f} ms")
    L.append(f"      bound = {bound:.0f} ms per token; pager (E14, -t 3) {pager:.0f} ms = {pager / bound:.1f}x the bound")
L += ["",
      "Reading: on this VM the disk (served from host memory) could deliver a pass's streamed bytes in about a tenth",
      "of a second, and compute alone takes about as long, so a perfect pager would run close to the no-limit speed.",
      "The pager is about 4x above that bound: most of its time goes neither to compute nor to raw disk transfer.",
      "E15 (time compute threads wait in page faults) measures where that time goes. Caveats: fio reads in order from",
      "up to three places, not the pager's pattern; compute with no limit varies a lot run to run (E8)."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
