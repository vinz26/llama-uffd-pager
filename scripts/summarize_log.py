#!/usr/bin/env python3
"""Turn an experiment log into a table: one row per setting, over its rounds.

    python3 scripts/summarize_log.py results/slow_disk_3b/e5.log

Each experiment script writes one line per run to its log, for example

    20:28:16 pager_2000_r1 exit=0 seconds=53 read_MB=76762 eval="794.58 ms per token" output=IDENTICAL

The setting is the run name without its round suffix (_r1, _r2, ...). For each
setting this prints the number of runs, the mean, standard deviation, best and
median time per token, the mean data read from disk in GB, and how many runs
produced text identical to unmodified llama.cpp. Speedups in the report are the
ratio of two means from this table.
"""
import re
import statistics
import sys
from collections import OrderedDict

LINE = re.compile(r"^(?:\d\d:\d\d:\d\d )?(\S+) (.*)$")   # older logs have no time stamp
EVAL = re.compile(r'eval="([\d.]+) ms per token"')
READ = re.compile(r"read_MB=(\d+)")
EXIT = re.compile(r"exit=(\d+)")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    runs = OrderedDict()
    with open(sys.argv[1]) as f:
        for line in f:
            m = LINE.match(line.strip())
            if not m or "exit=" not in m.group(2):
                continue
            name, rest = m.groups()
            setting = re.sub(r"_r\d+$", "", name)
            r = runs.setdefault(setting, {"ms": [], "read": [], "same": 0, "n": 0, "failed": 0})
            r["n"] += 1
            e = EXIT.search(rest)
            if e and e.group(1) != "0":
                r["failed"] += 1
            ms = EVAL.search(rest)
            if ms:
                r["ms"].append(float(ms.group(1)))
            rd = READ.search(rest)
            if rd:
                r["read"].append(int(rd.group(1)) / 1000)
            if "output=IDENTICAL" in rest:
                r["same"] += 1

    width = max([len("setting")] + [len(s) for s in runs])
    print(f"{'setting':<{width}}  runs  mean ms   sd ms  best ms  median ms  read GB  identical")
    for setting, r in runs.items():
        ms = r["ms"]
        mean = f"{statistics.mean(ms):8.1f}" if ms else "       -"
        sd = f"{statistics.stdev(ms):7.1f}" if len(ms) > 1 else "      -"
        best = f"{min(ms):8.1f}" if ms else "       -"
        median = f"{statistics.median(ms):9.1f}" if ms else "        -"
        read = f"{statistics.mean(r['read']):7.1f}" if r["read"] else "      -"
        failed = f", {r['failed']} failed" if r["failed"] else ""
        print(f"{setting:<{width}}  {r['n']:4d}  {mean}  {sd}  {best}  {median}  {read}  {r['same']}/{r['n']}{failed}")


if __name__ == "__main__":
    main()
