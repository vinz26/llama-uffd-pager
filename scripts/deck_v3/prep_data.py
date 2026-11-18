#!/usr/bin/env python3
"""Turn results/presentation/plotted_data.csv into the numbers the 15-minute deck charts.

Every chart in the deck reads from the JSON this writes, so the slides show exactly the
data behind presentation_graphs.pdf (no new runs).

    python3 scripts/deck_v3/prep_data.py
"""
import csv
import json
import statistics as st
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRES = ROOT / "results" / "presentation"
OUT = PRES / "deck_v3"


def load():
    data = OrderedDict()
    with open(PRES / "plotted_data.csv") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["chart"], r["series"]), []).append(float(r["value"]))
    return data


def ms(v):
    """mean, sample SD, median, min, max of a list."""
    return {
        "n": len(v),
        "mean": st.mean(v),
        "sd": st.stdev(v) if len(v) > 1 else 0.0,
        "median": st.median(v),
        "min": min(v),
        "max": max(v),
        "values": v,
    }


def layer_strip(run, layer, first_block, blocks):
    """Times (s) when one layer is in memory, from an E13 bpftrace run, parsed with the
    experiment's own code (results/e13_evict_trace/plot_e13.py). The layer counts as in memory
    while more than half of its pages are in the page cache. Returns `blocks` in-memory spans,
    starting at span `first_block` (skips the warm-up), in a window that ends just after the next
    read starts, so the strip shows the layer being needed again."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("plot_e13", ROOT / "results/e13_evict_trace/plot_e13.py")
    pe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pe)
    bt = ROOT / f"results/e13_evict_trace/runs/{run}.bt"
    layers, others = pe.load_map(pe.MAPS[run[:2]])
    t0, add, dele = pe.parse_bt(bt)
    shift = float(bt.with_suffix(".clock").read_text().split()[1]) - t0
    nb = max(b for _, b in list(add) + list(dele)) + 1
    owner = pe.bucket_owner(layers, others, nb)
    pages = sum(e - s for s, e in layers[layer]) // 4096
    nt = max(t for t, _ in list(add) + list(dele)) + 1
    net = [0] * nt
    for sign, series in ((1, add), (-1, dele)):
        for (t, b), v in series.items():
            if owner[b][0] == layer:
                net[t] += sign * v
    spans, cur, start = [], 0, None
    for t in range(nt):
        cur += net[t]
        inside = cur > pages / 2
        if inside and start is None:
            start = t
        elif not inside and start is not None:
            spans.append([start * pe.BUCKET_S - shift, t * pe.BUCKET_S - shift])
            start = None
    keep = spans[first_block:first_block + blocks + 1]
    w0 = keep[0][0] - 0.25
    w1 = keep[-1][0] + 0.15                      # just after the next read starts
    shown = [[a - w0, min(b, w1) - w0] for a, b in keep]
    gaps = [keep[i + 1][0] - keep[i][1] for i in range(len(keep) - 1)]
    held = [b - a for a, b in keep[:-1]]
    r = lambda x: round(x, 3)
    return {"run": run, "layer": layer, "window_s": r(w1 - w0), "in_memory": [[r(a), r(b)] for a, b in shown],
            "gap_median_s": r(st.median(gaps)), "held_median_s": r(st.median(held)),
            "period_median_s": r(st.median([keep[i + 1][0] - keep[i][0] for i in range(len(keep) - 1)]))}


def main():
    d = load()
    g = lambda chart, series: ms(d[(chart, series)])
    out = {}

    budgets = ["25", "50", "75", "100", "nolimit"]
    # 01: decode time across budgets (grid, -t 4)
    f1 = {}
    for m in ["3b", "8b"]:
        f1[m] = {}
        for s in ["normal", "swap", "pager"]:
            f1[m][s] = [g("01_performance_memory", f"{m}/{b}/{s}")
                        if ("01_performance_memory", f"{m}/{b}/{s}") in d else None for b in budgets]
        f1[m]["speedup50"] = f1[m]["normal"][1]["mean"] / f1[m]["pager"][1]["mean"]
    out["fig01"] = f1

    # 02: E9 reads at 50%
    out["fig02"] = {m: {"normal": g("02_disk_traffic_e9", f"{m}/normal/t4"),
                        "pager": g("02_disk_traffic_e9", f"{m}/pager/t3")} for m in ["3b", "8b"]}

    # 03: E2 ablation
    out["fig03"] = OrderedDict((k, g("03_feature_ablation", k))
                               for k in ["unmodified", "first", "direct_8mb", "workers_3", "ahead"])

    # 04: E9 compute threads
    out["fig04"] = {m: {f"{s}_{t}": g("04_compute_threads", f"{m}/{s}/{t}")
                        for s in ["normal", "pager"] for t in ["t3", "t4"]} for m in ["3b", "8b"]}

    # 05: E5 / E6 disk caps
    caps = {"3b": ["none", "2000", "500"], "8b": ["none", "1000", "500"]}
    f5 = {}
    for m, cl in caps.items():
        rows = []
        for c in cl:
            nt = d[("05_storage_bandwidth", f"{m}/{c}/normal/time")]
            pt = d[("05_storage_bandwidth", f"{m}/{c}/pager/time")]
            nr = d[("05_storage_bandwidth", f"{m}/{c}/normal/reads")]
            pr = d[("05_storage_bandwidth", f"{m}/{c}/pager/reads")]
            paired = [a / b for a, b in zip(nt, pt)]
            rows.append({"cap": c, "speedup": st.mean(nt) / st.mean(pt),
                         "read_ratio": st.mean(nr) / st.mean(pr),
                         "paired_min": min(paired), "paired_max": max(paired), "paired": paired})
        f5[m] = rows
    out["fig05"] = f5

    # 06: huge pages
    out["fig06"] = {
        "sweep": {k: g("06_huge_pages", f"sweep/{k}") for k in ["4k_seq", "2m_thp"]},
        "inference": {m: {k: g("06_huge_pages", f"inference/{m}/{k}") for k in ["pager", "huge"]}
                      for m in ["3b", "8b"]},
    }

    # 07: no-limit runs (E8)
    out["fig07"] = {m: {s: g("07_no_limit_variability", f"{m}/{s}") for s in ["normal", "anon", "pager"]}
                    for m in ["3b", "8b"]}

    # 08: peak process RSS as % of the cgroup cap (max over runs)
    out["fig08"] = {m: [max(d[("08_correctness_memory", f"{m}/{b}/rss")]) for b in ["25", "50", "75", "100"]]
                    for m in ["3b", "8b"]}

    # 09 / 10: read size and worker count (A1 / A2)
    out["fig09"] = OrderedDict((k, g("09_backup_read_size", k)) for k in ["normal", "dio4096", "dio8192", "dio16384"])
    out["fig10"] = OrderedDict((k, g("10_backup_worker_count", k)) for k in ["normal", "w1", "w2", "w3", "w4"])

    # 11: reads across budgets (grid)
    out["fig11"] = {m: {s: [g("11_backup_disk_reads_grid", f"{m}/{b}/{s}")
                            if ("11_backup_disk_reads_grid", f"{m}/{b}/{s}") in d else None for b in budgets]
                        for s in ["normal", "swap", "pager"]} for m in ["3b", "8b"]}

    # E13 (results/e13_evict_trace/summary.txt): weights read in 18 passes, x the weights
    out["e13"] = {"3b": {"default": 17.9, "sequential": 10.2}, "8b": {"default": 17.0, "sequential": 8.8},
                  "untraced_ms": {"3b": {"default": 1072.3, "sequential": 529.7},
                                  "8b": {"default": 2324.3, "sequential": 1096.5}}}

    # Slide 2's gap (how long before reuse Linux evicts a layer): when layer 0 is in memory, from
    # the E13 trace (3B, 50% budget, unmodified). The spans drew a backup slide, removed 2026-11-18.
    out["e13_layer0"] = layer_strip("3b_l50_none_trace", layer=0, first_block=4, blocks=5)

    # E14 (results/e14_hints/runs/*.done): hints baseline vs pager, 50% budget, 3 rounds
    import re
    e14 = {}
    for f in sorted((ROOT / "results" / "e14_hints" / "runs").glob("*.done")):
        line = f.read_text()
        m, s, t, _ = re.match(r"(\w\w)_(\w+)_t(\d)_r(\d)", f.stem).groups()
        e14.setdefault(m, {}).setdefault(f"{s}_t{t}", {"ms": [], "gb": [], "out": []})
        e = e14[m][f"{s}_t{t}"]
        e["ms"].append(float(re.search(r'eval="([0-9.]+)', line).group(1)))
        e["gb"].append(int(re.search(r"read_MB=(\d+)", line).group(1)) / 1024)
        e["out"].append(re.search(r"output=(\w+)", line).group(1))
    for m in e14:
        for k, e in e14[m].items():
            assert set(e["out"]) == {"IDENTICAL"}, (m, k, e["out"])
            e14[m][k] = {"ms": ms(e["ms"]), "gb": ms(e["gb"])}
        base = e14[m]["normal_t4"]["ms"]["mean"]
        for k in e14[m]:
            e14[m][k]["speedup"] = base / e14[m][k]["ms"]["mean"]
        best = min(("sequential_t4", "stream_t3", "stream_t4"), key=lambda k: e14[m][k]["ms"]["mean"])
        e14[m]["best_hint"] = best
        e14[m]["pager_vs_best_hint"] = e14[m][best]["ms"]["mean"] / e14[m]["pager_t3"]["ms"]["mean"]
    out["e14"] = e14

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "data.json").write_text(json.dumps(out, indent=1))
    print("e14:", {m: {k: round(v["speedup"], 2) for k, v in e14[m].items() if isinstance(v, dict)} for m in e14},
          {m: (e14[m]["best_hint"], round(e14[m]["pager_vs_best_hint"], 2)) for m in e14})

    # Print the headline numbers so they can be checked against the PDF.
    print("fig01 speedup at 50%:", {m: round(f1[m]["speedup50"], 2) for m in f1})
    print("fig02 reads:", {m: (round(v["normal"]["mean"], 1), round(v["pager"]["mean"], 1)) for m, v in out["fig02"].items()})
    print("fig03 ms:", {k: round(v["mean"]) for k, v in out["fig03"].items()})
    print("fig04 ms:", {m: {k: round(x["mean"]) for k, x in v.items()} for m, v in out["fig04"].items()})
    print("fig05:", {m: [(r["cap"], round(r["speedup"], 2), round(r["read_ratio"], 2)) for r in v] for m, v in f5.items()})
    print("fig06 sweep median:", {k: v["median"] for k, v in out["fig06"]["sweep"].items()},
          "inference:", {m: {k: round(x["mean"]) for k, x in v.items()} for m, v in out["fig06"]["inference"].items()})
    print("fig07 medians:", {m: {k: round(x["median"]) for k, x in v.items()} for m, v in out["fig07"].items()})
    print("fig08 rss%:", {m: [round(x, 1) for x in v] for m, v in out["fig08"].items()})
    print("fig09:", {k: round(v["mean"]) for k, v in out["fig09"].items()})
    print("fig10:", {k: round(v["mean"]) for k, v in out["fig10"].items()})


if __name__ == "__main__":
    main()
