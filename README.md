# Layer-aware user-space pager for llama.cpp (CSC 501)

Running LLMs larger than their memory limit. We use Linux `userfaultfd` to take over loading the model's weights from the SSD, so we can keep some layers in memory and stream the others, without changing llama.cpp's compute code.

Team: Vineeta Vishwas Bhujle, Smruthi Bangalore Thandava Murthy.

## Status
- Milestone 1 (done): `tests/pager_test.c`, a userfaultfd fault handler that serves a region from a file and passes its checks.
- Milestone 2 (done): llama.cpp runs the 3B model with its weights served by our pager (`pager/`). Output is identical to the unmodified run and there is no second copy of the weights.
- Milestone 3 (done): GGUF layer map. The pager finds each layer's bytes in the file (a layer can be in several pieces), checked against gguf-py's reader by `tests/check_layer_map.py`.
- Step 3 (done): memory budget. The non-layer tensors and some evenly spread layers stay in memory; the rest are streamed through a 2-layer buffer and dropped with `MADV_DONTNEED`. Stays inside the budget with identical output.
- Step 5a (done): reads with `O_DIRECT`, skipping the page cache. Under a 1105 MB limit with the 3B model, the pager with 4 MB reads takes 842 ms per token vs 1024 for unmodified llama.cpp (1.22x faster), reading 40% less from disk.
- Read size and worker threads (done): 8 MB reads (experiment A1) and 3 worker threads (A2). Under the same limit: 715 ms per token vs 1056 for unmodified llama.cpp (1.48x faster, mean of 3 runs).
- Loading ahead with tripwires (done): while compute works on a streamed layer, the workers load the next one; a page left out of each layer (a tripwire) tells the pager when compute reaches it. Under the same limit: 423 ms per token vs 1120 for unmodified llama.cpp (2.65x faster, mean of 3 runs, 3B model).
- 100% budget (done): if the budget covers all the weights, every layer is pinned and nothing is streamed.
- 8B model and experiment grid (done): 108 runs across 2 models, 4 memory limits plus no limit, and 3 systems (unmodified, swap, pager), all with identical output. **8B at the 50% limit: 1729 ms per token vs 4630 for unmodified llama.cpp (2.68x faster, mean of 3 runs), which meets the proposal's goal of at least 2x.**
- Side-by-side version run and longer correctness runs (done): measured together on one machine, each idea's gain on 3B at the 50% limit, ending at 2.63x with loading ahead (E2). With two longer prompts at 128 tokens, the pager's output matches unmodified llama.cpp on both models (E3).
- Success test with 5 runs and a slower disk (done): 8B at the 50% limit over 5 rounds, 1473 vs 3771 ms per token (2.56x, every round above 2x, E4). With disk reads capped at 500 MB/s, the speedup falls to the ratio of bytes read: from 2.29x to 1.63x on 3B (E5), and from 2.60x to 1.42x on 8B (E6).
- 5 runs at the other limits and no-limit overhead (done): 8B at 25% is 1.99x, 8B at 75% 2.96x, 3B at 50% 2.48x (E7). With no limit, run-to-run noise dominates; best against best, the pager costs about 11% on 3B and nothing measurable on 8B (E8).
- Huge pages, the professor's page-layout idea (done): `LLAMA_PAGER_HUGE=1` merges memory that is never dropped into 2 MB pages with `MADV_COLLAPSE`. It works with userfaultfd, but gives no gain on the VM (P6). Along the way: with 3 compute threads instead of 4 the pager does better, 3.49x on 8B at 50% (P6c).
- Best thread count for each system, correctness on new prompts, and other limits (done): with each system at its best thread count (pager `-t 3`, unmodified `-t 4`), 8B at 50% is **3.15x** faster and 3B 3.26x (E9, 5 runs); 8B at 25% is 2.21x and at 75% 4.10x (E11). 12 more pager runs on 3 new prompts all matched unmodified output (E10). All summarised in `results.md`.
- Next: the report, due November 10, 2026. Results: `results.md` (summary) and `results/README.md` (every experiment); charts: `results/charts/`.

## Where things are
- `HANDOFF.md`: current state, project setup and checks, how the pager works, how to run experiments, next tasks. **Start here.**
- `PLAN.md`: current status, next steps, and the 4-day plan.
- `NEXT_TASKS.md`: open problems and next tasks, in detail, with their status.
- `scripts/`: `run_grid.sh` runs the experiment grid; `collect.py` turns it into a CSV and summary table; `make_charts.py` makes the report charts.
- `decisions.md`: every design decision, with the reasons, alternatives and trade-offs; open decisions at the end.
- `flow.md`: how the code runs (entry and exit points, threads, call order).
- `PROJECT_NOTES.md`, `RUNLOG.md`, `commands_history.txt`: history from milestones 1-2 (notes, every command we ran, the shell history).
- `pager/`: `llama-pager.h` declares the public API; `llama-pager.cpp` implements the pager; `apply_pager_patch.py` installs both files and connects them to llama.cpp and CMake.
- `tests/`: `pager_test.c`, the standalone userfaultfd test; `check_layer_map.py`, an independent check of the layer map.
- `results/`: logs, scripts and summaries of every experiment, plus the exact pager code each step ran with. Start with `results/README.md`.

