# Handoff: where the project is and how to carry on

Last updated 2026-12-01 (two pager fixes, D-78 and D-79, measured in E20; E19 rerun on VCL-7 finished and summarized). Before that 2026-11-18 (new experiments E12-E19 on VCL-6, hints baseline built, 15-minute deck). Read this first; it points to everything else. For the newest work, section 1b below is current; `PLAN.md`'s status predates it.

## 1. Where things stand

**The pager is built and the main goal is met:** 2.68x faster than unmodified llama.cpp on 8B at the 50% limit, with identical output. The November 10 deadline (D-68) passed; on 2026-11-17 Smruthi said there is plenty of time, so the cut work is back (section 1b).

All five components from the proposal work on both models:

| Component | State | Where |
|---|---|---|
| 1. Model region served by userfaultfd | done | `llama_pager_create`, `handle_fault`, `serve` |
| 2. GGUF layer map (a layer can be in several pieces) | done | `build_layer_map` |
| 3. Budget split: non-layer tensors + evenly spread pinned layers + 2-layer streaming buffer | done | `plan_budget` |
| 4. Tripwire pages to see where compute is | done | `tripwire`, `layer_started` |
| 5. Loading and eviction: MADV_DONTNEED, worker threads, O_DIRECT, UFFDIO_COPY, loading ahead | done | `evict`, `handler`, `queue_layer` |

**Latest result: the grid** (`results/grid/`, 2026-11-06 to 11-07, one machine, 108 runs, generated text identical in all of them). Mean ms per token, with the speedup against unmodified. Each setting has 3 runs, except unmodified and pager at 100% and no limit, which have 6:

| Model, limit | Unmodified | Swap | Pager | Pager vs unmodified |
|---|---|---|---|---|
| 3B, 25% | 2567 | 4314 | 1220 | 2.10x |
| 3B, 50% | 2320 | 4434 | 935 | 2.48x |
| 3B, 75% | 2349 | 3221 | 645 | 3.64x |
| 3B, 100% | 204 | 224 | 226 | 0.90x |
| 3B, no limit | 160 | - | 191 | 0.84x |
| 8B, 25% | 4515 | 24501 | 2366 | 1.91x |
| **8B, 50%** | **4630** | **14980** | **1729** | **2.68x** |
| 8B, 75% | 4274 | 9339 | 1439 | 2.97x |
| 8B, 100% | 471 | 704 | 641 | 0.73x |
| 8B, no limit | 387 | - | 458 | 0.84x |

The pager wins whenever memory is tight, and is slower when it isn't (100% and no limit, where timings are also noisy). Swap is slower than unmodified at every limit below 100%. Disk reads and details are in `results/README.md`.

**What each idea gained: E2** (`results/e2_versions/`, 3B at the 50% limit, 1128 MB, 3 shuffled rounds in one session on one machine, generated text identical every time). It ran on a different machine from the grid, so compare within this table only:

| | ms per token | vs unmodified |
|---|---|---|
| Unmodified llama.cpp | 1832 | 1.00x |
| Pager, first version (page cache, 256 KB reads, 1 worker) | 2394 | 0.77x |
| + O_DIRECT, 8 MB reads | 1075 | 1.70x |
| + 3 worker threads | 1112 | 1.65x |
| **+ loading ahead with tripwires** | **697** | **2.63x** |

3 workers alone made no measurable difference here, as 1112 vs 1075 is within the noise. In A3, loading ahead did best with 3 workers. "First version" is the current code with features turned off, so it's close to the original, not exactly it.

**Correctness: E3** (`results/e3_correctness/`): two other prompts at 128 tokens, one long enough to fill in several batches, on both models. All 8 pager runs at the 25% and 50% limits match unmodified llama.cpp byte for byte.

**Success test with 5 runs: E4** (`results/e4_8b_5runs/`, 8B at the 50% limit, 5 rounds in alternating order, all identical): normal 3771 ± 135, pager 1473 ± 115 ms per token, **2.56x**. Every round is between 2.28x and 2.80x. It ran on a different machine from the grid's 2.68x.

