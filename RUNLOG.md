# Run log: everything we ran (CSC 501 pager project)

> **History:** this log covers milestones 1-2 (up to 2026-10-22). Later experiments are saved in `results/`, indexed in `results/README.md`.

Machine: NCSU VCL VM (KVM), kernel 6.8.0-54-generic, about 7.8 GB RAM, 4 CPUs, cgroup v2, sudo available.
llama.cpp tag b11744 in `~/llama.cpp`. Model `~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf` (about 2 GB).

**How exact is this log?** Sections 3 to 7 are the exact commands and outputs from 2026-10-19 and 2026-10-22. Sections 1 and 2 are reconstructed from memory of the session, so parts are marked "check". To get the real commands, run `history | less` on the VCL machine (or `history > ~/commands_history.txt` and commit it).

---

## 1. Environment checks (2026-10-19)
Goal: see whether this VM can run the project without a kernel build.
- `uname -r` gave `6.8.0-54-generic`.
- Kernel config greps (userfaultfd support) and `cat /sys/fs/cgroup/cgroup.controllers`: cgroup v2 with the memory controller is available, so memory limits work.
- `nproc`, `free -h`, `df -h`, `swapon --show`, `systemd-detect-virt`: about 7.8 GB RAM, 4 CPUs, no swap, virtualization = `kvm`.
- Conclusion: no kernel build needed. This is a VM (the proposal says no VMs, so say so in the report).

## 2. Setup (2026-10-19) (check against `history`)
- `sudo apt install` of the build tools (the first multi-line paste got mangled and the clone and build did not run, so everything was redone one command at a time).
- `git clone https://github.com/ggml-org/llama.cpp` and checked out tag **b11744**. The first build was b11745, and we pinned to b11744 for the project.
- Build in tmux: `cmake -B build`, then `cmake --build build -j4`.
- Model downloaded with `wget` into `~/models/`.

## 3. Baseline runs (2026-10-19)
`llama-cli` rejected `-no-cnv`, and `llama-completion` accepts it. Without `-no-cnv -c 512` it went into chat mode (n_ctx = 42496).

Command shape (flags exactly as in `run1.txt` and `run2.txt`):
```
./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 -n 64 -p "..." | tee run1.txt
```
| Run | Setup | Result |
|---|---|---|
| run1 | no memory limit | 15.19 tokens/s |
| run2 | 1.2 GB limit: `systemd-run --scope -p MemoryMax=1200M -p MemorySwapMax=0 ...` | 0.96 tokens/s (about 16x slower) |

For run2 we read `pgmajfault` and `pgpgin` from `/proc/vmstat` before and after (`before.txt`, `after.txt`): about 797k major faults, about 2 GB read per token (the whole model), kernel read speed about 1.9 GB/s.
Conclusion: the premise holds. Under the limit the kernel re-reads the whole model for every token.

## 4. Disk speed test with fio (2026-10-19)
| Read size | Speed |
|---|---|
| 4 MB | 8398 MiB/s |
| 256 KB | 2372 MiB/s |

Big reads are about 3.5x faster. Caveats: the VM disk is probably cached by the host, so the absolute speed is optimistic, and fio's psync engine kept queue depth at 1 (try `--ioengine=libaio` for parallel reads).

## 5. Milestone 1: userfaultfd test, `pager_test.c` (2026-10-19)
```
gcc -O2 -pthread -o pager_test pager_test.c
./pager_test 64 256
```
Output:
```
sequential pass: 256 faults (expected 256), 2276 MB/s, 0 bad pages
after eviction: 256 new faults on 2000 random reads, 0 bad pages total
total faults: 512, MB installed: 128
PASS
```
Works without sudo. Meaning: one fault per 256 KB chunk; data correct; faults recur after `MADV_DONTNEED`. The speed is mostly page cache, not SSD.
(Bug fixed along the way: the fault counter was not `volatile`, so the second line first printed "0 new faults".)

## 6. Milestone 2: llama.cpp reads from the userfaultfd region (2026-10-22)
Code inspection first (read-only):
- `grep -rn "mmap(" src/` showed exactly one place that maps the model: `src/llama-mmap.cpp` line 495.
- `sed -n 470,540p` and `sed -n 540,610p src/llama-mmap.cpp`: flags `MAP_SHARED`, `PROT_READ`, plus posix_madvise hints; `unmap_fragment` and the destructor only call `munmap`.
- `grep -n "mapping" src/llama-model-loader.cpp` and `sed -n 1695,1740p`: the loader uses `ggml_backend_tensor_alloc(buf_mmap, cur, data)`, which points each tensor straight at the mapped address (no copy) on the CPU path.

Patch: copy `llama-pager.h` into `src/`, run `python3 src/apply_pager_patch.py` from `~/llama.cpp` (printed `patched src/llama-mmap.cpp`), then `cmake --build build -j4`.

Test runs (with `LLAMA_PAGER=1`):
1. Run 1 failed with `[pager] pread: Bad file descriptor`. llama.cpp closes the model fd after loading. Fix: `g->file_fd = dup(file_fd);` (edited with `vi +128 src/llama-pager.h`).
2. Run 2 failed with `[pager] UFFDIO_COPY: No such file or directory`. llama.cpp unmaps unused parts of the file (header and tail), so a 256 KB chunk can overlap a hole. Fix: also treat `ENOENT` as "skip this page" (lines 79 and 89).
3. Run 3 succeeded:
```
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p "Hello" 2>&1 | tee pager_run1.txt
```
Result: `[pager] on: region 1925 MB, chunk 256 KB`, `[pager] faults served: 7675, MB installed: 1918`, eval 15.61 tokens/s (unmodified: 15.19).

Correctness check (greedy, same flags, logs discarded):
```
LLAMA_PAGER=1 ... 2>/dev/null > out_pager.txt
./build/bin/llama-completion ... 2>/dev/null > out_normal.txt
diff out_pager.txt out_normal.txt && echo IDENTICAL
```
Result: `IDENTICAL` (one short prompt, 64 tokens).

No-copy check:
```
LLAMA_PAGER=1 /usr/bin/time -v ./build/bin/llama-completion ... 2>&1 | grep -E "Maximum resident|pager"
```
Result: maximum resident set size 2,104,792 KB (about 2.0 GB), so there is no second copy of the weights (a copy would be near 4 GB).

Conclusion: llama.cpp computes straight from memory filled by our pager, with `--no-repack`, on the CPU.

## 7. Not done yet
- Eviction, pinning, layer map (GGUF), prefetching, tripwires.
- Runs under a memory limit with the pager.
- madvise/fadvise baseline, 8B model, full experiment grid.
- Longer output correctness checks with several prompts.
- `setup.sh`.