## Reproduce Milestone 2
Needs llama.cpp tag **b11744** and a 4-bit GGUF model (we used Llama-3.2-3B-Instruct-Q4_K_M, and Meta-Llama-3.1-8B-Instruct-Q4_K_M for the grid). Neither is in this repo. On a fresh Ubuntu machine, `./setup.sh` does steps 1-4 and downloads the model. By hand:

1. Clone llama.cpp and check out tag b11744 into `~/llama.cpp`.
2. From this repo, install and patch: `python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp`. This copies both pager files and updates `src/llama-mmap.cpp` and `src/CMakeLists.txt`. It also upgrades an existing header-only installation and is safe to rerun.
3. Change to the llama.cpp checkout: `cd ~/llama.cpp`.
4. Build: `cmake -B build` then `cmake --build build -j4 --target llama-completion`. (Building every target fails in llama.cpp's web-UI download since November 2026; the experiments only need `llama-completion`.)
5. Run with the pager on:
```
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p "Hello"
```
It prints `[pager] on: ...` at the start and `[pager] faults served: ...` at the end. Without `LLAMA_PAGER=1`, llama.cpp runs unmodified.

`--no-repack` is required. With repacking on, llama.cpp copies all weights at load time and the pager has no effect.

## Editing the pager

Edit `pager/llama-pager.cpp` for implementation changes and `pager/llama-pager.h` for public API changes. The implementation is grouped into internal state, layer mapping and budget planning, fault handling and loading ahead, huge-page promotion, and initialization. Internal helpers and state remain private to that compilation unit.

After editing, rerun the installer from this repo, then rebuild the llama.cpp checkout:

```bash
python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp
cmake --build ~/llama.cpp/build -j4 --target llama-completion
```

CMake compiles `llama-pager.cpp` separately into `libllama`; `llama-mmap.cpp` includes only the API header. On non-Linux platforms the implementation supplies disabled stubs. Historical code snapshots in `results/` retain the exact header-only versions used for those measurements; new grid runs save both source files.

Installer regression checks (requires a llama.cpp checkout containing tag b11744; the checks use temporary copies):

```bash
PAGER_TEST_LLAMA_DIR=~/llama.cpp python3 -m unittest discover -s tests -p 'test_pager_install.py' -v
```

## Pager settings (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `LLAMA_PAGER=1` | off | turn the pager on |
| `LLAMA_PAGER_BUDGET_MB` | no limit | memory the weights may use; turns on pinning, streaming and eviction |
| `LLAMA_PAGER_BUFFER` | 2 | streamed layers kept in memory at once |
| `LLAMA_PAGER_CHUNK_KB` | 8192 | size of each read from the file (8 MB was fastest, `results/a1_chunk`) |
| `LLAMA_PAGER_WORKERS` | 3 | handler threads loading chunks at the same time (`results/a2_workers`) |
| `LLAMA_PAGER_AHEAD=0` | on | with a budget, don't load the next streamed layer ahead (no tripwires) |
| `LLAMA_PAGER_DIRECT=0` | O_DIRECT on | read through the page cache instead |
| `LLAMA_PAGER_MAP=1` | off | print the full layer map at start-up |
| `LLAMA_PAGER_HUGE=1` | off | turn memory that is never dropped into 2 MB huge pages with `MADV_COLLAPSE` (experiment P6: no gain on VCL) |
| `LLAMA_PAGER_PIN` | `spread` | where the budget's pinned layers go: `spread` evenly, or bunched at the `front` or `back` (experiment E18; same number of layers) |
| `LLAMA_PAGER_DEDUP=0` | on | let a queued range be read again after a fault has read it: the old behaviour, only for experiment E20 (D-78) |

To run under a memory limit like the experiments: `systemd-run --user --scope -p MemoryMax=1105M -p MemorySwapMax=0 env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 ./build/bin/llama-completion ...` (see `results/README.md`).

## Hints baseline (environment variables, D-73)
Without `LLAMA_PAGER`, `LLAMA_HINTS` keeps llama.cpp's normal file mapping and only gives the kernel hints that follow the pager's plan. `pin` and `stream` use `LLAMA_PAGER_BUDGET_MB` and `LLAMA_PAGER_BUFFER` like the pager, and need a memlock limit above the pinned size (for example `sudo systemd-run --uid=$(id -u) -p LimitMEMLOCK=infinity ...`).

| `LLAMA_HINTS=` | Hints given |
|---|---|
| `random` | `madvise(MADV_RANDOM)` on the whole mapping: no readahead |
| `sequential` | `madvise(MADV_SEQUENTIAL)` on the whole mapping |
| `pin` | `mlock` the non-layer tensors and the pinned layers; the kernel pages the rest |
| `stream` | `pin`, plus at each streamed layer's start: `MADV_WILLNEED` on the next streamed layer, `MADV_DONTNEED` and `POSIX_FADV_DONTNEED` on the streamed layers outside the window |
| `cb` | no hints, only the layer callback (measures its cost) |

## Test program
```
gcc -O2 -pthread -o pager_test tests/pager_test.c
./pager_test 64 256
```
Prints PASS when the pager serves faults correctly (64 MB file, 256 KB chunks).

## Notes
- Measurements so far come from an NCSU VCL virtual machine, so absolute disk speeds may be optimistic.
- Each VCL reservation is a fresh machine. Keep everything re-creatable from this repo.
