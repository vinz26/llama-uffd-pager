# Presentation graphs

11 slide-sized figures: 8 main, 3 backup. Each PNG is 2560 × 1440 (16:9); SVGs are scalable. The PDF contains every figure. No new inference experiments were run.

## Suggested slide order

For the evaluation section: 08 (validation), 01 (performance), 02 (reads), 03 (ablation), 04 (threads), 05 (storage), 06 (professor’s question), 07 (no limit), then your conclusion. Figures 09–11 are backups.

## Reading the figures

- Times are decode ms/token, excluding prompt processing and loading. Lower is better.
- Mean error bars are ±1 sample standard deviation, not confidence intervals. Measurement details and repetition counts are retained in these notes, not on slides.
- Disk reads come from system-wide pgpgin deltas, include the whole run, and may include other activity. The saved read_MB values are MiB, so charts use GiB. Old prose often called these GB.
- Speedups are ratios of means, not means of run ratios. Storage charts also show paired-round speedups as individual points.
- A 50% weight budget means half the GGUF file size; the total cgroup cap adds measured runtime headroom. These are VM experiments, not bare-metal measurements.
- No-limit charts retain all runs. Do not interpret a best-run comparison as a stable overhead estimate.
- No cgroup peak-memory counter was saved in the grid: RSS is shown and labeled as process RSS. Do not equate it with cgroup memory usage.
- Only final E9 runs are used; vm178_partial is excluded. Absolute timings from different experiments should not be merged.
- Historical snapshots were used for these measurements; these graphs do not benchmark the current refactored source.

## Figures and speaker notes

### 01_performance_memory (main)

[PNG](01_performance_memory.png) · [SVG](01_performance_memory.svg)

**Slide heading:** At a 50% weight budget, 8B runs 2.68× faster

**Takeaway:** 8B at 50%: 2.68× faster with the same compute-thread count.

The shared logarithmic time axis shows baseline, swap and pager across budgets. The total cgroup limit also includes runtime memory.

Context: Both models • 4 compute threads • same memory limit for all systems

Source: grid, 108 runs; mean ± 1 sample SD; n=3, or 6 at 100% / no limit for baseline and pager.
64 requested tokens; cold guest cache; swap enabled only for the swap system; no unlimited swap measurement.

Sources: `results/grid/grid.csv`; `scripts/run_grid.sh`

### 02_disk_traffic_e9 (main)

[PNG](02_disk_traffic_e9.png) · [SVG](02_disk_traffic_e9.svg)

**Slide heading:** At a 50% budget, the pager reads 35–40% less

**Takeaway:** Keeping layers resident eliminates a substantial share of rereads.

Disk traffic for the same E9 configurations used in the tuned comparison. Values are whole-run system-wide pgpgin deltas, not isolated steady-state device I/O.

Context: E9 • 50% weight budget • baseline: 4 compute threads; pager: 3

Source: E9 final session only; mean ± 1 SD; n=3 for 3B, n=5 for 8B.
Whole-run reads, including load and prefill; 64 requested tokens. read_MB logs store MiB; plotted as GiB.

Sources: `results/e9_headline/runs/*.done`; `results/e9_headline/e9.sh`

### 03_feature_ablation (main)

[PNG](03_feature_ablation.png) · [SVG](03_feature_ablation.svg)

**Slide heading:** Large reads and prefetching speed up 3B at 50%

**Takeaway:** Direct / larger reads and loading ahead deliver the main gains.

The basic configuration is slower than baseline. Extra workers alone do not improve E2; prefetching lowers mean decode time to about 697 ms/token.

Context: E2 • 3B • 50% weight budget • features enabled cumulatively

Source: E2, one session; mean ± 1 SD; n=3 per configuration. Speedup = baseline mean / configuration mean.
Direct I/O and read size change together. The basic configuration is a feature-disabled reconstruction.

Sources: `results/e2_versions/*.done`; `results/e2_versions/e2.sh`

### 04_compute_threads (main)

[PNG](04_compute_threads.png) · [SVG](04_compute_threads.svg)

**Slide heading:** Thread tuning lifts the 8B speedup to 3.15×

**Takeaway:** 8B: 2.68× with equal threads → 3.15× with each system tuned.

The baseline favors four compute threads; the pager favors three. The tuned comparison does not change the CPU allocation of the VM.

Context: E9 • 50% weight budget • same session • pager has 3 I/O workers

Source: E9 final session; mean ± 1 SD; 3B n=3, 8B n=5 per setting; 4-vCPU VM.
Best tested = unmodified at 4 compute threads / pager at 3; only 3 and 4 were tested here.

Sources: `results/e9_headline/runs/*.done`; `results/e9_headline/e9.sh`

### 05_storage_bandwidth (main)

[PNG](05_storage_bandwidth.png) · [SVG](05_storage_bandwidth.svg)

**Slide heading:** At 500 MB/s, the speedup falls to 1.4–1.6×

**Takeaway:** At 500 MB/s, the speedup is close to the reduction in bytes read.

At 500 MB/s the measured speedup is 1.63× on 3B and 1.42× on 8B. Uncapped reads on this VM were unusually fast. Ratios have no fabricated error bars; round variation is shown explicitly.

Context: 50% weight budget • throughput speedup compared with the ratio of bytes read

Sources: E5 (3B) and E6 (8B); n=3 per system/cap. Lines = ratios of means; faint dots = paired-round speedups.
Bandwidth caps do not reproduce all physical SSD behavior. Read ratio uses whole-run traffic; speedup uses decode time.

