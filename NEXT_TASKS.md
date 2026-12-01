# Open problems and next tasks

Written 2026-11-01, at handoff. The pager is built and runs the 3B model 2.65x faster than unmodified llama.cpp at the 50% limit (`HANDOFF.md` §1). What's left is mostly the evaluation the proposal promises, a few fixes needed for it, and the report.

Each task says why it matters, what to do, where in the code, how to check it, and when it's done. `D-` and `O-` numbers point to `decisions.md`. Effort guesses are rough.

**Update 2026-11-07:** the deadline moved to November 10, so some tasks were cut (D-68). The Status column below is current, and the task details are the original plan. For what to do next, follow the status at the top of `PLAN.md`.

## Order at a glance

| # | Task | Why | Needs | Effort | Status |
|---|---|---|---|---|---|
| T1 | Prepare the 8B model | the success test is on 8B | - | half a day | **Done**: identical output, non-weight memory 179 MB, layer map matches the separate checker, sha256 saved |
| T2 | Load token_embd on demand for models with a separate output layer | otherwise 8B wastes about 280 MB of budget | T1 | 1 day | Not done: 8B passed 2x without it |
| T3 | Fix the plan at a 100% budget | the 100% runs would still stream layers | - | 1 hour | **Done** (D-66) |
| T4 | Fix ranges read twice (O-12) | wasted disk reads, worse with few workers | - | half a day | **Done** 2026-12-01 (D-78, E20): reads = installed; 8B 1.05x faster with 3 workers, 1.28x with 1 |
| T5 | Baseline: madvise/fadvise hints | promised in the proposal (D-03); not built | - | 2-3 days | Cut: the report must say it wasn't built |
| T6 | Baseline: anonymous memory + swap | promised in the proposal; not built | - | half a day | **Done**, in the grid |
| T7 | Settings experiments A5 (buffer), A6 (placement), A7 (compute threads) | choose the settings for the grid | T3 | 1 day | Cut: kept the current defaults |
| T8 | Grid script and result collector | about 180 runs need to be automatic and resumable | T5, T6 | 1-2 days | **Done** |
| T9 | Run the full grid | the main results | T1-T8 | 1-2 days, mostly machine time | **Done**, smaller version: 3 systems, 108 runs, on one machine |
| T10 | Analysis, charts, report | the deliverable | T9 | 1-2 weeks | E2, E3 and charts done; report not started |
| P1-P6 | Open problems to look into if there's time | report material, possible extensions | - | - | P6 (huge pages) **done**, no gain (D-69); P4 (race) **done** 2026-12-01 (D-79, E20); P1-P3 and P5 not done: future work in the report |

The original timeline to mid-December no longer applies.

---

## T1. Prepare the 8B model

**Why:** the proposal's success test is "at least 2x faster on 8B at the 50% limit, with identical output". Only 3B has been measured.

**What to do:**
1. Download Llama 3.1 8B Instruct Q4_K_M (about 4.9 GB) into `~/models/`. Probably `https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF/resolve/main/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` (check the name; record the sha256 like `results/environment_vcl_152.7.177.151.txt` does).
2. Check the layer map against the independent reader:
```
PYTHONPATH=~/llama.cpp/gguf-py python3 tests/check_layer_map.py MODEL.gguf > py_map.txt 2> py_checks.txt
LLAMA_PAGER=1 LLAMA_PAGER_MAP=1 ./build/bin/llama-completion -m MODEL.gguf ...flags... 2>&1 | sed -n 's/^\[pager\] map //p' > pager_map.txt
diff py_map.txt pager_map.txt && echo SAME; cat py_checks.txt
```
   Expect 32 layers, and other tensors including `output.weight` (8B has a separate output layer; 3B reuses `token_embd`).
3. Check correctness with no budget: unmodified vs `LLAMA_PAGER=1`, same flags, `cmp` the outputs.
4. Measure its non-weight memory: run with `LLAMA_PAGER=1` and no budget under `/usr/bin/time -v`; non-weight = maximum resident set size minus the `MB installed` line. (3B: about 143 MB.)
5. Compute its limits: budget = 25/50/75/100% of the weights, limit = non-weight + budget. Pick one definition of "the weights" and use it for both models: so far the 3B 50% budget was 962 MB = half of the region (1925 MB, the whole file including its 7.8 MB header), while the tensors themselves are 1918 MB (sum them from the layer map). The difference is under 0.5%, but say which one the report uses.

**Done when:** the map matches, the output is identical, and the numbers for step 5 are written in a `results/` folder.

## T2. Load token_embd on demand when the model has a separate output layer

