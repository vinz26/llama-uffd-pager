# Decisions log

Every meaningful choice in this project: what we picked, why, what else we could have done, and what we gave up.
Add an entry when the decision is made, not later. If a decision is replaced, keep the old entry and mark it "Replaced by D-NN".

**Source** says how sure we are of the reason:
- **proposal**: from the submitted proposal.
- **notes**: written in `PROJECT_NOTES.md` or `RUNLOG.md` at the time.
- **code**: stated in a code comment.
- **history**: seen in `commands_history.txt`.
- **inferred**: reconstructed later from the code and history, or a guess not yet tested. Confirm or correct it.
- **while building**: decided while writing the code (milestone 3 on), with the reasoning written down at the time.
- **experiment A1, A2, ... / test run**: chosen from a measurement; see `results/README.md`.

Template:
```
### D-NN: short title
- Date:
- Decision:
- Why:
- Other options:
- Trade-off accepted:
- Source:
```

---

## Project direction

### D-01: Take over paging with userfaultfd
- Date: proposal
- Decision: handle llama.cpp's weight page faults in our own code, using Linux `userfaultfd`.
- Why: the kernel evicts the page used longest ago, which for this workload is always the layer needed next. Our code knows the layer order, so it can prefetch and evict better, without changing llama.cpp's compute code.
- Other options: change how llama.cpp loads weights (what existing tools do); only give the kernel hints with `madvise`/`posix_fadvise` (kept as a baseline, D-03).
- Trade-off accepted: Linux only. Each fault takes a trip to our thread and back, which is slower than a fault the kernel handles itself.
- Source: proposal

### D-02: Pin some layers, stream the rest through a two-layer buffer
- Date: proposal
- Decision: keep evenly spaced layers always in memory; load the others one at a time just before use and free them right after.
- Why: every token reads all layers in the same order, so what comes next is known exactly.
  - Why pin: when the model doesn't fit, the kernel's "evict the oldest page" keeps nothing useful (measured: about 2 GB read per token with a 1.2 GB limit, i.e. the whole model). Every pinned byte is a byte never read again, so reads per token drop to model size − pinned size.
  - Why stream the rest: unpinned layers must still be read every token; streaming reads them ahead of use, in big reads, and frees them right after, so only a two-layer buffer is needed.
  - Why evenly spaced: the buffer only lets the SSD get two layers ahead. Each pinned layer gives the SSD a short break to load the next streamed layer. Spread out, every break gets used; bunched together, the SSD fills the buffer and then sits idle.
- Trade-off accepted: relies on that fixed order. Anything that breaks it (other code touching weights) falls back to slow on-demand reads.
- Source: proposal; "why evenly spaced" inferred

### D-03: Compare against a "hinted" baseline
- Date: proposal
- Decision: also run llama.cpp following the same pin-and-stream plan using only `madvise`/`posix_fadvise` hints.
- Why: shows whether userfaultfd is really needed, or whether hints to the kernel get the same benefit.
- Source: proposal

### D-04: Professor's huge-page idea is a stretch goal
- Date: after proposal feedback
- Decision: only after the core pager works; a small microbenchmark (sequential sweep, 4 KB pages vs huge pages).
- Why: the professor called it speculative; the core pager comes first.
- Source: notes

---

## Environment and measurement

### D-05: Use an NCSU VCL virtual machine
- Date: 2026-10-19
- Decision: develop and measure on a VCL VM (kernel 6.8, 4 CPUs, 7.8 GB RAM, cgroup v2, sudo).
- Why: available now; userfaultfd and memory cgroups work without building a kernel.
- Other options: bare-metal Linux with an NVMe SSD (what the proposal promised); our own laptops (macOS has no userfaultfd).
- Trade-off accepted: disk speeds probably come from the host's cache (fio showed 8.4 GB/s), so absolute numbers are optimistic. Each reservation is a fresh machine, so everything must be scripted (`setup.sh`). Must be stated in the report.
- Status: revisit. Ask the professor about bare metal.
- Source: notes

### D-06: Pin llama.cpp to tag b11744
- Date: 2026-10-19
- Decision: always build llama.cpp at tag b11744.
- Why: the patch matches exact lines of llama.cpp code, and results must be repeatable.
- Trade-off accepted: no upstream fixes. The first build was b11745; why b11744 was chosen instead is not recorded.
- Source: notes, history lines 4-6

### D-07: Start with Llama 3.2 3B (Q4_K_M), 8B later
- Date: 2026-10-19
- Decision: develop and test on the 3B model first.
- Why: about 2 GB, so it is quick to download and run, and leaves room on a 7.8 GB VM. Time is short.
- Trade-off accepted: success criterion 2 is about the 8B model. It has to be run later, or the professor told it won't be.
- Source: notes

### D-08: Use `llama-completion`, not `llama-cli`
- Date: 2026-10-19
- Decision: run every experiment with `llama-completion`.
- Why: at b11744, `llama-cli` rejects `-no-cnv` and goes into chat mode. `llama-completion` runs one prompt and exits.
- Source: notes, history lines 14-17

### D-09: Fixed run flags
- Date: 2026-10-19
- Decision: `-no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack`.
- Why:
  - `-c 512`: small context, small KV cache. Without it the context was 42496.
  - `-ngl 0`: CPU only.
  - `-t 4`: all 4 CPUs, and a fixed thread count keeps output repeatable.
  - `--temp 0`: greedy decoding, so the output is the same every run. Needed for the correctness check.
  - `--no-repack`: see D-21.
- Note: the docs show the baseline with `-n 64` and no `--no-repack`, but the history (line 18) shows `-n 100 --no-repack` was actually used.
- Source: notes, history

### D-10: Memory limit with a systemd cgroup scope, swap off
- Date: 2026-10-19
- Decision: `sudo systemd-run --scope -p MemoryMax=1.2G -p MemorySwapMax=0 <command>`.
- Why: a cgroup limit also counts the page cache, so llama.cpp's mapped model has to compete for memory like on a small laptop. With swap off, evicted pages can't hide in swap and must be re-read from the model file.
- Other options: a smaller VM; another program eating memory.
- Trade-off accepted: 1.2G means 1.2 GiB (about 1288 MB), while the notes say 1200M. It is not one of the proposal's planned limits (non-weight memory + 25/50/75/100% of the model).
- Source: history line 22; reason inferred

### D-11: Measure reads with /proc/vmstat, after dropping the page cache
- Date: 2026-10-19
- Decision: record `pgmajfault` and `pgpgin` before and after the run; run `drop_caches` first.
- Why: simple and needs no tools. The differences give the number of disk faults and bytes read. Dropping the cache makes the first read really come from disk.
- Trade-off accepted: the counters are for the whole machine, so other programs' reads are included (small on an idle VM).
- Source: history lines 20-23; reason inferred

### D-12: fio test, 4 MB vs 256 KB direct reads
- Date: 2026-10-19
- Decision: compare sequential direct reads of the model file at 4 MB and 256 KB.
- Why: 256 KB is about the kernel's read size per fault in the baseline; 4 MB is the kind of read the pager plans to use. Result: big reads are about 3.5x faster.
- Trade-off accepted: fio's default engine does one read at a time, so `--iodepth=4` had no effect. Parallel reads are untested (try `--ioengine=libaio`). Raw output was not saved.
- Source: notes, history lines 26-27

---

## Milestone 1: standalone test (`tests/pager_test.c`)

### D-13: Build a standalone test before touching llama.cpp
- Date: 2026-10-19
- Decision: write a small C program that uses userfaultfd on a test file.
- Why: checks that userfaultfd works on VCL (permissions, kernel support) and lets us learn the API in a small program where bugs are easy to find.
- Source: notes

### D-14: Test file with a computable pattern
- Date: 2026-10-19
- Decision: the 8-byte word at position i holds `i * 0x9E3779B97F4A7C15 + 1`.
- Why: any byte can be checked without keeping a second copy of the file. The large multiplier spreads the values, so a page from the wrong place won't match by accident.
- Trade-off accepted: `check_page` only checks the first and last word of each page.
- Source: code; reason inferred

### D-15: Test eviction with MADV_DONTNEED, then random reads
- Date: 2026-10-19
- Decision: after the first pass, free every page and read 2000 random pages.
- Why: the streaming design depends on this: free pages, touch them again, they fault again and come back with correct data.
- Source: code, notes

### D-16: Use UFFD_USER_MODE_ONLY, with a fallback
- Date: 2026-10-19
- Decision: create the userfaultfd with `UFFD_USER_MODE_ONLY`; if the kernel rejects that flag, try without it.
- Why: on this kernel, ordinary users may only use userfaultfd with this flag (unless a system setting allows more). It only handles faults from user code, which is all we need. So no sudo is needed. The fallback covers older kernels that don't know the flag.
- Source: code; reason inferred

---

## Milestone 2: llama.cpp integration

### D-17: Hook the single mmap call in src/llama-mmap.cpp
- Date: 2026-10-22
- Decision: replace llama.cpp's one `mmap` of the model file (`llama_mmap::impl`, line 495 at b11744) with our region.
- Why: every tensor's address is computed from that one mapping, so replacing it redirects all weight reads, with about 13 lines changed and nothing in the compute code.
- Other options: intercept `mmap` with `LD_PRELOAD` (no rebuild, but fragile); a hook in the model loader; switch to llama2.c.
- Trade-off accepted: tied to llama.cpp's internals at this tag (D-06).
- Source: notes

### D-18: Turn the pager on with the env var LLAMA_PAGER=1
- Date: 2026-10-22
- Decision: the patched code only uses the pager when `LLAMA_PAGER=1` is set.
- Why: one build runs both the pager and unmodified llama.cpp, so baseline comparisons use the exact same binary.
- Source: notes

### D-19: Apply the patch with a Python script of exact text replacements
- Date: 2026-10-22
- Decision: `pager/apply_pager_patch.py` replaces 5 exact snippets in `src/llama-mmap.cpp`.
- Why: each snippet must match exactly once or the script stops, so it can't silently patch the wrong place. Easy to re-run on fresh VCL machines.
- Other options: a git diff or `.patch` file.
- Trade-off accepted: breaks if llama.cpp changes those lines (fine while the version is pinned).
- Source: code; reason inferred

### D-20: The pager is a header-only file in llama.cpp's src/

Replaced by D-70.

- Date: 2026-10-22
- Decision: all pager code lives in `llama-pager.h`, included by `llama-mmap.cpp`.
- Why: no change to llama.cpp's CMake files is needed.
- Trade-off accepted: its functions and globals are `static`, so only one file may include it (true today).
- Source: inferred