**Slower disk: E5** (`results/e5_slow_disk/`, 3B at the 50% limit, disk reads capped with the cgroup io controller, 3 rounds, all identical): 2.29x with no cap, 2.27x at 2000 MB/s (neither system reaches that rate), **1.63x at 500 MB/s**. At 500 MB/s both systems read at the cap, so the speedup equals the ratio of bytes read (124 vs 76 GB). On a slow disk the pager's lead shrinks to its read saving. Table in `results/README.md`.

**Slower disk on 8B: E6** (`results/e6_8b_slow_disk/`, 8B at the 50% limit, same method, 3 rounds, all identical): 2.60x with no cap, 1.62x at 1000 MB/s, **1.42x at 500 MB/s**, again the read ratio. Under a cap the pager reads more, 128 GB with no cap against 141 GB at 500 MB/s. This is probably layers loaded ahead being evicted and read again. It wasn't fixed.

**5 runs at the other limits: E7** (`results/e7_5runs/`, 5 rounds, all identical): 8B at 25%: **1.99x** (one round of five at 1.79x), so "about 2x"; 8B at 75%: 2.96x; 3B at 50%: 2.48x. The last two match the grid.

**No-limit overhead: E8** (`results/e8_overhead/`, no limit, 5 rounds, all identical): the runs are very noisy, with each system sometimes 2-4x slower than its best. Best runs: 3B unmodified 110, anonymous memory (`--load-mode none`) 108, pager 122 ms; 8B 242 / 244 / 244 ms. perf shows the slow runs spending 35-41% of their time with OpenMP threads spinning, waiting for a thread that lost its CPU (4 threads on 4 vCPUs). The grid's 0.84x is mostly this noise. The pager's own cost is about 11% on 3B and too small to see on 8B.

**Huge pages, the professor's page-layout question: P6** (`results/p6_page_layout/`, D-69). `UFFDIO_COPY` only installs 4 KB pages, scattered in physical memory. The new setting `LLAMA_PAGER_HUGE=1` merges each 2 MB block that is never dropped into one huge page with `MADV_COLLAPSE`, once the block is fully loaded. It works with identical output, but gives no gain on this VM: 3B 549 vs 546 and 8B 1331 vs 1264 ms at 50% with `-t 3`, and equal with no limit. A microbenchmark shows why: huge pages make one thread 11% faster, but 4 threads are limited by memory bandwidth whatever the layout.

**Compute threads (found in P6c):** with `-t 3` the pager is faster at 50% (8B 1264 vs 1473 ms with `-t 4`) and unmodified llama.cpp slower (4407 vs 3771), because the pager's workers need a CPU. Same-thread-count speedups: 3.70x (3B) and 3.49x (8B). Every main result uses `-t 4`, so they understate the pager.

**The same steps, from the earlier experiments** (3B Q4_K_M, 1105 MB cgroup limit = 143 MB non-weight + 50% of the 1925 MB of weights, swap off, mean of 3 runs, generated text identical every time, each step a separate experiment on VCL-2):

| | ms per token | vs unmodified |
|---|---|---|
| Unmodified llama.cpp | 1120 | 1.00x |
| Pager, first version (page cache, 256 KB reads, 1 thread) | 1583 | 0.7x |
| + O_DIRECT, 8 MB reads | 733 | 1.5x |
| + 3 worker threads | 715 | 1.5x |
| **+ loading ahead with tripwires** | **423** | **2.65x** |

The pager reads 40% less from disk than the kernel (76 GB vs 127 GB per run): the kernel re-reads the whole model every token, the pager only the streamed layers. Every experiment is listed in `results/README.md`.

**What's left** (section 7): submit the code and put the graded commit hash in the report (E19 and E20 are done). The report was restructured on 2026-12-01 to the professor's required sections, with E19 as its main result (D-86). The presentation is done. The charts are in `results/charts/`.

