# CSC 501 project notes: layer-aware user-space pager for llama.cpp

> **History:** these notes were written during milestones 1-2 (up to 2026-10-22) and are not updated any more. For the current state see `HANDOFF.md`; for design decisions see `decisions.md`.

Last updated: 2026-10-22. Written so another person (or another Claude) can pick up the project.

## Project in one paragraph
Team: Vin (Vineeta Bhujle) and Smruthi Bangalore Thandava Murthy, NCSU CSC 501 (OS).
We chose the professor's idea 3, "User-space paging". When a language model is bigger than the memory it is allowed to use, llama.cpp (which mmaps the model file) makes the kernel page weights in and out with LRU-style eviction. Every token reads all layers in the same order, which is the worst case for LRU, so almost the whole model is re-read from the SSD for every token, in small reads. We will build a pager using Linux `userfaultfd` that keeps some layers pinned in memory and streams the rest through a small buffer, without changing llama.cpp's compute code.

Deadline: Vin says the second week of November. The submitted proposal says the final report is due Dec 1. Check which is right.

## Professor's feedback (after reading the proposal)
He asked us to also explore page allocation: can weights be mapped to memory pages so they line up better with the CPU hardware prefetcher? He called it speculative. Our plan is to treat it as a stretch goal only, after the core pager works. A small microbenchmark would do: sequential sweep over memory with 4 KB pages vs huge pages.

## Design (from the proposal)
1. Memory region: an empty anonymous mmap the size and layout of the GGUF file, registered with userfaultfd (MISSING mode), used instead of the file mapping.
2. Layer map: parse GGUF tensor names (`blk.N.*`) to map address ranges to layers. Tensors are only 32-byte aligned, so a page can belong to two layers (needs a page-to-owner count). Tied embeddings (token_embd reused as the output head) must stay resident.
3. Memory budget: cgroup v2 limit. After runtime state (KV cache), split the rest into evenly spaced pinned layers plus a two-layer streaming buffer.
4. Tripwire: one deliberately unloaded 4 KB page at the start of each streamed layer. Its fault tells us the layer started. It is served from an in-memory copy. It resets by itself when the streamed layer is freed.
5. Load and evict: on layer start, free finished streamed layers (`madvise(MADV_DONTNEED)`), prefetch upcoming ones with multi-MB reads (`O_DIRECT` later), install with `UFFDIO_COPY`. Pages touched too early are read on demand.

Biggest risk: llama.cpp may copy weights out of the mapping at load time (repacking). Use `--no-repack` and verify first. Fallbacks: intercept mmap with LD_PRELOAD, a one-line hook in llama.cpp that reports layer start instead of tripwires, or llama2.c.

Baselines: unmodified llama.cpp; the same pin-and-stream plan using madvise/posix_fadvise; weights in anonymous memory with swap; no memory limit.
Lower bound per token: max(compute time, (M - P) / W), with M = model size, P = pinned bytes, W = measured SSD read speed.
Success criteria: (1) identical greedy output (`--temp 0`, fixed thread count) vs unmodified llama.cpp, (2) at least 2x tokens/s vs unmodified llama.cpp, 8B model at a 50% limit (3B first because of time).

## Environment
- NCSU VCL virtual machine (KVM). Kernel 6.8.0-54-generic, cgroup v2 with the memory controller, sudo available, ~7.8 GB RAM, 4 CPUs.
- Each VCL reservation is a different, fresh machine, so everything must be re-creatable from a script. No kernel build was needed.
- llama.cpp at tag **b11744**, cloned to `~/llama.cpp`, built in `~/llama.cpp/build`.
- Model: `~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf` (about 2 GB).
- Files are backed up in `/mnt/ncsudrive/v/vbhujle/OS_project/` (NCSU network drive). Do not build there.

## Commands that worked
Run commands one at a time. Large multi-line pastes got mangled in the terminal. Use tmux for the build.

Run llama.cpp (use `llama-completion`, not `llama-cli`):
```
./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 -n 64 -p "..." | tee run1.txt
```
(Ctrl+C then Ctrl+D if it drops into chat mode.) The exact flags used in run1.txt/run2.txt are in those files.

Memory-limited run (1.2 GB, swap off):
```
systemd-run --scope -p MemoryMax=1200M -p MemorySwapMax=0 <same llama-completion command>
```

fio comparison: 4 MB reads vs 256 KB reads (psync engine, so queue depth was 1).