**Why:** the budget plan keeps every non-layer tensor in memory (D-41). That's right for 3B, where `token_embd` is also the output layer and is read in full every token. In 8B the output layer is `output.weight`; `token_embd` (about 280 MB) is only used to look up the input token, a few KB per token. Keeping it in memory would take about 280 MB of an 8B budget (about a quarter of the 25% budget) for nothing.

**What to do** (in `pager/llama-pager.h`):
1. Detect the case: `output.weight` is among `g->others`.
2. In `plan_budget`, leave `token_embd` out of the kept tensors in that case, and reserve a small amount for it instead (say 16 MB: each token touches one row, about 2.3 KB, so roughly one page per distinct token).
3. In `handle_fault`, when the faulting span is that `token_embd`, serve only the faulting page (like the tripwire case), not an 8 MB chunk; otherwise every new token would read 8 MB.
4. Never evict it (it grows by about one page per distinct token, a few hundred KB per run), or drop it at the start of each token if you want a hard bound.
5. Leave 3B (no `output.weight`) exactly as it is.

**Check:** 8B under a limit with a budget: identical output; `[pager] budget` line shows more pinned layers than without the change; peak memory stays under the limit. 3B: same results as before (A3 numbers, within noise).

**Done when:** both checks pass; add a decision entry replacing D-41 for this case.

## T3. Fix the budget plan at 100%

**Why:** `plan_budget` always reserves the streaming buffer (2 x the largest layer), then pins what fits. The 3B weights are 1918 MB (1610 MB of layers + 308 MB of other tensors); pinning every layer as well as reserving the buffer needs 308 + 122 + 1610 = 2040 MB, so at a 100% budget it pins fewer and still streams and evicts some layers. The 100% runs should behave like no limit.

**What to do:** in `plan_budget`, if the budget covers all the weights (sum of all layers + other tensors), pin every layer and set no buffer (nothing is streamed).

**Check:** `LLAMA_PAGER_BUDGET_MB=1925` on 3B: `pinned 28 of 28`, `layers evicted: 0`, same speed as no budget.

## T4. Fix ranges read twice (O-12)

**Status 2026-12-01:** code done as described below (D-78), with `LLAMA_PAGER_DEDUP=0` to turn it off for the comparison. Measured in E20 (`results/e20_dedup/summary.txt`, D-80): with the fix the pager reads what it installs; 8B 1.28x faster with 1 worker, 1.05x with 3, 1.14x at 500 MB/s; all output identical.

**Why:** when a fault lands on a range that's still queued to load ahead (not yet being loaded), the fault reads it, and the queued job reads it again later. A3 measured 94.5 GB read for 76 GB installed with 1 worker, 85 GB with 2, 77 GB with 3.

**What to do:** in `handle_fault`, under the lock, after computing `[off, end)`: remove from `g->jobs` every job whose range lies inside `[off, end)`. Both use the same chunk grid within a piece, so a queued range is either inside the fault's range or doesn't overlap it.

**Check:** rerun A3's `on_w1` and `on_w2` (script `results/a3_ahead/a3.sh`): disk reads should drop to about 76 GB; time per token should improve or stay the same; output identical.

## T5. Baseline: llama.cpp with madvise/fadvise hints

**Why:** the proposal (D-03) compares against llama.cpp following the same pin-and-stream plan using only kernel hints, to show whether userfaultfd is really needed.

**Design (to finish):** keep llama.cpp's normal `mmap` of the file; at each layer start, tell the kernel what's next and what's done:
- **Knowing which layer is running:** llama.cpp has an evaluation callback, `cb_eval` (passed to the context in `common/common.cpp:1736`, installed with `ggml_backend_sched_set_eval_callback` in `src/llama-context.cpp:1537`). Graph tensors are named `<name>-<layer>` (`src/llama-context.cpp:2849`, e.g. `attn_norm-5`). My understanding of `ggml_backend_sched_compute_splits` (check it in `ggml/src/ggml-backend.cpp`): the scheduler calls the callback with `ask = true` for each node; if it returns true, everything up to that node is computed and the callback is called again with `ask = false`. So returning true only for each layer's first node (`attn_norm-<il>`) gives a call exactly when compute reaches layer `il`, at the cost of splitting each token's graph into about 30 pieces. Returning false for everything else keeps the rest batched.
- **At layer il:** `madvise(MADV_WILLNEED)` on the next streamed layer's pieces (from the layer map), and for the streamed layer that just finished, `madvise(MADV_DONTNEED)` (unmaps it) plus `posix_fadvise(POSIX_FADV_DONTNEED)` (drops it from the page cache, which is what's charged to the cgroup). Pinned layers: `mlock` them (needs a higher memlock limit, e.g. `systemd-run ... -p LimitMEMLOCK=infinity`), or leave them and see whether the kernel keeps them.
- **Where:** a small addition to our patch: set `params.cb_eval` when an environment variable such as `LLAMA_HINTS=1` is set (in `common_init_from_params`, or in `tools/completion`), with the layer map and budget plan reused from `llama-pager.h` (they only need the file descriptor).
- **Variants worth one run each:** whole-file `MADV_RANDOM` (no readahead) and `MADV_SEQUENTIAL`, as simple "hint" points.

