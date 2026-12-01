# Results index

Every experiment run so far, in order, with where its files are. Use this as the starting point for the report. The latest experiments (E9 headline in one session, E10 new prompts, E11 thread counts at other limits) are in `../results.md`, with files in `e9_headline/`, `e10_prompts/` and `e11_threads/`.

**Model** for experiments 1-14: `Llama-3.2-3B-Instruct-Q4_K_M.gguf` (2,019,377,696 bytes, sha256 `6c1a2b41…c728ff`, see `environment_vcl_152.7.177.151.txt`). Experiments 15-20 add `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` (4,920,739,232 bytes, sha256 `7b064f58…3557c`, checked on VCL-4; both checksums in `models_sha256.txt`).
**llama.cpp**: tag b11744, CPU only, built with OpenMP, `GGML_NATIVE=ON`, Release.
**Common flags** unless noted: `-no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello`.
**"IDENTICAL"** means the generated text (stdout) is byte-for-byte the same as unmodified llama.cpp with the same flags.

## Machines

| Name | Used for | Details |
|---|---|---|
| VCL-1 | baseline, fio, milestones 1-2 (2026-10-19 to 10-22) | KVM VM, kernel 6.8.0-54, 4 CPUs, 7.8 GB, no swap. Details in `../RUNLOG.md` section 1. No longer available. |
| VCL-2 `152.7.177.151` | milestone 3 to A3 (2026-10-29 to 11-01) | KVM VM, Ubuntu 24.04.5, kernel 6.8.0-147, Intel Xeon (Icelake) 4 vCPUs, 7.8 GiB, 2 GB swap, virtio disk (512 B blocks), ext4. Full details: `environment_vcl_152.7.177.151.txt`. |
| VCL-3 `vclvm178-254` | E1, pilot, grid (2026-11-06 to 11-07) | Kernel 6.8.0-54, 4 threads used. Other details weren't saved. No longer available: access was lost, and its `/home` with it. |
| VCL-4 `vclvm176-225` | 8B layer-map check, E2 to E8 (2026-11-07 to 11-08) | Kernel 6.8.0-54, Intel Xeon (Skylake) 4 vCPUs, 7.8 GiB, 2 GB swap. Unmodified output for both models, and 3B pager output, match VCL-3 byte for byte. |
| VCL-5 `vclvm177-159` | E9 to E11 (2026-11-09) | See `e9_headline/prep_vm177.log`. |
| VCL-6 `vclvm176-216` (`152.7.176.216`) | E12 onward (from 2026-11-17) | Ubuntu 24.04.5, kernel 6.8.0-149, Intel Xeon (Icelake, **with AVX-512**) 4 vCPUs, 7.8 GiB, 2 GB swap; MGLRU on, THP `madvise`, swappiness 60; avahi masked. Faster than the earlier VMs (8B unmodified at 50%: about 2300 ms per token vs 3800 on VCL-5), but outputs match the grid's byte for byte. Full details: `environment_vcl_152.7.176.216.txt`. |
| VCL-7 `vclvm177-150` (`152.7.177.150`) | E20 (from 2026-12-01) | Ubuntu 24.04.5, kernel 6.8.0-149, Intel Xeon (Icelake, with AVX-512) 4 vCPUs, 7.8 GiB, 2 GB swap; the same type as VCL-6; avahi masked. Full details: `environment_vcl_152.7.177.150.txt`. |

## Experiments

