#!/usr/bin/env python3
"""Turn a grid folder into one CSV and a summary table.

    python3 scripts/collect.py ~/grid results/first_grid/grid.csv

Status of a run:
  ok         finished, and the output matches the model's no-limit unmodified run
  DIFFERENT  finished, but the output doesn't match
  timeout    stopped at the time limit
  failed     no timing line: killed by the memory limit, or another error
"""
import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

MAX_SECONDS = 1800
NUM = r"([0-9.]+)"


def first(pattern, text):
    m = re.search(pattern, text, re.M)
    return float(m.group(1)) if m else None


def read_meta(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def parse_run(meta_path, grid):
    model, limit = meta_path.relative_to(grid).parts[:2]
    system, run = meta_path.stem.rsplit("_r", 1)
    meta = read_meta(meta_path)
    err = meta_path.with_suffix(".err").read_text(errors="replace")
    out = meta_path.with_suffix(".out").read_bytes()
    ref_path = grid / model / "nolimit" / "normal_r1.out"
    ref = ref_path.read_bytes() if ref_path.exists() else b""

    ms = first(rf"^(?!.*prompt).* eval time =\s*[0-9.]+ ms /\s*\d+ runs\s*\(\s*{NUM} ms per token", err)
    runs = first(r"^(?!.*prompt).* eval time =\s*[0-9.]+ ms /\s*([0-9]+) runs", err)
    seconds = int(meta.get("seconds", 0))

    if ms is None:
        status = "timeout" if seconds >= MAX_SECONDS else "failed"
    elif not ref or out != ref:
        status = "DIFFERENT"
    else:
        status = "ok"

    peak_kb = first(r"Maximum resident set size \(kbytes\): ([0-9]+)", err)
    return {
        "model": model,
        "limit": limit,
        "system": system,
        "run": int(run),
        "status": status,
        "ms_per_token": ms,
        "eval_runs": runs,
        "prompt_ms": first(rf"prompt eval time =\s*{NUM} ms", err),
        "load_ms": first(rf"load time =\s*{NUM} ms", err),
        "seconds": seconds,
        "read_mb": meta.get("read_mb"),
        "peak_mb": round(peak_kb / 1024) if peak_kb else None,
        "memory_limit": meta.get("memory_limit"),
        "budget_mb": meta.get("budget_mb"),
        "swapin_pages": meta.get("swapin_pages"),
        "swapout_pages": meta.get("swapout_pages"),
        "faults": first(r"\[pager\] faults served: ([0-9]+)", err),
        "evictions": first(r"layers evicted: ([0-9]+)", err),
        "exit": meta.get("exit"),
        "host": meta.get("host"),
    }


def limit_key(limit):
    return 1000 if limit == "nolimit" else int(limit)


def main():
    grid = Path(sys.argv[1]).expanduser()
    rows = [parse_run(p, grid) for p in sorted(grid.glob("*/*/*.meta"))]
    if not rows:
        sys.exit(f"no finished runs in {grid}")

    if len(sys.argv) > 2:
        dest = Path(sys.argv[2])
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    groups = defaultdict(list)
    for row in rows:
        groups[row["model"], row["limit"], row["system"]].append(row)

    print(f"{'model':5} {'limit':8} {'system':7} {'runs':>4} {'ok':>3} "
          f"{'ms/token':>9} {'stdev':>7} {'read MB':>8} {'peak MB':>8} {'vs normal':>9}")
    for key in sorted(groups, key=lambda k: (k[0], limit_key(k[1]), k[2])):
        model, limit, system = key
        runs = groups[key]
        good = [r for r in runs if r["status"] == "ok"]
        times = [r["ms_per_token"] for r in good]
        mean = statistics.mean(times) if times else None
        stdev = statistics.stdev(times) if len(times) > 1 else 0.0
        base = [r["ms_per_token"] for r in groups.get((model, limit, "normal"), []) if r["status"] == "ok"]
        speedup = f"{statistics.mean(base) / mean:.2f}x" if base and mean else "-"
        reads = [int(r["read_mb"]) for r in good if r["read_mb"]]
        peaks = [r["peak_mb"] for r in good if r["peak_mb"]]
        print(f"{model:5} {limit:8} {system:7} {len(runs):4} {len(good):3} "
              f"{mean if mean is None else round(mean):>9} {stdev:7.0f} "
              f"{round(statistics.mean(reads)) if reads else '-':>8} {max(peaks) if peaks else '-':>8} {speedup:>9}")

    problems = [r for r in rows if r["status"] != "ok"]
    hosts = sorted({r["host"] for r in rows})
    print(f"\n{len(rows)} runs, {len(problems)} with problems; machines: {', '.join(map(str, hosts))}")
    for r in problems:
        print(f"  {r['model']}/{r['limit']}/{r['system']}_r{r['run']}: {r['status']} (exit {r['exit']})")


if __name__ == "__main__":
    main()