### D-21: Require --no-repack
- Date: 2026-10-22
- Decision: always run with `--no-repack`, for the pager and for the baselines.
- Why: with repacking on, llama.cpp copies the weights into a CPU-friendly layout at load time and never reads our region again, so the pager does nothing.
- Trade-off accepted: the repacked layout can compute faster on some CPUs, so our numbers may be a bit slower than llama.cpp's default. Baselines must use the same flag to be fair.
- Source: notes; confirmed in llama.cpp code (repack buffers are not "default" buffers, so their tensors get copied)

### D-22: userfaultfd "missing" mode on empty anonymous memory
- Date: 2026-10-19 (M1), 2026-10-22 (M2)
- Decision: the region is anonymous private memory registered with `UFFDIO_REGISTER_MODE_MISSING`; we fill pages with `UFFDIO_COPY`.
- Why: the simplest mode. The region starts empty and our code fills each page. Freeing a page with `MADV_DONTNEED` makes it "missing" again, so streaming can reuse it.
- Other options: "minor" mode (needs a shared-memory or hugetlbfs region); write-protect mode.
- Trade-off accepted: without swap, the kernel can't take these pages back. Under a cgroup limit, the pager must keep itself under budget or the process is killed.
- Source: code; other options inferred

### D-23: The region is read+write (llama.cpp's own mapping is read-only)
- Date: 2026-10-22
- Decision: `mmap(..., PROT_READ | PROT_WRITE, ...)`.
- Why: code comment says so `UFFDIO_COPY` can install pages. (Not tested whether read-only would also work.)
- Trade-off accepted: a stray write into the weights would no longer crash; it would silently change a weight.
- Source: code comment

### D-24: One handler thread, synchronous reads, no prefetch, no eviction (for now) (Replaced by D-44, D-55, D-61)
- Date: 2026-10-22
- Decision: one thread serves faults one at a time with `pread`.
- Why: get correct output first, then make it fast.
- Trade-off accepted: startup is about 1.5 s slower (warmup fills 1.9 GB at about 1.2 GB/s). Under a memory limit the process would be killed.
- Status: temporary. Component 5 (worker threads, prefetch, eviction) replaces it.
- Source: notes

### D-25: 256 KB chunks by default, set by LLAMA_PAGER_CHUNK_KB (Replaced by D-59: 8 MB)
- Date: 2026-10-22
- Decision: each fault reads and installs a 256 KB chunk; the size can be changed with the env var.
- Why: same size as the Milestone 1 test and close to the kernel's own read size in the baseline, so early comparisons are like-for-like. The env var allows chunk-size experiments.
- Source: inferred

### D-26: Read through the page cache for now (no O_DIRECT) (Replaced by D-52)
- Date: 2026-10-22
- Decision: plain `pread` on a normal file descriptor.
- Why: `O_DIRECT` needs aligned buffers, offsets and lengths. Plain `pread` is simpler for a first version.
- Trade-off accepted: the page cache keeps a second copy of what was read, and it counts against a cgroup limit.
- Status: temporary. The proposal plans `O_DIRECT`.
- Source: inferred

### D-27: dup() the model file descriptor
- Date: 2026-10-22
- Decision: `g->file_fd = dup(file_fd)`.
- Why: llama.cpp closes the model file when its loader finishes. The pager still needs to read it. (Bug: "pread: Bad file descriptor".)
- Source: notes

### D-28: Treat ENOENT like EEXIST: copy page by page and skip
- Date: 2026-10-22
- Decision: if `UFFDIO_COPY` fails with `ENOENT`, fall back to per-page copies and skip pages that fail.
- Why: llama.cpp unmaps the unused start and end of the region, so a chunk can overlap a hole. (Bug: "UFFDIO_COPY: No such file or directory".)
- Trade-off accepted: a real `ENOENT` caused by a bug would also be skipped silently.
- Source: notes

### D-29: Exit the whole process on pager errors
- Date: 2026-10-22
- Decision: `_exit(1)` if `pread` or `UFFDIO_COPY` fails.
- Why: the faulting thread can't be told about an error; it would wait forever. Failing loudly is better than hanging.
- Source: inferred

### D-30: Skip llama.cpp's posix_madvise hints when the pager is on
- Date: 2026-10-22
- Decision: the patch skips the `WILLNEED`/`RANDOM` hints and the NUMA hint.
- Why: they are hints for the kernel's paging of a file mapping, which the pager replaces.
- Note: `posix_fadvise(fd, SEQUENTIAL)` on the file still runs (line 488 at b11744). Because our `dup`'d descriptor shares the same open file, it also affects the pager's reads (larger readahead).
- Source: code; note from reading llama.cpp

### D-31: How we check correctness and "no copy"
- Date: 2026-10-22
- Decision: correctness = `diff` of greedy output with and without the pager. No copy = peak memory from `/usr/bin/time -v`.
- Why: with `--temp 0`, a wrong weight byte almost certainly changes the text. Peak memory near 2 GB (not about 4 GB) shows llama.cpp didn't copy the weights.
- Trade-off accepted: one prompt, 64 tokens, no memory limit. Weaker than the proposal's criterion (same output under the same memory limits).
- Source: notes

---

## Milestone 3: layer map (component 2)

### D-32: Use llama.cpp's built-in GGUF reader for the layer map
- Date: 2026-10-29
- Decision: `gguf_init_from_file_ptr` with `no_alloc = true` (header only), then `gguf_get_data_offset`, `gguf_get_tensor_name/offset/size`.
- Why: already tested and handles the format's details (alignment, versions), so there's less code to get wrong.
- Other options: our own GGUF parser; getting the offsets from llama.cpp's loader through a bigger patch.
- Trade-off accepted: depends on ggml's API (fine, version pinned, D-06).
- Source: while building

### D-33: Read the header through a fresh handle (/proc/self/fd/N)
- Date: 2026-10-29
- Decision: `fopen("/proc/self/fd/<pager fd>")` gives the reader its own file position.
- Why: the GGUF reader seeks while reading (`ggml/src/gguf.cpp` line 954 at b11744). A `dup()`'d fd shares llama.cpp's file position, so reading through it could move llama.cpp's position.
- Trade-off accepted: relies on Linux's /proc (the pager is Linux-only anyway).
- Source: code reading

### D-34: A layer = the tensors named blk.N.*; other tensors kept one by one
- Date: 2026-10-29
- Decision: group by the `blk.N.` name prefix; `token_embd`, `output_norm`, `rope_freqs` go in a separate list, each with its own range.
- Why: that's llama.cpp's naming for per-layer tensors. The other tensors sit in different parts of the file, so one combined range would cover almost the whole file.
- Source: code

### D-35: First version only prints the map
- Date: 2026-10-29
- Decision: build and print the map at start-up; how faults are served doesn't change. If the map can't be built, the pager still runs.
- Why: a small, safe step. Checked: output IDENTICAL and fault count unchanged (7675 faults, 1918 MB).
- Source: while building

### D-36: Check the map against a second, independent reader
- Date: 2026-10-29
- Decision: `tests/check_layer_map.py` reads the file with gguf-py's `GGUFReader` (Python, a separate implementation) and prints the same table; `diff` the two.
- Result: SAME, all 31 lines (28 layers + 3 other tensors).
- Source: while building

### D-37: A layer is a list of pieces; a new piece starts when the layer changes in file order
- Date: 2026-10-29
- Decision: each layer stores a list of [start, end) pieces. All tensors are sorted by file position and walked in order. A tensor joins its layer's last piece if the tensor just before it in the file is from the same layer; otherwise it starts a new piece.
- Why: as one range, layer 20 spanned 453 MB and covered layers 3-9, though only 60 MB of it was its own. Evicting that range would drop 7 other layers. This rule guarantees that a piece holds only its own layer's bytes, with no size threshold.
- Other options: split where the gap between a layer's own tensors is bigger than the alignment (32 bytes). It works for this file (layer 20's gap is 393 MB), but it depends on the alignment, which a GGUF file can set differently.
- Trade-off accepted: one sort of about 255 tensors at start-up (negligible). The sort is there because the header's tensor list doesn't have to be in file order (inferred; not checked for this file).
- Source: while building

### D-38: Count shared pages between neighbours in the file; drop the "holes" check
- Date: 2026-10-29
- Decision: sort all pieces and other tensors by position. Count a shared page when the end of one and the start of the next (from different owners) fall in the same 4 KB page. The summary line now gives how many layers are split and the total number of pieces, instead of "SOME HAVE HOLES". All other tensors count as one owner, so pages shared among them aren't counted.
- Why: pages are shared by neighbours in the file, not by layer N and N+1 (layer 19's last page holds layer 2's start). The first count (23) compared layer N with N+1 and was wrong. A hole can't exist inside a piece, so the old holes check had nothing left to catch; what it was really detecting was the split.
- Trade-off accepted: a piece smaller than one page would make a page count twice. No such piece in this file. Not counting pages shared among other tensors assumes they will always stay in memory (inferred, not decided).
- Source: while building

### D-39: Map lines list the pieces; the Python check also tests pieces a second way
- Date: 2026-10-29
- Decision: map line format `blk.N bytes n_tensors start-end [start-end ...]`. Other tensors are unchanged but now listed in file order. `tests/check_layer_map.py` groups the same way, then also tests every tensor against every piece (it must be inside exactly one piece, of its own layer), and prints its own shared-page count.
- Why: the diff only shows that both programs follow the same rule. The extra test checks the property eviction needs without using the grouping rule. In the pager, each map line is built as one string and printed with one call, because llama.cpp's log thread could print in the middle of a line built from several calls (inferred risk, not seen).
- Result (2026-10-29, VCL 152.7.177.151, 3B): MAP SAME (31 lines); every tensor inside exactly one piece of its own layer; 30 shared pages in both; output IDENTICAL; 7675 faults, 1918 MB (unchanged).
- Source: while building

### Findings from the map (Llama 3.2 3B Q4_K_M), 2026-10-29
- **Layers are not stored in order.** File order is roughly 0, 1, 10-19, 2, 20 (part), 3-9, 20 (rest), 21-27. Most likely this comes from the original Hugging Face files, which sort names as text ("10" before "2") and split the model over two files (inferred).
- **Layer 20 is in two pieces:** about 40 MB at 1060 MB and its `ffn_down` (about 20 MB) at 1493 MB. Its single [start, end) span covers layers 3-9, so a layer must be stored as a list of pieces, not one range. Done (D-37): bytes 1111257632-1153724960 (40.5 MB) and 1565667872-1586336288 (19.7 MB).
- **Inside a layer, file order is not compute order:** attn_norm, ffn_down, ffn_gate, ffn_up, ffn_norm, attn_k, attn_output, attn_q, attn_v. Compute starts with attn_norm (first in the file too), then attention, then the FFN.
- **Layer sizes vary: 54.0, 54.8, 60.2 or 61.0 MB.** Q4_K_M stores some `attn_v` and `ffn_down` tensors as Q6_K.
- **`token_embd` is 308 MB (Q6_K) and there is no `output.weight`.** The output head reuses `token_embd` (tied embeddings), so it's read in full every token.
- **Every boundary between neighbours in the file is in the middle of a page:** 31 runs in file order, so 30 boundaries, and all 30 share a 4 KB page (D-38). The first count of 23 compared layer N with N+1 and was wrong. So the first and last page of almost every piece also hold a neighbour's bytes (see O-9).