| # | Date | Machine | What | Code | Key result | Files |
|---|---|---|---|---|---|---|
| 1 | 10-19 | VCL-1 | Baseline: unmodified llama.cpp, no limit vs 1.2 GB limit (no `--no-repack`) | unmodified | 15.19 vs 0.96 tokens/s (16x slower); about 2 GB read per token | `baseline/` |
| 2 | 10-19 | VCL-1 | fio disk speed, one read at a time | - | 4 MB reads 8398 MiB/s, 256 KB 2372 MiB/s (VM disk, probably host-cached) | `../RUNLOG.md` §4 |
| 3 | 10-19 | VCL-1 | Milestone 1: `tests/pager_test.c` (64 MB file, 256 KB chunks) | commit `b7f947f` | 512 faults, 0 bad pages, faults recur after MADV_DONTNEED: PASS | `../RUNLOG.md` §5 |
| 4 | 10-22 | VCL-1 | Milestone 2: llama.cpp on the pager, no limit | commit `b7f947f` | IDENTICAL; 7675 faults, 1918 MB; 15.61 tokens/s (unmodified 15.19); peak memory 2.0 GB (no second copy) | `milestone2/`, `../RUNLOG.md` §6 |
| 5 | 10-29 | VCL-2 | Milestone 3: layer map vs gguf-py's reader | see note A | map SAME (31 lines); every tensor inside exactly one piece of its own layer; 30 shared pages; IDENTICAL; faults unchanged | `milestone3/` |
| 6 | 10-29 | VCL-2 | Step 3, tests 1-2: budget off / 962 MB budget, no limit | `step3/llama-pager.h` (note B) | IDENTICAL both; budget: peak memory 2060 → 1025.5 MB, 1298 evictions, 780 ms per token | `step3/` |
| 7 | 10-29 | VCL-2 | Step 3, test 3: normal vs pager under a 1105 MB limit | `step3/llama-pager.h` | IDENTICAL; normal 1054 ms per token (127 GB read), pager 1583 (76 GB read) | `step3/` |
| 8 | 10-29 | VCL-2 | Step 3, test 4: pager read size 1 MB / 4 MB under the limit | `step3/llama-pager.h` | 1486 / 1403 ms per token; 15x fewer faults, only 11% faster | `step3/` |
| 9 | 11-01 | VCL-2 | Profile of step 3 under the limit (perf), and 3 vs 4 compute threads | `step3/llama-pager.h` | handler thread busy almost all the time, 56% of it page-cache work from pread; 1.6 of 4 CPUs used. `-t 3`: pager 1429, normal 1304 | `step3/profile/` |
| 10 | 11-01 | VCL-2 | Step 5a: O_DIRECT reads under the limit, 256 KB / 1 MB / 4 MB, plus profile | `step5a/llama-pager.h` | IDENTICAL; normal 1024 ms per token; pager 1334 / 1169 / **842 (1.22x faster than normal)**; pread work gone from the profile | `step5a/` |
| 11 | 11-01 | VCL-2 | A1: read size 4 / 8 / 16 MB with O_DIRECT, 3 rounds | `a1_chunk/llama-pager.h` (= step 5a) | IDENTICAL; means: normal 1088, 4 MB 834, **8 MB 733 (1.48x)**, 16 MB 747 → default 8 MB | `a1_chunk/` |
| 12 | 11-01 | VCL-2 | A2: worker threads 1 / 2 / 3 / 4, 8 MB reads, 3 rounds, plus profiles | `a2_workers/llama-pager.h` | IDENTICAL; means: normal 1056, 1 worker 807, 2: 748, **3: 715 (1.48x)**, 4: 729 → default 3; UFFDIO_COPY's copy is now the main cost | `a2_workers/` |
| 13 | 11-01 | VCL-2 | fio: O_DIRECT read speed of the model file | - | 12 GB/s (8 MB, one at a time), about 25 GB/s (several at once): the disk isn't the limit | `fio_vcl2/` |
| 14 | 11-01 | VCL-2 | A3: loading ahead with tripwires, off vs on, on with 1-4 workers, 3 rounds, plus profile | `a3_ahead/llama-pager.h` | IDENTICAL; means: normal 1120, ahead off 749, on with 1 worker 770, 2: 497, **3: 423 (2.65x)**, 4: 428 | `a3_ahead/` |
| 15 | 11-06 | VCL-3 | E1: first 8B result, unmodified vs pager at the 50% limit (2525 MB), 3 rounds | `e1_8b/llama-pager.h` (note C) | IDENTICAL; means: normal 4863, pager 1962 (2.48x); 208 vs 131 GB read | `e1_8b/` |
| 16 | 11-06 | VCL-3 | Pilot: 1 run per setting, both models, 25% / 100% / no limit | `pilot/llama-pager.h` | 14 runs, all IDENTICAL; 100% budget: all layers pinned, 0 evictions on both models | `pilot/` |
| 17 | 11-06 to 11-07 | VCL-3 | **The grid:** both models, 25 / 50 / 75 / 100% and no limit, unmodified, swap and pager | `grid/llama-pager.h` | 108 runs, all IDENTICAL, all exit 0; **8B at 50%: 2.68x**. Table below | `grid/` |

