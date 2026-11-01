# Handoff: where the project is and how to carry on

Last updated 2026-11-01. Read this first; it points to everything else.

## 1. Where things stand

**The pager is built.** All five components from the proposal work on the 3B model:

| Component | State | Where |
|---|---|---|
| 1. Model region served by userfaultfd | done | `llama_pager_create`, `handle_fault`, `serve` |
| 2. GGUF layer map (a layer can be in several pieces) | done | `build_layer_map` |
| 3. Budget split: non-layer tensors + evenly spread pinned layers + 2-layer streaming buffer | done | `plan_budget` |
| 4. Tripwire pages to see where compute is | done | `tripwire`, `layer_started` |
| 5. Loading and eviction: MADV_DONTNEED, worker threads, O_DIRECT, UFFDIO_COPY, loading ahead | done | `evict`, `handler`, `queue_layer` |

**Latest result** (3B Q4_K_M, 1105 MB cgroup limit = 143 MB non-weight + 50% of the 1925 MB of weights, swap off, mean of 3 runs, generated text identical every time):

| | ms per token | vs unmodified |
|---|---|---|
| Unmodified llama.cpp | 1120 | 1.00x |
| Pager, first version (page cache, 256 KB reads, 1 thread) | 1583 | 0.7x |
| + O_DIRECT, 8 MB reads | 733 | 1.5x |
| + 3 worker threads | 715 | 1.5x |
| **+ loading ahead with tripwires** | **423** | **2.65x** |

The pager reads 40% less from disk than the kernel (76 GB vs 127 GB per run): the kernel re-reads the whole model every token, the pager only the streamed layers. Every experiment is listed in `results/README.md`.

**What's left** is mostly evaluation (section 7): the 8B model, two missing baselines, and the full grid of runs (the proposal's ≥2x goal is for 8B at the 50% limit; only 3B is measured so far).

## 2. Start on a fresh VCL machine (about 15 minutes)

