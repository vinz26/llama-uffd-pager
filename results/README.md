# Results

Each folder holds one experiment: the script that ran it, the raw output of every run, a `summary.txt`, and a copy of the exact pager source it ran with (`llama-pager.h` and `llama-pager.cpp`). The main [README](../README.md#reproducing-the-results) explains how to rerun an experiment.

## Which folder backs which part of the report

The "Logs go to" column is where the run script writes its output on the machine. The "Summary" column is the command that turns those logs into the numbers in the report.

| Report | Folder | What it measures | Run script | Logs go to | Summary | Run time |
|---|---|---|---|---|---|---|
| Figure 5, Tables 4, 6, 9 and 10 | `e19_final_grid/` | The final grid: six systems, five memory limits, both models, 264 runs | `e19.sh` | `~/e19` | `summarize_e19.py` | 4.2 h |
| Tables 8 and 15 | `e20_dedup/` | The fix for ranges read twice, old and new behaviour in one build | `e20.sh` | `~/e20` | `summarize_e20.py` | 1.6 h |
| Figure 6 | `e2_versions/` | The pager's ideas added one at a time | `e2.sh` | `~/e2_versions` | `../scripts/make_charts.py` | 0.4 h |
| Table 8 | `e17_correctness/` | The final code on five prompts | `e17.sh` | `~/e17` | `summarize_e17.py` | 1.0 h |
| Table 8 | `e10_prompts/` | Three more prompts | `e10.sh` | `~/e10_prompts` | `summarize_log.py` | 0.6 h |
| Table 8 | `e3_correctness/` | Two longer prompts | `e3.sh` | `~/e3_correctness` | `summarize_log.py` | 0.4 h |
| Table 8 | `grid/` | The first grid: three systems at every limit | `../scripts/run_grid.sh` | `~/grid` | `../scripts/collect.py` | not recorded |
| Table 11 | `e15_fault_wait/` | Time compute threads spend in page faults (bpftrace) | `e15.sh` | `~/e15` | `summarize_e15.py` | 0.3 h |
| Table 12 | `e14_hints/` | Each kind of kernel hint | `e14.sh` | `~/e14` | `summarize_e14.py` | 1.3 h |
| Table 13 | `e16_lower_bound/` | Compute time and disk speed for the lower bound | `e16.sh` | `~/e16` | `summarize_e16.py` | 0.1 h |
| Table 14 | `e5_slow_disk/` | Disk reads capped, 3B | `e5.sh` | `~/e5_slow_disk` | `summarize_log.py` | 0.6 h |
| Table 14 | `e6_8b_slow_disk/` | Disk reads capped, 8B | `e6.sh` | `~/e6_8b_slow_disk` | `summarize_log.py` | 1.1 h |
| Table 16 | `p6_page_layout/` | Memory read speed of page layouts, and huge pages in llama.cpp | `run.sh`, `p6b.sh`, `p6c.sh` | this folder | `bench.log`, `p6b.log` and `p6c.log` | 0.8 h |
| Sections 1.1 and 3.5 | `e13_evict_trace/` | Page-cache trace of unmodified llama.cpp (bpftrace) | `e13.sh` | `~/e13` | `plot_e13.py` | 0.1 h |
| Section 1.1 | `baseline/` | The first measurement, with and without a memory limit | run by hand | this folder | none | minutes |
| Section 3.1 | `e9_headline/` | Both systems at 3 and 4 compute threads | `e9.sh` | `~/e9` | `summarize_log.py` | 1.0 h |
| Section 3.2 | `milestone3/`, `layer_map_8b/` | The pager's layer map against llama.cpp's own GGUF reader | run by hand | this folder | none | minutes |
| Sections 2.6 and 3.4 | `step3/` | CPU profile of the first pager (perf) | `profile/prof.sh` | this folder | `profile/summary.txt` | minutes |
| Section 3.4 | `a1_chunk/` | Read size | `a1.sh` | `~/a1` | `summarize_log.py` | under 1 h |
| Section 3.4 | `a3_ahead/` | Worker count with loading ahead | `a3.sh` | `~/a3` | `summarize_log.py` | under 1 h |
| Section 3.8 | `e18_pin_place/` | Pinned layers spread or bunched | `e18.sh` | `~/e18` | `summarize_e18.py` | 0.4 h |
| Section 3.9 | `e8_overhead/` | No memory limit, with perf profiles | `e8.sh` | `~/e8_overhead` | `summarize_log.py` | 0.2 h |
| Table 5 | `fio_vcl2/` | Disk read speed (fio) | run by hand | this folder | `summary.txt` | minutes |

`summarize_log.py` is `../scripts/summarize_log.py`. Give it the log of the run, for example `python3 scripts/summarize_log.py ~/e5.log`. The `summarize_eNN.py` scripts read the `runs/` folder next to them.

## Other files

| File | What it is |
|---|---|
| `charts/` | The report's charts, drawn by `../scripts/make_charts.py` |
| `environment_vcl_*.txt` | Full details of machines 2, 6 and 7 below |
| `models_sha256.txt` | Checksums of the two model files |
| `queue_e20_e19.sh` | Adds the 4 GB swap file that the final grid's swap baseline needs, then runs `e20.sh` and `e19.sh` |

## Machines

Every machine was an NCSU VCL virtual machine (KVM) with 4 virtual CPUs, 7.8 GB of memory and Ubuntu 24.04. Each comparison in the report uses runs from one machine in one session.

| Machine | CPU and kernel | Folders |
|---|---|---|
| 1 | Linux 6.8.0-54 | `baseline/` |
| 2 | Intel Xeon (Icelake), Linux 6.8.0-147 | `milestone3/`, `step3/`, `a1_chunk/`, `a3_ahead/`, `fio_vcl2/` |
| 3 | Linux 6.8.0-54 | `grid/` |
| 4 | Intel Xeon (Skylake), Linux 6.8.0-54 | `e2_versions/`, `e3_correctness/`, `e5_slow_disk/`, `e6_8b_slow_disk/`, `e8_overhead/`, `p6_page_layout/`, `layer_map_8b/` |
| 5 | Linux 6.8.0-54 | `e9_headline/`, `e10_prompts/` |
| 6 | Intel Xeon (Icelake, with AVX-512), Linux 6.8.0-149 | `e13_evict_trace/` to `e18_pin_place/` |
| 7 | Intel Xeon (Icelake, with AVX-512), Linux 6.8.0-149 | `e19_final_grid/`, `e20_dedup/` |

Some logs and summaries use our internal labels. VCL-1 to VCL-7 are machines 1 to 7 above. Labels such as D-78 point to entries in our design log, which is not part of this repository.