## 1b. New since 2026-11-17 (VCL-6, `152.7.176.216`)

The machine and every change are recorded in `results/environment_vcl_152.7.176.216.txt` (AVX-512 CPU, avahi masked, a 4 GB swap file added). Results are indexed in `results/README.md`, rows 32 onward.

| Exp. | What | State | Result |
|---|---|---|---|
| E12 | split source (D-70) vs the old header-only code, same machine | done | same output, same speed within noise (D-71) |
| E13 | bpftrace on page-cache add/evict for the model file (D-72) | done | unmodified rereads the whole model every pass, at 50% and 75%, evicting in read order; with `MADV_SEQUENTIAL`/`MADV_RANDOM` Linux keeps a fixed half |
| E14 | hints baseline (D-73: `LLAMA_HINTS=random/sequential/pin/stream/cb`) vs pager, 50% | done | `sequential` alone 2.0x over unmodified, full hints 2.1x, pager 3.1-3.2x: **1.44x (8B) and 1.55x (3B) over the best hints** |
| E16 | proposal's lower bound (D-75) | done | pager at 3.8-3.9x the bound: most time is neither compute nor disk transfer |
| E17 | 5 more prompts on the final code, pager 25/50%, hints 50% | done | all 30 pager and hints runs identical to unmodified, and all match E3/E10's earlier references |
| E15 | time spent waiting in page faults, one bpftrace probe for every system (D-76) | done | compute threads wait in faults 84-85% of the run unmodified, 70-77% with hints, 26-34% with the pager (`-t 3`) |
| E18 | pinned layers spread vs bunched, `LLAMA_PAGER_PIN` (D-74) | done | spread 1.07-1.11x faster at 75%, about equal at 50%, never worse: default stays |
| E19 | final grid: 6 systems x 5 limits x 2 models, 5 rounds (swap 3) (D-77) | done, rerun on VCL-7 (D-81), 2026-12-01 10:14-14:28 EST. The incomplete VCL-6 run was erased (still in git, commit b328272) | all 264 identical; below 100% pager `-t 3` fastest everywhere: over unmodified 8B 2.34x / 3.19x / 4.59x, 3B 2.54x / 3.27x / 5.10x at 25 / 50 / 75%, 1.52-1.60x over the full hints baseline; swap slowest; pager `-t 4` within 2% of unmodified without pressure |
| E20 | the two fixes below, each fix's old and new behaviour in one session (D-80) | done (VCL-7, 2026-12-01 08:36-10:14 EST) | all 70 identical; with the fix reads = installed; 8B 1.05x faster (3 workers), 1.28x (1 worker), 1.14x at 500 MB/s; pager vs unmodified at 50%: 8B 3.16x, 3B 3.34x |

The queue runs in tmux session `queue` on VCL-6 (`results/queue_e15_e19.sh`; resumable). Logs are copied to `results/<exp>/runs/` from the Mac. The 15-minute deck (`results/presentation/deck_v3/`) quotes the E13 trace on slide 2. E14 (the hints baseline) isn't on a slide, only in the conclusion's notes. 19 slides, no backup slides; E15-E19 aren't in it yet.