**Check:** identical output; under the 1105 MB limit on 3B, compare with unmodified (1120 ms per token) and the pager (423). Record disk reads: the hints should cut them toward the pager's 76 GB if they work.

**Done when:** it runs reliably under the limits, its design is in `decisions.md`, and its overhead with no limit is measured.

## T6. Baseline: anonymous memory + swap

**Why:** the proposal's third baseline: weights in ordinary memory, with the kernel swapping them under the limit.

**What to do:**
- Run unmodified llama.cpp with `--load-mode none` (copies the weights into ordinary memory at load; at b11744 there is no `--no-mmap`) under the limit, with swap allowed: `systemd-run --user --scope -p MemoryMax=<limit> -p MemorySwapMax=infinity ...`.
- Swap space: the VCL machine has 2 GB (`/dev/dm-0`). It needs at least weights minus budget: 3B at 25% about 1.5 GB (fits), 8B at 25% about 3.5 GB. Add a swap file for 8B: `sudo fallocate -l 8G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`.
- Clear the page cache before each run, as for the others. Record `pswpin`/`pswpout` from `/proc/vmstat` with `pgpgin`.
- Load time will be long (the whole file is read into memory, then swapped out under the limit); report it separately from time per token.

**Caveat for the report:** swap is on the same virtual disk as the model.

## T7. Settings experiments (A5, A6, A7)

Same setup as A3 (`results/a3_ahead/a3.sh`), 3 rounds each, 3B at the 1105 MB limit:
- **A5, buffer size:** `LLAMA_PAGER_BUFFER=2/3/4`. With loading ahead, a buffer of 3 loads two layers ahead. The budget is fixed, so a bigger buffer means fewer pinned layers (the `[pager] budget` line shows it). O-5's simulation says this trade-off matters as much as placement.
- **A6, placement:** needs a new setting in `plan_budget`, e.g. `LLAMA_PAGER_PIN=spread|first`, where `first` pins layers 0..P-1. Spread is the current default (D-42).
- **A7, compute threads:** pager with `-t 3` vs `-t 4` (unmodified llama.cpp stays at its best, `-t 4`).

**Done when:** each has a `results/` folder and summary; the defaults are set from the results.

## T8. Grid script and result collector

**Why:** about 180 runs; they must be automatic, resumable, and saved the same way every time.

