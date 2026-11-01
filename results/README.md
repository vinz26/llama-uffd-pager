# Results index

Every experiment run so far, in order, with where its files are. Use this as the starting point for the report.

**Model** for all runs: `Llama-3.2-3B-Instruct-Q4_K_M.gguf` (2,019,377,696 bytes, sha256 `6c1a2b41…c728ff`, see `environment_vcl_152.7.177.151.txt`).
**llama.cpp**: tag b11744, CPU only, built with OpenMP, `GGML_NATIVE=ON`, Release.
**Common flags** unless noted: `-no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello`.
**"IDENTICAL"** means the generated text (stdout) is byte-for-byte the same as unmodified llama.cpp with the same flags.

## Machines

| Name | Used for | Details |
|---|---|---|
| VCL-1 | baseline, fio, milestones 1-2 (2026-10-19 to 10-22) | KVM VM, kernel 6.8.0-54, 4 CPUs, 7.8 GB, no swap. Details in `../RUNLOG.md` section 1. No longer available. |
| VCL-2 `152.7.177.151` | milestone 3 onward (2026-10-29 →) | KVM VM, Ubuntu 24.04.5, kernel 6.8.0-147, Intel Xeon (Icelake) 4 vCPUs, 7.8 GiB, 2 GB swap, virtio disk (512 B blocks), ext4. Full details: `environment_vcl_152.7.177.151.txt`. |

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

**Note A:** the milestone 3 map was printed by the version just before step 3. Without `LLAMA_PAGER_BUDGET_MB` the step 3 code prints the same map, so `step3/llama-pager.h` reproduces it.
**Note B:** `step3/llama-pager.h` is the code for every step 3 run except the very first budget run, which crashed with `UFFDIO_COPY: Resource temporarily unavailable`; that run used the same file without the EAGAIN fix (decision D-49). The file was rebuilt from the current code by undoing the step 5a edits, and its function line numbers match those recorded during step 3.

## How the limited runs were done (experiments 7-10)
- `systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0 <command>`.
  1105 MB = about 143 MB of non-weight memory (measured: peak memory with no budget minus 1918 MB of weights) + 962 MB (50% of the 1925 MB of weights).
- Pager runs add `LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962`.
- Before every run: `sync; echo 3 > /proc/sys/vm/drop_caches` (with sudo). Without this, the file stays cached and charged to another cgroup, and the limit doesn't affect it.
- Disk reads: `pgpgin` from `/proc/vmstat` before and after each run.
- Time per token: llama.cpp's `eval time` line (63 runs after the first token; warmup and prompt are separate).

## Caveats to state in the report
- **One run per setting** up to experiment 10, **3 rounds** for A1 and A2; one prompt ("Hello"), 64 tokens. The proposal asks for 5 runs each; the timing noise is visible (no-limit pager runs varied 63-90 ms per token; A2's 1-worker runs varied 757-896).
- **The VCL disk is very fast** (12-25 GB/s, experiment 13, probably the host's memory), so these results show CPU and waiting costs, not SSD speed. On a real SSD both normal llama.cpp and the pager would be slower, and reading less (the pager's advantage) would matter more.
- **3B model only**; the proposal's main target is 8B at a 50% limit.
- **Virtual machines**, not bare metal; the VCL disk is virtual and may be cached by the host.
- Two different VCL machines (experiments 1-4 vs 5-10); don't compare absolute numbers across them.
- The perf runs (16 tokens) are a bit slower than unprofiled runs.
