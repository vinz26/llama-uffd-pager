# Project status and plan: what is done, what comes next

Written 2026-11-06, from all 8 Markdown files, the pager code, the git history and a look at the VCL machine in use that day. Status updated 2026-11-07.

## Status on 2026-11-07 (read this first)

**The main goal is met.** 8B at the 50% limit: pager 1729 ms per token, unmodified 4630, so **2.68x faster** (mean of 3 runs, identical output). All results are in `results/README.md`.

| Work | State |
|---|---|
| 8B model (T1) | Done: the layer map matches the separate checker (`results/layer_map_8b/`), and the sha256 is in `results/models_sha256.txt` |
| 100% budget fix (T3) | Done: every layer pinned, 0 evictions, on both models |
| Swap baseline (T6) | Done, as part of the grid |
| Grid script and collector (T8) | Done |
| Pilot | Done: 14 runs, `results/pilot/` |
| Grid | Done: all 84 planned runs plus 24 extra, 108 in total, all finished with identical output. `results/grid/` |
| `token_embd` on demand (T2) | Not done, and not needed for the goal |
| E2, side-by-side version run | **Done** on the new machine: 15 runs, all with identical output. The full pager is 2.63x faster than unmodified |
| E3, longer correctness runs | **Done** on the new machine: all 8 pager runs match unmodified llama.cpp byte for byte |
| E4, success test with 5 runs | **Done**: 8B at the 50% limit, 5 rounds, all identical: normal 3771, pager 1473 ms per token (2.56x), every round above 2x |
| E5, slower disk | **Done**: 3B at the 50% limit with disk reads capped: 2.29x with no cap, 1.63x at 500 MB/s, where the speedup equals the read ratio |
| E6, slower disk on 8B | **Done**: 8B at the 50% limit: 2.60x with no cap, 1.42x at 500 MB/s (again the read ratio). Under a cap the pager reads about 10% more |
| E7, 5 runs at other limits | **Done**: 8B at 25%: 1.99x (about 2x); 8B at 75%: 2.96x; 3B at 50%: 2.48x. All identical |
| E8, no-limit overhead | **Done**: no-limit runs are too noisy for means (OpenMP threads waiting on each other). Best runs: the pager costs about 11% on 3B, nothing measurable on 8B |
| P6, huge pages (the professor's idea) | **Done**: `LLAMA_PAGER_HUGE=1` merges memory that is never dropped into 2 MB pages with `MADV_COLLAPSE`. Works, output identical, but no gain on this VM |
| Compute threads (found in P6c) | With `-t 3` the pager does better at 50%: 8B 1264 vs 1473 ms with `-t 4`. Confirmed in one session by E9 and E11 |
| Charts | **Done**: `results/charts/`, made by `scripts/make_charts.py` |
| E9, headline in one session | **Done**: both models at 50%, each system at `-t 3` and `-t 4`, all 32 runs identical. Best vs best: **8B 3.15x, 3B 3.26x**; same threads (`-t 4`): 2.68x and 2.75x. `results/e9_headline/` |
| E10, correctness on new prompts | **Done**: 12 pager runs (2 models x 3 prompts x 2 limits), all identical to unmodified. `results/e10_prompts/` |
| E11, thread counts at the other limits | **Done**: 8B, 5 rounds, 30 runs identical. 25%: 2.21x best vs best (2.15x even slowest vs fastest); 75%: 4.10x. `results/e11_threads/` |
| Results summary | **Done**: `results.md`, the findings in plain language with limits (section 11) |
| Report | Not started |

**We lost access to the machine the grid ran on (`vclvm178-254`).** Its `/home` is gone, but everything on the network drive survived, including the grid. E2 and E3 were rerun on a new machine (`vclvm176-225`). Its unmodified output for both models, and its 3B pager output, match the old machine's byte for byte.

**All experiments are done. Next steps:**
1. Write the report, using `results.md` for the findings, `results/README.md` for the numbers and `results/charts/` for the figures.
2. Final read, then submit by November 10.

**The report must say:**
- The hints baseline wasn't built.
- Everything ran on VCL virtual machines, not the bare-metal Linux with an NVMe SSD the proposal planned. The VM's disk is very fast, so real disk costs are hidden. E5 capped disk reads instead: at 500 MB/s the pager's lead falls to 1.63x, the ratio of bytes read.
- Correctness testing is narrower than the proposal promised: the grid used one prompt, and E3 added 2 prompts for the pager at the 25% and 50% limits.
- The huge-page idea was tried (P6) and gave no gain on the VM; hugetlbfs and a 2 MB-aligned file layout weren't tried.
- Every main result uses `-t 4` on 4 vCPUs; with `-t 3` the pager does better (P6c), so the `-t 4` speedups understate it.
- Each grid setting has 3 runs, or 6 for some, not the 5 the proposal asks for. Only the success test (E4) has 5 runs.
- The pager is slower when memory isn't tight: 0.73x to 0.90x at 100% and no limit in the grid. E8 shows this is mostly noise; best against best, it costs about 11% on 3B and nothing measurable on 8B.
- 8B at the 25% limit is about 2x at the grid's settings (1.91x in the grid, 1.99x over 5 runs in E7), and clearly above 2x with each system at its best thread count (2.21x, E11).
- On a slower disk the lead shrinks to the read ratio (E5, E6): 1.63x on 3B and 1.42x on 8B at 500 MB/s. Under a cap the 8B pager reads about 10% more.
- E2 to E5 ran on a different machine from the grid. E5 ran as system units (needed for the disk cap), so compare its runs only with each other.
- E2's "first pager" is the current code with features turned off, not the original code.

## Deadline update: 4-day plan (follow this one)

**The deadline is November 10, 2026.** This section replaces the order and timeline in sections 6 and 7. Those sections assumed mid-December, so use them only for detail on a task.

### What we keep and what we cut

| Task | Decision | Why |
|---|---|---|
| 8B model (T1) | **Keep** | The success test depends on it |
| 100% budget fix (T3) | **Keep** | Small fix, and the 100% runs are wrong without it |
| Swap baseline (T6) | **Keep** | Needs no new code |
| Grid script and collector (T8) | **Keep, simple version** | Runs must be automatic and survive a dropped connection |
| Side-by-side version run | **Keep, 3 runs each** | Gives the report a clean "what each idea gained" table |
| `token_embd` on demand (T2) | **Maybe** | Do it only if the first 8B result is near or below 2x |
| Hints baseline (T5) | **Cut** | 2-3 days of work with open design gaps. The report must say it wasn't built |
| Ranges read twice (T4) | **Cut** | Wastes only 1.4 GB of 77 GB with 3 workers. Report it as a known issue |
| Settings experiments (T7) | **Cut** | Keep the current defaults (2-layer buffer, spread placement, `-t 4`) |
| Extras (P1-P6) | **Cut**, except P6 | Mention P1-P5 as future work. P6 (huge pages) was done afterwards and gave no gain (D-69) |

### The smaller grid

- 2 models x 4 limits (25/50/75/100%) x 3 systems (unmodified, swap, pager) x 3 runs = 72 runs.
- No-limit unmodified and no-limit pager x 3 runs x 2 models = 12 runs.
- **Total: 84 runs**, roughly 3-5 hours if the earlier estimate holds. A run that hits its time limit is reported as "too slow", not re-run.
- **What actually ran:** all 84, plus 3 more rounds (24 runs) of unmodified and pager at 100% and no limit, 108 in total. The grid took about 4.5 hours, and no run hit the time limit. The command for the extra rounds wasn't saved.
- Correctness: every grid run is compared with unmodified output. Add one longer run (`-n 128`, longer prompt) per model at the 50% limit. The report must say this is narrower than the proposal promised. `e3.sh` goes further than this: 2 prompts per model at the 25% and 50% limits.

### Schedule

| When | Work | Done when | Status on Nov 7 |
|---|---|---|---|
| **Fri Nov 6, tonight** | Setup, 3B check on this machine, 8B layer map, non-weight memory for both models, T3 fix | This machine's 3B number is recorded and the budgets are written down | Done, except no 8B layer-map check was saved |
| **Sat Nov 7, morning** | **First 8B result:** 50% limit, unmodified vs pager, 3 rounds. T2 only if needed | We know whether 2x is reached | Done on Nov 6: 2.48x, T2 not needed |
| **Sat Nov 7, afternoon** | Grid script, collector, swap setup, pilot of 1 run per setting | Pilot results look right | Done on Nov 6 |
| **Sat Nov 7, night** | Freeze the code and start the grid | Grid running detached with `nohup` | Done: the grid finished at 01:56 on Nov 7 |
| **Sun Nov 8** | Finish the grid, side-by-side run, longer correctness runs, charts | All results copied off VCL and committed | Done on Nov 7 |
| **Sun night - Mon Nov 9** | Write the report | Full draft finished | To do |
| **Tue Nov 10** | Final read, fill gaps, submit | Submitted | To do |

Everything must run on one VCL reservation if possible, so keep this machine until the grid ends and copy results off after every batch.

### Risks to watch

- **Memory limit command:** `systemctl --user` failed in one shell on the old machine ("Failed to connect to bus"), and every experiment uses `systemd-run --user`. It worked for the whole grid, and a short test worked on the new machine. The fallback is `sudo systemd-run --scope`.
- **8B misses 2x:** this didn't happen at the 50% limit (2.68x). At the 25% limit it reached 1.91x, which isn't the success test but must be reported.
- **VCL machine lost mid-work:** this happened (see the status above). Copy results to the drive after every run, and check the current reservation's end time before starting long runs.

## 1. The short version

- **The pager is built and works on both models.** At the 50% limit it is 2.68x faster than unmodified llama.cpp on 8B and 2.48x on 3B, and the generated text is identical.
- **The main goal is met.** The proposal asks for at least 2x on the **8B** model at the 50% limit.
- **All experiments and charts are done.** The report is what's left.

Sections 2 and 3 explain the project. Sections 5 to 10 were written before the deadline moved to November 10, and are kept for the detail on each task. Where they disagree with the status at the top of this file, the status is right.

## 2. The project in plain words

When a model is bigger than the memory it may use, Linux keeps throwing out the part of the model that is needed next. So almost the whole model gets re-read from disk for every token.

Our pager takes over this job using a Linux feature called `userfaultfd`. It knows the order in which layers are used, so it can make better choices. llama.cpp's compute code doesn't change.

| Word | Meaning |
|---|---|
| Weights | The model's numbers, stored in the GGUF file |
| Layer | One block of weights. Every token uses all layers, in order |
| Memory limit | The total memory the program may use, enforced by Linux (cgroup) |
| Budget | The part of the limit that weights may use |
| Pinned layer | Always kept in memory, never re-read |
| Streamed layer | Loaded just before use, dropped right after |
| Loading ahead | Loading the next layer while compute works on the current one |
| Tripwire | One page left out on purpose. When compute touches it, the pager knows that layer has started |
| Baseline | Another way of running the model, used for comparison |
| The grid | The full set of tests: every model x limit x system |

## 3. What is done

### The pager (all 5 parts from the proposal)

| Part | What it does | State |
|---|---|---|
| 1. Model region | Serves weights from our own code when llama.cpp touches them | Done |
| 2. Layer map | Finds each layer's bytes in the file; checked against a second, separate reader | Done. The check against the second reader is saved for 3B only |
| 3. Budget split | Keeps non-layer tensors, pins evenly spread layers, streams the rest through a 2-layer buffer | Done |
| 4. Tripwires | Tell the pager when compute reaches a layer | Done |
| 5. Loading and eviction | Direct reads, 3 worker threads, 8 MB reads, loading ahead, dropping finished layers | Done |

### What each idea gained (3B, 50% limit, 1105 MB)

These numbers come from separate experiments on an earlier machine, so they can't be compared directly with the grid. E2 is the clean side-by-side version of this table.

| Version | ms per token | Compared with unmodified |
|---|---|---|
| Unmodified llama.cpp (A3 run) | 1120 | 1.00x |
| First pager (page cache, 256 KB reads, 1 thread) | 1583 | slower |
| + direct reads (O_DIRECT), 8 MB | 733 | about 1.5x |
| + 3 worker threads | 715 | about 1.5x |
| **+ loading ahead with tripwires** | **423** | **2.65x** |

The pager also reads 40% less from disk: 76 GB per run against 127 GB.

### Other work already done
- Full setup script (`setup.sh`), so a fresh VCL machine can be rebuilt.
- 17 experiments saved in `results/`, each with logs and scripts. Later ones also keep the exact pager code they ran with.
- Design notes: `decisions.md` (every choice and why), `flow.md` (how the code runs), `HANDOFF.md`, `NEXT_TASKS.md`.
- Grid script and collector (`scripts/run_grid.sh`, `scripts/collect.py`), the 100% budget fix, the swap baseline, and the 8B and grid results.

## 4. What is not done

| Area | Missing |
|---|---|
| Fixes | Some ranges get read twice (T4, cut). 8B's `token_embd` takes about 280 MB of budget (T2, not done) |
| Baselines | The madvise/fadvise hints baseline wasn't built (cut) |
| Testing | The grid has only one prompt ("Hello", 2 tokens) and 3 runs per setting, or 6 for some. The proposal asks for 5. E3 adds 2 longer prompts, for the pager only |
| Report | Not started |

## 5. Problems I found in the current plan

These aren't in `NEXT_TASKS.md`. The plan in section 6 already allows for them.

1. **This is a different machine.** This one is `vclvm178-254` with kernel 6.8.0-54. The results came from `152.7.177.151` with kernel 6.8.0-147. `results/README.md` says not to compare absolute numbers across machines, so the 423 ms figure may not repeat here.
2. **A grid spread over several reservations could mix machines.** T8 plans to resume on a new reservation, and each reservation can be a different machine. Each run should record its machine, and each model should finish on one machine, or at least re-run its unmodified baseline there.
3. **The "what each idea gained" table mixes separate experiments.** Unmodified llama.cpp itself ranged from 1024 to 1120 ms between experiments, about 9%. The report needs one clean re-run of all versions, side by side. The existing settings can already switch most of these ideas on and off.
4. **A bigger buffer breaks the 3B 25% test.** At 25% the budget is about 481 MB. Non-layer tensors (308) + 2 layers (122) = 430 MB, so it fits but leaves room for no pinned layers. With a 3-layer buffer it needs 491 MB and the model refuses to load. If A5 picks a bigger buffer, that test needs its own setting.
5. **The 143 MB non-weight figure is out of date.** It was measured on older code, before the 3 x 8 MB read buffers. Peak memory at 1105 MB already reaches 1083 MB, so the margin is small. Measure again with the current code, for both models, before setting the grid limits.
6. **The 180-run estimate leaves out the correctness check.** T10 wants 3 prompts at `-n 128` for every system and limit. That is 96 more long runs, perhaps another 6-10 hours (my rough guess). Plan for it or cut it down.
7. **The hints baseline (T5) design has gaps.** The callback runs in `common/`, but it needs the address of llama.cpp's mapping, which is private to `llama-mmap.cpp`. A second mapping wouldn't work, because `madvise(DONTNEED)` only affects the mapping it's called on. Also, `llama-pager.h` is meant to be included by one file only (D-20). A second include gets its own separate copy of the pager's state, so it would have to set that copy up itself.
8. **The T3 fix needs care at exact 100%.** The fix must run before the "budget too small" check. If 100% is defined as the 1918 MB of tensors, rounding could leave the budget just short, so round up.
9. **Tuning only on 3B may not suit 8B.** T7 picks settings on 3B, but 8B's layers are larger. Add one buffer-size check on 8B.

One thing checked and found fine: T4's idea that a queued range is either fully inside a fault's range or doesn't overlap it matches the code (`queue_layer` and `handle_fault`).

## 6. What to do next, in order

T numbers match `NEXT_TASKS.md`, which has the fine detail. Steps with no T number are new.

### Stage A: get ready (first week)

**Step 1. Set up this machine** (about 15 minutes, new step)
- Run `bash setup.sh` inside `tmux`, then the checks in `HANDOFF.md` section 2.
- Build in `~/llama.cpp`, not on the network drive.
- Save the machine details as a new `results/environment_*.txt` and add it to the machine table.
- Done when: output is `IDENTICAL` and the 1105 MB run reports a time per token. If it's far from 420 ms, record the new number as this machine's starting point.

**Step 2. Prepare the 8B model** (T1, half a day)
- Download it, record its sha256, and check its layer map with `tests/check_layer_map.py`.
- Check that output is identical with no budget.
- Measure non-weight memory for 8B, and again for 3B, with the current code.
- Decide what "the weights" means for percentages (O-14). I suggest the whole file, as the 3B runs have used so far.
- Done when: the map matches, the output is identical, and the budgets and limits are saved in `results/`.

**Step 3. Fix the 100% budget** (T3, 1 hour)
- In `plan_budget`, if the budget covers all weights, pin every layer and use no buffer.
- Done when: 3B shows `pinned 28 of 28` and `layers evicted: 0`.

**Step 4. Stop reading ranges twice** (T4, half a day)
- In `handle_fault`, under the lock, remove queued jobs that lie inside the range about to be read.
- Done when: re-running A3's 1 and 2 worker cases reads about 76 GB, with identical output.

**Step 5. Load 8B's `token_embd` on demand** (T2, 1 day)
- Only when the model has a separate `output.weight`. Serve one page at a time and reserve a small amount for it (about 16 MB).
- Leave 3B unchanged.
- Done when: 8B pins more layers and stays under its limit with identical output, and 3B's numbers are unchanged within noise.

**First real answer:** run 8B at the 50% limit, unmodified against pager, 3 rounds. This shows early whether the 2x goal is in reach, while there is still time to react.

### Stage B: build the comparisons (second week)

**Step 6. Swap baseline** (T6, half a day)
- Do this first because it's the easy one and needs no new code.
- Use `--load-mode none` with swap allowed. 8B needs an extra swap file, because this machine has only 2 GB.
- Report load time separately from time per token.

**Step 7. Hints baseline** (T5, 2-3 days)
- First settle the gaps in problem 7, and write the design in `decisions.md`.
- Add a small function in the patch that gives the callback the mapping's address and the layer plan. Confirm that the first graph node of each layer really is `attn_norm-<il>`.
- Done when: it runs reliably under the limits with identical output, and its overhead with no limit is measured.

**Step 8. Stress checks** (P5, half a day)
- A long prompt, checks that tripwires fire correctly on 8B, and memory margin at the 25% limits.
- Done when: both models pass at 25%. A run killed for memory (exit 137) means the budget must also leave room for the read buffers.

**Step 9. Settings experiments** (T7, 1 day)
- A5 buffer size, A6 pinned-layer placement, A7 compute threads. Add one buffer check on 8B.
- Set the defaults from the results, keeping problem 4 in mind.

### Stage C: the big run (third and fourth weeks)

**Step 10. Grid script and collector** (T8, 1-2 days)
- As described in T8, and also record the machine name and kernel with every run.
- Do a pilot with 1 run per setting and check the results by hand.

**Step 11. Freeze the code** (new step)
- Commit and tag the pager version. Every grid run must use this exact code. Any later fix means re-running the affected tests.

**Step 12. Run the grid** (T9, 1-2 days, mostly machine time)
- 2 models x 4 limits x 4 systems x 5 runs, plus the no-limit runs: about 180 in total.
- Copy results off VCL after every batch and commit them.
- Check each batch: output identical, no unexpected exit codes, peak memory under the limit.

**Step 13. Side-by-side version run** (new step, a few hours)
- Run each version from the table in section 3 on 3B at 50%, 5 runs each, in one session. This fixes problem 3.

**Step 14. Correctness run** (from T10)
- 3 prompts at `-n 128`. To save time, run it once per system and limit.

### Stage D: the report (from about December 1)

**Step 15. Charts and report** (T10, 1-2 weeks)
- Time per token against memory limit, one line per system, with error bars.
- Disk read per token against limit. This shows the core idea best.
- Peak memory against limit.
- What each idea gained (from step 13), and before-and-after profiles.
- The success test: 8B at 50%, speedup and identical output.
- Caveats to state: a VM, not bare metal; the virtual disk reads at 12-25 GB/s, far faster than a real SSD; one context size; greedy decoding.

## 7. Suggested timeline

| Dates | Work |
|---|---|
| Nov 7-13 | Stage A, ending with the first 8B result |
| Nov 14-20 | Stage B |
| Nov 21-27 | Grid script, pilot, code freeze. Thanksgiving is Nov 26, so leave slack |
| Nov 28-Dec 4 | Grid, side-by-side run, correctness run |
| Dec 1 to deadline | Report, overlapping with the end of the grid |

This leaves little spare time. If it slips, cut in this order: the 5 runs per setting down to 3, then the 25% limit on 8B. Never cut the 8B 50% result or the identical-output check.

## 8. Decisions for the team

1. **What is the exact deadline?** The notes only say "mid-December" (O-4). The timeline depends on the real date.
2. **Who does what?** Vineeta and Smruthi could split this, for example code fixes and baselines for one, grid and charts for the other.
3. **Ask the professor about bare metal?** (O-2) Even a few runs on a real SSD would make the report stronger, because the VCL disk hides disk costs. Worth asking this week.
4. **What if 8B misses 2x?** Report it honestly with the reasons. The first 8B result in Stage A gives early warning, and there would be time to tell the professor.
5. **Which extra to add, if time allows?** (O-6) My suggestion:
   - The huge-page microbenchmark (P6), because the professor asked about it and it's small.
   - Then `UFFDIO_MOVE` (P2), which could remove the largest remaining pager cost. Its name is in this machine's kernel headers, but it hasn't been tried.
   - Leave the others (P1, P3, P4) as report notes unless they become a problem.

## 9. Files this work will touch

| File | Change |
|---|---|
| `pager/llama-pager.h` | `plan_budget` (T2, T3, placement setting), `handle_fault` (T2, T4) |
| `pager/apply_pager_patch.py` | Hooks for the hints baseline (T5) |
| `scripts/run_grid.sh`, `scripts/collect.py` | New (T8). Reuse the `run()` function in `results/a3_ahead/a3.sh` as the starting point |
| `results/` | One new folder per experiment, plus new rows in `results/README.md` |
| `decisions.md`, `flow.md`, `HANDOFF.md`, `README.md` | Updated in the same commit as each change |

## 10. How we'll know it's working

- **Every code change:** output compared with `cmp` against unmodified llama.cpp, then the checks in `HANDOFF.md` section 2.
- **Layer map on any new model:** `tests/check_layer_map.py` must match the pager's map.
- **No slowdown on 3B:** after T2-T4, a 3B run under the limit stays close to this machine's starting number from Step 1.
- **Project finished when:** 8B at the 50% limit has a measured speedup from 5 runs, output is identical across all systems and limits, peak memory stays under each limit, and the report is written.