1. Reserve the **Ubuntu 24.04** image (kernel 6.8, which all our results use; the 22.04 image has kernel 5.15 and wasn't tested). Click **Connect!** and log in with SSH.
2. Get the repo onto the machine: `git clone git@github.com:vinz26/llama-uffd-pager.git` (needs an SSH key that GitHub knows; or clone on your laptop and copy it over with `git bundle` + `scp`).
3. Inside `tmux` (a dropped connection then doesn't kill the build): `cd llama-uffd-pager && bash setup.sh`. It installs tools, clones llama.cpp at **b11744**, copies `pager/llama-pager.h` into it, patches `src/llama-mmap.cpp`, builds, and downloads the 3B model.
4. Check it works:
```
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
ARGS="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
./build/bin/llama-completion $ARGS > ~/out_normal.txt 2>/dev/null
LLAMA_PAGER=1 ./build/bin/llama-completion $ARGS > ~/out_pager.txt 2> ~/err_pager.txt
cmp ~/out_normal.txt ~/out_pager.txt && echo IDENTICAL
grep "^\[pager\]" ~/err_pager.txt
```
   Expect `IDENTICAL` and `[pager] on: region 1925 MB, chunk 8192 KB, O_DIRECT reads, 3 workers`.
5. Check it under a memory limit (the setup of all our experiments):
```
sync; sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0 \
  env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 ./build/bin/llama-completion $ARGS > ~/out_lim.txt 2> ~/err_lim.txt
cmp ~/out_normal.txt ~/out_lim.txt && echo IDENTICAL
grep -E " eval time|^\[pager\]" ~/err_lim.txt
```
   Expect `IDENTICAL`, `loading ahead: on, with tripwires`, and about 420 ms per token on a machine like ours.
6. Optional, for profiling: `sudo apt-get install linux-tools-common linux-tools-$(uname -r)` and `sudo sysctl -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0`.

To change the pager: edit `pager/llama-pager.h` in the repo, `cp` it to `~/llama.cpp/src/`, then `cmake --build build -j4 --target llama-completion` in `~/llama.cpp`. The patch to `llama-mmap.cpp` never needs redoing.

## 3. How the pager works

All the code is in `pager/llama-pager.h` (one header, about 600 lines). The patch makes llama.cpp call `llama_pager_create(fd, size)` instead of `mmap()` when `LLAMA_PAGER=1`. Settings are environment variables, listed in `README.md`.

**At load** (`llama_pager_create`): open the file a second time with O_DIRECT; make an empty anonymous region the size of the file; register it with userfaultfd (missing mode); read the GGUF header and group tensors into layers (`build_layer_map`); with `LLAMA_PAGER_BUDGET_MB`, split the budget (`plan_budget`); start the worker threads. llama.cpp then points every tensor into the region, without reading anything.

**Workers** (`handler`, 3 by default, all on the same userfaultfd), in priority order:
1. a page fault → `handle_fault`: find which layer piece the page is in (`find_span`); if it's a streamed layer other than the current one, compute has just reached it → `layer_started`: drop every other streamed layer (`evict`, MADV_DONTNEED) and queue the next streamed layer to load ahead (`queue_layer`); then read the 8 MB chunk around the page (cut at the piece's edges) with O_DIRECT and install it with UFFDIO_COPY, which wakes the waiting compute thread (`serve`).
2. otherwise a queued range to load ahead (`take_job` → `serve`).
3. otherwise sleep in `poll` on the userfaultfd and an eventfd that's written when ranges are queued.

**Tripwires:** loading ahead leaves out each piece's first whole page. When compute reaches that layer it faults on that page; that fault is the signal that starts the next layer loading. Only that one page is then served.

**Why the output can't change:** a missing page is always filled from the file before the faulting thread continues, and evicting drops pages llama.cpp never wrote to. Evicting the wrong thing only costs time.

The full call flow, thread by thread and with line numbers, is in `flow.md`.

## 4. Key decisions (details and alternatives in `decisions.md`)

| Decision | Why | Ref |
|---|---|---|
| userfaultfd missing mode on an empty anonymous region, filled with UFFDIO_COPY | lets us choose what is in memory, without changing llama.cpp's compute code | D-01, D-22 |
| Hook the one `mmap` in `llama-mmap.cpp` with a script of exact text replacements; llama.cpp pinned to b11744 | smallest change to llama.cpp; the patch only applies to that version | D-06, D-17, D-19 |
| `--no-repack` is required | with repacking llama.cpp copies all weights at load and the pager does nothing | D-21 |
| A layer is a list of pieces in the file | layers aren't stored in order; layer 20 of the 3B model is split around layers 3-9 | D-37 |
| Non-layer tensors always kept; pinned layers spread evenly; buffer = 2 x the largest layer | token_embd is read in full every token (it's also the output layer in 3B); a simulation found spreading never worse than bunching | D-41, D-42 |
| Eviction rounds each piece inward to whole pages | every layer boundary falls in the middle of a page shared with a neighbour | D-38, D-45 |
| O_DIRECT reads, 8 MB | the page cache was over half the pager's time; 8 MB was fastest (A1) | D-52, D-59 |
| 3 worker threads, one lock for the bookkeeping | best in A2/A3; reads and copies run outside the lock | D-55, D-56, D-60 |
| Loading ahead with tripwire pages | workers idled while compute waited; tripwires show when compute reaches a layer loaded in full | D-61, D-62 |
| Budget is a setting, not read from the cgroup | when the region is made, llama.cpp hasn't allocated its other memory yet | D-40 |

## 5. Running an experiment the way we did

- **Limit and budget:** limit = non-weight memory + X% of the weights; `LLAMA_PAGER_BUDGET_MB` = X% of the weights. For 3B: non-weight ≈ 143 MB (peak memory with the pager and no budget, minus 1918 MB of weights), so 50% = budget 962, limit 1105 MB.
- **Before every limited run:** `sync; echo 3 > /proc/sys/vm/drop_caches` (sudo). Otherwise the model stays cached and charged to another cgroup, and the limit doesn't bite.
- **Measure:** time per token from llama.cpp's ` eval time` line; disk reads from `pgpgin` in `/proc/vmstat` before and after; peak memory with `/usr/bin/time -v`; output compared with `cmp` against the unlimited unmodified run.
- **Run detached:** start scripts with `nohup ./script.sh > log 2>&1 &` so a dropped SSH connection can't kill them, and alternate the settings within each round. A complete working example: `results/a3_ahead/a3.sh`.
- **Save:** one folder per experiment in `results/` with all `out_*` and `err_*` files, the script, the log, a copy of the `llama-pager.h` used, and a `summary.txt`; add a row to `results/README.md`. Copy logs off VCL as soon as a run ends.
- Commit after each step; the commit messages in `git log` show the style we use.

## 6. Pitfalls we hit

- **VCL "Connection refused"** usually means your IP changed (e.g. you joined the VPN): click **Connect!** on the reservation again. A reservation is a fresh machine each time; re-run `setup.sh`.
- `--no-mmap` doesn't exist at b11744; for weights in ordinary memory use `--load-mode none`.
- With `MemorySwapMax=0`, the pager's memory can't be swapped or reclaimed, so going over the limit kills the process. The worker read buffers (8 MB each) count against the limit but not the budget.
- `pgrep -f llama-completion` inside an SSH command matches the SSH command itself; use `pgrep -x llama-completio` (process names are cut to 15 characters).
- Don't rebuild while an experiment runs: the running script would pick up the new binary.
- In perf 6.8, sort per thread with `--sort pid,...` (`tid` isn't a key, and `--tid` filters wrongly without it).
- The VCL disk reads at 12-25 GB/s (probably host memory, `results/fio_vcl2`), much faster than an SSD. State this in the report.
- A 16-token output isn't a byte prefix of the 64-token one: llama-completion adds `\n\n` at the end. Compare runs with the same `-n`.

## 7. Open problems and next tasks

In rough order; the open decisions (O-...) are at the end of `decisions.md`.

1. **8B model.** Download Llama 3.1 8B Instruct Q4_K_M (about 4.9 GB), check its map with `tests/check_layer_map.py`, measure its non-weight memory. 8B has a separate `output.weight`, so its `token_embd` (about 280 MB) is only read a few rows per token: load it on demand instead of keeping it in memory (D-41 assumed the 3B layout).
2. **Baselines** from the proposal, not built yet: (a) llama.cpp with madvise/fadvise hints, e.g. WILLNEED on the next layer and DONTNEED behind, using the layer map (to design); (b) anonymous memory + swap: `--load-mode none` with swap allowed (8B needs a swap file bigger than VCL's 2 GB).
3. **O-12:** a fault on a range still queued to load ahead reads it, and the queued job reads it again later (18 GB wasted per run with 1 worker, 1.4 GB with 3).
4. **Settings experiments:** buffer of 2/3/4 layers (A5), spread vs bunched pinning (A6, needs a bunched option), 3 vs 4 compute threads (A7).
5. **The full grid:** 3B and 8B; limits at 25/50/75/100%; unmodified, hints, swap, pager; 5 runs each, shuffled. About 180 runs, 6-10 hours of machine time; needs one reusable script.
6. **Analysis for the report:** disk reads per token vs limit; speed vs limit; final profile; pager overhead with no limit (O-7); 3 prompts and 128-token outputs for correctness.
7. Maybe: remove UFFDIO_COPY's copy (UFFDIO_MOVE, or minor-fault mode with a memfd and UFFDIO_CONTINUE); bare-metal runs (O-2).

A natural split: one person takes 1 and 3 (pager code), the other 2 and the grid script (5); then share the runs and the analysis.

## 8. Where things are

| File | What |
|---|---|
| `HANDOFF.md` | this file |
| `README.md` | overview, reproduce steps, pager settings |
| `pager/llama-pager.h` | the pager |
| `pager/apply_pager_patch.py` | hooks it into llama.cpp's `llama-mmap.cpp` |
| `setup.sh` | sets up a fresh VCL machine |
| `tests/pager_test.c` | standalone userfaultfd test (milestone 1) |
| `tests/check_layer_map.py` | independent check of the layer map |
| `decisions.md` | every design decision: why, alternatives, trade-offs; open decisions at the end |
| `flow.md` | how the code runs: entry and exit points, threads, call order |
| `results/README.md` | index of every experiment, machine details, caveats |
| `PROJECT_NOTES.md`, `RUNLOG.md`, `commands_history.txt` | history from milestones 1-2 |
