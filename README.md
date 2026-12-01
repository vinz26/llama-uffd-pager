# A layer-aware user-space pager for llama.cpp

**Team members:** Vineeta Vishwas Bhujle (vbhujle) and Smruthi Bangalore Thandava Murthy (sbangal6)

CSC 501 Operating Systems, NC State University, Fall 2026

## Overview

[llama.cpp](https://github.com/ggml-org/llama.cpp) can run a language model that is bigger than its memory, but it gets very slow. The Linux kernel keeps evicting the layers that are about to be used again. We built a pager that takes over this job from user space with Linux `userfaultfd`. It keeps a fixed set of layers in memory and streams the rest from disk just before they are needed. llama.cpp's compute code is not changed.

With memory for half of the model, the pager makes llama.cpp **3.19x faster on Llama 3.1 8B** and **3.27x faster on Llama 3.2 3B**. The generated text is identical to unmodified llama.cpp in every run we made.

## Contents

1. [How it works](#how-it-works)
2. [Results](#results)
3. [Our code](#our-code)
4. [Dependencies](#dependencies)
5. [System](#system)
6. [Build](#build)
7. [Run](#run)
8. [Reproducing the results](#reproducing-the-results)
9. [Figures and tables](#figures-and-tables)
10. [Limitations and future work](#limitations-and-future-work)

## How it works

llama.cpp reads every layer of the model in order, once per token. When memory is short, the kernel evicts the pages that were used longest ago. In this loop those are the pages needed next, so unmodified llama.cpp reads every layer from disk on every token.

The pager replaces llama.cpp's `mmap()` of the model file with an empty region of anonymous memory registered with `userfaultfd`. When a compute thread touches a missing page, the kernel pauses the thread. One of three pager threads reads that part of the file and installs it with `UFFDIO_COPY`, which wakes the thread.

```mermaid
flowchart LR
    subgraph llamacpp["llama.cpp process"]
        C["Compute threads"] -- "read weights" --> R[("Model region<br/>(anonymous memory)")]
        R -- "missing page:<br/>userfaultfd event" --> W["Pager worker threads (3)"]
        W -- "UFFDIO_COPY installs pages" --> R
        W -- "MADV_DONTNEED evicts layers" --> R
    end
    W -- "8 MB reads with O_DIRECT" --> F[("GGUF model file<br/>on disk")]
```

**The memory budget.** The pager splits its budget for the weights into three parts.

| Part | What it holds |
|---|---|
| Shared tensors | Tensors outside the layers, such as the token embedding table. They always stay in memory. |
| Pinned layers | As many whole layers as fit, spread evenly through the model. They are loaded once and never evicted. |
| Streaming buffer | Two layers: the one being computed and the next one being loaded. |

Every other layer is streamed. It is read once per token and then evicted with `madvise(MADV_DONTNEED)`.

**Fast reads.** Each read is 8 MB, skips the page cache with `O_DIRECT`, and stops at the edge of a layer. Three worker threads read in parallel.

**Loading ahead with tripwires.** While compute works on one streamed layer, the workers load the next one. The pager leaves out the first page of every layer it loads ahead. Compute faults on that page as soon as it reaches the layer. This "tripwire" fault tells the pager to evict the previous layer and start loading the next one.

**The output cannot change.** Every page is filled from the model file before the paused thread continues, and weights are never written. A bad decision about what to keep can cost time, but it cannot change the output.

## Results

We ran Llama 3.2 3B (a 2.0 GB file) and Llama 3.1 8B (a 4.9 GB file), both in 4-bit form, on virtual machines with 4 CPUs and 8 GB of memory. Each run is limited with a cgroup to the memory llama.cpp needs besides the weights, plus a share of the model file. It generates 64 tokens after the page cache is cleared.

![Time per generated token at each memory limit for five systems on both models](results/charts/e19_time_per_token.png)

| Model and limit | Unmodified | Swap | Full kernel hints | Pager | Pager speedup |
|---|---|---|---|---|---|
| 8B, 25% | 2,300 ms | 16,352 ms | 1,492 ms | 984 ms | 2.34x |
| 8B, 50% | 2,352 ms | 15,270 ms | 1,152 ms | 738 ms | **3.19x** |
| 8B, 75% | 2,096 ms | 6,397 ms | 697 ms | 456 ms | 4.59x |
| 3B, 25% | 1,095 ms | 2,002 ms | 689 ms | 430 ms | 2.54x |
| 3B, 50% | 1,081 ms | 1,960 ms | 513 ms | 331 ms | **3.27x** |
| 3B, 75% | 1,092 ms | 1,421 ms | 329 ms | 214 ms | 5.10x |

Time per generated token, mean of 5 runs (3 for swap), all on one machine in one session. The full kernel hints give the kernel the pager's plan through `mlock` and `madvise`, and they are built into this repo as a baseline.

**Why the pager is faster**

- The kernel evicts each layer before its next use, so unmodified llama.cpp barely gets faster with more memory. The pager turns the extra memory into pinned layers.
- The pager reads 8 MB at a time with three threads, before compute arrives. The kernel reads 128 KB at a time, and only after a thread faults. Compute threads spend 84% of their time waiting on page faults without the pager, and 26 to 34% with it.
- Swap is the slowest option everywhere, because it writes clean weights out to swap before reading them back.

**What each idea added** (3B at the 50% limit, measured earlier on a different machine)

| Version | ms per token | Speedup |
|---|---|---|
| Unmodified llama.cpp | 1,832 | 1.00x |
| First pager: 256 KB reads through the page cache, 1 worker | 2,394 | 0.77x |
| + 8 MB `O_DIRECT` reads | 1,075 | 1.70x |
| + 3 worker threads | 1,112 | 1.65x |
| + loading ahead with tripwires | **697** | **2.63x** |

**Where it doesn't help**

- **The model fits in memory.** There is nothing to stream, and the pager with 4 compute threads is within the noise of unmodified llama.cpp.
- **The disk is slow.** With disk reads capped at 500 MB/s, the 8B speedup fell from 2.60x to 1.42x. Our virtual machines read from disk at 12 to 25 GB/s, much faster than a real SSD.

## Our code

We built on **llama.cpp release [b11744](https://github.com/ggml-org/llama.cpp/tree/b11744)**. It is not included in this repository. The setup script downloads it.

### Files we wrote

| File | What it does |
|---|---|
| [`pager/llama-pager.cpp`](pager/llama-pager.cpp) | The pager, about 1,000 lines of C++. The kernel-hints baseline is in the same file. On systems other than Linux it compiles to stubs that keep the pager off. |
| [`pager/llama-pager.h`](pager/llama-pager.h) | The functions llama.cpp calls. |
| [`pager/apply_pager_patch.py`](pager/apply_pager_patch.py) | The installer. It copies the two files above into llama.cpp and makes the changes listed below. It refuses to touch any llama.cpp version other than b11744. |
| [`setup.sh`](setup.sh) | Sets up a fresh Ubuntu machine from start to finish. |
| [`tests/`](tests/) | A stand-alone `userfaultfd` test, a test of the installer, a separate check of the layer map, and a benchmark of page layouts. |
| [`scripts/`](scripts/) | Scripts that run the first grid, summarize logs and draw the report's charts. |
| [`results/`](results/) | One folder per experiment, with its run script, raw logs, summary script and the exact pager source it used. [`results/README.md`](results/README.md) is the index. |

### Files we changed in llama.cpp

The installer changes three files in llama.cpp b11744, about 20 lines in total.

| File | Change |
|---|---|
| `src/llama-mmap.cpp` | With `LLAMA_PAGER=1`, the model file is opened with `llama_pager_create()` instead of `mmap()`, and llama.cpp skips its own memory hints. With `LLAMA_HINTS` set, the file is mapped as usual and handed to the kernel-hints baseline. |
| `src/llama-context.cpp` | With `LLAMA_HINTS` set, llama.cpp calls our code at the start of each layer. The hints baseline needs this. |
| `src/CMakeLists.txt` | Adds `llama-pager.cpp` to the llama library. |

We did not change llama.cpp's compute code or the Linux kernel. Without `LLAMA_PAGER` or `LLAMA_HINTS`, the patched llama.cpp behaves the same as before.

## Dependencies

The pager needs Linux 5.11 or later. It opens `userfaultfd` with the `UFFD_USER_MODE_ONLY` flag, which a normal user can do without changing any kernel setting.

**Setup script:** [`setup.sh`](setup.sh) installs everything below on a fresh Ubuntu 24.04 machine. The [Build](#build) section shows how to run it.

| Dependency | Version we used | Needed for |
|---|---|---|
| gcc and g++ (`build-essential`) | 13.3.0 | Building llama.cpp and the pager |
| CMake | 3.28.3 | Building llama.cpp |
| Python | 3.12.3 | The installer, tests and summary scripts |
| git, wget | Ubuntu 24.04 packages | Downloading llama.cpp and the models |
| llama.cpp | release b11744 | The program the pager runs in |
| systemd | 255 | Running under a memory limit with `systemd-run` |
| bpftrace | 0.20.2 | Page-fault and page-cache traces |
| perf (`linux-tools`) | 6.8 | CPU profiles |
| fio | Ubuntu 24.04 package | Measuring disk speed |
| matplotlib | Ubuntu 24.04 package | Drawing the charts |
| numpy, PyYAML, tqdm | Ubuntu 24.04 packages | The layer-map check |
| GNU time, tmux | Ubuntu 24.04 packages | Measuring peak memory and running long experiments |

### Models

The models are too large to keep in the repository. The setup script downloads them from Hugging Face.

| Model file | Size in bytes |
|---|---|
| [Llama-3.2-3B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF) | 2,019,377,696 |
| [Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF) | 4,920,739,232 |

Their SHA-256 checksums are in [`results/models_sha256.txt`](results/models_sha256.txt).

### Permissions

You need `sudo` to clear the page cache before each run. The slow-disk tests also need it to cap the disk's read speed, and the kernel-hints baseline needs it to raise the memory-lock limit.

## System

All our results come from virtual machines on NC State's Virtual Computing Lab (VCL). They are KVM virtual machines, not bare metal.

| Component | What we used |
|---|---|
| CPU | 4 virtual CPUs, Intel Xeon (Skylake or Icelake), 1 thread per core |
| Memory | 7.8 GB. Most machines also had a 2 GB swap partition. We added a 4 GB swap file for the 8B swap baseline. |
| OS | Ubuntu 24.04.5 LTS |
| Kernel | Linux 6.8.0 (6.8.0-54, 6.8.0-147 or 6.8.0-149, generic) |
| Disk | Virtual disk with ext4, reading at 12 to 25 GB/s |
| Type | KVM virtual machine |

VCL gives you a fresh machine with each reservation, so our experiments ran on seven machines of this kind. Every speedup we report compares runs made on the same machine in the same session. [`results/README.md`](results/README.md) lists which machine ran each experiment. Full details of three of the machines, including CPU flags and package versions, are in [`results/environment_vcl_152.7.177.151.txt`](results/environment_vcl_152.7.177.151.txt), [`results/environment_vcl_152.7.176.216.txt`](results/environment_vcl_152.7.176.216.txt) and [`results/environment_vcl_152.7.177.150.txt`](results/environment_vcl_152.7.177.150.txt).

## Build

### With the setup script

Use a fresh Ubuntu 24.04 machine. Run the script inside `tmux`, so a dropped connection doesn't stop it.

```bash
git clone https://github.com/vinz26/llama-uffd-pager.git ~/llama-uffd-pager
cd ~/llama-uffd-pager
bash setup.sh
```

It takes about 15 minutes. When it finishes, you will have:

| Path | What it is |
|---|---|
| `~/llama.cpp` | llama.cpp b11744 with the pager installed |
| `~/llama.cpp/build/bin/llama-completion` | The program we used for every run |
| `~/models/` | The 3B model. Run `WITH_8B=1 bash setup.sh` to download the 8B model too. |

Each step checks whether it is already done, so it is safe to run the script again.

### By hand

```bash
git clone --depth 1 --branch b11744 https://github.com/ggml-org/llama.cpp.git ~/llama.cpp
python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp
cd ~/llama.cpp && cmake -B build && cmake --build build -j4 --target llama-completion
```

Build only the `llama-completion` target. Building every target fails at a web UI download step that b11744 can no longer complete.

If you change the pager, run the installer again and rebuild. The installer is safe to run more than once.

## Run

### Example

```bash
cd ~/llama.cpp
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf \
    -no-cnv -c 512 -ngl 0 -t 3 --temp 0 --no-repack -n 64 -p "Hello"
```

The pager prints `[pager] on: ...` when it starts and `[pager] faults served: ...` when it exits. Leave out `LLAMA_PAGER=1` to run unmodified llama.cpp.

Keep the `--no-repack` flag. Without it, llama.cpp copies all the weights into its own memory when it loads the model, and the pager has nothing to do.

To check that the output is unchanged, run the command once with `LLAMA_PAGER=1` and once without it. Save each output to a file and compare the two files with `cmp`.

### Under a memory limit

This runs the 3B model at the 50% limit, the same setup as our main result.

```bash
sync && sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -p MemoryMax=1128M -p MemorySwapMax=0 \
    env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 \
    ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf \
    -no-cnv -c 512 -ngl 0 -t 3 --temp 0 --no-repack -n 64 -p "Hello"
```

| Part of the command | What it does |
|---|---|
| `sync && sudo sh -c 'echo 3 > ...drop_caches'` | Clears the page cache. Otherwise the model file may still be cached from an earlier run, and the limit won't apply to it. |
| `systemd-run ... MemoryMax=1128M -p MemorySwapMax=0` | Runs llama.cpp in a cgroup with a 1,128 MB limit and no swap. |
| `LLAMA_PAGER_BUDGET_MB=962` | The pager's memory budget for the weights. |

The pager doesn't read the cgroup limit, so you set its budget yourself. Use the limit minus the memory llama.cpp needs besides the weights. With these flags, that is about 166 MB for the 3B model and 179 MB for the 8B model. For the 8B model at 50%, use `MemoryMax=2525M` and `LLAMA_PAGER_BUDGET_MB=2346`.

When it starts, the pager prints how it split the budget:

```
[pager] budget 962 MB: other tensors 308.2 MB, buffer 2 x 61.0 MB, pinned 8 of 28 layers (453.1 MB): 1 5 8 12 15 19 22 26
```

### Settings

The pager is configured with environment variables. Only `LLAMA_PAGER` and `LLAMA_PAGER_BUDGET_MB` are needed for normal use. The rest exist for experiments.

| Variable | Default | What it does |
|---|---|---|
| `LLAMA_PAGER=1` | off | Turns the pager on. |
| `LLAMA_PAGER_BUDGET_MB` | none | Memory budget for the weights. Without it, the pager loads pages but never evicts them. |
| `LLAMA_PAGER_BUFFER` | 2 | Number of streamed layers in memory at once. |
| `LLAMA_PAGER_CHUNK_KB` | 8192 | Size of each read. 8 MB was the fastest size we tried. |
| `LLAMA_PAGER_WORKERS` | 3 | Number of worker threads. |
| `LLAMA_PAGER_AHEAD=0` | on | Turns off loading ahead. Layers are then loaded only when compute faults on them. |
| `LLAMA_PAGER_DIRECT=0` | on | Reads through the page cache instead of with `O_DIRECT`. |
| `LLAMA_PAGER_PIN` | `spread` | Where the pinned layers go: spread evenly (`spread`), or grouped at the `front` or `back` of the model. |
| `LLAMA_PAGER_HUGE=1` | off | Merges memory that is never evicted into 2 MB huge pages. It works, but it gave no gain on our machines. |
| `LLAMA_PAGER_MAP=1` | off | Prints the full layer map at start-up. |
| `LLAMA_PAGER_DEDUP=0` | on | Turns off the fix that stops a range from being read twice. It exists only to measure that fix. |

### The kernel-hints baseline

Set `LLAMA_HINTS` instead of `LLAMA_PAGER` to run the baseline we compare against. llama.cpp then keeps its normal `mmap()`, and our code only gives the kernel hints that follow the pager's plan. The `pin` and `stream` modes use the same `LLAMA_PAGER_BUDGET_MB` and `LLAMA_PAGER_BUFFER` settings as the pager.

| `LLAMA_HINTS=` | What it does |
|---|---|
| `random` | Turns off readahead with `MADV_RANDOM`. |
| `sequential` | Gives the `MADV_SEQUENTIAL` hint for the whole file. |
| `pin` | Locks the shared tensors and the pinned layers in memory with `mlock`. The kernel handles the rest. |
| `stream` | Does what `pin` does. At each streamed layer, it also asks the kernel to load the next streamed layer and to drop the ones that are done. |
| `cb` | Gives no hints. It only measures the cost of calling our code at each layer. |

The `pin` and `stream` modes need a memory-lock limit larger than the pinned layers. Run them with `sudo systemd-run --uid=$(id -u) -p LimitMEMLOCK=infinity ...`.

### Tests

| Test | What it checks | How to run it |
|---|---|---|
| Installer | The patch applies cleanly to b11744, running it twice changes nothing, and it refuses other llama.cpp versions. It works on temporary copies. | `PAGER_TEST_LLAMA_DIR=~/llama.cpp python3 -m unittest discover -s tests -p 'test_pager_install.py' -v` |
| Stand-alone `userfaultfd` | Serves a 64 MB file through `userfaultfd`, checks every page, evicts them all, and checks 2,000 random pages again. Prints PASS if all the data is correct. | `gcc -O2 -pthread -o pager_test tests/pager_test.c && ./pager_test 64 256` |
| Layer map | Reads the GGUF file with llama.cpp's own Python reader, separately from the pager. Its output should match what the pager prints with `LLAMA_PAGER_MAP=1`. | `PYTHONPATH=~/llama.cpp/gguf-py python3 tests/check_layer_map.py ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf` |
| Output | Every experiment compares the generated text with unmodified llama.cpp's using `cmp`. Across two models, six prompts and limits from 25% to 100%, every run has matched. | Built into each experiment script |

## Reproducing the results

### Requirements

| Requirement | Why |
|---|---|
| An Ubuntu 24.04 machine set up with `setup.sh` | The scripts expect the repo in `~/llama-uffd-pager`, llama.cpp in `~/llama.cpp` and the models in `~/models`. |
| Passwordless `sudo` | The scripts call `sudo -n` to clear the page cache, start each run in its cgroup and cap the disk speed. If `sudo` asks for a password, they stop at the first run. VCL machines have passwordless `sudo`. |
| The 8B model | Most experiments use both models. Run `WITH_8B=1 bash setup.sh` to download it. |
| 4 GB of free swap, for the final grid only | The swap baseline on 8B needs it. `results/queue_e20_e19.sh` adds a 4 GB swap file and then runs the final grid. |

Times depend on the machine and its disk, so expect different times from ours. The speedups should be similar on a machine like ours.

### A ten-minute check of the main result

This runs unmodified llama.cpp and the pager on the 3B model at the 50% limit, then checks that the outputs match.

```bash
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
FLAGS="-no-cnv -c 512 -ngl 0 --temp 0 --no-repack -n 64 -p Hello"

sync && sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -p MemoryMax=1128M -p MemorySwapMax=0 \
    ./build/bin/llama-completion -m $M -t 4 $FLAGS > plain.txt 2> plain.err

sync && sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -p MemoryMax=1128M -p MemorySwapMax=0 \
    env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 \
    ./build/bin/llama-completion -m $M -t 3 $FLAGS > pager.txt 2> pager.err

cmp plain.txt pager.txt && echo "outputs are identical"
grep " eval time" plain.err pager.err | grep -v prompt
```

The last line prints the time per token of each run. On our machine it was about 1,080 ms for unmodified llama.cpp and 330 ms for the pager.

### Rerunning an experiment

[`results/README.md`](results/README.md) lists every experiment with the part of the report it backs, its run script, where its logs go, its summary script and how long it takes.

1. Start the script in the background from the root of the repository.
   ```bash
   cd ~/llama-uffd-pager
   nohup bash results/e5_slow_disk/e5.sh > ~/e5.log 2>&1 &
   ```
2. Summarize the new runs.
   - Folders with their own `summarize_*.py` script read the `runs/` folder next to it. Copy your runs there first, then run the script.
     ```bash
     cp ~/e19/* results/e19_final_grid/runs/
     python3 results/e19_final_grid/summarize_e19.py
     ```
   - The other folders use the shared summary script. Give it your log.
     ```bash
     python3 scripts/summarize_log.py ~/e5.log
     ```
3. Redraw the charts with `python3 scripts/make_charts.py`. For Figure 6, first copy `~/e2_versions/*.done` into `results/e2_versions/`.

Copying replaces our runs in your copy of the repository, and `git checkout results/` brings them back. The notes at the end of each `summary.txt` describe our own runs.

## Figures and tables

This section shows where each figure and table in our report comes from. All folders are under `results/`. All raw data is in the repository. The only files left out are the models, which the setup script downloads.

Each run script writes one log line per run, with the time per token, the data read from disk and whether the output matched. The summary script turns that log into the numbers in the report. A speedup is always the ratio of two means from the summary.

Run the summary scripts from the root of the repository. They need only Python. The chart script also needs matplotlib.

```bash
python3 results/e19_final_grid/summarize_e19.py
python3 scripts/summarize_log.py results/e5_slow_disk/e5.log
python3 scripts/make_charts.py
```

| Figure or table in the report | Data | Run script | Summary or plotting script |
|---|---|---|---|
| Figures 1 to 4: diagrams of the problem and the design | none | | |
| Tables 1, 2, 3, 5, 7 and 17: descriptive tables | none | | |
| Table 4: the budget split for 3B at 50% | `e19_final_grid/runs/` | `e19.sh` | The pager prints the split at start-up, in each run's `.err` file. |
| Table 6: limits, budgets and pinned layers | `e19_final_grid/runs/` | `e19.sh` | The same start-up line. The limits follow the rule in [Under a memory limit](#under-a-memory-limit). |
| Table 8: correctness checks | `e19_final_grid/`, `e20_dedup/`, `e17_correctness/`, `e10_prompts/`, `e3_correctness/`, `grid/` | `e19.sh`, `e20.sh`, `e17.sh`, `e10.sh`, `e3.sh`, `scripts/run_grid.sh` | `summarize_e19.py`, `summarize_e20.py`, `summarize_e17.py`, `scripts/summarize_log.py` (for `e3.log` and `e10.log`) and `scripts/collect.py` |
| Figure 5: time per token at each memory limit | `e19_final_grid/` | `e19.sh` | `summarize_e19.py` writes `summary.csv`, then `scripts/make_charts.py` draws `charts/e19_time_per_token.png` |
| Tables 9 and 10: speedups, time and bytes read | `e19_final_grid/` | `e19.sh` | `summarize_e19.py` |
| Figure 6: time per token as each idea is added | `e2_versions/` | `e2.sh` | `scripts/make_charts.py` draws `charts/e2_versions.png` |
| Table 11: share of time spent in page faults | `e15_fault_wait/` | `e15.sh` (with bpftrace) | `summarize_e15.py` |
| Table 12: what each kernel hint does | `e14_hints/` | `e14.sh` | `summarize_e14.py` |
| Table 13: distance from the lower bound | `e16_lower_bound/`, `e14_hints/` | `e16.sh` | `summarize_e16.py` |
| Table 14: speedup with disk reads capped | `e5_slow_disk/`, `e6_8b_slow_disk/` | `e5.sh`, `e6.sh` | `scripts/summarize_log.py` on `e5.log` and `e6.log` |
| Table 15: the fix for ranges read twice | `e20_dedup/` | `e20.sh` | `summarize_e20.py` |
| Table 16: memory read speed of page layouts | `p6_page_layout/` | `run.sh`, which runs `tests/page_layout_bench.c` | `bench.log` has the best and median speed of each layout in each of five rounds. The table shows the median of the five medians. |
| Table 18: where each result comes from | none | | |
| Disk read speed, quoted in Table 5 | `fio_vcl2/` | run by hand with fio | `summary.txt` |
| Layer map check, quoted in section 3.2 | `milestone3/`, `layer_map_8b/` | run by hand | `tests/check_layer_map.py` |
| CPU profile of the first pager, quoted in sections 2.6 and 3.4 | `step3/` | `profile/prof.sh` (with perf) | `profile/summary.txt` |
| First measurement, quoted in section 1.1 | `baseline/` | run by hand, with the output saved in the folder | none |
| Page-cache trace, quoted in sections 1.1 and 3.5 | `e13_evict_trace/` | `e13.sh` (with bpftrace) | `plot_e13.py` |
| Read size and worker count, quoted in section 3.4 | `a1_chunk/`, `a3_ahead/` | `a1.sh`, `a3.sh` | `scripts/summarize_log.py` on each folder's log. Each folder's `summary.txt` explains the results. |
| Thread counts, quoted in section 3.1 | `e9_headline/` | `e9.sh` | `scripts/summarize_log.py` on `e9.log` |
| Pin placement, quoted in section 3.8 | `e18_pin_place/` | `e18.sh` | `summarize_e18.py` |
| Noise without a limit, quoted in section 3.9 | `e8_overhead/` | `e8.sh` | `scripts/summarize_log.py` on `e8.log` |

The tables in this README come from the same data. The main result, the kernel-hints comparison and the other memory limits are from `summarize_e19.py`, and what each idea added is from `e2_versions/`.

## Limitations and future work

- The pager runs only on Linux. On other systems it compiles to stubs that keep it off.
- We tested it only with CPU inference, with the two Llama models above and with llama.cpp b11744.
- You have to set the memory budget by hand. The pager can't read it from the cgroup, because llama.cpp hasn't allocated its other memory yet when the pager starts.
- All our results come from virtual machines with a very fast disk. We would like to measure on real hardware with an NVMe SSD, where disk reads cost more.
- On the 8B model, the token embedding table (about 280 MB) always stays in memory, even though each token reads only a few KB of it. Loading it on demand would leave room for more pinned layers.
- Each chunk is copied twice: from disk into a worker's buffer, then into the model region by `UFFDIO_COPY`. Moving pages with `UFFDIO_MOVE`, or using the minor-fault mode of `userfaultfd` on a shared-memory file, could remove the second copy.