---

## Step 3: memory budget, pinned and streamed layers (component 3)

### D-40: The budget is a setting (LLAMA_PAGER_BUDGET_MB), not read from the cgroup
- Date: 2026-10-29
- Decision: `LLAMA_PAGER_BUDGET_MB` = memory the weights may use. Unset: no budget, the pager behaves as before.
- Why: when the region is made, llama.cpp hasn't allocated the KV cache and compute buffers yet, so the pager can't tell how much of the cgroup limit is left for weights. A plain number is also easy to sweep in the experiments (25/50/75/100%).
- Other options: read `memory.max` of our own cgroup and subtract an estimate of the non-weight memory.
- Trade-off accepted: the experiment script has to set the cgroup limit and the budget to match.
- Source: while building (inferred)

### D-41: The non-layer tensors are always kept, and come out of the budget first
- Date: 2026-10-29
- Why: token_embd (308 MB) is also the output head, read in full every token. Every byte kept saves one read of it per token, so per MB, keeping it saves as much as pinning a layer. Streaming it would need a 308 MB buffer slot (about 5 layers).
- Trade-off accepted: at a 25% budget for 3B (481 MB), 308 MB goes here, so little or nothing is left for pinned layers (inferred, not tested).
- Source: while building (inferred)

### D-42: Buffer = BUFFER x the largest layer; pinned layers spread evenly
- Date: 2026-10-29
- Decision: buffer = `LLAMA_PAGER_BUFFER` (default 2) x the largest layer. Then the most pinned layers that fit, with the i-th of P at layer (2i + 1) * N / (2P): the middle layer of each of P equal parts. For P up to N the picks never repeat.
- Why: a 2-layer buffer and even spacing come from the proposal; the simulation in O-5 found spread never worse than bunched. The buffer size is a setting because O-5 showed it matters as much as placement. The largest layer is used so any streamed layers fit.
- Other options: bunched placement (to add later as an experiment setting); picking layers by size so one more fits.
- Trade-off accepted: at 962 MB the evenly spread 9 needed 532.6 MB and only 531.8 MB was left, so 8 were pinned (453 MB) and about 79 MB of the budget goes unused.
- Result at 962 MB: pinned 1 5 8 12 15 19 22 26; 20 layers streamed.
- Source: proposal (2-layer buffer, even spacing); while building

### D-43: A budget that's too small stops the model from loading
- Date: 2026-10-29
- Decision: if the budget doesn't cover the other tensors and the buffer, or the map can't be built, `llama_pager_create` returns MAP_FAILED and llama.cpp stops with "mmap failed".
- Why: running anyway would go over the limit and be killed later, in the middle of a run, which is harder to understand.
- Source: while building

### D-44: Eviction starts now, driven by faults (the minimal part of component 5)
- Date: 2026-10-29
- Decision: a fault in a streamed layer that isn't loaded means that layer has just started. If BUFFER streamed layers are loaded, drop the oldest with MADV_DONTNEED on all its pieces. Pinned layers and the other tensors are never dropped.
- Why: the region is anonymous memory and the limited runs allow no swap (`MemorySwapMax=0`; the machine itself has 2 GB of swap, corrected 2026-11-01), so the kernel can't free it; under a limit smaller than the model the process would be killed. Without eviction the budget is only a number. Using the fault itself to see a layer start needs no tripwires (component 4): it's late (the layer already waits for its first chunk) but correct.
- Other options: wait for tripwires first (O-1).
- Trade-off accepted: nothing is loaded ahead, so every streamed layer waits for its pages. Faster than kernel paging only because pinned layers aren't re-read.
- Source: while building

### D-45: Eviction rounds each piece inward to whole pages (resolves O-9)
- Date: 2026-10-29
- Why: a page a piece only partly covers also holds a neighbour's bytes (all 30 boundaries are mid-page, D-38). Keeping them costs at most 2 pages per piece (30 shared pages, 120 KB). Since they're never dropped, a shared page faults only once, on the first pass.
- Source: while building

### D-46: With a budget, each read is cut at the edges of the span it's in
- Date: 2026-10-29
- Decision: the 256 KB chunk is cut to the faulting span's pages (a layer piece or an other tensor, rounded out to whole pages). Without a budget, reads are whole chunks as before, so the fault count stays 7675.
- Why: otherwise a fault near a layer's edge installs part of the neighbour too, and those pages wouldn't be counted in any loaded layer, so memory could drift above the plan.
- Trade-off accepted: smaller reads at piece edges.
- Source: while building

