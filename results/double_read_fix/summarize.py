#!/usr/bin/env python3
"""Summarize E20 (runs/*.done) into summary.txt."""
import math
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
rows = defaultdict(list)
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    g = lambda k: re.search(k + r"=(\S*)", l).group(1)   # noqa: E731
    m = re.match(r"(\w\w)_(pager_w(\d)_d(\d)|normal)_(\w+)_r(\d)", f.stem)
    model, sysname, w, d, cap, r = m.groups()
    key = (model, "pager" if w else "normal", int(w) if w else 0, int(d) if d else -1, cap)
    rows[key].append(dict(
        ms=float(re.search(r'eval="([0-9.]+)', l).group(1)), read=int(g("read_MB")) / 1024,
        inst=int(g("installed_MB")) / 1024 if g("installed_MB") else None,
        peak=int(g("peak_KB")) / 1024, out=g("output"), exit=int(g("exit")),
        skipped=int(g("skipped")) if g("skipped") else 0,
        late=int(g("late_drops")) if g("late_drops") else 0))


def welch(a, b):
    """Welch's t for mean(a) - mean(b)."""
    return (st.mean(a) - st.mean(b)) / math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))


def mean(v, k):
    return st.mean(x[k] for x in v)


n_all = sum(len(v) for v in rows.values())
L = ["E20: the fix for ranges read twice (D-78, O-12) and the late-load drop (D-79), one build, 5 shuffled rounds",
     "Machine: VCL-7 vclvm177-150, 2026-12-01 08:36-10:14 EST. Code: runs/llama-pager.{h,cpp} (with D-78 and D-79).",
     "LLAMA_PAGER_DEDUP=0 turns D-78 off (the old behaviour); D-79 has no switch. Pager -t 3, unmodified -t 4.",
     "50% limit: 3B 1128M (budget 962), 8B 2525M (budget 2346); MemorySwapMax=0; via sudo systemd-run --uid.",
     "'500' = disk reads capped at 500 MB/s with IOReadBandwidthMax (E6's setup).",
     f"Runs: {n_all}, exit 0: {sum(x['exit'] == 0 for v in rows.values() for x in v)}, "
     f"IDENTICAL: {sum(x['out'] == 'IDENTICAL' for v in rows.values() for x in v)}.",
     "",
     "ms per token mean +- sd; GB read and installed per run (extra = read - installed: bytes read twice);",
     "skipped = queued ranges a fault read first (D-78); late = ranges dropped after a late load (D-79), per run.",
     ""]
L.append(f"  {'setting':28s} {'ms/token':>16s} {'read':>7s} {'inst.':>7s} {'extra':>6s} {'skipped':>8s} {'late':>6s} {'peak MB':>8s}")
order = [("3b", 1, "none"), ("3b", 2, "none"), ("3b", 3, "none"), ("8b", 1, "none"), ("8b", 3, "none"), ("8b", 3, "500")]
for model in ("3b", "8b"):
    v = rows[(model, "normal", 0, -1, "none")]
    L.append(f"  {model + ' unmodified':28s} {mean(v, 'ms'):8.1f} +- {st.stdev(x['ms'] for x in v):5.1f} {mean(v, 'read'):7.1f}"
             f" {'':>7s} {'':>6s} {'':>8s} {'':>6s} {max(x['peak'] for x in v):8.0f}   n={len(v)}")
    for mo, w, cap in order:
        if mo != model:
            continue
        for d in (0, 1):
            v = rows[(model, "pager", w, d, cap)]
            name = f"{model} pager {w}w {'fix on ' if d else 'fix off'}{' 500MB/s' if cap != 'none' else ''}"
            L.append(f"  {name:28s} {mean(v, 'ms'):8.1f} +- {st.stdev(x['ms'] for x in v):5.1f} {mean(v, 'read'):7.1f}"
                     f" {mean(v, 'inst'):7.1f} {mean(v, 'read') - mean(v, 'inst'):6.1f} {mean(v, 'skipped'):8.0f}"
                     f" {mean(v, 'late'):6.1f} {max(x['peak'] for x in v):8.0f}   n={len(v)}")
    L.append("")

L.append("Fix on vs off (D-78), same workers: speed ratio (off / on), Welch t, and extra GB read removed")
for model, w, cap in order:
    on, off = rows[(model, "pager", w, 1, cap)], rows[(model, "pager", w, 0, cap)]
    a, b = [x["ms"] for x in off], [x["ms"] for x in on]
    L.append(f"  {model} {w} worker{'s' if w > 1 else ' '}{' 500 MB/s' if cap != 'none' else '         '}:"
             f" {st.mean(a) / st.mean(b):.2f}x faster (t {welch(a, b):5.1f}),"
             f" extra read {mean(off, 'read') - mean(off, 'inst'):5.1f} -> {mean(on, 'read') - mean(on, 'inst'):4.1f} GB")
L.append("")
L.append("Speedup of the pager (3 workers, fix on) over unmodified, this machine and session")
for model in ("3b", "8b"):
    base = mean(rows[(model, "normal", 0, -1, "none")], "ms")
    L.append(f"  {model}: {base / mean(rows[(model, 'pager', 3, 1, 'none')], 'ms'):.2f}x"
             f" (fix off: {base / mean(rows[(model, 'pager', 3, 0, 'none')], 'ms'):.2f}x)")
L.append("")
L += ["Findings:",
      "1. D-78 removes the double reads completely: with it, every setting reads what it installs (within 0.1 GB).",
      "   Without it, the extra reads per run were 3B 16.4 / 9.0 / 1.7 GB with 1 / 2 / 3 workers, 8B 39.7 / 8.8 GB",
      "   with 1 / 3 workers, and 8B 17.6 GB with reads capped at 500 MB/s.",
      "2. It makes the pager faster where there were double reads: 8B 1.28x with 1 worker and 1.05x with 3 (the",
      "   default, Welch t 4.5); 3B 1.15x / 1.08x / 1.01x with 1 / 2 / 3 workers (3 workers: no clear difference,",
      "   t 0.7); 8B on the capped disk 1.14x (t 61).",
      "3. This explains E6's extra reads under a cap (8B at 500 MB/s, old code: 141 vs 128 GB with no cap): with the",
      "   old behaviour the pager reads 17.6 GB more than it installs, with the fix nothing.",
      "4. D-79 acts mostly on those double reads: with D-78 off it dropped 4-41 late ranges per run (means) at full disk",
      "   speed and 515 per run at 500 MB/s; with D-78 on, 0-2.4. So most late loads were second reads of ranges",
      "   whose layer compute had already finished. With 1 worker there are none, as expected: the one worker",
      "   does both the evicting and the loading, so nothing can be evicted while it loads.",
      "   D-79 has no switch, so what those pages would have cost without it isn't measured here; peak memory",
      "   is the same with D-78 on and off.",
      "5. With both fixes, the pager at 50% with 3 workers is 3.16x faster than unmodified on 8B and 3.34x on 3B",
      "   (3.02x and 3.30x with D-78 off, same session).",
      "6. All 70 runs give exactly the unmodified text.",
      "Caveats: one VM; the 500 MB/s cap is cgroup throttling, not a real slow disk; GB here are 1024 MB, as in the",
      "E14-E19 summaries (check/summary.txt used 1000 MB)."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