**What to write** (e.g. `scripts/run_grid.sh` and `scripts/collect.py`):
- Settings at the top: models, limits (25/50/75/100%), systems (unmodified, hints, swap, pager), runs per setting (5), `-n`, prompt.
- Per model: its non-weight memory and weights (from T1), so the script computes each budget and limit.
- For each round, shuffle the order of settings; before each run: `sync`, drop caches, read `/proc/vmstat`.
- Run each under `systemd-run --user --scope` with the right limit and swap setting, and `timeout` (e.g. 30 min) so a stuck run can't block the grid; record the exit code (137 = killed for memory).
- Save `results/grid/<model>/<pct>/<system>_r<k>.out|err`; skip runs whose files already exist, so the grid can be resumed after a dropped connection or a new reservation.
- `collect.py`: parse every `err` file into one CSV: model, limit, system, run, ms per token, prompt time, load time, MB read, peak memory, faults, evictions, exit code, output identical (`cmp` against the model's unlimited unmodified output).
- Start it with `nohup`; pilot with 1 run per setting first.

## T9. Run the full grid

2 models x 4 limits x 4 systems x 5 runs = 160 runs, plus unlimited unmodified and unlimited pager x 5 for each model = 180. Rough time: 6-10 hours, mostly 8B at 25% for unmodified and swap. Spread it over nights; copy results off VCL after each batch; commit them.

**Check after each batch:** every output identical; no unexpected exit codes; peak memory under each limit; the 3B 50% numbers close to A3.

## T10. Analysis and the report

**Charts and tables:**
- ms per token vs memory limit, one line per system, for each model (mean of 5 runs with error bars).
- Disk read per token vs limit: shows the core point. Under a limit the kernel re-reads the whole model every token (LRU evicts exactly what's needed next when the model is read in a loop); the pager reads only the streamed layers.
- Peak memory vs limit (all under the limit?).
- The step-by-step story on 3B at 50%: 1583 → 1334 → 842 → 733 → 715 → 423 ms per token (`results/README.md`, experiments 7-14), i.e. what each idea bought.
- Profiles before and after (`results/step3/profile`, `step5a`, `a2_workers`, `a3_ahead`): where the time went.
- Success test: 8B at 50%, speedup and identical output.

**Correctness beyond "Hello":** 3 prompts of different lengths, `-n 128`, identical output for every system and limit.

**Caveats to state:** VM, not bare metal; the VCL disk reads at 12-25 GB/s (`results/fio_vcl2`), much faster than an SSD, so these results reflect CPU and waiting costs more than disk speed; one context size (`-c 512`); greedy decoding.

---

## Open problems (if there's time, or as report material)

### P1. Overhead with no limit (O-7)
With no limit and no faults during generation, the pager has been slower than unmodified llama.cpp: about 63 ms per token unmodified, 68 with `--load-mode none` (ordinary memory), 71-105 with the pager. Part of it comes with anonymous memory in general. Needs 5-run measurements first; then candidates: page layout in physical memory, the worker threads (they should be asleep in `poll`), transparent huge pages (file mappings vs anonymous memory).

### P2. The copy in UFFDIO_COPY (O-10)
The biggest pager cost left is copying each chunk from the read buffer into the region (`_copy_from_user`, 14% of samples in A3's profile). Ways to avoid it:
- `UFFDIO_MOVE` moves pages instead of copying them (added in Linux 6.8; check `grep UFFDIO_MOVE /usr/include/linux/userfaultfd.h` on VCL). Read with O_DIRECT into an anonymous buffer, then move its pages into the region.
- Minor-fault mode: keep the weights in a memfd (shmem), read into it with O_DIRECT through a second mapping, and install pages with `UFFDIO_CONTINUE` (no copy). Eviction becomes `fallocate(PUNCH_HOLE)` on the memfd plus `MADV_DONTNEED`. A bigger change.
Either would be a good extension (O-6).

### P3. VM vs bare metal (O-2)
All numbers are from a VCL virtual machine whose disk is served at memory speed. E5 capped disk reads to imitate a slower disk: at 500 MB/s both systems are limited by the disk, and the pager's lead falls to the ratio of bytes read (1.63x, from 2.29x with no cap). A few key runs on bare metal would make the report stronger, if a machine is available.

### P4. Known race: a range loaded for a layer that was just evicted
**Status 2026-12-01:** code done as suggested below, for faults as well as loading ahead (D-79). The counter "ranges dropped after a late load" shows how often it acts. E20: mostly the double reads of T4 (515 per run at 500 MB/s with T4's fix off); with T4's fix on, 0-2.4 per run.

If a worker is loading a range (ahead or for a fault) while another worker evicts that layer, the pages are installed after the eviction and stay until the layer is evicted again (D-56, D-61). At most one chunk per worker; never seen in the counters. Fix if needed: after a loaded-ahead range finishes, check under the lock whether its layer is still in `g->loaded`, and if not, `madvise(MADV_DONTNEED)` that range (rounded inward).

### P5. Robustness
- **Memory headroom:** the worker read buffers (3 x 8 MB) count against the limit but not the budget. At 1105 MB the peak was 1083 MB. Check 8B and the 25% limits for margin; if a run is killed (exit 137), reduce the budget by the buffers.
- **Tripwires on another model:** they assume compute starts a layer at its first piece (`attn_norm`, true for Llama). On 8B, check `tripwire faults` ≈ pieces x passes and `MB loaded ahead` ≈ MB installed.
- **Longer prompts:** only a 2-token prompt has been tried. A long prompt (prefill in batches) touches each layer once per batch; check it still works and is faster.
- **Very small budgets:** below "other tensors + buffer" the model refuses to load (D-43), by design; say so in the report.

### P6. Huge pages (D-04)
The professor's idea, kept as a stretch goal: a small microbenchmark of a sequential sweep over 4 KB vs 2 MB pages, then maybe UFFDIO_COPY into a huge-page region.

---

## Where to look
- Current state and setup: `HANDOFF.md`.
- Every decision and the open ones: `decisions.md`.
- How the code runs: `flow.md`.
- Every experiment, with scripts and logs: `results/README.md`; the most complete example script is `results/a3_ahead/a3.sh`.