Code changes: the hints baseline in `pager/llama-pager.cpp` (installer now also patches `src/llama-context.cpp`; tests updated, all pass on b11744), `LLAMA_PAGER_PIN` in `plan_budget()`, `setup.sh` builds only `llama-completion` (the full build now fails in llama.cpp's web-UI download, D-71). Committed on 2026-11-18.

**New on 2026-12-01** (built on VCL-7, `152.7.177.150`, installer tests pass; quick check in `results/e20_dedup/check/`, all output identical):
- **D-78, ranges read twice (T4, O-12):** a fault now takes the queued load-ahead ranges it reads off the queue. `LLAMA_PAGER_DEDUP=0` restores the old behaviour, for E20 only.
- **D-79, the known race (P4):** a range whose layer was evicted while it loaded is dropped again (`drop_if_evicted()`), so it can't sit above the budget.
- Both print a new line at exit: `[pager] queued ranges a fault read first: N, ranges dropped after a late load: M`.
- E20 is done (`results/e20_dedup/summary.txt`). E19 ran after it in tmux session `queue` on VCL-7 (10:14-14:28 EST) and is summarized in `results/e19_final_grid/summary.txt`; all its logs are copied to `results/e19_final_grid/`. VCL-7 is recorded in `results/environment_vcl_152.7.177.150.txt`; the Mac's `~/.ssh/id_ed25519_vcl` key is installed on it.

## 2. Set up a machine for the project (about 15 minutes)

All our results use the **Ubuntu 24.04** VCL image (kernel 6.8); the 22.04 image has kernel 5.15 and wasn't tested.

1. With the repo on the machine, run `bash setup.sh` from the repo, inside `tmux`. It installs tools, clones llama.cpp at **b11744**, installs `pager/llama-pager.h` and `pager/llama-pager.cpp`, patches `src/llama-mmap.cpp` and `src/CMakeLists.txt`, builds, and downloads the 3B model. It doesn't download 8B: get that from the URL in `NEXT_TASKS.md` T1, into `~/models/`.
2. Check it works:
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
3. Check it under a memory limit (the setup of all our experiments):
```
sync; sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0 \
  env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 ./build/bin/llama-completion $ARGS > ~/out_lim.txt 2> ~/err_lim.txt
cmp ~/out_normal.txt ~/out_lim.txt && echo IDENTICAL
grep -E " eval time|^\[pager\]" ~/err_lim.txt
```
   Expect `IDENTICAL` and `loading ahead: on, with tripwires`. Speed depends on the machine: 3B at the 50% limit took about 420 ms per token on VCL-2 (1105 MB limit) and 935 on the grid machine (1128 MB limit).
4. Optional, for profiling: `sudo apt-get install linux-tools-common linux-tools-$(uname -r)` and `sudo sysctl -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0`.

To change the pager: edit `pager/llama-pager.cpp` (or the public API in `pager/llama-pager.h`), run `python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp` from this repo, then `cmake --build ~/llama.cpp/build -j4 --target llama-completion`. Rerunning the installer also upgrades an old header-only checkout: it adds the implementation to CMake even if `llama-mmap.cpp` is already patched.

Source-split validation (2026-11-16): all four installer integration tests passed against b11744, and the patched `libllama` built on macOS with Metal and OpenMP disabled. A source comparison confirmed that the implementation changed only in includes, comments, and public function linkage. The Linux implementation has not been built or run after this refactor; repeat the Linux build and output comparisons above before taking new measurements.

## 3. How the pager works

The public API is in `pager/llama-pager.h`; the implementation is in `pager/llama-pager.cpp`, compiled separately into `libllama` (D-70). The implementation has sections for state, layer mapping and budgets, fault handling and loading ahead, huge pages, and initialization. The patch makes llama.cpp call `llama_pager_create(fd, size)` instead of `mmap()` when `LLAMA_PAGER=1`. Settings are environment variables, listed in `README.md`.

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

- **The grid:** `scripts/run_grid.sh` runs every setting in shuffled rounds and skips finished runs on a restart; `python3 scripts/collect.py <grid folder> <csv>` makes the CSV and summary table. Each run's results are copied to the repo as it finishes.
- **Limit and budget:** limit = non-weight memory + X% of the weights; `LLAMA_PAGER_BUDGET_MB` = X% of the weights, where the weights are the whole file (3B 1925 MB, 8B 4692 MB). Non-weight memory is peak memory with the pager and no budget, minus the MB installed. The grid uses 166 MB for 3B and 179 MB for 8B, so 8B at 50% = budget 2346, limit 2525 MB, and 3B at 50% = budget 962, limit 1128 MB. Earlier experiments used 143 MB for 3B (limit 1105 MB), measured on older code.
- **Before every limited run:** `sync; echo 3 > /proc/sys/vm/drop_caches` (sudo). Otherwise the model stays cached and charged to another cgroup, and the limit doesn't bite.
- **Measure:** time per token from llama.cpp's ` eval time` line; disk reads from `pgpgin` in `/proc/vmstat` before and after; peak memory with `/usr/bin/time -v`; output compared with `cmp` against the unlimited unmodified run.
- **Run detached:** start scripts with `nohup ./script.sh > log 2>&1 &` so a dropped SSH connection can't kill them, and alternate the settings within each round. A complete working example: `results/a3_ahead/a3.sh`.
- **Save:** one folder per experiment in `results/` with all `out_*` and `err_*` files, the script, the log, copies of both `llama-pager.h` and `llama-pager.cpp` used, and a `summary.txt`; add a row to `results/README.md`. Copy logs off VCL as soon as a run ends.
- Commit after each step; the commit messages in `git log` show the style we use.

## 6. Pitfalls we hit

- `--no-mmap` doesn't exist at b11744; for weights in ordinary memory use `--load-mode none`.
- With `MemorySwapMax=0`, the pager's memory can't be swapped or reclaimed, so going over the limit kills the process. The worker read buffers (8 MB each) count against the limit but not the budget.
- `pgrep -f llama-completion` inside an SSH command matches the SSH command itself; use `pgrep -x llama-completio` (process names are cut to 15 characters).
- Don't rebuild while an experiment runs: the running script would pick up the new binary.
- In perf 6.8, sort per thread with `--sort pid,...` (`tid` isn't a key, and `--tid` filters wrongly without it).
- The VCL disk reads at 12-25 GB/s (probably host memory, `results/fio_vcl2`), much faster than an SSD. State this in the report, along with E5: with reads capped at 500 MB/s, the speedup falls to the read ratio (1.63x).
- E5 needs `sudo systemd-run --uid=$(id -u)` (a system unit): `IOReadBandwidthMax` has no effect under `systemd-run --user`, because the io controller isn't delegated to the user's systemd.
- A 16-token output isn't a byte prefix of the 64-token one: llama-completion adds `\n\n` at the end. Compare runs with the same `-n`.
- **A VCL machine can disappear with everything in `/home`.** We lost `vclvm178-254` this way, along with any E2 and E3 results, because those scripts then copied to the drive only when they finished. They were rerun on a new machine and now copy after every run. Do the same in any new script.
- `tests/check_layer_map.py` needs `numpy` (`sudo apt-get install python3-numpy python3-yaml python3-tqdm`); without it the Python map comes out empty. `scripts/make_charts.py` needs `python3-matplotlib`.
- 8B swap runs need more swap than VCL's 2 GB: `run_grid.sh` skips a run with less free swap than file size - budget + 200 MB (3719 MB for 8B at 25%). `NEXT_TASKS.md` T6 shows how to add a swap file. The swap setup used for the grid wasn't saved.

## 7. Open problems and next tasks

**What to do next is at the top of `PLAN.md`.** `NEXT_TASKS.md` has each task's detail and current status. In short:

0. **Code submission, due the night of 2026-12-01.** The report must list the commit graded, and it must be pushed by then. The README now has the required sections and maps every figure and table in the report to its scripts (D-84). `setup.sh` installs every tool the experiments use (D-83). E19 has finished: commit its results and push again, then put the final commit hash in the report.
1. **E19 is done** (2026-12-01, all 264 runs, findings in `results/e19_final_grid/summary.txt`). E15, E17 and E18 are summarized too. The presentation is done.
2. **The report** (T10). The findings are in `results.md`, every experiment in `results/README.md`, and the figures in `results/charts/` (`python3 scripts/make_charts.py` remakes them). The report must state the limits listed in `PLAN.md`. A first draft with every section exists since 2026-12-01 as Smruthi's Claude doc "Final report: a layer-aware user-space pager for llama.cpp" (not in the repo, ask her to share it). On 2026-12-01 it was restructured into the required sections (Problem and approach, Technical detail, Evaluation, Limitations and next steps), with four diagrams, 18 numbered tables and E19 as the main result (section 3.3, Figure 5 from `scripts/make_charts.py`). Still open: the graded commit hash in Appendix A, the who-did-what table in Appendix B, and a check of the citations against the papers.
3. **Cut for the deadline** (D-68), now partly done: the hints baseline (T5) is built and measured (D-73, E14); placement of pinned layers (part of T7) is E18. The fix for ranges read twice (T4, O-12) and the race (P4) are written (D-78, D-79), to be tested in E20. Still open: the buffer and read-size sweeps (rest of T7), `token_embd` on demand (T2).
4. **Future work for the report** (P1-P6): overhead with no limit (O-7), removing UFFDIO_COPY's copy, bare metal, robustness. (Huge pages, P6, were done: no gain, D-69. The race, P4, is fixed by D-79.)

## 8. Where things are

| File | What |
|---|---|
| `HANDOFF.md` | this file |
| `PLAN.md` | current status, next steps, and the 4-day plan |
| `NEXT_TASKS.md` | open problems and next tasks, in detail, with their status |
| `README.md` | overview, reproduce steps, pager settings |
| `pager/llama-pager.h` | public API declarations |
| `pager/llama-pager.cpp` | pager implementation and non-Linux stubs |
| `pager/apply_pager_patch.py` | installs both files and patches llama.cpp's mmap and CMake integration |
| `scripts/run_grid.sh`, `scripts/collect.py` | run the experiment grid and summarize it |
| `scripts/make_charts.py` | makes the report charts in `results/charts/` |
| `scripts/summarize_log.py` | turns any experiment's one-line-per-run log into a table of means, best and median (D-82) |
| `setup.sh` | sets up a fresh VCL machine |
| `tests/pager_test.c` | standalone userfaultfd test (milestone 1) |
| `tests/check_layer_map.py` | independent check of the layer map |
| `decisions.md` | every design decision: why, alternatives, trade-offs; open decisions at the end |
| `flow.md` | how the code runs: entry and exit points, threads, call order |
| `results/README.md` | index of every experiment, machine details, caveats |
| `PROJECT_NOTES.md`, `RUNLOG.md`, `commands_history.txt` | history from milestones 1-2 |

## 9. Measurement audit follow-ups (queued 2026-12-01)

User authorized the audit reruns on VCL-7 (`152.7.177.150`), with 28 days left in the reservation. The new tmux session `audit-reruns` waits for E20 and E19 to finish successfully; it does not change their binary or scripts. Its isolated directory is `~/pager-audit-v1`.

The suite has 268 planned runs: reference and instrumentation checks; E18 with dedup enabled; E8 with 256 forced tokens and matched thread counts; both models at 50% with uncapped/500 MB/s reads against normal and hints baselines; and E15 with generation-only phase markers and paired untraced controls. Exact design and interpretation: `scripts/audit_reruns/README.txt`. No new benchmark results are claimed yet.

The runner saves per-cgroup I/O, effective memory/I/O limits, peak memory, memory events, source/binary hashes, commands and raw output. It checks byte-identical output and stops on validation failure. Tracing compiles on VCL; synthetic and real-model runtime validation happen after the upstream queue finishes. `COMPLETE` is written only when every follow-up run passes.

A local background copier (`scripts/audit_reruns/watch.py`, PID recorded in `results/audit_reruns/copy.pid`) copies results every five minutes into `results/audit_reruns/vcl7/` and also retrieves E20/E19 runs. It depends on this Mac remaining awake and network-connected; the VCL queue itself is independent. Progress: `~/pager-audit-v1/queue.log`; aggregates: `~/pager-audit-v1/summary.json`; failure indicator: `~/pager-audit-v1/FAILED`.
