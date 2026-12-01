# Results

This folder holds every experiment behind our report, with its raw data.

## Background

A language model such as Llama is a stack of layers. To generate each word (a "token"), llama.cpp reads every layer of the model once, from the first to the last. Our models are files of 2.0 GB (Llama 3.2 3B) and 4.9 GB (Llama 3.1 8B).

When the model does not fit in the memory llama.cpp is allowed to use, Linux decides which parts stay in memory. It throws out the parts used longest ago, which in this loop are the parts needed next. So llama.cpp reads the whole model from disk again for every token, and becomes very slow. Our pager makes this decision for llama.cpp instead. It keeps a fixed set of layers in memory and loads the others from disk just before they are needed.

Most experiments run llama.cpp under a memory limit and measure the time it takes to generate each token. A limit of 50% means that memory can hold half of the model, plus what llama.cpp needs for everything else. Every run also checks that the generated text is exactly the same as unmodified llama.cpp's.

## What is in each folder

Each folder holds one experiment, laid out the same way:

| File | What it is |
|---|---|
| `README.md` | What the experiment asks, what it ran, what we found and how to rerun it |
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run |
| `runs/` | The raw output of every run (not every folder has one) |
| `summarize.py` | Turns the runs into `summary.txt` (where a folder has no `summarize.py`, `../scripts/summarize_log.py` does this from `run.log`) |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source the experiment ran with |

To rerun an experiment, use `reproduce.sh` in the root of the repository (see the main [README](../README.md#reproducing-the-results)). It saves your results in `~/reproduced/<folder>/`, so you can compare them with ours here.

## Which folder backs which part of the report

| Report | Folder | What it shows | Run time |
|---|---|---|---|
| Figure 5, Tables 4, 6, 9 and 10 | `final_grid/` | How fast llama.cpp generates text with our pager, without it, and with three other approaches (swap and two kinds of hints to Linux), when memory can hold 25%, 50%, 75% or all of the model. This is the main result. | 4.2 h |
| Tables 8 and 15 | `double_read_fix/` | How much faster the pager became after we stopped it from reading the same part of the model file twice. | 1.6 h |
| Figure 6 | `ideas_one_at_a_time/` | How much each of the pager's ideas helps, turned on one at a time: large reads that skip Linux's file cache, more reader threads, and loading the next layer before it is needed. | 0.4 h |
| Table 8 | `correctness_final_code/` | Whether the final pager produces exactly the same text as unmodified llama.cpp on five different prompts. | 1.0 h |
| Table 8 | `correctness_more_prompts/` | Whether the pager produces exactly the same text as unmodified llama.cpp on three new prompts, including a long passage. | 0.6 h |
| Table 8 | `correctness_long_prompts/` | Whether the pager produces exactly the same text as unmodified llama.cpp when it writes longer answers, including to a long prompt. | 0.4 h |
| Table 8 | `first_grid/` | Our first comparison of llama.cpp with and without the pager, and with swap, at every memory limit. Its outputs are the reference text that every other experiment is checked against. | not recorded |
| Table 11 | `page_fault_wait/` | How much of their time llama.cpp's threads spend waiting for parts of the model to arrive from disk, with and without the pager. | 0.3 h |
| Table 12 | `kernel_hints/` | Whether Linux can do as well as the pager if llama.cpp only gives it hints about what to keep and what to load next. | 1.3 h |
| Table 13 | `lower_bound/` | The fastest llama.cpp could possibly run on this machine under a memory limit, and how far the pager is from it. | 0.1 h |
| Table 14 | `slow_disk_3b/`, `slow_disk_8b/` | Whether the pager still helps on a slower disk. Disk reads are capped at speeds like those of real SSDs. | 0.6 h, 1.1 h |
| Table 16 | `huge_pages/` | Whether keeping the model in large 2 MB memory pages, instead of the usual 4 KB pages, makes reading it faster. | 3 min, and 0.8 h for the llama.cpp runs |
| Sections 1.1 and 3.5 | `page_cache_trace/` | A trace of which parts of the model Linux keeps in memory and which it throws out, without the pager. It shows Linux throwing out the part needed next. | 0.1 h |
| Section 3.1 | `thread_counts/` | Whether llama.cpp is faster with 3 or 4 compute threads, with and without the pager. | 1.0 h |
| Section 3.4 | `read_size/` | How large each of the pager's disk reads should be: 4, 8 or 16 MB. | under 1 h |
| Section 3.4 | `worker_count/` | How many reader threads the pager needs to load the next layer in time: 1 to 4. | under 1 h |
| Section 3.8 | `pin_placement/` | Whether the layers the pager keeps in memory for good should be spread through the model or bunched together. | 0.4 h |
| Section 3.9 | `no_limit/` | Whether the pager slows llama.cpp down when the whole model fits in memory. | 0.2 h |
| Section 1.1 | `first_measurement/` | How much slower llama.cpp gets when the model does not fit in memory, measured before we built the pager. Run by hand. | minutes |
| Section 3.2 | `layer_map_3b/`, `layer_map_8b/` | Whether the pager finds each layer in the right place in the model file, checked against llama.cpp's own file reader. Run by hand. | minutes |
| Sections 2.6 and 3.4 | `first_pager_profile/` | A CPU profile showing why our first pager was slow: most of its time went to managing Linux's file cache. Run by hand. | minutes |
| Table 5 | `disk_speed/` | How fast the virtual machine's disk reads. It is much faster than a real SSD. Run by hand. | minutes |

## Systems compared

The experiments compare these ways of running llama.cpp when the model does not fit in memory. Each folder's `README.md` says which ones it uses.

| System | What it is | Compute threads |
|---|---|---|
| Unmodified llama.cpp | llama.cpp as it is. It maps the model file into memory (`mmap()`), and Linux decides which parts stay in memory. This is the baseline that everything is compared against. | 4 |
| Swap | llama.cpp copies the whole model into ordinary memory (`--load-mode none`). Linux moves the parts that do not fit to the swap area on disk, and reads them back when they are needed. | 4 |
| `MADV_SEQUENTIAL` hint | Unmodified llama.cpp, plus one hint telling Linux that the model file is read from start to end. | 4 |
| Full kernel hints | Unmodified llama.cpp, plus our pager's plan given to Linux as hints. It locks the layers the pager would keep (`mlock`), asks for the next layer early (`MADV_WILLNEED`), and drops the layers that are done (`MADV_DONTNEED`). | 3 |
| The pager | llama.cpp with our pager turned on (`LLAMA_PAGER=1`). The pager decides what stays in memory. | 3, or 4 when the model fits |

"Compute threads" is the number of threads that llama.cpp computes with. Our machines have 4 CPUs. The pager and the full hints run best with 3 compute threads, which leaves one CPU for their own work.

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
