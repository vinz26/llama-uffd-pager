# Results

Each folder holds one experiment from our report, laid out the same way:

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run |
| `runs/` | The raw output of every run (not every folder has one) |
| `summarize.py` | Turns the runs into `summary.txt` (where a folder has no `summarize.py`, `../scripts/summarize_log.py` does this from `run.log`) |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source the experiment ran with |

Each folder also has its own `README.md` that explains what the experiment asks, what it ran, what we found and how to rerun it.

To rerun an experiment, use `reproduce.sh` in the root of the repository (see the main [README](../README.md#reproducing-the-results)). It saves your results in `~/reproduced/<folder>/`, so you can compare them with ours here.

## Which folder backs which part of the report

| Report | Folder | What it measures | Run time |
|---|---|---|---|
| Figure 5, Tables 4, 6, 9 and 10 | `final_grid/` | The final grid: six systems, five memory limits, both models, 264 runs | 4.2 h |
| Tables 8 and 15 | `double_read_fix/` | The fix for ranges read twice, old and new behaviour in one build | 1.6 h |
| Figure 6 | `ideas_one_at_a_time/` | The pager's ideas added one at a time | 0.4 h |
| Table 8 | `correctness_final_code/` | The final code on five prompts | 1.0 h |
| Table 8 | `correctness_more_prompts/` | Three more prompts | 0.6 h |
| Table 8 | `correctness_long_prompts/` | Two longer prompts | 0.4 h |
| Table 8 | `first_grid/` | The first grid: three systems at every limit (run by `../scripts/run_grid.sh`) | not recorded |
| Table 11 | `page_fault_wait/` | Time compute threads spend in page faults (bpftrace) | 0.3 h |
| Table 12 | `kernel_hints/` | Each kind of kernel hint | 1.3 h |
| Table 13 | `lower_bound/` | Compute time and disk speed for the lower bound | 0.1 h |
| Table 14 | `slow_disk_3b/`, `slow_disk_8b/` | Disk reads capped with the cgroup io controller | 0.6 h, 1.1 h |
| Table 16 | `huge_pages/` | Memory read speed of page layouts (`run.sh`), and llama.cpp with huge pages (`p6b.sh`, `p6c.sh`) | 3 min, and 0.8 h for the llama.cpp runs |
| Sections 1.1 and 3.5 | `page_cache_trace/` | Page-cache trace of unmodified llama.cpp (bpftrace) | 0.1 h |
| Section 3.1 | `thread_counts/` | Both systems at 3 and 4 compute threads | 1.0 h |
| Section 3.4 | `read_size/` | Read sizes of 4, 8 and 16 MB | under 1 h |
| Section 3.4 | `worker_count/` | 1 to 4 workers with loading ahead | under 1 h |
| Section 3.8 | `pin_placement/` | Pinned layers spread out or bunched together | 0.4 h |
| Section 3.9 | `no_limit/` | No memory limit, with perf profiles | 0.2 h |
| Section 1.1 | `first_measurement/` | The first measurement, with and without a limit (run by hand) | minutes |
| Section 3.2 | `layer_map_3b/`, `layer_map_8b/` | The pager's layer map against llama.cpp's own GGUF reader (run by hand with `../tests/check_layer_map.py`) | minutes |
| Sections 2.6 and 3.4 | `first_pager_profile/` | CPU profile of the first pager with perf (`profile/prof.sh`) | minutes |
| Table 5 | `disk_speed/` | Disk read speed with fio (run by hand) | minutes |

## Systems compared

The experiments compare these ways of running llama.cpp under a memory limit. Each folder's `README.md` says which ones it uses.

| System | How the weights reach memory | Compute threads |
|---|---|---|
| Unmodified llama.cpp | llama.cpp maps the model file with `mmap()`, and the kernel's page cache decides what stays in memory. This is the baseline. | 4 |
| Swap | llama.cpp reads the weights into ordinary memory (`--load-mode none`), and the kernel swaps them out under the limit. | 4 |
| `MADV_SEQUENTIAL` hint | Unmodified llama.cpp plus one hint on the whole file, telling the kernel that it is read in order. | 4 |
| Full kernel hints | Unmodified llama.cpp plus the pager's plan given to the kernel as hints: `mlock` on the pinned layers, `MADV_WILLNEED` on the next streamed layer and `MADV_DONTNEED` on finished ones (`LLAMA_HINTS=stream`). | 3 |
| The pager | Our userfaultfd pager (`LLAMA_PAGER=1`) with a memory budget. | 3, or 4 when the model fits |

A memory limit of 50% means the cgroup allows the memory llama.cpp needs besides the weights, plus half of the model file. Every run is checked against the output of unmodified llama.cpp with no limit.

## Other files

| File | What it is |
|---|---|
| `charts/` | Figures 5 and 6 of the report, drawn by `../scripts/make_charts.py` |
| `environment_vcl_*.txt` | Full details of machines 2, 6 and 7 below |
| `models_sha256.txt` | Checksums of the two model files |

## Machines

Every machine was an NCSU VCL virtual machine (KVM) with 4 virtual CPUs, 7.8 GB of memory and Ubuntu 24.04. Each comparison in the report uses runs from one machine in one session.

| Machine | CPU and kernel | Folders |
|---|---|---|
| 1 | Linux 6.8.0-54 | `first_measurement/` |
| 2 | Intel Xeon (Icelake), Linux 6.8.0-147 | `layer_map_3b/`, `first_pager_profile/`, `read_size/`, `worker_count/`, `disk_speed/` |
| 3 | Linux 6.8.0-54 | `first_grid/` |
| 4 | Intel Xeon (Skylake), Linux 6.8.0-54 | `ideas_one_at_a_time/`, `correctness_long_prompts/`, `slow_disk_3b/`, `slow_disk_8b/`, `no_limit/`, `huge_pages/`, `layer_map_8b/` |
| 5 | Linux 6.8.0-54 | `thread_counts/`, `correctness_more_prompts/` |
| 6 | Intel Xeon (Icelake, with AVX-512), Linux 6.8.0-149 | `page_cache_trace/`, `kernel_hints/`, `page_fault_wait/`, `lower_bound/`, `correctness_final_code/`, `pin_placement/` |
| 7 | Intel Xeon (Icelake, with AVX-512), Linux 6.8.0-149 | `final_grid/`, `double_read_fix/` |

## Old names

Logs and summaries written during the project use our internal names. This table maps them to the folders above. VCL-1 to VCL-7 are machines 1 to 7. Labels such as D-78 point to entries in our design log, which is not part of this repository.

| Old name | Folder | Old name | Folder |
|---|---|---|---|
| E19 | `final_grid/` | E10 | `correctness_more_prompts/` |
| E20 | `double_read_fix/` | E3 | `correctness_long_prompts/` |
| E2 | `ideas_one_at_a_time/` | grid | `first_grid/` |
| E17 | `correctness_final_code/` | E9 | `thread_counts/` |
| E15 | `page_fault_wait/` | A1 | `read_size/` |
| E14 | `kernel_hints/` | A3 | `worker_count/` |
| E16 | `lower_bound/` | E18 | `pin_placement/` |
| E5, E6 | `slow_disk_3b/`, `slow_disk_8b/` | E8 | `no_limit/` |
| P6 | `huge_pages/` | baseline | `first_measurement/` |
| E13 | `page_cache_trace/` | milestone 3 | `layer_map_3b/` |
| step 3 | `first_pager_profile/` | fio_vcl2 | `disk_speed/` |