| 18 | 11-07 | VCL-4 | 8B layer map vs gguf-py's reader | `grid/llama-pager.h` | map SAME (36 lines); every tensor inside exactly one piece of its own layer; 36 shared pages | `layer_map_8b/` |
| 19 | 11-07 | VCL-4 | **E2:** what each idea gained, all versions side by side, 3B at the 50% limit (1128 MB), 3 shuffled rounds | `grid/llama-pager.h` (note D) | IDENTICAL; means: normal 1832, first 2394, + O_DIRECT 8 MB 1075, + 3 workers 1112, **+ loading ahead 697 (2.63x)**; 127 vs 76 GB read | `e2_versions/` |
| 20 | 11-07 | VCL-4 | **E3:** correctness with 2 other prompts (one long, `-b 64`), 128 tokens, both models, pager at the 25% and 50% limits | `grid/llama-pager.h` | all 8 pager runs IDENTICAL to unmodified with no limit | `e3_correctness/` |
| 21 | 11-07 | VCL-4 | **E4:** the success test with 5 runs: 8B at the 50% limit (2525 MB), unmodified vs pager, 5 rounds in alternating order | `grid/llama-pager.h` | IDENTICAL, all exit 0; means: normal 3771 ± 135, pager 1473 ± 115 (**2.56x**); every round 2.28x-2.80x, slowest pager vs fastest normal 2.24x; 203 vs 129 GB read; peak memory 2.46 / 2.09 GiB | `e4_8b_5runs/` |
| 22 | 11-07 | VCL-4 | **E5:** slower disk: 3B at the 50% limit (1128 MB), unmodified vs pager, disk reads capped at none / 2000 / 500 MB/s, 3 shuffled rounds | `grid/llama-pager.h` (note E) | IDENTICAL, all exit 0; speedup 2.29x / 2.27x / **1.63x**. At 500 MB/s both sit at the cap, and the speedup equals the read ratio (124 vs 76 GB). Table below | `e5_slow_disk/` |
| 23 | 11-07 to 11-08 | VCL-4 | **E6:** E5 on 8B: 8B at the 50% limit (2525 MB), unmodified vs pager, reads capped at none / 1000 / 500 MB/s, 3 shuffled rounds | `grid/llama-pager.h` (note E) | IDENTICAL, all exit 0; speedup 2.60x / 1.62x / **1.42x**, again equal to the read ratio at 500 MB/s. Under a cap the pager reads more: 128 / 134 / 141 GB. Table below | `e6_8b_slow_disk/` |
| 24 | 11-08 | VCL-4 | **E7:** 5 runs at the other limits: 8B at 25% (1352 MB) and 75% (3698 MB), 3B at 50% (1128 MB), unmodified vs pager, 5 rounds in alternating order | `grid/llama-pager.h` | IDENTICAL, all exit 0; means: **8B 25%: 4022 vs 2026 (1.99x)**, rounds 1.79x-2.09x; 8B 75%: 3231 vs 1090 (2.96x); 3B 50%: 1967 vs 792 (2.48x). Table below | `e7_5runs/` |
| 25 | 11-08 | VCL-4 | **E8:** no limit: unmodified vs unmodified with `--load-mode none` ("anon") vs pager, both models, 5 shuffled rounds, then perf record and perf stat on 3B | `grid/llama-pager.h` | IDENTICAL, all exit 0; very noisy (3B unmodified 110-287 ms). Best runs: 3B 110 / 108 / 122, 8B 242 / 244 / 244. Slow runs spend 35-41% of CPU spinning in OpenMP. Table below | `e8_overhead/` |
| 26 | 11-08 | VCL-4 | **P6 microbenchmark** (the professor's page-layout question): `tests/page_layout_bench.c` sweeps 2 GB in order, as a matrix-vector product reads weights, with 1 and 4 threads; 5 layouts, 5 shuffled rounds | - | 1 thread: huge pages 8.24 GB/s vs 7.43 for 4 KB pages (+11%); 4 threads: all about 35-38 GB/s (memory bandwidth), scattered 4 KB pages 27.7. `MADV_COLLAPSE` works on a userfaultfd region, but often fails for lack of free 2 MB blocks | `p6_page_layout/bench.log` |
| 27 | 11-08 | VCL-4 | **P6b:** `LLAMA_PAGER_HUGE=1` vs pager vs unmodified; no limit with `-t 4` and `-t 3` (5 rounds), 50% limit with `-t 4` (3 rounds) | `p6_page_layout/p6b/` code (note F) | IDENTICAL, all 78 exit 0; 958 of 962 (3B) and 2226 of 2346 (8B) blocks became huge pages. No limit, `-t 3`: 3B 150 / 156 / 154, 8B 334 / 325 / 325 (unmodified / pager / huge): no gain. `-t 4` too noisy to compare | `p6_page_layout/p6b/` |
| 28 | 11-08 | VCL-4 | **P6c:** the 50% limit again with `-t 3`, 5 shuffled rounds, final huge-page code | `p6_page_layout/p6c/llama-pager.h` | IDENTICAL, all 30 exit 0; 3B: 2020 / **546 (3.70x)** / 549; 8B: 4407 / **1264 (3.49x)** / 1331 (0.95x of the pager). Huge pages give no gain; **3 threads help the pager.** Table below | `p6_page_layout/p6c/` |
| 29-31 | 11-09 | VCL-5 | E9 headline, E10 new prompts, E11 thread counts at other limits | see `../results.md` | see `../results.md` | `e9_headline/`, `e10_prompts/`, `e11_threads/` |
| 32 | 11-17 | VCL-6 | **E12:** the split source (D-70) against E9's header-only code, same machine and session (D-71). No limit, both models, one run each; then 50% limit, unmodified `-t 4` vs old pager `-t 3` vs new pager `-t 3`, 5 shuffled rounds per model | old: `e12_split_check/old_e9_header/`; new: `e12_split_check/llama-pager.{h,cpp}` | IDENTICAL, all 36 exit 0, and all match the grid's outputs. **New = old within noise:** 8B 771 vs 782 ms (−1.3%, Welch t −0.66), 3B 337 vs 328 (+2.6%, t 1.05); same reads (8B 135.5 GB, 3B 76.1 GB) and peak memory. Best vs best: 8B **3.00x**, 3B **3.23x** (E9: 3.15x, 3.26x) | `e12_split_check/` (`summary.txt`) |
| 33 | 11-17 | VCL-6 | **E13:** eviction trace (D-72): bpftrace on the page-cache add/delete tracepoints for the model file, unmodified llama.cpp, 16 tokens; 3B at 50% and 75%, 8B at 50%; plus `LLAMA_HINTS=sequential` (3B, 8B) and `random` (3B) at 50%; each repeated untraced | `e13_evict_trace/llama-pager.{h,cpp}` (hints build) | All 12 outputs IDENTICAL (prefix of the 64-token reference). **Unmodified re-reads the whole model every pass (17.0-17.9x the weights in 18 passes), at 50% and 75%; every layer is evicted between uses, in exactly the order it was read (rank correlation 1.000).** At 75% the eviction just comes later (about 250 ms before reuse). **With `MADV_SEQUENTIAL` or `MADV_RANDOM` Linux keeps a fixed half of the file and never re-reads it** (3B layers 3-9 and 20-27; 8B 19-31 and 9): 10.2x and 8.8x the weights. Tracing costs 3-27% | `e13_evict_trace/` (`summary.txt`, `runs/*.png`) |
| 34 | 11-17 | VCL-6 | **E14:** the hints baseline (D-73): unmodified, `cb`, `random`, `sequential`, `pin` and `stream` hints, and the pager, at the 50% limit, both models, 3 shuffled rounds (60 runs) | `e14_hints/llama-pager.{h,cpp}` | IDENTICAL, all 60 exit 0. Over unmodified `-t 4` (8B / 3B): **`sequential` alone 2.01x / 1.97x** (reads 101 / 68 GB, less than the pager); full hints `stream -t 3` 2.15x / 2.08x; `pin` 1.59x / 1.51x; `random` 0.34x / 0.32x; callback alone 1.03x / 0.98x; **pager `-t 3` 3.10x / 3.23x, 1.44x / 1.55x faster than the best hint** | `e14_hints/` (`summary.txt`) |
| 35 | 11-17 | VCL-6 | **E16:** the proposal's lower bound (D-75): fio on the model file (8 MiB reads; O_DIRECT 1 and 3 jobs, buffered 1 job) and compute time with no limit (`-t 3`/`-t 4`, both models, 5 rounds) | `e16_lower_bound/llama-pager.{h,cpp}` | fio O_DIRECT 14.5 GB/s (1 job), 25.0 GB/s (3 jobs), buffered 1.9 GB/s. Bound = max(compute, streamed ÷ read speed): 3B 87 ms, 8B 202 ms per token; **the pager (E14) is at 3.9x (3B) and 3.8x (8B) the bound**, so most of its time is neither compute nor disk transfer | `e16_lower_bound/` (`summary.txt`) |
| 36 | 11-17 | VCL-6 | **E17:** correctness of the final code on the 5 prompts of E3 and E10, 128 tokens: per model and prompt, unmodified with no limit (reference), pager at 25% and 50%, `LLAMA_HINTS=stream` at 50%; long prompts in 3 and 8 batches; all `-t 4` | `e17_correctness/llama-pager.{h,cpp}` | **All 30 pager and hints runs IDENTICAL to the reference**, and all 40 runs (references included) match E3/E10's references from earlier machines byte for byte; all exit 0. Single runs, so speed only for orientation: pager 50% about 1.4x faster than `stream` 50% at `-t 4` | `e17_correctness/` (`summary.txt`) |
| 37 | 11-17 | VCL-6 | **E15:** time spent waiting in page faults (D-76): bpftrace on `handle_mm_fault()` of llama-completion, 50% limit, both models, unmodified `-t 4`, `sequential` `-t 4`, `stream` `-t 3`, pager `-t 4` and `-t 3`, 2 shuffled rounds (20 runs) | `e15_fault_wait/llama-pager.{h,cpp}` | IDENTICAL, all 20 exit 0. Share of each compute thread's time spent in faults: **unmodified 84-85%** (7.2 M faults per 8B run), `sequential` 76-77%, `stream` 70%, **pager 26-34% at `-t 3`** (13-21% at `-t 4`), with about 1% as many faults; nearly all its fault time is 4-7 thousand waits of 1-16 ms for an 8 MB read. Fault waits are only about a third of the pager's time | `e15_fault_wait/` (`summary.txt`) |
| 38 | 11-17 | VCL-6 | **E18:** pinned layers spread (default) vs bunched at the front or back, `LLAMA_PAGER_PIN` (D-74), same budget; pager `-t 3`, both models at 50% and 75%, 5 shuffled rounds (60 runs) | `e18_pin_place/llama-pager.{h,cpp}` | IDENTICAL, all 60 exit 0. **At 75% spreading is faster: 8B 1.11x (Welch t 5.5), 3B 1.07x (t 4.1)** over the better bunched plan; at 50% 8B 1.04x (t 3.0), 3B 1.01x (no difference). Bunched plans read more (8B 75%: 77 vs 72 GB), probably ranges read twice (inferred). Spreading never worse, so the default (D-42) stands | `e18_pin_place/` (`summary.txt`) |
| 39 | 12-01 | VCL-7 | **E19:** the final grid (D-77, rerun as D-81): unmodified, swap, `sequential`, `stream`, pager `-t 4` and `-t 3`; 25/50/75/100% and no limit; both models; 5 shuffled rounds (swap 3), 264 runs. Runs after E20 (`queue_e20_e19.sh`). A first, incomplete run on VCL-6 (2026-11-17) was erased; its files are in git, commit b328272 | `e19_final_grid/runs/llama-pager.{h,cpp}` (with D-78, D-79) | 264/264 IDENTICAL. Below 100%, pager `-t 3` is fastest at every limit: over unmodified 8B 2.34x / 3.19x / 4.59x, 3B 2.54x / 3.27x / 5.10x at 25 / 50 / 75%, and 1.52-1.60x over the full hints baseline. Swap slowest everywhere. At 100% and no limit, pager `-t 4` within 2% of unmodified (3B no limit 6%) | `e19_final_grid/` |
| 40 | 12-01 | VCL-7 | **E20:** the fix for ranges read twice (D-78) and the late-load drop (D-79), with `LLAMA_PAGER_DEDUP=1` vs `=0` in one build (D-80): 3B at 50% with 1/2/3 workers, 8B at 50% with 1/3 workers, 8B at 50% with reads capped at 500 MB/s; unmodified `-t 4` for both models; pager `-t 3`; 5 shuffled rounds (70 runs). Quick check first: `e20_dedup/check/` | `e20_dedup/runs/llama-pager.{h,cpp}` | All 70 exit 0 and IDENTICAL. **With the fix the pager reads what it installs** (extra reads removed: 8B 39.7 GB with 1 worker, 8.8 with 3, 17.6 at 500 MB/s). **Faster: 8B 1.05x with 3 workers (t 4.5), 1.28x with 1, 1.14x at 500 MB/s**; 3B 1.01x / 1.08x / 1.15x with 3 / 2 / 1 workers. Explains E6's extra reads. Late-load drops: 515 per run at 500 MB/s with D-78 off, 0-2.4 with it on. Pager vs unmodified at 50%: **8B 3.16x, 3B 3.34x** | `e20_dedup/` (`summary.txt`) |

E2 and E3 were first run on VCL-3, but those results were lost with the machine, because the scripts then copied to the drive only at the end. They now copy after every run.

**Note A:** the milestone 3 map was printed by the version just before step 3. Without `LLAMA_PAGER_BUDGET_MB` the step 3 code prints the same map, so `step3/llama-pager.h` reproduces it.
**Note B:** `step3/llama-pager.h` is the code for every step 3 run except the very first budget run, which crashed with `UFFDIO_COPY: Resource temporarily unavailable`; that run used the same file without the EAGAIN fix (decision D-49). The file was rebuilt from the current code by undoing the step 5a edits, and its function line numbers match those recorded during step 3.
**Note C:** E1 ran just before the 100% budget fix. The fix only applies when the budget covers all the weights, so it doesn't change the plan at the 50% limit.
**Note D:** E2's versions are the current code with features turned off by settings (`e2.sh`), so "first" is close to, but not exactly, the original first version.
**Note F:** P6b ran with the first huge-page code, which also marked the region `MADV_HUGEPAGE`. The final code (P6c, and the repo) doesn't, because `MADV_COLLAPSE` doesn't need it. The kernel's counters showed no difference: `thp_collapse_alloc` rose by exactly the pager's own collapses (374 on 3B at 50%), and nothing was split.
**Note E:** E5 and E6 cap reads with the cgroup io controller (`IOReadBandwidthMax` on `/dev/mapper/ubuntu-root`). The user's systemd doesn't get the io controller, so E5 and E6 start each run as a system unit with `sudo systemd-run --uid=<user>`, still as the same user. Before E5, a 1 GB read under a 200 MB/s cap took 5.4 s (0.3 s with no cap). Compare their runs only within each experiment.

## Slower disk (experiments 22-23, E5 and E6)

**E5 (experiment 22)**

3B at the 50% limit, mean of 3 runs, all IDENTICAL. Times are ms per token; "rate" is GB read divided by the whole run's time.

| Read cap | Unmodified | Pager | Pager vs unmodified | GB read: unmodified / pager | Rate, MB/s: unmodified / pager |
|---|---|---|---|---|---|
| none | 1739 ± 25 | 758 ± 169 | 2.29x | 123.8 / 74.7 | 1077 / 1490 |
| 2000 MB/s | 1814 ± 143 | 799 ± 12 | 2.27x | 123.7 / 75.0 | 1035 / 1430 |
| 500 MB/s | 4036 ± 3 | 2482 ± 7 | **1.63x** | 123.7 / 76.0 | 473 / 472 |

**E6 (experiment 23):** 8B at the 50% limit, same method, caps of 1000 and 500 MB/s.

| Read cap | Unmodified | Pager | Pager vs unmodified | GB read: unmodified / pager | Read ratio | Rate, MB/s: unmodified / pager |
|---|---|---|---|---|---|---|
| none | 3967 ± 37 | 1526 ± 42 | 2.60x | 202.6 / 128.5 | 1.58x | 1079 / 1771 |
| 1000 MB/s | 5034 ± 27 | 3104 ± 3 | 1.62x | 202.6 / 134.5 | 1.51x | 867 / 939 |
| 500 MB/s | 9243 ± 2 | 6520 ± 4 | **1.42x** | 202.6 / 141.3 | 1.43x | 475 / 474 |

- **At 2000 MB/s nothing changes:** neither system reads that fast on average, so the cap is never reached.
- **At 500 MB/s both systems read at the cap,** so time follows bytes read. The speedup (1.63x) equals the ratio of bytes read (1.63x), so the only gain left is reading 39% less.
- **On the fast disk the pager gains more than its read saving** (2.29x against a 1.66x read ratio). The extra comes from fewer, larger reads and loading ahead, which hide waiting. On a slow disk the waiting goes back to being transfer time.
- **8B (E6) behaves the same way:** at 500 MB/s both read at the cap, and the speedup (1.42x) equals the read ratio (1.43x).
- **Under a cap the 8B pager reads more:** 128 GB with no cap, 134 at 1000 MB/s, 141 at 500 MB/s, the same in every round. That's about 10% extra on the slowest disk, which costs it part of its lead. 3B barely shows this (76 → 78 GB). Our guess, not checked: on a slow disk, layers loaded ahead are evicted and read again before they're used. Without it, the 500 MB/s result would be near 202.6 / 128.5 = 1.58x.
- **For the report:** on a slower disk the pager is still faster and its output is still identical, but its advantage shrinks to the read ratio. This replaces the earlier guess that a real SSD would make the advantage larger.

## 5 runs at the other limits (experiment 24, E7)

Mean ± sd of 5 runs, ms per token, all IDENTICAL. Grid values (VCL-3, 3 runs) for comparison.

| Model, limit | Unmodified | Pager | Pager vs unmodified | Each round | Slowest pager vs fastest unmodified | GB read: unmodified / pager | Grid |
|---|---|---|---|---|---|---|---|
| 8B, 25% | 4022 ± 110 | 2026 ± 127 | **1.99x** | 2.07, 1.99, 2.00, 2.09, 1.79 | 1.72x | 202.7 / 178.9 | 1.91x |
| 8B, 50% (E4) | 3771 ± 135 | 1473 ± 115 | 2.56x | 2.28 to 2.80 | 2.24x | 202.6 / 129.0 | 2.68x |
| 8B, 75% | 3231 ± 400 | 1090 ± 117 | 2.96x | 2.31, 3.25, 2.91, 3.36, 3.10 | 2.31x | 145.5 / 70.4 | 2.97x |
| 3B, 50% | 1967 ± 105 | 792 ± 87 | 2.48x | 2.74, 2.25, 2.46, 2.40, 2.63 | 2.08x | 123.7 / 74.7 | 2.48x |

- **8B at 25% is right at 2x** (1.99x), up from 1.91x in the grid; one round of five was below (1.79x). Report it as "about 2x", not as above it.
- **The other two match the grid:** 2.96x vs 2.97x, and 2.48x vs 2.48x, on a different machine.
- **Unmodified 8B at 75% varies a lot** (2830-3725 ms), and so does how much it reads (132-167 GB). The pager reads 70.4 GB every time.
- **Peak memory** stayed under each limit: largest pager peaks 1037 / 3399 / 1049 MiB for limits of 1352 / 3698 / 1128 MB.

## No-limit overhead (experiment 25, E8)

No memory limit, 5 shuffled rounds, ms per token, all IDENTICAL. "anon" is unmodified llama.cpp with `--load-mode none`: weights read into ordinary anonymous memory, as with the pager, but with no faults to handle.

| Model | Unmodified: best / median | anon: best / median | Pager: best / median | All 5 runs, unmodified |
|---|---|---|---|---|
| 3B | 110 / 112 | 108 / 125 | 122 / 140 | 110, 111, 112, 112, 287 |
| 8B | 242 / 304 | 244 / 348 | 244 / 336 | 242, 245, 304, 382, 493 |

- **The runs are too noisy for a mean.** Every system has runs 2-4x slower than its best: 3B anon went from 108 to 416 ms.
- **Best against best,** the pager costs about 11% on 3B (122 vs 110) and nothing on 8B (244 vs 242). Anonymous memory alone costs nothing (108, 244).
- **The noise is OpenMP threads waiting for each other.** In the perf profiles (3B, `perf_3b_*.top.txt`), the slow runs (unmodified 186 ms, anon 256 ms) spent 35% and 41% of samples spinning in `libgomp`. The fast one (pager 112 ms) spent 4%, and 82% in the matrix kernels. llama.cpp runs 4 compute threads on 4 vCPUs, so when another thread or the host takes a CPU, the other 3 spin until it's back.
- **perf stat:** the VM doesn't expose TLB or cache-miss counters (`not supported`). Page faults: unmodified 38.6 K, anon 530 K, pager 46.1 K.
- **For the report:** the grid's 0.84x with no limit is mostly this noise. The pager's real cost with no limit is up to about 10% on 3B and too small to measure on 8B. Results with no limit and at 100% should be read as noisy.

## Page layout and huge pages (experiments 26-28, P6)

**The question** (the professor's, D-04): can the weights be placed in memory pages so that they suit the CPU's hardware prefetcher better? The pager installs every page with `UFFDIO_COPY`, which only makes 4 KB pages, at whatever physical addresses the kernel hands out. Pages next to each other in the file aren't next to each other in RAM, and each 4 KB page needs its own TLB entry. Intel's prefetchers also follow a stream only within a 4 KB page. A 2 MB huge page is physically contiguous and needs one TLB entry.

**What was built:** `LLAMA_PAGER_HUGE=1` (off by default). The region starts on a 2 MB boundary. A background thread finds each 2 MB block that is never dropped (every block with no budget; with one, blocks holding only pinned layers and non-layer tensors). Once all of a block's pages are loaded, it calls `madvise(MADV_COLLAPSE)` on it, and the kernel copies the block into one huge page. `MADV_COLLAPSE` refuses a userfaultfd block with any page missing, so the block must be complete first. It finishes about 4 s after start-up on 3B, during loading and warm-up.

**Microbenchmark (experiment 26),** GB/s, median of 5 rounds (each the median of 10 passes over 2 GB):

| Layout | 1 thread | 4 threads | Huge pages obtained |
|---|---|---|---|
| 4 KB pages, filled in order | 7.43 | 35.0 | 0 |
| 4 KB pages, filled in random order (scattered) | 7.40 | 27.7 | 0 |
| 2 MB huge pages (`MADV_HUGEPAGE`) | 8.24 | 35.5 | 1958-2048 MB |
| `UFFDIO_COPY` in 8 MB pieces, as the pager | 7.89 | 33.9 | 0 |
| the same, then `MADV_COLLAPSE` | 7.99 | 37.9 | 64-2048 MB (failed in 4 of 5 rounds: no free 2 MB blocks) |

**In llama.cpp (P6c, 50% limit, `-t 3`, 5 rounds, ms per token, mean ± sd):**

| Model | Unmodified | Pager | Pager + huge pages | Huge-page blocks |
|---|---|---|---|---|
| 3B | 2020 ± 17 | 546 ± 55 (3.70x) | 549 ± 30 (3.68x) | 371-374 of 375 (742 MB) |
| 8B | 4407 ± 82 | 1264 ± 60 (3.49x) | 1331 ± 68 (3.31x) | 835 of 955 (1670 MB) |

- **Answer to the question:** huge pages can be used with userfaultfd, by collapsing complete blocks after they're loaded, but on this VM they give no gain. No limit: 154 vs 156 ms (3B), 325 vs 325 (8B). 50% limit: the same on 3B, 5% slower on 8B (slower in 4 of 5 rounds).
- **Why, most likely:** with 4 threads the sweep is limited by memory bandwidth, the same for every layout (microbenchmark). llama.cpp's quantized dot products also do a lot of arithmetic per byte, so TLB misses and prefetch restarts are a small share of the time. Only one thread on its own gains (11%). The streamed layers, where most of the time under a limit goes, can't use huge pages, because they are dropped and reloaded every token. In a VM, whether the host backs guest memory with huge pages also matters, and the VM exposes no TLB counters to check.
- **Not tried:** hugetlbfs (needs huge pages set aside by root, and UFFDIO_COPY of whole 2 MB pages); laying the file out so each layer starts on a 2 MB boundary.

**Compute threads (found along the way):** with `-t 3` the pager is faster and unmodified llama.cpp slower than with `-t 4`, the grid's setting:

| 50% limit, same machine | Unmodified `-t 4` | Unmodified `-t 3` | Pager `-t 4` | Pager `-t 3` |
|---|---|---|---|---|
| 3B | 1967 (E7) | 2020 | 792 (E7) | 546 |
| 8B | 3771 (E4) | 4407 | 1473 (E4) | 1264 |

- The pager's 3 workers need CPU time to read and copy (`UFFDIO_COPY`). With 4 compute threads on 4 vCPUs they compete, and compute threads wait at OpenMP barriers. With 3, one CPU is left for the workers.
- **Each at its best thread count:** 8B 3771 / 1264 = **2.98x**, 3B 1967 / 546 = 3.60x. These come from different experiments on the same machine, so confirm in one session before quoting them as the headline.
- Runs with `-t 3` are also much less noisy (no-limit spread about 10%, against up to 4x with `-t 4`).

## The grid (experiment 17)

Mean of the runs that finished with identical output, which was all of them. Times are ms per token, and reads are MB per run. "Pinned" is the number of layers the pager keeps in memory.

| Model, limit | Budget / memory limit (MB) | Pinned | Unmodified | Swap | Pager | Pager vs unmodified | Read: unmodified / swap / pager |
|---|---|---|---|---|---|---|---|
| 3B, 25% | 481 / 647 | 0 of 28 | 2567 | 4314 | 1220 | 2.10x | 127065 / 127752 / 105797 |
| 3B, 50% | 962 / 1128 | 8 of 28 | 2320 | 4434 | 935 | 2.48x | 126730 / 127684 / 76388 |
| 3B, 75% | 1443 / 1609 | 17 of 28 | 2349 | 3221 | 645 | 3.64x | 125790 / 83591 / 42815 |
| 3B, 100% | 1925 / 2091 | 28 of 28 | 204 | 224 | 226 | 0.90x | 1946 / 1948 / 1946 |
| 3B, no limit | - | - | 160 | - | 191 | 0.84x | 1946 / - / 1961 |
| 8B, 25% | 1173 / 1352 | 1 of 32 | 4515 | 24501 | 2366 | 1.91x | 207518 / 252809 / 182410 |
| **8B, 50%** | **2346 / 2525** | **10 of 32** | **4630** | **14980** | **1729** | **2.68x** | 207481 / 211093 / 131557 |
| 8B, 75% | 3519 / 3698 | 20 of 32 | 4274 | 9339 | 1439 | 2.97x | 181508 / 135677 / 72032 |
| 8B, 100% | 4692 / 4871 | 32 of 32 | 471 | 704 | 641 | 0.73x | 4714 / 4735 / 4481 |
| 8B, no limit | - | - | 387 | - | 458 | 0.84x | 4714 / - / 4490 |

- **Reproduce the table:** `python3 scripts/collect.py results/grid results/grid/grid.csv`. Charts: `python3 scripts/make_charts.py` writes `charts/time_per_token.png`, `charts/disk_reads.png` and `charts/e2_versions.png`.
- **Runs per setting:** 3, or 6 for unmodified and pager at 100% and no limit. The extra rounds 4-6 all finished between 22:55 and 23:04 on 11-06, and the command for them wasn't saved.
- **How it ran:** `scripts/run_grid.sh`, in shuffled order, with `-n 64 -p Hello`, a 1800 s limit per run (the longest took 1165 s), and page cache cleared before each run. Swap runs use `--load-mode none` with `MemorySwapMax=infinity`; the others use `MemorySwapMax=0`.
- **Memory:** pager peak memory stayed under the limit in every run.
- **Noise:** timings at 100% and no limit vary a lot, for example the 8B pager at 100% is 641 ± 373 ms. Don't read much into small differences there.

## How the limited runs were done (experiments 7-10)
- `systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0 <command>`.
  1105 MB = about 143 MB of non-weight memory (measured: peak memory with no budget minus 1918 MB of weights) + 962 MB (50% of the 1925 MB of weights).
- Pager runs add `LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962`.
- Before every run: `sync; echo 3 > /proc/sys/vm/drop_caches` (with sudo). Without this, the file stays cached and charged to another cgroup, and the limit doesn't affect it.
- Disk reads: `pgpgin` from `/proc/vmstat` before and after each run.
- Time per token: llama.cpp's `eval time` line (63 runs after the first token; warmup and prompt are separate).

## Caveats to state in the report
- **One run per setting** up to experiment 10, **3 rounds** for A1 and A2, **3 or 6 rounds** in the grid, **5 rounds** for 8B at 25%, 50% and 75% and 3B at 50% (E4, E7), on VCL-4; one prompt ("Hello"), 64 tokens. The proposal asks for 5 runs each; the timing noise is visible (no-limit pager runs varied 63-90 ms per token; A2's 1-worker runs varied 757-896).
- **The hints baseline wasn't built** (D-68), so the grid compares 3 systems, not the 4 in the proposal.
- **The pager is slower when memory isn't tight:** 0.73x to 0.90x at 100% and no limit in the grid. E8 shows most of that is run-to-run noise from OpenMP threads waiting on each other; best against best, the cost is about 11% on 3B and none on 8B.
- **Compute threads:** every main result uses `-t 4` on 4 vCPUs, which leaves no CPU for the pager's workers. With `-t 3` the pager does better (P6c: 8B at 50% 1264 ms vs 1473 with `-t 4`), so the `-t 4` speedups understate it. Thread count wasn't tuned (T7 was cut).
- **Huge pages:** tried (P6) and gave no gain on this VM; it may differ on bare metal.
- **8B at the 25% limit is about 2x, not clearly above it:** 1.91x in the grid, 1.99x over 5 runs in E7, with one round at 1.79x. The success test is at 50%.
- **The VCL disk is very fast** (12-25 GB/s, experiment 13, probably the host's memory), so these results show CPU and waiting costs, not SSD speed. E5 tested a slower disk by capping reads: at 500 MB/s both systems are limited by the disk, and the pager's lead falls from 2.29x to 1.63x on 3B (E5), and from 2.60x to 1.42x on 8B (E6), the ratio of bytes read. On a real SSD, expect the speedup to come close to the read ratio rather than grow.
- **Swap** was measured on the VM's virtual disk; the swap setup used wasn't saved. Say so when reporting the swap numbers.
- **Virtual machines**, not the bare-metal Linux with an NVMe SSD the proposal planned; the VCL disk is virtual and may be cached by the host.
- **Correctness:** the grid used one prompt; E3 added 2 prompts at 128 tokens, for the pager at the 25% and 50% limits only.
- Several different VCL machines (experiments 1-4, 5-14, 15-17, and 18-22); don't compare absolute numbers across them. For example, unmodified 3B at the 50% limit took about 1120 ms per token on VCL-2 and 2320 on VCL-3, with slightly different limits. All grid runs are on one machine.
- The perf runs (16 tokens) are a bit slower than unprofiled runs.
