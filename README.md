# A layer-aware user-space pager for llama.cpp

**Team members:** Vineeta Vishwas Bhujle (vbhujle) and Smruthi Bangalore Thandava Murthy (sbangal6)

This project was built for CSC 501 (Operating Systems) at NC State University in Fall 2026.

## Overview

This project lets [llama.cpp](https://github.com/ggml-org/llama.cpp) run a language model that is larger than the memory it is allowed to use, and run it about three times faster than llama.cpp does on its own. It does this by taking over, from user space, the job of deciding which parts of the model's weights are in memory. The pager is built on Linux `userfaultfd`. It does not change any of llama.cpp's compute code.

**Highlights**

- With memory for only half of the model's weights, the pager generates text **3.16x faster** than unmodified llama.cpp on Llama 3.1 8B and **3.34x faster** on Llama 3.2 3B.
- The generated text is byte for byte identical to unmodified llama.cpp's in every run we made.
- It is 1.4x to 1.6x faster than llama.cpp given the best Linux memory hints we could build, which follow the same plan.
- The pager is about 1,000 lines of C++ in two files. The change to llama.cpp itself is a few lines, applied by a script.

## Contents

1. [Overview](#overview)
2. [The problem](#the-problem)
3. [How the pager works](#how-the-pager-works)
4. [Results](#results)
5. [Our code](#our-code)
6. [Dependencies](#dependencies)
7. [System](#system)
8. [Build](#build)
9. [Run](#run)
10. [Figures and tables](#figures-and-tables)
11. [Limitations and future work](#limitations-and-future-work)
12. [Repository layout](#repository-layout)

## The problem

By default, llama.cpp maps the model file into memory with `mmap()`. The program can then read the weights as if they were already in memory. The Linux kernel loads each page of the file from disk the first time it is touched, and it keeps the page in its page cache, which is the kernel's in-memory copy of recently used file data.

This works well when the whole model fits in memory. It works badly when it doesn't. To generate each token, llama.cpp reads every layer of the model in the same order, from the first layer to the last. When memory runs out, the kernel frees the pages that were used longest ago. In a loop like this one, those are exactly the pages that are needed next. We traced the kernel's page cache and found that, under a memory limit of half the model, every layer was dropped before it was used again, in exactly the order it had been read. As a result, unmodified llama.cpp reads the entire model from disk again for every token, even though half of it could have stayed in memory.

The pager fixes this by deciding for itself what stays in memory. It knows the order in which layers are used, so it can keep a fixed set of layers in memory for good and stream the others in just before they are needed.

## How the pager works

```mermaid
flowchart LR
    subgraph llamacpp["llama.cpp process"]
        C["Compute threads"] -- "read weights" --> R[("Model region<br/>(anonymous memory)")]
        R -- "missing page:<br/>userfaultfd event" --> W["Pager worker threads (3)"]
        W -- "UFFDIO_COPY installs pages" --> R
        W -- "MADV_DONTNEED drops layers" --> R
    end
    W -- "8 MB reads with O_DIRECT" --> F[("GGUF model file<br/>on disk")]
```

### Taking over the model's memory

When llama.cpp loads a model and the pager is turned on, it calls `llama_pager_create()` instead of `mmap()`. The pager creates an empty region of anonymous memory, the same size as the model file, and registers it with `userfaultfd` in "missing" mode. llama.cpp then points every tensor into this region, exactly as it would with `mmap()`. No weights are read at this point.

From then on, whenever a compute thread reads a page that isn't there yet, the kernel pauses that thread and sends a message to the pager instead of loading the page itself. A pager worker thread reads the data from the model file and installs it with the `UFFDIO_COPY` call, which also wakes the waiting thread. Because the region is ordinary anonymous memory, the pager can drop any part of it with `madvise(MADV_DONTNEED)`, and the next read of that part simply causes a new fault.

### Finding the layers in the file

To make decisions per layer, the pager needs to know where each layer's weights are in the file. At start-up it reads the header of the GGUF model file and groups the tensors by layer, using their names (`blk.N.*`). The file doesn't always store layers in order. In the 3B model, part of layer 20 sits between layers 3 and 9. So the pager stores each layer as a list of pieces, and never treats one layer's range as covering another layer's bytes. Tensors that belong to no layer, such as the token embedding table, are kept separately.

### Splitting the memory budget

The user gives the pager a memory budget for the weights. The pager splits it in three parts.

1. The tensors outside the layers are always kept, because they are used for every token.
2. A streaming buffer holds two layers at a time: the layer being computed and the next one being loaded.
3. The rest of the budget pins as many whole layers as fit. A pinned layer is loaded once and never dropped. The pinned layers are spread evenly through the model, for example layers 1, 5, 8, 12, 15, 19, 22 and 26 of the 3B model's 28 layers at the 50% limit. A pinned layer between two streamed ones gives loading ahead extra time to catch up. In our measurements, spreading was never slower than bunching the pinned layers together, and up to 1.11x faster.

All other layers are streamed. They are read from disk once per token and dropped after use.

### Serving page faults

Three worker threads share the work. For each fault, a worker reads the 8 MB part of the file around the missing page and installs all of it at once. The read is cut at the edges of the layer piece, so that one layer's read never brings in another layer's bytes. Reads use `O_DIRECT`, which copies data from disk straight into the worker's buffer and skips the kernel's page cache. With ordinary reads, managing the page cache took more than half of the workers' time.

The workers keep track of the ranges they are loading. When several compute threads fault on the same range at once, only one read is made, and the others wait for it.

### Loading ahead with tripwires

Serving faults alone leaves the compute threads waiting for every read. So when compute reaches a streamed layer, the workers drop the streamed layer before it and start loading the next streamed layer while compute works on the current one.

The difficulty is knowing when compute reaches a layer that is already fully loaded, because then no faults happen. The pager solves this with a tripwire. When it loads a layer ahead, it leaves out the first page of each piece of that layer. In Llama models, the first tensor of a layer in the file is also the first one compute uses, so compute faults on that page as soon as it reaches the layer. That fault tells the pager to drop the old layer and start loading the next one. Only the single missing page has to be read, so the tripwire costs almost nothing.

### Avoiding wasted work

Two smaller mechanisms keep the pager from doing unnecessary work.

- If compute reaches a part of a layer that is still waiting in the load-ahead queue, the fault reads it at once, and the pager removes it from the queue so that it isn't read a second time. Before this fix, 9 GB per run on the 8B model was read twice with the default 3 workers, and 40 GB with a single worker. Fixing it made the pager 5% faster with the default settings and 14% faster on a slow disk.
- If a layer is dropped while a worker is still loading part of it, the worker drops that part again when it finishes, so memory use never stays above the budget.

### Why the output can't change

A page is always filled from the model file before the paused thread can continue, and the pager only ever drops pages that llama.cpp never writes to. So every weight llama.cpp reads has its correct value. A bad decision about what to keep can only cost time, never change a result. All of our runs confirm this by comparing the generated text with unmodified llama.cpp's, byte for byte.

## Results

### How we measured

All measurements were made on virtual machines with 4 virtual CPUs and 8 GB of memory, running Ubuntu 24.04 with Linux kernel 6.8. The [System](#system) section describes them in full. We used two models in 4-bit quantization (Q4_K_M), which stores each weight in about 4 bits instead of 16: Llama 3.2 3B Instruct (a 2.0 GB file) and Llama 3.1 8B Instruct (a 4.9 GB file).

Each run is limited with a Linux cgroup, through `systemd-run`, to the memory llama.cpp needs besides the weights, plus a given percentage of the model file. Swap is turned off, except for the swap baseline, and the page cache is cleared before every run. At the 50% limit, the 3B model gets 1,128 MB and the 8B model gets 2,525 MB. The pager's budget is the weights' share of that limit. Each run generates 64 tokens from the prompt "Hello" on the CPU with greedy decoding. Time per token comes from llama.cpp's own timing report, and every run's output is compared with unmodified llama.cpp's.

### Main result

Memory limit at 50% of the model, mean of 5 runs each, on one machine and in one session. Unmodified llama.cpp uses 4 compute threads and the pager uses 3, which is each one's fastest setting on 4 CPUs.

| Model | Unmodified llama.cpp | With the pager | Speedup | Read from disk per run |
|---|---|---|---|---|
| Llama 3.1 8B | 2,374 ms per token | 751 ms per token | **3.16x** | 203 GB vs 126 GB |
| Llama 3.2 3B | 1,099 ms per token | 329 ms per token | **3.34x** | 124 GB vs 74 GB |

The original goal of the project was at least a 2x speedup on the 8B model at this limit.

### What each idea contributed

The same 3B, 50% setup, measured side by side in one session, with the pager's features turned on one at a time. This ran on a different machine and before the last fixes, so compare its numbers only with each other.

| Version | ms per token | Speedup |
|---|---|---|
| Unmodified llama.cpp | 1,832 | 1.00x |
| Pager with page-cache reads, 256 KB at a time, 1 worker | 2,394 | 0.77x |
| + `O_DIRECT` reads of 8 MB | 1,075 | 1.70x |
| + 3 worker threads | 1,112 | 1.65x |
| + loading ahead with tripwires | **697** | **2.63x** |

The first version was slower than llama.cpp itself, because one thread did all the reading through the page cache. Bypassing the page cache gave the largest single gain. Three workers alone made no measurable difference, but loading ahead works best with them, because one worker can serve faults while the others load ahead.

### Comparison with other approaches

At the 50% limit, mean of 3 runs on one machine, before the last fixes:

| Approach | 8B ms per token | 8B speedup | 3B ms per token | 3B speedup |
|---|---|---|---|---|
| Unmodified llama.cpp | 2,354 | 1.00x | 1,093 | 1.00x |
| Kernel hint `MADV_SEQUENTIAL` only | 1,171 | 2.01x | 556 | 1.97x |
| Full kernel hints (pin, prefetch, drop) | 1,096 | 2.15x | 525 | 2.08x |
| **The pager** | **760** | **3.10x** | **338** | **3.23x** |

The kernel hints are built into this repo as a baseline. They give the kernel the same plan as the pager: lock the pinned layers in memory, ask for the next streamed layer early, and drop the layers that are done. They help, but they still leave the reading to the kernel's page cache. Moving the weights to swap instead was the slowest option of all: on the 8B model at the 50% limit it was 3.2x slower than unmodified llama.cpp.

### Why it is faster

- **It reads less.** The pager reads the streamed layers once per token. Unmodified llama.cpp reads the whole model once per token.
- **It reads better.** It uses 8 MB `O_DIRECT` reads from three threads, instead of the kernel's 128 KB readahead through the page cache.
- **Compute waits less.** We timed every page fault with bpftrace. With unmodified llama.cpp, the compute threads spend 84% to 85% of the run waiting in page faults. With the pager they spend 26% to 34%, and they take about 1% as many faults.

### Where it doesn't help

- **When the model fits in memory**, there is nothing to stream. The pager is then about as fast as unmodified llama.cpp, or up to about 11% slower on the 3B model.
- **On a slow disk**, the speedup shrinks to the ratio of bytes read. With disk reads capped at 500 MB/s, it falls from 2.29x to 1.63x on 3B and from 2.60x to 1.42x on 8B. The virtual machines' disk is much faster than a real SSD, at 12 to 25 GB/s, so the main results show the pager in a favourable setting.

### Results at other memory limits

These come from an earlier version of the pager, measured on one machine with 4 compute threads for every system and 3 runs each. The machine, the code and the thread counts differ from the main result, so compare these numbers only with each other.

| Model and limit | Unmodified | Swap | Pager | Pager speedup |
|---|---|---|---|---|
| 8B, 25% | 4,515 ms | 24,501 ms | 2,366 ms | 1.91x |
| 8B, 50% | 4,630 ms | 14,980 ms | 1,729 ms | 2.68x |
| 8B, 75% | 4,274 ms | 9,339 ms | 1,439 ms | 2.97x |
| 3B, 25% | 2,567 ms | 4,314 ms | 1,220 ms | 2.10x |
| 3B, 50% | 2,320 ms | 4,434 ms | 935 ms | 2.48x |
| 3B, 75% | 2,349 ms | 3,221 ms | 645 ms | 3.64x |

The raw logs, scripts and summaries of every experiment are in [`results/`](results/), together with the exact pager source each one ran with. [`results/README.md`](results/README.md) lists them all. The [Figures and tables](#figures-and-tables) section shows which script produced each result.

## Our code

We wrote all of the code in this repository. We built it on top of **llama.cpp at release [b11744](https://github.com/ggml-org/llama.cpp/tree/b11744)**, which is not included here. The setup script downloads it.

**Files we wrote**

| File | What it is |
|---|---|
| [`pager/llama-pager.cpp`](pager/llama-pager.cpp) | The pager (about 1,000 lines of C++): the `userfaultfd` region, the GGUF layer map, the budget split, the worker threads, loading ahead with tripwires, and eviction. The same file also contains the kernel-hints baseline. On systems other than Linux it compiles to stubs that leave the pager turned off. |
| [`pager/llama-pager.h`](pager/llama-pager.h) | The functions llama.cpp calls. |
| [`pager/apply_pager_patch.py`](pager/apply_pager_patch.py) | The installer. It copies the two files above into llama.cpp and makes the changes listed below. It checks every change before it makes any, and it refuses to touch a llama.cpp version it doesn't recognize. |
| [`setup.sh`](setup.sh) | Sets up a fresh Ubuntu machine: installs the dependencies, downloads llama.cpp, installs the pager, builds, and downloads the models. |
| [`tests/`](tests/) | A stand-alone `userfaultfd` test, a test of the installer, an independent check of the layer map, and a small benchmark of page layouts. |
| [`scripts/`](scripts/) | Scripts that run the experiment grid, summarize results and draw the charts. `scripts/deck_v3/` builds our presentation slides. |
| `results/*/*.sh`, `results/*/*.py` | The script that ran each experiment, and the script that summarized it, next to its results. |

**Files of llama.cpp we changed**

The installer makes these changes to llama.cpp b11744. Together they are about 20 lines.

| File | Change |
|---|---|
| `src/llama-mmap.cpp` | When `LLAMA_PAGER=1` is set, the model file is opened with `llama_pager_create()` instead of `mmap()`, and llama.cpp's own memory hints are skipped. When `LLAMA_HINTS` is set instead, the file is mapped as usual and then handed to the kernel-hints baseline. |
| `src/llama-context.cpp` | When `LLAMA_HINTS` is set, llama.cpp calls a function of ours at the start of each layer, which the kernel-hints baseline needs. |
| `src/CMakeLists.txt` | Adds `llama-pager.cpp` to the llama library. |

We did not change llama.cpp's compute code, its model loader, or the Linux kernel. Without `LLAMA_PAGER` or `LLAMA_HINTS`, the patched llama.cpp runs exactly as before. The layer-map check in `tests/check_layer_map.py` uses llama.cpp's own Python GGUF reader, `gguf-py`, which comes with the llama.cpp download.

## Dependencies

The pager needs Linux with `userfaultfd`, which every recent kernel has. All our results use Ubuntu 24.04 with kernel 6.8. The pager asks the kernel for a `userfaultfd` that only handles faults from user code (the `UFFD_USER_MODE_ONLY` flag, in Linux 5.11 and later). Ordinary users may open one of these without changing any kernel setting.

The setup script [`setup.sh`](setup.sh) installs everything below on a fresh Ubuntu 24.04 machine. These are the versions we used.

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
| GNU time, tmux | Ubuntu 24.04 packages | Measuring peak memory, and running long experiments |

The models are not in this repository. The setup script downloads them from Hugging Face:

- [Llama-3.2-3B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF) (2,019,377,696 bytes)
- [Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF) (4,920,739,232 bytes)

Their SHA-256 checksums are in [`results/models_sha256.txt`](results/models_sha256.txt).

You also need `sudo` rights on the machine to clear the page cache before each run, to cap the disk's read speed, and to raise the memory-lock limit for the kernel-hints baseline.

## System

Every result comes from virtual machines on NC State's Virtual Computing Lab (VCL). They are KVM virtual machines, not bare metal. Each reservation gives a fresh machine, so the experiments ran on several machines of the same kind. Every speedup we report compares runs made on one machine in one session.

| | All machines |
|---|---|
| CPU | 4 virtual CPUs, Intel Xeon (Skylake or Icelake), 1 thread per core |
| Memory | 7.8 GB, with a 2 GB swap partition on most machines. A 4 GB swap file was added for the swap baseline on the 8B model. |
| OS | Ubuntu 24.04.5 LTS |
| Kernel | Linux 6.8 (6.8.0-54, 6.8.0-147 or 6.8.0-149, generic) |
| Disk | Virtual disk with ext4, reading 12 to 25 GB/s, which is much faster than a real SSD |
| Type | Virtual machine (KVM) |

| Machine | CPU and kernel | Results that ran on it |
|---|---|---|
| 1 | kernel 6.8.0-54 (CPU model not recorded), no swap | The first baseline and the first working pager: `results/baseline/`, `results/milestone2/` |
| 2 | Intel Xeon (Icelake), kernel 6.8.0-147 | The design studies: `results/milestone3/`, `results/step3/`, `results/step5a/`, `results/a1_chunk/` to `results/a3_ahead/`, `results/fio_vcl2/` |
| 3 | kernel 6.8.0-54 (CPU model not recorded) | The first grid at all memory limits: `results/grid/`, `results/e1_8b/`, `results/pilot/` |
| 4 | Intel Xeon (Skylake), kernel 6.8.0-54 | `results/e2_versions/` to `results/e8_overhead/`, `results/p6_page_layout/`, `results/layer_map_8b/` |
| 5 | kernel 6.8.0-54 (CPU model not recorded) | `results/e9_headline/` to `results/e11_threads/` |
| 6 | Intel Xeon (Icelake, with AVX-512), kernel 6.8.0-149 | `results/e12_split_check/` to `results/e18_pin_place/` |
| 7 | Intel Xeon (Icelake, with AVX-512), kernel 6.8.0-149 | `results/e20_dedup/` and `results/e19_final_grid/` |

The full details of three of these machines, including the CPU flags, memory settings and package versions, are in [`results/environment_vcl_152.7.177.151.txt`](results/environment_vcl_152.7.177.151.txt) (machine 2), [`results/environment_vcl_152.7.176.216.txt`](results/environment_vcl_152.7.176.216.txt) (machine 6) and [`results/environment_vcl_152.7.177.150.txt`](results/environment_vcl_152.7.177.150.txt) (machine 7).

## Build

### With the setup script

On a fresh Ubuntu 24.04 machine, clone this repository into your home folder and run the setup script from its root. Run it inside `tmux`, so that a dropped connection doesn't stop it.

```bash
git clone https://github.com/vinz26/llama-uffd-pager.git ~/llama-uffd-pager
cd ~/llama-uffd-pager
bash setup.sh
```

The script installs the dependencies, clones llama.cpp at b11744 into `~/llama.cpp`, installs the pager, builds the `llama-completion` program and downloads the 3B model into `~/models/`. To download the 8B model as well, run `WITH_8B=1 bash setup.sh`. Each step checks whether it is already done, so the script is safe to run again. It takes about 15 minutes.

### By hand

```bash
git clone --depth 1 --branch b11744 https://github.com/ggml-org/llama.cpp.git ~/llama.cpp
python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp
cd ~/llama.cpp && cmake -B build && cmake --build build -j4 --target llama-completion
```

The installer copies `llama-pager.h` and `llama-pager.cpp` into llama.cpp's `src/` folder and makes the changes listed in [Our code](#our-code). Build only the `llama-completion` target, because building every target fails in a web-UI download step that b11744 can no longer complete.

After you change the pager, run the installer again and rebuild. The installer can be run any number of times.

## Run

### A first run

```bash
cd ~/llama.cpp
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf \
    -no-cnv -c 512 -ngl 0 -t 3 --temp 0 --no-repack -n 64 -p "Hello"
```

The pager prints `[pager] on: ...` at start-up and a summary line, `[pager] faults served: ...`, at exit. Without `LLAMA_PAGER=1`, llama.cpp runs exactly as before. The `--no-repack` flag is required, because with repacking llama.cpp copies all the weights into its own memory at load time and the pager has nothing to do.

To check that the output is unchanged, run the same command once without `LLAMA_PAGER=1` and once with it, save each output to a file, and compare the two files with `cmp`.

### Running under a memory limit

This reproduces the 3B, 50% setup from the results:

```bash
sync && sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -p MemoryMax=1128M -p MemorySwapMax=0 \
    env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 \
    ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf \
    -no-cnv -c 512 -ngl 0 -t 3 --temp 0 --no-repack -n 64 -p "Hello"
```

The first line clears the page cache. Without it, the model file can stay cached from an earlier run and be charged to a different cgroup, so the limit would not take effect. The pager doesn't read the limit by itself, so the budget has to be set separately. Set it to the memory limit minus what llama.cpp needs besides the weights, which is about 166 MB for the 3B model and 179 MB for the 8B model with these flags. For the 8B model at 50%, use `MemoryMax=2525M` and `LLAMA_PAGER_BUDGET_MB=2346`.

With a budget, the pager prints how it split it at start-up, for example:

```
[pager] budget 962 MB: other tensors 308.2 MB, buffer 2 x 61.0 MB, pinned 8 of 28 layers (453.1 MB): 1 5 8 12 15 19 22 26
```

### Configuration

The pager is configured with environment variables.

| Variable | Default | What it does |
|---|---|---|
| `LLAMA_PAGER=1` | off | Turns the pager on. |
| `LLAMA_PAGER_BUDGET_MB` | no budget | Sets how much memory the weights may use. With a budget, the pager pins, streams and drops layers. Without one, it only loads pages and never drops them. |
| `LLAMA_PAGER_BUFFER` | 2 | Sets how many streamed layers are in memory at once. |
| `LLAMA_PAGER_CHUNK_KB` | 8192 | Sets the size of each read from the file. 8 MB was the fastest size we measured. |
| `LLAMA_PAGER_WORKERS` | 3 | Sets the number of worker threads. |
| `LLAMA_PAGER_AHEAD=0` | on | Turns off loading ahead, so that layers are only loaded when compute faults on them. |
| `LLAMA_PAGER_DIRECT=0` | on | Reads through the page cache instead of with `O_DIRECT`. |
| `LLAMA_PAGER_PIN` | `spread` | Places the pinned layers evenly (`spread`), or bunches them at the `front` or `back` of the model. |
| `LLAMA_PAGER_HUGE=1` | off | Merges memory that is never dropped into 2 MB huge pages with `MADV_COLLAPSE`. It works, but it gave no gain on our machines. |
| `LLAMA_PAGER_MAP=1` | off | Prints the full layer map at start-up. |
| `LLAMA_PAGER_DEDUP=0` | on | Restores the old behaviour in which a range already read by a fault is read again from the queue. It exists only to measure that fix. |

### The kernel-hints baseline

The same source file also contains the baseline the pager is compared against. With `LLAMA_HINTS` set, and `LLAMA_PAGER` not set, llama.cpp keeps its normal `mmap()` of the file, and our code only gives the kernel hints that follow the pager's plan. The `pin` and `stream` modes use the same `LLAMA_PAGER_BUDGET_MB` and `LLAMA_PAGER_BUFFER` settings as the pager. They also need a memory-lock limit above the size of the pinned layers, which you can set with `sudo systemd-run --uid=$(id -u) -p LimitMEMLOCK=infinity ...`.

| `LLAMA_HINTS=` | What it does |
|---|---|
| `random` | Calls `madvise(MADV_RANDOM)` on the whole file, which turns readahead off. |
| `sequential` | Calls `madvise(MADV_SEQUENTIAL)` on the whole file. |
| `pin` | Locks the tensors outside the layers and the pinned layers in memory with `mlock`, and leaves the rest to the kernel. |
| `stream` | Does what `pin` does. In addition, at the start of each streamed layer it asks the kernel to load the next streamed layer (`MADV_WILLNEED`) and to drop the streamed layers that are no longer needed (`MADV_DONTNEED` and `POSIX_FADV_DONTNEED`). |
| `cb` | Gives no hints and only installs the layer callback, to measure what the callback costs. |

### Tests

- **Installer test.** This checks that the patch applies cleanly to llama.cpp's b11744 sources, that running it twice changes nothing, and that it refuses other llama.cpp sources without changing any file. It works on temporary copies and needs a llama.cpp checkout that contains the tag.
  ```bash
  PAGER_TEST_LLAMA_DIR=~/llama.cpp python3 -m unittest discover -s tests -p 'test_pager_install.py' -v
  ```
- **Stand-alone userfaultfd test.** This serves a 64 MB file through `userfaultfd` in 256 KB chunks and checks the first and last 8 bytes of every page. It then drops all the pages, checks 2,000 random pages again, and prints PASS if all the data is correct.
  ```bash
  gcc -O2 -pthread -o pager_test tests/pager_test.c && ./pager_test 64 256
  ```
- **Layer map check.** `tests/check_layer_map.py` reads the GGUF file with llama.cpp's own Python reader, independently of the pager. Its output should match the map the pager prints with `LLAMA_PAGER_MAP=1`.
- **Output check.** Every experiment compares the generated text with unmodified llama.cpp's using `cmp`. Across two models, six prompts and memory limits from 25% to 100%, every run has matched.

### Running the experiments

Each experiment has its own folder in `results/`, with the script that ran it. The scripts expect this repository in `~/llama-uffd-pager`, llama.cpp in `~/llama.cpp` and the models in `~/models`, as the setup script leaves them. The newer scripts check that the installed pager matches the one in this repository before they start. Each run takes from a few minutes to several hours, so start them in the background, for example:

```bash
cd ~/llama-uffd-pager
nohup bash results/e20_dedup/e20.sh > ~/e20.log 2>&1 &
```

The grid of all systems and memory limits runs with `nohup bash scripts/run_grid.sh > ~/grid.log 2>&1 &`. It can be stopped and restarted, and it skips the runs that have finished.

## Figures and tables

This table lists the figures and tables in our project report, the folder their data comes from, and the scripts that produce them. All folders are under `results/`. The run script of each experiment writes one log line per run, with the time per token, the data read from disk and whether the output matched. The summary script then turns the logs into the numbers in the report. A speedup is always the ratio of two means from the summary.

Run the summary scripts from the root of the repository, for example `python3 scripts/summarize_log.py results/e5_slow_disk/e5.log` or `python3 results/e14_hints/summarize_e14.py`. They need only Python. The chart script also needs matplotlib.

| Figure or table in the report | Data | Run script | Summary or plotting script |
|---|---|---|---|
| Figure: how the pager serves a missing page (section 3) | none, it is a diagram | | |
| Table: memory budget and pinned layers at each limit (section 5) | `grid/` | `scripts/run_grid.sh` | The limits follow the rule in [Running under a memory limit](#running-under-a-memory-limit). The pager prints the number of pinned layers at start-up, in each run's `.err` file. |
| Table: correctness checks (6.1) | `grid/`, `e3_correctness/`, `e10_prompts/`, `e17_correctness/`, `e20_dedup/` | `scripts/run_grid.sh`, `e3.sh`, `e10.sh`, `e17.sh`, `e20.sh` | `scripts/collect.py`, `scripts/summarize_log.py` (for `e3.log` and `e10.log`), `summarize_e17.py`, `summarize_e20.py` |
| Figure: time per token at each memory limit (6.2) | `grid/` | `scripts/run_grid.sh` | `scripts/collect.py` makes `grid/grid.csv`, then `scripts/make_charts.py` draws `charts/time_per_token.png` |
| Table: speedup at each memory limit (6.2) | `grid/`, `e11_threads/`, `e20_dedup/` | `scripts/run_grid.sh`, `e11.sh`, `e20.sh` | `scripts/collect.py` for the first two columns. `scripts/summarize_log.py` on `e11.log` for 25% and 75%, and `summarize_e20.py` for 50%, in the last column. |
| Figure: time per token as each idea is added (6.3) | `e2_versions/` | `e2.sh` | `scripts/make_charts.py` draws `charts/e2_versions.png` |
| Figure: data read from disk at each memory limit (6.4) | `grid/` | `scripts/run_grid.sh` | `scripts/make_charts.py` draws `charts/disk_reads.png` |
| Table: share of time spent in page faults (6.4) | `e15_fault_wait/` | `e15.sh` (with bpftrace) | `summarize_e15.py` |
| Table: kernel hints and the pager (6.5) | `e14_hints/` | `e14.sh` | `summarize_e14.py` |
| Table: distance from the lower bound (6.6) | `e16_lower_bound/`, `e14_hints/` | `e16.sh` | `summarize_e16.py` |
| Table: speedup with disk reads capped (6.7) | `e5_slow_disk/`, `e6_8b_slow_disk/` | `e5.sh`, `e6.sh` | `scripts/summarize_log.py` on `e5.log` and `e6.log` |
| Table: compute thread counts (6.7) | `e9_headline/` | `e9.sh` | `scripts/summarize_log.py` on `e9.log` |
| Table: the fix for ranges read twice (6.7) | `e20_dedup/` | `e20.sh` | `summarize_e20.py` |
| Table: time per token with no memory limit (6.8) | `e8_overhead/` | `e8.sh` | `scripts/summarize_log.py` on `e8.log` (best and median columns) |
| Table: memory read speed of page layouts (6.9) | `p6_page_layout/` | `run.sh`, which runs `tests/page_layout_bench.c` | `bench.log` prints the best and median speed of each layout in each of five rounds. The table shows the median of the five medians. |
| Page-cache trace quoted in section 2 and 6.4 | `e13_evict_trace/` | `e13.sh` (with bpftrace) | `plot_e13.py` |
| Placement of pinned layers quoted in 6.7 | `e18_pin_place/` | `e18.sh` | `summarize_e18.py` |
| Read size, worker count and loading ahead, quoted in 6.3 | `a1_chunk/`, `a2_workers/`, `a3_ahead/` | `a1.sh`, `a2.sh`, `a3.sh` | `scripts/summarize_log.py` on each folder's log. Each folder's `summary.txt` explains the results. |
| Final grid of all systems and limits | `e19_final_grid/` | `e19.sh` | `summarize_e19.py` |

The tables in this README come from the same places. The main result is from `summarize_e20.py`, what each idea contributed is from `e2_versions/`, the comparison with other approaches is from `summarize_e14.py`, and the results at other memory limits are from `scripts/collect.py`.

## Limitations and future work

- The pager runs only on Linux. On other systems it compiles to stubs that leave it turned off.
- It was tested only with CPU inference, with the two Llama models above, and with llama.cpp b11744.
- The memory budget must be given by hand. The pager can't read it from the cgroup, because when the region is created llama.cpp hasn't allocated its other memory yet.
- All results come from virtual machines with a very fast disk. A run on real hardware with an NVMe SSD would show how much of the gain remains when disk reads are expensive.
- On the 8B model, the token embedding table (about 280 MB) is always kept in memory, although each token reads only a few kilobytes of it. Loading it on demand would free that memory for more pinned layers.
- Each chunk is copied twice: once from disk into a worker's buffer, and once more into the model region by `UFFDIO_COPY`. Moving the pages with `UFFDIO_MOVE`, or using `userfaultfd`'s minor-fault mode on a shared-memory file, could remove the second copy.

## Repository layout

| Path | Contents |
|---|---|
| [`pager/llama-pager.cpp`](pager/llama-pager.cpp) | The pager and the kernel-hints baseline. |
| [`pager/llama-pager.h`](pager/llama-pager.h) | The functions llama.cpp calls. |
| [`pager/apply_pager_patch.py`](pager/apply_pager_patch.py) | The installer, which copies the pager into llama.cpp and patches it. |
| [`setup.sh`](setup.sh) | Sets up a fresh Ubuntu machine. |
| [`tests/`](tests/) | The tests described above, plus a small huge-page benchmark. |
| [`scripts/`](scripts/) | Scripts that run the experiment grid, summarize results and draw the charts. |
| [`results/`](results/) | Logs, scripts and summaries of every experiment, with the exact pager source each one used. |