Sources: `results/e5_slow_disk/*.done`; `results/e6_8b_slow_disk/*.done`

### 06_huge_pages (main)

[PNG](06_huge_pages.png) · [SVG](06_huge_pages.svg)

**Slide heading:** Huge pages did not improve inference on this VM

**Takeaway:** A microbenchmark improvement did not translate into an inference gain.

The sequential sweep gains about 11% with huge pages. Actual inference is approximately unchanged on 3B and slower on average on 8B. These are guest-VM results, not a claim about all hardware.

Context: Professor’s page-layout question • P6 microbenchmark and P6c application measurements

Left: P6, 2 GiB sweep; median of 5 round medians; dots show each round. Right: P6c, mean ± 1 SD, n=5.
P6c uses 3 compute threads; huge-page promotion covers eligible resident regions, not the streamed layers.

Sources: `results/p6_page_layout/bench.log`; `results/p6_page_layout/p6c/*.done`; `tests/page_layout_bench.c`

### 07_no_limit_variability (main)

[PNG](07_no_limit_variability.png) · [SVG](07_no_limit_variability.svg)

**Slide heading:** When weights fit, overhead is hard to isolate

**Takeaway:** These runs do not support a precise, universal overhead percentage.

All five runs are shown, including slow observations. The original approximately 11% 3B overhead statement compared best runs; the distribution is too variable to present that as a stable overhead.

Context: E8 • no memory limit • 4 compute threads • every measured run is shown

Source: E8; n=5 per system/model; dots = individual runs; black bars and numbers = medians.
Anonymous load uses --load-mode none. No runs discarded; best-run comparisons are not overhead estimates.

Sources: `results/e8_overhead/*.done`; `results/e8_overhead/e8.sh`

### 08_correctness_memory (main)

[PNG](08_correctness_memory.png) · [SVG](08_correctness_memory.svg)

**Slide heading:** All tested outputs matched the reference

**Takeaway:** Evidence covers the tested workloads; it is not a proof for every input.

Grid outputs were re-compared against saved references when generating this figure. E3/E10 success is taken from saved completion records. Process RSS is not total cgroup usage, so this figure does not claim a measured cgroup peak.

Context: Correctness checks across prompts and budgets • memory evidence from the grid

Sources: grid CSV + output files; E3 completion records; E10 log. The 108 grid runs include 42 pager runs.
RSS bars are the maximum across repetitions, not cgroup memory. All grid runs exited successfully; cgroup peak was not recorded.

Sources: `results/grid/grid.csv`; `results/grid/**/*.out`; `results/e3_correctness/*_p*.done`; `results/e10_prompts/e10.log`

### 09_backup_read_size (backup)

[PNG](09_backup_read_size.png) · [SVG](09_backup_read_size.svg)

**Slide heading:** For 3B at 50%, 8 MiB reads had the lowest mean

**Takeaway:** 8 MiB had the lowest mean; 16 MiB used more buffer space without a gain.

Historical tuning result. Three repetitions and overlapping variability do not establish a universal optimum; the selected default reflects these measurements and resource costs.

Context: 3B • 50% weight budget • direct I/O • before loading-ahead optimization

Source: a1_chunk; mean ± 1 SD; n=3 per setting; 4 compute threads; cgroup cap 1105 MiB; weight budget 962 MiB.
Historical configuration: compare within this experiment, not against absolute times from later VM sessions.

Sources: `results/a1_chunk/err_*.txt`; `results/a1_chunk/a1.log`

### 10_backup_worker_count (backup)

[PNG](10_backup_worker_count.png) · [SVG](10_backup_worker_count.svg)

**Slide heading:** For 3B at 50%, extra workers give modest gains

**Takeaway:** Three workers had the lowest mean; differences among 2–4 were small.

Historical tuning result. Three repetitions and overlapping variability do not establish a universal optimum; the selected default reflects these measurements and resource costs.

Context: 3B • 50% weight budget • direct I/O • before loading-ahead optimization

Source: a2_workers; mean ± 1 SD; n=3 per setting; 4 compute threads; cgroup cap 1105 MiB; weight budget 962 MiB.
Historical configuration: compare within this experiment, not against absolute times from later VM sessions.

Sources: `results/a2_workers/err_*.txt`; `results/a2_workers/a2.log`

### 11_backup_disk_reads_grid (backup)

[PNG](11_backup_disk_reads_grid.png) · [SVG](11_backup_disk_reads_grid.svg)

**Slide heading:** More memory means fewer rereads

**Takeaway:** Pinning more layers reduces repeated disk traffic.

Whole-run disk reads, including loading and prefill; binary units (GiB). Error bars are one sample SD.

Context: Both models • 4 compute threads • same memory limit for all systems

Source: grid, 108 runs; mean ± 1 sample SD; n=3, or 6 at 100% / no limit for baseline and pager.
64 requested tokens; cold guest cache; swap enabled only for the swap system; no unlimited swap measurement.

Sources: `results/grid/grid.csv`; `scripts/run_grid.sh`

## Reproduce

Requires Python with matplotlib, numpy, and Pillow (validated with matplotlib 3.10.8).

```bash
MPLCONFIGDIR=/tmp/llama-pager-mpl python3 scripts/make_presentation_charts.py
```

The generator checks expected counts, successful exits, and recorded output matches. It also compares the 108 grid outputs with saved references. plotted_data.csv links every plotted observation to its source; summary_statistics.csv records the aggregate values. PNG/SVG/PDF assets and these notes are included in presentation_graphs.zip.