### D-47: Finding a fault's span: binary search; a shared page goes to the later span
- Date: 2026-10-29
- Decision: `find_span` searches the file-ordered `spans` list for the last span overlapping the faulting page.
- Why: the kernel gives the fault address rounded down to its page (we don't ask for `UFFD_FEATURE_EXACT_ADDRESS`), so a shared page overlaps two spans and we can't tell which one was touched. Either is fine: shared pages are never dropped (D-45), so this only happens on the first pass.
- Source: while building (inferred, not tested separately)

### D-48: Start the handler thread after the map and the plan
- Date: 2026-10-29
- Why: the handler reads the map and the plan, so they must be finished before it runs. Nothing can fault earlier anyway: no one has the region's address until `llama_pager_create` returns.
- Source: while building

### D-49: UFFDIO_COPY's EAGAIN means "partial copy"; handle it like EEXIST
- Date: 2026-10-29
- Found by: test 2's first run stopped with `[pager] UFFDIO_COPY: Resource temporarily unavailable`.
- Why it happens: with a budget, a chunk can have a kept shared page after dropped pages. UFFDIO_COPY installs the pages before it, then returns EAGAIN, with the bytes it copied in `copy`. EEXIST is returned only when the first page is already there. Before budgets, chunks were always all present or all missing, so this never came up.
- Decision: count the `copy` bytes, then copy the rest page by page, skipping pages already there (the existing EEXIST path).
- Source: test run; EAGAIN for a partial copy is in the ioctl_userfaultfd man page

### D-50: Run long VCL jobs detached, and copy logs back right after
- Date: 2026-10-30
- Decision: start experiment runs on VCL with `nohup` (or inside tmux) writing to log files, not inside the SSH command. Copy the logs into `results/` as soon as a run finishes.
- Why: on 2026-10-29 the SSH connection dropped during the chunk-size runs (test 4). They happened to finish first, but a run still going would have been killed with the connection. The logs were safe on the machine, but they're only reachable while VCL lets us in.
- Also learned: "Connection refused" from VCL usually means its firewall no longer accepts our IP address (for example after joining the VPN). Clicking **Connect!** on the reservation page again fixes it; it doesn't mean the reservation ended.
- Source: while building

### D-51: Profile with perf record, outside the cgroup, before building the next part
- Date: 2026-11-01
- Decision: `perf record -F 999 -g` (task-clock) around `systemd-run --user --scope ... llama-completion`, 16 tokens; perf itself stays outside the cgroup and follows the program through systemd-run's exec. Report with `--sort pid,dso,sym` (perf 6.8 calls the thread id `pid`; without it in the sort key, `--tid` filtering mixes threads). Needs `kernel.perf_event_paranoid=-1` and `kernel.kptr_restrict=0` (reset at reboot).
- Why: test 4 showed bigger reads barely help, so guessing the next fix was risky. On-CPU sampling shows where each thread's CPU time goes; comparing samples with wall time shows how busy each thread is.
- Trade-off accepted: on-CPU only; time spent waiting for the disk isn't shown directly (inferred from the gap between CPU time and wall time).
- Source: while building

### D-54: Keep every result reproducible for the report
- Date: 2026-11-01
- Decision: each experiment folder holds full logs, the script or commands, a summary, and the exact `llama-pager.h` it ran with; `results/README.md` indexes all experiments; each VCL machine's details are recorded in `results/environment_*.txt`.
- Why: we write a detailed report from these results. Before this, nothing after milestone 2 was committed, so no result could be tied to a code version, and the new machine's details weren't written down (they showed it has 2 GB of swap, which earlier notes said it didn't).
- How the step 3 code was recovered: rebuilt from the current code by undoing the step 5a edits; its function line numbers match those recorded during step 3.
- Source: while building (needed for the report)

### Step 3 results (2026-10-29, VCL 152.7.177.151, 3B, "Hello", 64 tokens, -t 4)
- Non-weight memory: peak memory 2060 MB with no budget, minus 1918 MB of weights = **about 143 MB**.
- Test 1, no budget: output IDENTICAL, 7675 faults, 1918 MB, 0 evictions (nothing changed).
- Test 2, 962 MB budget, no limit (file in RAM): output IDENTICAL. Peak memory 1025.5 MB = 143 + 883 (308 + 453 + 2 x about 61), inside the budget. 1298 evictions (about 20 per pass over 65 passes: warmup, prompt, 63 tokens). 75963 MB installed, about 1169 MB per pass = exactly the 20 streamed layers. 780 ms per token vs 63 with no budget: with the file in RAM this is the cost of serving 1.17 GB per token through one handler thread, about 1.5 GB/s (see O-10).
- Test 3, 1105 MB cgroup limit (143 + 962), page cache cleared before each run (`sudo` drop_caches; otherwise the cached file is charged to another cgroup and the limit doesn't bite). Both runs: output IDENTICAL, not killed.
  - Normal llama.cpp: 1054 ms per token, 126844 MB read from disk (about 1950 MB per pass: the whole model every token, as in the first baseline). About 1.85 GB/s.
  - Pager: **1583 ms per token (1.5x slower)**, 76349 MB read (about 1175 MB per pass: 40% less). About 0.74 GB/s.
  - So the pager reads less but reads it much more slowly: one handler thread, one 256 KB read at a time, every compute thread waiting. The kernel reads ahead and has 4 threads faulting at once. fio did 2.3 GiB/s with 256 KB reads one at a time on the old machine, so the disk isn't the limit (O-10).
  - The proposal's success criterion is not met yet; loading ahead with worker threads (component 5) is next.
- Test 4, chunk size under the same limit (`LLAMA_PAGER_CHUNK_KB`): 256 KB 1583 ms per token (305240 faults), 1 MB 1486 (77341), 4 MB 1403 (20415). All IDENTICAL. 15x fewer faults made it only 11% faster, so the number of faults is not the main cost; the time goes somewhere in the read-and-copy path (O-10). Still slower than normal (1054).
- Summary and full logs in `results/step3/`.
- Profile (2026-11-01, D-51, `results/step3/profile/summary.txt`):
  - The handler thread is the bottleneck: busy on the CPU almost all the time (about 20 s in a 27 s run), 98% of it inside the kernel. pread is 56% of its time (page-cache work: adding pages, charging them to the cgroup, reclaiming to stay under the limit, copying out), UFFDIO_COPY 36%, madvise 5%, memset 2%.
  - Compute threads mostly spin-wait in libgomp (OpenMP). The machine is mostly idle: 1.6 of 4 CPUs busy (normal llama.cpp: 2.5, because each of its 4 threads handles its own faults).
  - 3 compute threads instead of 4: pager 1583 → 1429 ms per token, normal 1054 → 1304. So the final comparison should run normal at its best setting (4), and thread count can be a pager setting.

---

## Step 5a: O_DIRECT reads (component 5)

### D-52: Read with O_DIRECT through a second handle, on by default, with a fallback
- Date: 2026-11-01
- (Partly replaced by D-58: an O_DIRECT error now turns it off with a shared flag instead of closing the handle.)
- Decision: at start-up, open the model file again through `/proc/self/fd/N` with `O_DIRECT`. `serve()` reads with it first, asking for the whole page-aligned range; whatever it didn't read (end of the file, or a read that stopped off a page boundary) is finished with ordinary pread on the old handle. If the open fails, all reads are ordinary; if an O_DIRECT read fails, the handle is closed and reads are ordinary from then on, with one message each. `LLAMA_PAGER_DIRECT=0` turns it off for comparisons.
- Why: the profile (D-51) showed over half of the handler's time was page-cache work caused by ordinary pread: adding pages, charging them to the cgroup, reclaiming to stay under the limit, copying out. We never use that cached copy. O_DIRECT reads from disk straight into our buffer. It needs the buffer, offset and length aligned to the disk's block size (512 bytes on VCL); ours are all multiples of 4 KB already.
- Other options: `posix_fadvise(DONTNEED)` after each read (still fills and copies the cache); keep buffered reads and add worker threads only.
- Trade-off accepted: no kernel readahead, so each read waits for the disk; small reads may get slower. Bigger chunks and worker threads (next) are the answer if so. The fallback adds a second code path.
- Source: while building; profile D-51

### D-53: Zero only the part of the buffer past the end of the file
- Date: 2026-11-01
- Decision: `memset` only `[got, len)` after reading, instead of the whole buffer before reading.
- Why: only the last page of the file needs zero padding; clearing the whole buffer every time was 2% of the handler's time (D-51).
- Source: while building

### Step 5a results (2026-11-01, VCL 152.7.177.151, 3B, "Hello", 64 tokens, -t 4)
- No budget, no limit: output IDENTICAL, 7675 faults, 1918 MB, `O_DIRECT reads`, 64.4 ms per token (no change).
- Under the 1105 MB limit (page cache cleared each run, all outputs IDENTICAL), ms per token: normal 1024; pager with normal reads 1572; O_DIRECT 256 KB 1334, 1 MB 1169, **4 MB 842**.
  - **First time the pager beats normal llama.cpp under a limit: 1.22x faster**, reading 76 GB instead of 127 GB.
  - Disk reads now equal what's installed (76003 vs 75963 MB): no wasted readahead.
  - Profile (O_DIRECT, 256 KB): pread dropped from 25.8% to 3.3% of all samples; the handler went from 46% to 28%. UFFDIO_COPY is now 75% of the handler's CPU, mostly copying from our buffer into the new pages. The handler is busy only about 40% of the time; the rest is waiting for the disk, one read at a time.
  - Bigger reads now help a lot (unlike with buffered reads, test 4), because without readahead the chunk size is the size of each disk read.
  - Details: `results/step5a/summary.txt`.
- Not decided yet: the default chunk size (still 256 KB). 4 MB is best so far; 8 and 16 MB not tried (O-11).

---

## Step 5b: worker threads (component 5)

### D-55: Several handler threads on the same userfaultfd (LLAMA_PAGER_WORKERS)
- Date: 2026-11-01
- Decision: start `LLAMA_PAGER_WORKERS` handler threads (1-64). All of them poll and read the same userfaultfd; the kernel gives each fault message to exactly one reader, and that worker loads and installs the range. Default 1 until experiment A2 picks the number.
- Why: after O_DIRECT the single handler waits on the disk one read at a time and does all of UFFDIO_COPY's copying alone, while most CPUs are idle (step 5a profile). Several workers keep several reads in flight and spread the copying.
- Other options: one dispatcher thread handing jobs to a pool through a queue (it could merge duplicate faults before reading, but adds a hand-off per fault); prefetch threads per layer (that's loading ahead, the next step).
- Trade-off accepted: every worker wakes on each fault and all but one get EAGAIN (small CPU cost). Each worker has its own chunk-sized read buffer: 4 workers x 16 MB = 64 MB, which counts against the cgroup limit but isn't in the budget (the headroom was about 80 MB at 1105 MB).
- Source: while building; profiles D-51 and step 5a

### D-56: One lock for the bookkeeping; reading and copying outside it
- Date: 2026-11-01
- Decision: a mutex covers find_span, the "layer started" check, eviction (including madvise), cutting the range, and the in-flight list. pread and UFFDIO_COPY run outside it.
- Why: without it, two workers could both see the buffer full and drop two layers, or add the same layer twice.
- Trade-off accepted: madvise runs under the lock, so other workers wait for it (eviction was 3-5% of the handler's time). Known race, not seen: a worker still loading part of a layer that another worker has just evicted installs its pages after the eviction; they stay until that layer is evicted again (at most one chunk per worker; inferred). Fixed 2026-12-01 by D-79.
- Source: while building

### D-57: A fault on a range that's already being loaded waits for that load (partly replaced by D-65)
- Date: 2026-11-01
- Decision: `in_flight` holds the start offset of every range being loaded. A page always maps to the same range (same chunk, same span), so if its start is in flight, the worker skips the fault: the other worker's UFFDIO_COPY covers the page and wakes the waiting thread. Counted as "joined a load in progress".
- Why: llama.cpp's compute threads often touch the same chunk at almost the same moment; without this each fault would read it from disk again.
- Edge case: if the other worker finishes between the fault and the check, the range is read again and UFFDIO_COPY finds the pages already there (the EEXIST path): a wasted read, still correct.
- Source: while building

### D-58: An O_DIRECT error turns it off with a shared flag (replaces closing the handle in D-52)
- Date: 2026-11-01
- Why: with several workers, closing the handle while another worker is reading with it could make that read use a closed, or reused, file number. The handle now stays open and an atomic flag switches every worker to normal reads; the message is printed once.
- Source: while building

### D-59: Default read size 8 MB (resolves O-11)
- Date: 2026-11-01
- Decision: `LLAMA_PAGER_CHUNK_KB` default 256 → 8192.
- Why: experiment A1 (3 rounds under the 1105 MB limit, O_DIRECT): mean ms per token 4 MB 834, **8 MB 733**, 16 MB 747; normal llama.cpp 1088. 16 MB is no faster and needs a bigger buffer per worker.
- Trade-off accepted: with no budget, faults drop from 7675 to about 250, and a fault loads up to 8 MB even if only part is needed (reads are still cut at span edges with a budget, D-46). Tests that compare against 7675 faults must set `LLAMA_PAGER_CHUNK_KB=256`.
- Source: experiment A1, `results/a1_chunk/summary.txt`

### Step 5b results
- No budget, no limit (2026-11-01), all output IDENTICAL, all 1918 MB installed exactly once:
  - 256 KB, 1 worker: 7675 faults (unchanged). 256 KB, 4 workers: 26343 faults, of which 18668 joined a load in progress (7675 + 18668 = 26343).
  - 8 MB, 1 worker: 241 faults. 8 MB, 4 workers: 949 faults, 708 joined.
  - Why "joined" only shows with several workers: when one worker installs a chunk, UFFDIO_COPY wakes every thread waiting on it and the kernel drops their unread fault messages. With one worker those messages are never read; with several, other workers read them while the chunk is still loading.
- A2 under the limit (3 rounds, 8 MB reads, all IDENTICAL), mean ms per token: normal 1056; workers 1: 807, 2: 748, **3: 715**, 4: 729. Only about 10% from 1 to 3 workers, within noise between 2-4.
  - Profile: with 1 worker, UFFDIO_COPY is about 80% of the handler's time (copying from our buffer into the new pages 47%); O_DIRECT pread only 3%. About 1.5 of 4 CPUs busy.
  - Why workers alone help little: work only arrives when compute threads fault, and they mostly wait on the same one or two chunks, so extra workers sit idle and compute and loading take turns. Loading ahead is what gives them parallel work.
  - fio on this machine (`results/fio_vcl2`): O_DIRECT reads at 12 GB/s with one 8 MB read at a time, about 25 GB/s with several at once. The virtual disk isn't the limit for us (1.6 GB/s) or for normal llama.cpp (1.8 GB/s); both are limited by CPU work and waiting. Probably served from the host's memory: say so in the report.
  - Details: `results/a2_workers/summary.txt`.

### D-60: Default 3 worker threads
- Date: 2026-11-01
- Decision: `LLAMA_PAGER_WORKERS` default 1 → 3.
- Why: best mean in A2 (715 ms per token), and it leaves CPU for the 4 compute threads. Revisit after loading ahead, where workers should matter more.
- Trade-off accepted: 3 read buffers (24 MB at 8 MB each) count against the limit; peak memory 1074 MB of 1105.
- Source: experiment A2

---

## Step 5c: loading ahead, with tripwires (components 5 and 4)

### D-61: Load the next streamed layer ahead while compute works on the current one
- Date: 2026-11-01
- Decision: when compute reaches streamed layer l, keep l and the next `BUFFER - 1` streamed layers (in compute order, wrapping to layer 0 for the next token), evict every other streamed layer, and queue the new ones as chunk-sized ranges on the same grid as fault reads. Workers take queued ranges only when no fault is waiting. An eventfd wakes idle workers when ranges are queued. `LLAMA_PAGER_AHEAD=0` keeps the old behaviour (load on fault, drop the oldest).
- Why: A2 showed workers sit idle because work only arrives with faults, so compute and loading take turns. With BUFFER = 2 this is exactly the proposal's buffer: one layer in use, one loading.
- Other options: a separate prefetch thread (the workers are already idle most of the time); loading two or more layers ahead (that's BUFFER = 3+, experiment A5).
- Trade-off accepted: a range being loaded for a layer that gets evicted meanwhile is installed after the eviction (at most one chunk per worker, until that layer is evicted again; inferred, not seen). Fixed 2026-12-01 by D-79. At the end of a run the last layer loaded ahead is wasted.
- Source: while building

### D-62: Tripwires: leave each piece's first whole page out of loading ahead (resolves O-1)
- Date: 2026-11-01
- Decision: loading ahead skips each piece's first whole page (and the partly shared page before it). Any fault in a streamed layer other than the current one means compute has reached it; on its tripwire page only that page is served (the rest is loaded or queued).
- Why: a layer loaded ahead in full never faults, so without a tripwire the pager couldn't tell compute had arrived and would never queue the layer after it. The first page is where compute starts a layer: attn_norm is first both in the file and in compute order (map findings). The proposal's choice, so no llama.cpp hook is needed (O-1's fallback).
- Trade-off accepted: one extra 4 KB fault per piece per pass (about 1365 per run for the 3B model: 21 pieces x 65 passes). If a model starts a layer elsewhere, the tripwire fires later in the layer, or the next layer's first fault starts it instead: slower, not wrong.
- Source: proposal (tripwire pages); while building

### D-63: Ignore a fault whose page is already there (mincore)
- Date: 2026-11-01
- Decision: before anything else, `handle_fault` checks the page with `mincore`; if it's already in memory, the fault is counted as joined and ignored.
- Why: with several workers, a fault message can be read after another worker installed the page and woke the thread. With loading ahead such a stale fault in the previous layer would look like that layer starting again, and evict the layer compute is actually in.
- Source: while building (inferred race, not seen)

### D-64: When some pages are already there, copy around them instead of page by page
- Date: 2026-11-01
- Decision: after EEXIST/EAGAIN/ENOENT, continue UFFDIO_COPY from where it stopped, skipping only the page that's already there (or a hole), instead of retrying the whole range one page at a time.
- Why: a range ending in a kept shared page used to fall back to up to 2048 single-page copies for 8 MB. Ranges overlapping loaded data are common with loading ahead.
- Source: while building

### D-65: The in-flight list holds whole ranges; a fault waits if its page is inside one (replaces D-57's start-offset key)
- Date: 2026-11-01
- Why: ranges loaded ahead start after the tripwire, so they don't share start offsets with fault ranges. Checking whether the page lies inside any in-flight range works for both kinds.
- Source: while building

### Step 5c results
- Correctness, no limit (2026-11-01), all output IDENTICAL: no budget with 256 KB reads and 1 worker still 7675 faults; defaults (8 MB, 3 workers) 949 faults. Budget 962 MB, no limit: loading ahead off 780 ms per token; **on 393 ms per token**, 75202 of 76024 MB loaded ahead, 1394 tripwire faults, 1299 evictions, peak memory 1075 MB (same as before).
- No-budget run with defaults took 105 ms per token (no faults during generation): probably O-7 plus noise; check in the final runs.
- A3 under the limit (3 rounds, all IDENTICAL), mean ms per token: normal 1120; ahead off (3 workers) 749 (1.50x); ahead on with 1 worker 770, 2: 497, **3: 423 (2.65x)**, 4: 428. Peak memory 1058-1083 MB, under the 1105 MB limit.
  - 3 workers stays the default (D-60 confirmed): 1 worker can't keep up, 4 is no better.
  - With 1-2 workers the disk reads exceed what's installed (94.5 and 85.4 GB vs 76 GB): a fault loads a range that's still queued, and the queued job reads it again later (O-12). Small with 3 workers (77.4 GB).
  - Profile (3 workers): compute threads spin-wait in libgomp about 47% of samples; UFFDIO_COPY's copy 14%; ggml math 17%.
  - Details: `results/a3_ahead/summary.txt`.
- On the proposal's success test: 2.65x on the **3B** model at the 50% limit with identical output. The test itself is for **8B**, not measured yet. (Measured since: see "Grid results" below.)

### D-66: At a full budget, pin every layer and reserve no buffer (resolves O-13)
- Decision: if the budget covers all the weights (other tensors + all layers), `plan_budget` pins every layer and reserves no streaming buffer.
- Why: nothing is streamed in that case, so a buffer only wasted budget, and the 100% runs kept evicting layers.
- Alternatives: leave it as it was and report the 100% runs as streaming. Rejected: the 100% runs should show the pager with nothing to evict.
- Trade-offs: one more case in `plan_budget`. It stops evictions but doesn't make the pager faster than unmodified at 100% (grid: 0.90x on 3B, 0.73x on 8B).
- Checked: `pinned 28 of 28` on 3B and `pinned 32 of 32` on 8B, 0 evictions, identical output.
- Source: while building

### D-67: Budget percentages are of the whole file; non-weight memory measured again (resolves O-14)
- Decision: X% means X% of the region, the whole file including its header (3B 1925 MB, 8B 4692 MB). Non-weight memory is peak memory with the pager and no budget minus the MB installed, measured with the current code: 3B 166 MB, 8B 179 MB.
- Why: it matches the earlier 3B runs. The old 143 MB was measured before the 3 x 8 MB read buffers existed.
- Alternatives: percentages of the tensor bytes only (under 0.5% different).
- Trade-offs: the 3B 50% limit is now 1128 MB, not 1105 MB, so grid numbers aren't directly comparable with A3. The report should state the definition.
- Source: while building

### D-68: Cut the scope for the November 10 deadline
- Decision: keep the 8B model, the 100% fix, the swap baseline, the grid script, and the side-by-side and correctness runs. Cut the hints baseline (T5), the fix for ranges read twice (T4, O-12), the settings experiments (T7, so the defaults stay), and the extras (P1-P6). Do `token_embd` on demand (T2) only if 8B came in near or below 2x; it came in at 2.48x and then 2.68x, so T2 wasn't done. Use 3 runs per setting, not 5.
- Why: the deadline left about 4 days. See `PLAN.md`.
- Trade-offs: the proposal promised the hints baseline, 5 runs per setting and wider correctness testing. The report must say so. (Update: the huge-page idea was tried afterwards, with no gain: D-69.)
- Source: notes

### D-69: Huge pages for memory that is never dropped, with MADV_COLLAPSE (experiment P6, resolves D-04)
- Decision: `LLAMA_PAGER_HUGE=1`, off by default. The region starts on a 2 MB boundary. A background thread calls `madvise(MADV_COLLAPSE)` on each 2 MB block that is never dropped, once all its pages are loaded. It doesn't mark the region `MADV_HUGEPAGE`.
- Why: UFFDIO_COPY in missing mode on anonymous memory only installs 4 KB pages. `MADV_COLLAPSE` (Linux 6.1+) can merge them afterwards, but in a userfaultfd region only when no page of the block is missing, since the kernel won't fill holes behind the handler. Streamed layers are dropped every token, so only pinned layers and non-layer tensors qualify. Without `MADV_HUGEPAGE`, khugepaged leaves the region alone; it could otherwise merge a streamed layer that is about to be dropped.
- Result: no gain on VCL-4 (P6b, P6c): equal on 3B, 5% slower on 8B at the 50% limit. Most likely memory bandwidth, not TLB misses or prefetching, limits a multi-threaded sweep, and quantized dot products are compute-heavy.
- Other options: hugetlbfs with UFFDIO_COPY of whole 2 MB pages (needs root to reserve pages, and layers aren't 2 MB-aligned in the file); a 2 MB-aligned file layout.
- Source: experiment

### D-70: Separate the public pager header from its implementation
- Date: 2026-11-16
- Decision: keep only the two public function declarations in `pager/llama-pager.h`; move the implementation, private state, helpers, and non-Linux stubs to `pager/llama-pager.cpp`. Group related implementation functions into named sections. Install both files and add the `.cpp` to llama.cpp's `LLAMA_CORE_SOURCES` with the existing patch script.
- Why: requested code organization; callers should depend on a small interface and the implementation should compile once. Keep the paging algorithms, settings, and thread behavior unchanged.
- Other options: split each subsystem into a separate compilation unit, or retain the header-only implementation.
- Trade-off accepted: CMake now needs a patch as well as `llama-mmap.cpp`. The installer validates both patch sites before writing, handles fresh and previously patched checkouts, and can be rerun after source edits. One implementation file avoids exposing the shared state through a private header just to divide a roughly 700-line implementation.
- Experiment records: preserve existing header-only snapshots; future grid runs verify and save both files. This updates D-50's source-snapshot convention.
- Source: while building; user request

### D-71: Check the split source against the old code on one machine (E12), and build only `llama-completion`
- Date: 2026-11-17
- Decision: before any new experiment, build two llama.cpp trees on the same VM: `~/llama.cpp` with the split source (D-70), and `~/llama.cpp-old` with E9's header-only `llama-pager.h` (identical to the last commit's), patched with the last commit's installer. Compare outputs with no limit, then time both pagers against unmodified llama.cpp at the 50% limit, 5 shuffled rounds per model, at E9's best thread counts (unmodified `-t 4`, pagers `-t 3`). `setup.sh` now builds only the `llama-completion` target.
- Why: every result so far used the header-only code, and the split had never run on Linux (HANDOFF §2). Old and new side by side on one machine separate a code change from machine differences; comparing the new code only with E9's numbers from another VM could not. The build change: on 2026-11-17 the full build failed in llama.cpp's web-UI asset step (the "latest" UI download no longer matches b11744's file list), which also stopped `setup.sh` before the model download. The experiments only run `llama-completion`, which doesn't need the UI.
- Other options: compare the new code only with E9's numbers (different machine; absolute times differ between VMs); check only that the output is identical (wouldn't catch a slowdown); fix the UI step by pinning the UI download (more work, not needed).
- Trade-off accepted: about an hour of machine time, one prompt ("Hello", 64 tokens); the six-prompt check follows separately. `llama-server` and the other tools are no longer built.
- Source: while building

### D-72: Trace page-cache reads and evictions with bpftrace to test the LRU claim (E13)
- Date: 2026-11-17
- Decision: run unmodified llama.cpp under the limit (3B at 50% and 75%, 8B at 50%; `-t 4`, "Hello", 16 tokens) with `bpftrace` on two kernel tracepoints, `filemap:mm_filemap_add_to_page_cache` and `filemap:mm_filemap_delete_from_page_cache`, filtered to the model file's inode. Count pages in the kernel per 50 ms × 2 MiB bucket, print the counts at the end, and map buckets to layers on the Mac with the independent layer map (`plot_e13.py`). Repeat each run once without tracing to measure the overhead.
- Why: the project's motivation (D-01, D-02: "Linux evicts the layer needed next") was only inferred from reads ≈ the whole model per token; nothing showed the eviction order. The tracepoints report every page added to or removed from the page cache with its file index, which is exactly the eviction order. Counting in the kernel keeps the output small (tens of thousands of buckets instead of tens of millions of events) and avoids dropped events.
- What is measured: per layer and per pass, the share of the layer evicted since its previous read; when the eviction finished relative to the re-read; and the rank correlation between the order layers were read and the order they were evicted. A simulation of strict LRU on the 3B layer order gives 100% evicted and a correlation of 1.0. Note that strict LRU evicts a layer about (cache size ÷ model size) of a token after its use, not "just before" the next use; the precise claim is that of the pages in memory, the one evicted is the one needed soonest.
- Other options: sample residency with `fincore` or `mincore` every 50 ms (simpler, but coarser and misses pages read and evicted between samples); trace page faults (shows reads, not evictions); a kernel module (unnecessary).
- Trade-off accepted: the trace slows the run somewhat (measured by the untraced repeat); 16 tokens instead of 64 to keep the trace short; the kernel may evict in large batches, so 50 ms buckets blur the order slightly. MGLRU is enabled on this VM (`lru_gen` 0x0007), so this traces MGLRU, not the classic two-list LRU.
- Result (2026-11-17): confirmed for unmodified llama.cpp: the whole model is read every pass at 50% and 75%, every layer is evicted between uses, in the order it was read (correlation 1.000). Not expected: with `MADV_SEQUENTIAL` or `MADV_RANDOM` on the mapping (added to E13 after the E14 smoke test), Linux keeps a fixed half of the file and reads half as much. So "the kernel can't help" is too strong: its default treatment of mmap accesses is what fails. Our explanation (inferred from the kernel source, not checked on this kernel): since Linux 6.3, `vma_has_recency()` ignores accessed bits in `VM_SEQ_READ`/`VM_RAND_READ` mappings, leaving only refault-distance detection, which keeps a stable subset of a loop about twice the memory. E14 measures what this does to speed.
- Source: while building; result from experiment E13

### D-73: Build the hints baseline (resolves D-03; reverses the D-68 cut of T5)
- Date: 2026-11-17
- Decision: `LLAMA_HINTS=<mode>` keeps llama.cpp's normal file mapping and gives the kernel hints that follow the pager's plan, in five modes: `random` and `sequential` (whole-mapping `madvise`), `pin` (`mlock` the non-layer tensors and the layers `plan_budget()` pins, same budget as the pager), `stream` (pin, plus at each streamed layer's start `MADV_WILLNEED` on the next streamed layer and `MADV_DONTNEED` + `POSIX_FADV_DONTNEED` on streamed layers outside the pager's window of `LLAMA_PAGER_BUFFER` layers), and `cb` (layer events only, no hints). Layer starts come from llama.cpp's scheduler evaluation callback, which the patch installs in `llama_context` when no other callback is set: it asks to see each `attn_norm-<layer>` node. A helper thread gives the hints, so compute never waits for them. The code is a separate section of `llama-pager.cpp` and reuses the pager's layer map, plan and window logic.
- Why: the proposal promised this baseline (D-03) to show whether userfaultfd is needed or kernel hints get the same benefit; it is the comparison a reviewer asks for first. Splitting it into modes shows which part of the pager's gain the kernel can reach with each kind of hint: no readahead or more readahead, pinning alone, or pinning plus streaming. `cb` separates the callback's cost (it splits each pass into about 30 graph pieces with a synchronization each) from the hints' effect. A helper thread matches the pager, whose workers also read on their own threads.
- Other options: detect layer starts without the callback, by polling `mincore` on the mapping (racy, slow); patch `common` or the completion tool to set the callback (more edits outside `src/`); `LD_PRELOAD` (can't see layer starts); give hints from the compute thread (simpler, but `MADV_WILLNEED` allocates and submits reads synchronously, so compute would wait).
- Trade-off accepted: the patch now edits a third file, `src/llama-context.cpp` (two edits), and `llama-mmap.cpp` gets one more; with `LLAMA_HINTS` unset nothing changes. `mlock` needs a memlock limit above the pinned size: about 992 MiB on the VCL user session, enough for 3B at 50% (761 MiB) but not for 8B, so these runs go through `sudo systemd-run --uid` with `LimitMEMLOCK=infinity`, as E5 did. Hints are advice: the kernel may still evict a range read ahead before compute uses it; that is part of what this measures. Not yet built or run on Linux when written.
- Result (E14, 2026-11-17): the hints work and the output stays identical. `MADV_SEQUENTIAL` alone makes unmodified llama.cpp about 2x faster; the full pin-and-stream hints reach 2.15x (8B) and 2.08x (3B). The pager is 1.44x (8B) and 1.55x (3B) faster than the best hint while reading as much or more, so userfaultfd still pays, but for how it reads, not how much.
- Source: while building; design from NEXT_TASKS T5; result from experiment E14

### D-74: Test the spread placement of pinned layers against bunched placements (E18)
- Date: 2026-11-17
- Decision: `LLAMA_PAGER_PIN=spread|front|back` chooses where `plan_budget()` puts the pinned layers. `spread` (the default, D-02's rule) is unchanged. `front` pins the first P layers, `back` the last P, with P taken from the spread plan (fewer only if those layers don't fit), so the three differ only in placement: the same layer count, pinned bytes within 3%. E18 runs the pager (`-t 3`) with each placement at the 50% and 75% limits, both models, 5 shuffled rounds. The hints baseline reads the same setting, since it uses the same planner.
- Why: D-02's reason for spreading ("each pinned layer gives the disk a break to load the next streamed layer") was inferred and only simulated; E13 then showed that Linux with `MADV_SEQUENTIAL` keeps a bunched block, so the question became concrete. Keeping P fixed matters: on 3B, filling the budget with the first layers would fit 9 instead of 8 (smaller early layers), which would let `front` read less for a reason unrelated to placement.
- Other options: let each placement fill the budget (confounds placement with bytes read); simulate only (what D-02 had).
- Trade-off accepted: one more setting in the planner, off by default. At 25% the budget pins 0 or 1 layer, so placement is only tested at 50% and 75%.
- Result (E18, summarized 2026-12-01): spreading is faster at 75% (8B 1.11x, 3B 1.07x over the better bunched plan) and about equal at 50% (1.04x, 1.01x); never worse. The default stays spread.
- Source: while building

### D-75: Measure the inputs to the proposal's lower bound on this machine (E16)
- Date: 2026-11-17
- Decision: E16 measures the read speed of the model file with fio (8 MiB reads: O_DIRECT with 1 and 3 jobs, like one and three pager workers, and buffered with 1 job, cache cleared before each, 20 s each) and compute time with no limit (unmodified, `-t 3` and `-t 4`, both models, 5 rounds). The bound per token is max(compute time, bytes streamed per token ÷ read speed), with bytes streamed from the pager's plan and counters.
- Why: the proposal states this bound (PROJECT_NOTES "Lower bound per token") but it was never computed. It tells how far the pager is from the best a perfect pager could do on this machine, and so where the remaining time goes.
- Other options: use the fio numbers from VCL-2 (another machine); estimate compute time from E12's single runs (too few, E8 showed no-limit runs vary a lot).
- Trade-off accepted: fio reads the file in order from up to three places, which is close to, not the same as, the pager's pattern. The VM disk is served from host memory, so the bound is mostly compute-bound here.
- Source: while building; formula from the proposal

### D-76: Time page-fault waits with one bpftrace probe for every system (E15)
- Date: 2026-11-17
- Decision: E15 times every call to the kernel's `handle_mm_fault()` from the llama-completion process (kprobe + kretprobe, filtered by the process name), for unmodified, `sequential`, `stream`, and the pager at `-t 3` and `-t 4`, both models at 50%, 2 rounds. It records the total, a histogram, the total per thread and per second.
- Why: Linux's fault counters don't see the pager's faults (pager runs show only start-up major faults), so fault counts can't compare the systems; time spent waiting can. A file fault waits for the disk inside `handle_mm_fault()`, and a userfaultfd fault sleeps inside it (`handle_userfault`) until a worker installs the page, so one probe measures both the same way.
- Other options: a timer inside the pager (sees only the pager); `perf sched` or off-CPU profiling (heavier; mixes in OpenMP waits); `/proc/<pid>/schedstat` (no split by cause).
- Trade-off accepted: a retried fault is timed as two calls (the gap between them isn't counted); the pager's worker threads have the same process name and their few faults are included; the probes add about a microsecond per fault, so the traced runs' times are only used for shares, not as speed results.
- Result (E15, summarized 2026-12-01): compute threads spend 84-85% of the run in faults with unmodified llama.cpp, 70-77% with the hints, and 26-34% with the pager at `-t 3`, in about 1% as many faults.
- Source: while building

### D-77: The final grid (E19) (where it runs: replaced by D-81)
- Date: 2026-11-17
- Decision: one machine (VCL-6), final code. Both models; 25/50/75/100% of the file plus non-weight memory (the grid's limits, D-67) and no limit. Six systems, each at its best thread count from E9 and E14, plus the pager at the old grid's `-t 4`: unmodified `-t 4`, swap `-t 4`, `LLAMA_HINTS=sequential` `-t 4`, `LLAMA_HINTS=stream` `-t 3`, pager `-t 3`, pager `-t 4`. 5 rounds (the proposal's number), except swap: 3 rounds. Each round runs every setting once in shuffled order. All runs start through `sudo systemd-run --uid` with `LimitMEMLOCK=infinity`. A 4 GB swap file was added so the swap baseline fits 8B at 25% and 50%. Not run: swap and `stream` with no limit.
- Why: the earlier grid (VCL-3) had 3 runs, only `-t 4`, and no hints baseline; later results came from other machines and sessions. This grid puts every system the report compares in one session on one machine.
- Other options: 5 rounds of swap too (about 2 more hours; swap is the slowest system everywhere in the old grid, so more rounds wouldn't change any conclusion); keep 2 GB of swap and skip 8B swap at 25% and 50%.
- Trade-off accepted: about 6 hours of machine time. The swap file is on the same virtual disk and may perform differently from VCL-3's swap partition, so swap numbers aren't comparable across machines.
- Result: the first run, on VCL-6 (2026-11-17), stopped being copied after 163 of 264 runs, and VCL-6 became unreachable. On 2026-12-01 Smruthi had those results erased and E19 run again on VCL-7 (D-81). The erased files are still in git, in commit b328272. The VCL-7 rerun finished all 264 runs; its results are under D-81.
- Source: while building

### D-78: A fault takes the queued ranges it reads off the queue (resolves O-12)
- Date: 2026-12-01
- Decision: in `handle_fault`, under the lock and just before the range goes into `in_flight`, remove every queued load-ahead job that lies wholly inside the fault's range `[off, end)`. Count them (`skipped`, printed at exit as "queued ranges a fault read first"). `LLAMA_PAGER_DEDUP=0` turns this off, so the old behaviour can be measured with the same build (E20).
- Why: when compute reaches a layer before loading ahead has finished it, compute faults on ranges still in the queue. The fault reads the range, and later the queued job reads it again; its UFFDIO_COPY then finds every page already there. A3 measured 94.5 GB read for 76 GB installed with 1 worker, 85.4 with 2, 77.4 with 3. On a capped disk (E6) the pager also read more than with no cap, possibly for this reason (not tested yet).
- Why "wholly inside" is enough: within a piece, fault ranges and queued ranges are cut on the same chunk grid, and the fault's range is cut to the same piece. So a queued range of that piece is either inside the fault's range or apart from it. The only partial overlap is a piece's last page when it is shared with the next span (D-45); that job is left in the queue and reads one page twice at most.
- Other options: have the fault take the queued job and serve exactly its range (same effect, but the fault's own range can be bigger, from the piece's start); check the queue in `take_job` against pages already present with `mincore` (a system call per job, and it can't see a fault that is still reading).
- Trade-off accepted: one pass over the queue per fault, under the lock (at most about 40 jobs with a 2-layer buffer; tripwire faults are one page and remove nothing). `LLAMA_PAGER_DEDUP` adds a setting that only exists for the experiment.
- Result (E20, 5 rounds, 2026-12-01): with the fix every setting reads what it installs (within 0.1 GB). Extra reads removed per run: 8B 39.7 GB with 1 worker, 8.8 GB with 3, 17.6 GB at 500 MB/s; 3B 16.4 / 9.0 / 1.7 GB with 1 / 2 / 3 workers. Faster: 8B 1.28x (1 worker), 1.05x (3 workers, the default), 1.14x at 500 MB/s; 3B 1.15x / 1.08x / 1.01x. This was E6's extra reads under a cap.
- Source: while building

### D-79: Drop a range again if its layer was evicted while it loaded (fixes the known race in D-56 and D-61)
- Date: 2026-12-01
- Decision: after a worker installs a range of a streamed layer (a queued job or a fault), it takes the lock and checks whether that layer is still in `loaded`. If not, the layer was evicted while the range was being read, so the worker drops the range again with `MADV_DONTNEED`, rounded inward to the layer's pieces like `evict()` (shared edge pages stay, D-45). Counted as "ranges dropped after a late load". `evict()` now uses the same helper, `drop_pages()`.
- Why: before, such pages stayed in memory until the layer was evicted again: up to one chunk (8 MB) per worker above the budget. Under `MemorySwapMax=0` and a tight limit that could get the process killed. It was never seen in the counters on the fast VCL disk, but it becomes likelier when reads are slow (E6's capped disk).
- Why the check is right: a range is only taken while its layer is in `loaded` (eviction removes the layer's queued jobs, and a fault on a streamed layer adds it to `loaded` under the same lock). So "not in `loaded` now" means it was evicted in between. If it was evicted and then queued again, it's in `loaded` and the pages are wanted, so they stay. The check and the drop run under the lock, so a fault can't start that layer again in between. Dropping is always safe for the output: a dropped page is read from the file again on its next fault.
- Other options: a generation number per layer, bumped on eviction and compared after the load (more exact, more state); cancel the read (pread can't be cancelled); leave it as a known issue for the report.
- Trade-off accepted: a `std::find` over `loaded` (2 entries by default) after every load, under the lock; when it fires, one `madvise` under the lock, like eviction (D-56).
- Result (quick check, 2026-12-01): it acted twice in one 3B run at 50% with 3 workers, so the race does happen; no counter could see it before.
- Result (E20): most late loads were the double reads of D-78. With D-78 off, 4-41 ranges per run at full disk speed and 515 per run at 500 MB/s; with D-78 on, 0-2.4. None with 1 worker, since the one worker does both the evicting and the loading.
- Source: while building

### D-80: Measure D-78 and D-79 with one build, old and new behaviour side by side (E20)
- Date: 2026-12-01
- Decision: E20 runs one build on one machine, the pager at `-t 3` (its best, E9) with `LLAMA_PAGER_DEDUP=1` and `=0`: 3B at 50% with 1, 2 and 3 workers (A3's setup); 8B at 50% with 1 and 3 workers; 8B at 50% with reads capped at 500 MB/s (E6's setup), 3 workers. Unmodified llama.cpp `-t 4` at 50% for both models, so the new code's speedup can be stated. 5 shuffled rounds, through `sudo systemd-run --uid` (needed for the cap). Records disk reads, MB installed, the two new counters, peak memory, and the output check.
- Why: read bytes minus installed bytes measures the double reads directly. 1 worker is where A3 saw the most of them. The capped run tests whether D-78 explains E6's extra reads. `LLAMA_PAGER_DEDUP=0` avoids comparing two builds or machines.
- Other options: compare against A3 and E6 directly (other machines and code); add a switch for D-79 too (it only acts when its counter is above zero, which the logs show).
- Trade-off accepted: about 2.5 hours of machine time (inferred from earlier run lengths). No switch for D-79, so its effect on speed can't be separated; it is judged from its counter and peak memory.
- Result: all 70 runs IDENTICAL. Pager with both fixes over unmodified at 50%: 8B 3.16x, 3B 3.34x (D-78 off: 3.02x, 3.30x). `results/e20_dedup/summary.txt`.
- Source: while building

### D-81: Run E19 again on VCL-7 with the final code, after E20
- Date: 2026-12-01
- Decision: erase the incomplete VCL-6 results of E19 and run the same script (D-77's design, unchanged) on VCL-7, with the code that now includes D-78 and D-79. A queue script (`results/queue_e20_e19.sh`) waits until E20 has finished, adds a 4 GB swap file as on VCL-6, then starts E19. `e19.sh` now also saves the pager files it ran with.
- Why: Smruthi's call: VCL-6 isn't coming back, and an experiment with 2-3 runs per cell on code that has since changed isn't the final grid. Running after E20 keeps the two experiments from slowing each other's runs.
- Other options: keep the 163 runs and add rounds 4-5 on VCL-7 (mixes two machines and two code versions in one table); keep them as a separate, older result (Smruthi chose to erase them).
- Trade-off accepted: about 5 more hours of machine time (inferred from the VCL-6 run: 163 runs took 3 h 18 min, and rounds 4-5 have no swap runs). The reservation must last until E20 and E19 have both finished.
- Result (2026-12-01, 10:14-14:28 EST, 4 h 14 min): all 264 runs exit 0 and are IDENTICAL. Below 100%, pager `-t 3` is the fastest system at every limit on both models: over unmodified 8B 2.34x / 3.19x / 4.59x and 3B 2.54x / 3.27x / 5.10x at 25 / 50 / 75%, and 1.52x to 1.60x over the full hints baseline (`stream`), the best other system everywhere. Unmodified llama.cpp stays at the same speed from 25% to 75%. Swap is the slowest everywhere (8B at 50%: 6.5x slower than unmodified). Without pressure, the pager at `-t 4` is within 2% of unmodified (3B with no limit: 6% slower, within the noise). Matches E20 from the same morning within 2%. `results/e19_final_grid/summary.txt`.
- Source: while building

### D-82: One script that turns any experiment log into a table (`scripts/summarize_log.py`)
- Date: 2026-12-01
- Decision: add `scripts/summarize_log.py <log>`. It reads the one-line-per-run logs that every experiment script writes (`name_rN exit=... read_MB=... eval="X ms per token" output=IDENTICAL`), groups runs by name without the round suffix, and prints runs, mean, sd, best and median ms per token, mean GB read, and how many were identical.
- Why: the code submission must name the script that produces each figure and table in the report. E2-E11 and A1-A3 have no summary script (their numbers were worked out from the logs when each ran). Checked against the report: E9 (3,841 / 4,766 / 1,433 / 1,219 ms), E8 best and median, E5, E6 and E11 speedups all come out the same.
- Other options: one summary script per old experiment (more code, same result); say in the README that those numbers were computed by hand (true, but not reproducible by a script).
- Trade-off accepted: it doesn't compute speedups. The README says a speedup is the ratio of two means from its table.
- Source: while building

### D-83: `setup.sh` installs the analysis tools, and can download the 8B model
- Date: 2026-12-01
- Decision: the setup script now also installs bpftrace, python3-matplotlib, python3-numpy, python3-yaml, python3-tqdm and perf (`linux-tools-$(uname -r)`, allowed to fail). `WITH_8B=1` also downloads the 8B model (URL checked on 2026-12-01: size and SHA-256 match `results/models_sha256.txt`).
- Why: the submission asks for a setup script that installs every dependency. Before, these were separate manual steps (HANDOFF section 2, step 4, and section 6).
- Other options: list them in the README as manual steps only.
- Trade-off accepted: setup takes a little longer. Not run on a fresh machine since this change (the Mac can't run it), only checked with `bash -n`. The perf package must match the kernel, so a failure there prints a message instead of stopping the script.
- Source: while building

### D-84: The README follows the submission's required sections
- Date: 2026-12-01
- Decision: README.md now has the sections the submission asks for (team members, Overview, Our code, Dependencies, System, Build, Run, Figures and tables), added around the existing description, design and results, which stay. "Figures and tables" maps every figure and table in the report to its data folder, run script and summary or plotting script. Machines are numbered 1-7 in the order used, not by their VCL names.
- Why: the graders build and run the code from the README alone, and the README is also read by people outside the course, so it still avoids internal files and experiment numbers in its prose.
- Other options: a separate SUBMISSION.md (the instructions name the README).
- Trade-off accepted: a longer README.
- Source: while building
- Update 2026-12-01: the per-machine table was removed by D-85.

### D-85: README rewritten in plain language, with more tables and diagrams
- Date: 2026-12-01
- Decision: README.md was rewritten with short sentences and no filler. Dense paragraphs became tables (budget split, how we measured, why the pager is faster, the parts of the memory-limit command, the tests). A sequence diagram shows the tripwire. The table of machines 1-7 was replaced by a pointer to the machines table in `results/README.md`. "Avoiding wasted work" was cut to two sentences, and "Repository layout" was removed because "Our code" covers it. All numbers and the required sections are unchanged.
- Why: the user found the README hard to read and said it sounded machine-written. The professor's rubric only requires the sections, not the extra detail.
- Other options: keep the per-machine table (it repeated `results/README.md`).
- Trade-off accepted: less detail in the README itself. The details are still in `results/`.
- Source: user request

### D-86: The final grid is the report's main result, with its own chart
- Date: 2026-12-01
- Decision: `scripts/make_charts.py` draws a new chart, `results/charts/e19_time_per_token.png`, from `results/e19_final_grid/summary.csv`. It shows five systems at every limit on both models. The pager is drawn at its faster thread count at each limit (3 threads below 100%, 4 at 100% and with no limit). The README's main result, kernel-hints table and table of other limits now use E19 (8B 3.19x, 3B 3.27x at 50%) instead of E20, E14 and the first grid. The README's "Figures and tables" section follows the report's new numbering (Figures 1-6, Tables 1-18).
- Why: E19 ran every system at every limit on one machine with the final code, so it replaces three older sources with one. Drawing the pager at 3 threads everywhere would show it 35% slower than it is when the model fits, where 4 threads is the right setting.
- Other options: keep the first-grid chart (older code, 4 threads for every system, no hints baseline), or plot both pager thread counts (seven lines, hard to read).
- Trade-off accepted: the README's 50% numbers changed slightly (3.16x and 3.34x from E20 became 3.19x and 3.27x from E19). Both ran on the same machine on the same day and agree within 2%.
- Source: user request (report rewrite), while building

### Grid results
- E1, the first 8B result (2026-11-06, 3 rounds, all IDENTICAL), at the 50% limit: normal 4863, pager 1962 ms per token (2.48x).
- Grid (2026-11-06 to 11-07, 108 runs on one machine, all IDENTICAL): **8B at 50%: normal 4630, pager 1729 ms per token (2.68x). The proposal's success test is met.**
- Other pager results against unmodified: 8B 1.91x at 25%, 2.97x at 75%; 3B 2.10x at 25%, 2.48x at 50%, 3.64x at 75%. At 100% and no limit the pager is slower (0.73x to 0.90x).
- Swap is slower than unmodified at every limit below 100%, 8B at 25% most of all (24501 ms per token, 0.18x).
- E2 (2026-11-07, VCL-4, 3B at 50%, 3 rounds, all IDENTICAL), each idea measured side by side: normal 1832; first 2394 (0.77x); + O_DIRECT 8 MB 1075 (1.70x); + 3 workers 1112 (1.65x, no gain on its own); **+ loading ahead 697 (2.63x)**. Confirms D-52 and D-61/D-62 brought the gains.
- E3 (2026-11-07, VCL-4): 2 other prompts at 128 tokens, both models; every pager run at the 25% and 50% limits IDENTICAL to unmodified.
- E4 (2026-11-07, VCL-4), the success test with the proposal's 5 runs: **8B at 50%: normal 3771 ± 135, pager 1473 ± 115 ms per token (2.56x)**, all IDENTICAL. Every round is above 2x (2.28x-2.80x), and so is the slowest pager run against the fastest normal run (2.24x).
- E5 (2026-11-07, VCL-4, 3B at 50%, disk reads capped with the cgroup io controller, 3 rounds, all IDENTICAL): 2.29x with no cap, 2.27x at 2000 MB/s (never reached), **1.63x at 500 MB/s**. There both systems read at the cap, so the speedup equals the read ratio. A slower disk shrinks the pager's lead to its read saving; it doesn't grow it, as had been guessed.
- E6 (2026-11-08, VCL-4, the same on 8B at 50%, all IDENTICAL): 2.60x with no cap, 1.62x at 1000 MB/s, **1.42x at 500 MB/s**, again equal to the read ratio. Under a cap the pager reads more (128 → 134 → 141 GB), probably layers loaded ahead being evicted and read again; not fixed (no code changes before the deadline).
- E7 (2026-11-08, VCL-4, 5 rounds, all IDENTICAL): 8B at 25%: 4022 vs 2026 ms per token (**1.99x**, one round at 1.79x); 8B at 75%: 2.96x; 3B at 50%: 2.48x. The last two match the grid exactly.
- E8 (2026-11-08, VCL-4, no limit, 5 rounds, all IDENTICAL): too noisy for means; every system has runs 2-4x slower than its best. Best runs: 3B unmodified 110, anon (`--load-mode none`) 108, pager 122; 8B 242 / 244 / 244. perf shows slow runs spending 35-41% of samples spinning in OpenMP (4 threads on 4 vCPUs), the fast one 4%. So the grid's 0.84x with no limit is mostly noise; the pager's own cost is up to about 11% on 3B and too small to see on 8B.
- P6 (2026-11-08, VCL-4, D-69): huge pages through `MADV_COLLAPSE` work with userfaultfd but give no gain: with no limit and `-t 3`, 3B 154 vs 156 ms, 8B 325 vs 325; at 50% with `-t 3`, 3B 549 vs 546, 8B 1331 vs 1264. Microbenchmark: +11% on one thread, none on 4 (memory bandwidth).
- Compute threads (P6c): with `-t 3` the pager is faster at 50% (8B 1264 vs 1473 ms with `-t 4`) and unmodified slower (4407 vs 3771). Speedups at the same thread count: 3.70x (3B) and 3.49x (8B); each at its best: 3.60x and 2.98x, from different experiments. The `-t 4` results understate the pager, because its workers compete with 4 compute threads for 4 vCPUs.
- Full tables: `results/README.md`; charts: `results/charts/`.

---

## Open decisions (not made yet)

- **O-1:** ~~how to detect that a layer has started: tripwire pages (proposal) or a one-line hook in llama.cpp (fallback in notes).~~ Resolved 2026-11-01: tripwire pages (D-62).
- **O-2:** VCL or bare metal for the final numbers. Update 2026-11-07: the grid ran on VCL, and bare metal wasn't tried. State this in the report.
- **O-3:** ~~8B model, or 3B only. Now likely 8B too, since the deadline moved (O-4).~~ Resolved 2026-11-07: both were run.
- **O-4:** ~~deadline: second week of November or Dec 1. Resolved 2026-10-29: pushed to mid-December. Plan to extend the project.~~ Corrected 2026-11-06: the deadline is November 10, 2026 (D-68).
- **O-6:** ~~which extensions to add beyond the proposal.~~ Resolved: none, for the deadline (D-68). They go in the report as future work.
- **O-7:** (Update 2026-11-07: the grid confirms the gap across 6 runs per setting: with no limit, 3B 160 vs 191 and 8B 387 vs 458 ms per token, unmodified vs pager, with large noise. The cause wasn't investigated.) generation is slower with the pager even when nothing faults (2026-10-29, VCL 152.7.177.151, 3B, 64 tokens, "Hello"). ms per token: normal mmap about 63 (62.5-65.1, one outlier 89.4); `--load-mode none` (weights in ordinary program memory) about 68 (65.7-70.1); pager about 71-90. No huge pages in either case, single NUMA node. So part of the gap comes with ordinary anonymous memory in general, and the pager adds more. Needs more runs to separate from noise. A guess, not tested: the physical layout of the pages. Related to the professor's page-layout question (D-04).
- **O-8:** ~~store each layer as a list of contiguous pieces instead of one [start, end) range (needed because of layer 20), and count shared pages between neighbours in file order.~~ Done 2026-10-29: D-37, D-38, D-39.
- **O-9:** ~~what eviction does with a piece's shared first and last page: leave them in memory (up to 2 extra pages per piece, 8 KB) or drop them and let the neighbour fault them back. Decide when eviction is built.~~ Resolved 2026-10-29: leave them (D-45).
- **O-10:** the single handler thread serves about 1.5 GB/s even when the file is in RAM (pread + memset + UFFDIO_COPY, 256 KB at a time; test 2), and about 0.84 GB/s under the limit even with 4 MB reads (test 4). Bigger reads barely help, so per-fault cost isn't the main problem. Measured 2026-11-01 (D-51): one handler thread doing all the kernel work; over half of it is page-cache overhead from ordinary pread. Proposed order (not decided): (1) O_DIRECT reads, which skip the page cache (no adding, charging, reclaiming or copying out); (2) several worker threads, to spread the reads and UFFDIO_COPY over the idle CPUs; (3) loading ahead; (4) maybe UFFDIO_MOVE (newer kernels; check 6.8 has it) to move pages into the region instead of copying them. Update 2026-11-01: (1) done (D-52), 1.22x faster than normal with 4 MB reads. Now the handler waits on the disk one read at a time, and UFFDIO_COPY's copy is its biggest CPU cost. Update after A2: (2) done, small gain; the disk turned out not to be the limit (fio: 12-25 GB/s). The remaining cost is UFFDIO_COPY's copy plus compute and loading taking turns. Next: (3) loading ahead. Later, to remove the copy itself: UFFDIO_MOVE, or the minor-fault mode (weights in a memfd, installed with UFFDIO_CONTINUE without copying).
- **O-12:** (Resolved 2026-12-01: D-78, measured in E20.) a fault on a range that's queued to load ahead (not yet in flight) loads it, and the queued job reads it again later. Fix: when a fault's range matches a queued job, remove the job (or have the fault take it). Wasted 18 GB per run with 1 worker, 1.4 GB with 3 (A3). Update 2026-11-07: not fixed, cut for the deadline (D-68); report it as a known issue.
- **O-13:** ~~at a 100% budget `plan_budget` still reserves the streaming buffer, so it can't pin every layer (3B: 308 + 122 + 1610 = 2040 MB needed vs 1918 MB of weights) and keeps streaming some. Fix: if the budget covers all weights, pin everything with no buffer (`NEXT_TASKS.md` T3).~~ Resolved 2026-11-06: D-66.
- **O-14:** ~~which "weights" the budget percentages refer to. So far 50% = 962 MB = half of the 1925 MB region (the whole file, header included); the tensors are 1918 MB. Under 0.5% apart; pick one for the grid and say so in the report.~~ Resolved 2026-11-06: the whole file (D-67).
- **O-11:** (resolved 2026-11-01: 8 MB, D-59) default chunk size. 256 KB now; with O_DIRECT, 4 MB was much faster (842 vs 1334 ms per token). Try 8 and 16 MB, then set the default. Bigger chunks don't break the budget, since reads are cut at span edges (D-46).
- **O-5:** how to split the memory budget: how many pinned layers, and which ones. Update 2026-11-07: the settings experiments were cut (D-68), so the grid uses the defaults: a 2-layer buffer and evenly spread pinned layers.
  - Spread vs bunched (2026-10-29, corrected after simulation): spreading was never worse. A simple simulation (3B, 28 layers, 10 pinned, compute 2.3 ms per layer) gave, with a 2-layer buffer: fast disk (7 ms per layer) spread 126 ms vs bunched 139.6 ms per token (bunched about 11% slower); slow disk (28 ms per layer) no difference. With a 3-layer buffer the fast-disk gap shrinks to about 5%. So buffer size matters as much as placement: a bigger buffer vs more pinned layers is a real trade-off. Plan: default to spread, make placement and buffer size settings, and measure.
  - The tied output head (token_embd, probably about 300 MB, read in full every token) is a separate, bigger pin-or-stream choice. Get its exact size from the layer map.