## Results so far (3B model, VCL VM)
| Setting | Result |
|---|---|
| No memory limit | 15.19 tok/s |
| 1.2 GB limit | 0.96 tok/s (about 16x slower) |
| Reads per token under limit | about 2 GB, the whole 2.02 GB model |
| Major page faults under limit | about 797k |
| Kernel read speed under limit | about 1.9 GB/s |
| fio, 4 MB reads | 8398 MiB/s |
| fio, 256 KB reads | 2372 MiB/s |

Meaning: the premise holds. The kernel re-reads the whole model per token. Big reads are about 3.5x faster than the small ones (fio, 4 MB vs 256 KB reads). Pinning about 0.7 GB leaves about 1.3 GB read per token, a ceiling of roughly 6 tok/s against a 2x target of about 1.9 tok/s.

Caveats: the VM disk is probably cached by the host, so absolute speeds are optimistic. `--no-repack` is not fully verified. The 8B model is untested (RAM is tight). Test parallel reads with `fio --ioengine=libaio`.

## Milestone 1 done: userfaultfd works (`pager_test.c`)
Build: `gcc -O2 -pthread -o pager_test pager_test.c`. Run: `./pager_test 64 256` (size in MB, chunk in KB). It worked without sudo on VCL.

It makes a patterned 64 MB file, maps an empty region, serves faults from a handler thread (pread one 256 KB chunk, then `UFFDIO_COPY`), checks the data, evicts with `MADV_DONTNEED`, then checks that faults recur.

VCL output: 256 faults for 64 MB (one per 256 KB chunk), 0 bad pages, 256 new faults after eviction, PASS.

## Milestone 2 done: llama.cpp runs from our userfaultfd region (2026-10-22)
Files: `llama-pager.h` (the pager, header-only, goes in `src/` of llama.cpp) and `apply_pager_patch.py` (run from `~/llama.cpp`, edits `src/llama-mmap.cpp`: about 13 lines changed, nothing in the compute code).
- llama.cpp maps the model file in exactly one place (`src/llama-mmap.cpp`, the `mmap(...)` call in `llama_mmap::impl`). The patch replaces it, when env var `LLAMA_PAGER=1` is set, with an empty anonymous region registered with userfaultfd. With the variable unset, llama.cpp is unmodified (this gives the baseline for free). `LLAMA_PAGER_CHUNK_KB` sets the read size (default 256).
- The loader points each weight tensor straight at that address (`ggml_backend_tensor_alloc`), with no copy, when running on the CPU with `--no-repack`. Without `--no-repack` the repack path copies all weights at load time, which defeats the pager.
- Bugs found and fixed: (1) llama.cpp closes the model fd after loading, so the pager uses `dup(file_fd)`; (2) llama.cpp unmaps unused parts of the region (header and tail), so a chunk can overlap a hole, and `UFFDIO_COPY` then returns ENOENT. The pager now skips those pages.
- Run with the pager:
```
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p "Hello"
```
- Results (3B, no memory limit): `[pager] faults served: 7675, MB installed: 1918`; 15.61 tok/s (unmodified: 15.19). Generated text is identical to the unmodified run (`diff` of out_pager.txt and out_normal.txt printed IDENTICAL), one short prompt only. Peak memory 2,104,792 KB, so there is no second copy of the weights.
- Current limits of the pager: it only adds memory (no eviction), has no layer knowledge, and does no prefetching. Under a memory limit it would be killed, not slow down.

## Next steps (Milestone 3 and on)
1. Run the pager under the 1.2 GB cgroup limit to see it fail (expected), then add eviction with `madvise(MADV_DONTNEED)`.
2. Parse GGUF tensor names (`blk.N.*`) for the layer map. Watch pages shared between layers (tensors are 32-byte aligned) and keep the token embeddings / output head resident.
3. Add pinning, streaming, tripwires (or the one-line hook fallback) and prefetching.
4. Build the madvise/fadvise baseline.
5. Run the experiments (limits of non-weight memory plus 25/50/75/100% of the model, 5 runs each). Re-check output equality with longer outputs and several prompts.
6. Stretch: 4 KB vs huge page microbenchmark. Optional: io_uring, per-layer timeline.
7. Housekeeping: `setup.sh`, tell the professor if only 3B is finishable, ask about bare metal, confirm the deadline (second week of Nov vs Dec 1).

## Preferences for whoever helps
Use simple language and short answers, and explain terms plainly. Give terminal commands one at a time.
