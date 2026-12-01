#!/usr/bin/env python3
"""Summarize E15 (runs/*.done and runs/*.bt) into summary.txt."""
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt


def hist(bt):
    """Fault counts per histogram bucket, keyed by the bucket's lower bound in microseconds."""
    # Lines like "[1]   49715 |@@|" or "[2K, 4K)   2485 |@@  |"; K and M mean x1024 and
    # x1024^2 (bpftrace's hist buckets).
    scale = {"": 1, "K": 1024, "M": 1024 ** 2}
    return {int(a) * scale[k]: int(n)
            for a, k, n in re.findall(r"^\[(\d+)([KM]?)[^)\]]*[)\]]\s+(\d+)", bt, re.M)}


rows = defaultdict(list)
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    m, s, t, r = re.match(r"(\w\w)_(\w+)_t(\d)_r(\d)", f.stem).groups()
    t = int(t)
    bt = (D / "runs" / f"{f.stem}.bt").read_text()
    tids = sorted((int(v) for v in re.findall(r"^@per_tid_ns\[\d+\]: (\d+)", bt, re.M)), reverse=True)
    h = hist(bt)
    wall = float(re.search(r"wall_s=([0-9.]+)", l).group(1))
    rows[(m, s, t)].append(dict(
        ms=float(re.search(r'eval="([0-9.]+)', l).group(1)),
        out=re.search(r"output=(\w+)", l).group(1),
        exit=int(re.search(r"exit=(\d+)", l).group(1)),
        wall=wall,
        faults=int(re.search(r"^@faults: (\d+)", bt, re.M).group(1)),
        total=int(re.search(r"^@total_ns: (\d+)", bt, re.M).group(1)) / 1e9,
        # The t threads with the most fault time are the compute threads (the main
        # thread is one of them); the others (pager workers, helpers) wait microseconds.
        per_thread=[x / 1e9 for x in tids[:t]],
        short=sum(n for lo, n in h.items() if lo < 16),
        mid=sum(n for lo, n in h.items() if 16 <= lo < 1024),
        long=sum(n for lo, n in h.items() if lo >= 1024)))

n_all = sum(len(v) for v in rows.values())
L = ["E15: time llama.cpp's compute threads spend waiting in page faults (D-76), 50% limit, both models",
     "Machine: VCL-6 vclvm176-216, 2026-11-17 19:47-20:05 EST. Code: llama-pager.{h,cpp} in this folder.",
     "bpftrace times every handle_mm_fault() call of the llama-completion process (a file fault waits for the disk",
     "inside it; a userfaultfd fault sleeps inside it until a pager worker installs the page). 2 shuffled rounds,",
     "\"Hello\", 64 tokens, via sudo systemd-run --uid, MemorySwapMax=0, limits 1128M (3B) and 2525M (8B).",
     f"Runs: {n_all}, exit 0: {sum(x['exit'] == 0 for v in rows.values() for x in v)}, "
     f"IDENTICAL: {sum(x['out'] == 'IDENTICAL' for v in rows.values() for x in v)}.",
     "",
     "Means of 2 runs. 'per thread' = fault wait of each compute thread (the main thread is one of them), in s;",
     "'share' = mean fault wait per compute thread / wall time of the run (load included).",
     "Faults by length: short < 16 us (page already there), 16 us-1 ms, long >= 1 ms.",
     ""]
order = [("normal", 4), ("sequential", 4), ("stream", 3), ("pager", 4), ("pager", 3)]
for m in ("8b", "3b"):
    L.append(f"  {m:2s} {'system':10s} -t   ms/token  wall s  faults(k)  wait s  per thread (s)       share"
             f"   short   16us-1ms    long")
    for s, t in order:
        v = rows[(m, s, t)]
        pt = [st.mean(x["per_thread"][i] for x in v) for i in range(t)]
        share = st.mean(st.mean(x["per_thread"]) / x["wall"] for x in v)
        L.append(f"  {m:2s} {s:10s} {t:2d}  {st.mean(x['ms'] for x in v):8.1f}  {st.mean(x['wall'] for x in v):6.1f}"
                 f"  {st.mean(x['faults'] for x in v) / 1000:9.1f}  {st.mean(x['total'] for x in v):6.1f}"
                 f"  {' '.join(f'{p:5.1f}' for p in pt):20s} {share * 100:5.0f}%"
                 f"  {st.mean(x['short'] for x in v) / 1000:6.0f}k  {st.mean(x['mid'] for x in v) / 1000:8.0f}k"
                 f"  {st.mean(x['long'] for x in v) / 1000:6.1f}k")
    L.append("")
L += ["Findings:",
      "1. Unmodified llama.cpp's compute threads spend 84-85% of the run waiting in page faults, on both models:",
      "   about 7.2 million faults per 8B run. About 5 million are short (the page is in the page cache and only",
      "   needs mapping); about 2.2 million wait 16 us-1 ms, for the disk read.",
      "2. The kernel hints cut this only partly: MADV_SEQUENTIAL to 76-77%, the full hints baseline (stream) to 70%.",
      "3. The pager's compute threads wait 26-34% of the run at -t 3 and 13-21% at -t 4, with about 1% as many faults",
      "   (60-75k per run). Most of its faults are short, because the page was loaded ahead. 4-7 thousand per run wait",
      "   1-16 ms for an 8 MB read, and they make up nearly all of its fault time (8B -t 3 run 1: about 37 of 37.3 s,",
      "   estimated from the histogram's bucket midpoints).",
      "4. With -t 3 the pager is faster, although its threads wait longer in faults. A guess, not measured here:",
      "   faster compute catches up with loading ahead more often, while with -t 4 the compute threads and the",
      "   workers compete for the 4 CPUs (P6c).",
      "5. The main thread waits about twice as long as each other compute thread (8B), and up to 4 times as long",
      "   (3B -t 4). The cause wasn't investigated.",
      "6. Fault waits explain only about a third of the pager's time. E16 puts compute alone at about 200 ms of the",
      "   pager's 760-800 ms per 8B token. The rest isn't measured here. Likely candidates (inferred): the other",
      "   threads spinning at a barrier while one waits in a fault, and the workers' copying competing with compute.",
      "Caveats: when one OpenMP thread waits in a fault, the others spin at the next barrier, which this probe does",
      "not count, so fault time understates the stall. Tracing slows the runs by a few percent (D-76), so use the",
      "shares, not the times. Wall time includes model loading. 2 rounds."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
