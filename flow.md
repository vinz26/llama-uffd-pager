# How the code runs

This file follows execution through the files and functions: where each program starts, which function calls which, in what order, and where it ends.

There are four things that run:
1. **Build time:** `setup.sh` patches and builds llama.cpp.
2. **Milestone 1:** `tests/pager_test.c`, a standalone program.
3. **Milestone 2:** `llama-completion` with `LLAMA_PAGER=1`, where llama.cpp runs on our pager.
4. **Hints baseline:** `llama-completion` with `LLAMA_HINTS=<mode>`, where the kernel pages llama.cpp's normal mapping and our code only gives it hints (section 4b, D-73).

Section 4 shows the **fault path**: what happens every time a thread touches a missing page. Both programs use it.

llama.cpp line numbers are for tag b11744 **before** the patch. Our own files are linked with their line numbers.

---

## 1. Build time

```
setup.sh
 ├─ apt-get install build tools                 (skip with SKIP_APT=1)
 ├─ git clone llama.cpp at b11744 → ~/llama.cpp
 ├─ python3 pager/apply_pager_patch.py --llama-dir ~/llama.cpp
 │    ├─ validates the mmap hooks, the llama-context.cpp hooks and the CMake source-list
 │    │    entry (also accepts an existing patch, or an old one missing the hints hooks)
 │    ├─ installs llama-pager.h and llama-pager.cpp → ~/llama.cpp/src/
 │    └─ patches src/llama-mmap.cpp and src/llama-context.cpp (hints baseline),
 │         and adds llama-pager.cpp to src/CMakeLists.txt
 ├─ cmake -B build && cmake --build build --target llama-completion   (skip with SKIP_BUILD=1; D-71)
 │    └─ compiles llama-pager.cpp into libllama; llama-mmap.cpp includes its public header
 └─ wget the model → ~/models/                  (skip with SKIP_MODEL=1)
```

---

## 2. Milestone 1: `tests/pager_test.c`

Two threads: the **main thread** runs the tests, the **handler thread** serves faults.

**Entry:** `main()` ([pager_test.c:112](tests/pager_test.c#L112))

```
main()                                         main thread
 1. read args: size_MB (default 64), chunk_KB (default 256)
 2. make_file("/tmp/pager_test.bin")           :47   writes the checkable pattern
 3. open() the file
 4. mmap() an empty anonymous region           :128  addresses only, no memory yet
 5. syscall(userfaultfd)                        :132
 6. ioctl UFFDIO_API, UFFDIO_REGISTER           :137-142  "tell me about missing pages here"
 7. pthread_create(handler) ───────────────────────────► handler()  :83   handler thread starts
 8. Test 1: check_page() on every page, in order :152
      each first touch of a 256 KB chunk faults → handler → fill_chunk()   (section 4)
 9. madvise(MADV_DONTNEED) on the whole region  :158  every page is "missing" again
10. Test 2: check_page() on 2000 random pages   :161  faults happen again
11. stop_flag = 1, pthread_join()               :165-166
                                                      handler sees stop_flag within 100 ms
                                                      (its poll timeout) and returns
12. print totals and PASS/FAIL, return          :167-169
```

**Exit:** `main()` returns 0 (PASS) or 1 (FAIL).

The handler thread ([pager_test.c:83-101](tests/pager_test.c#L83-L101)):
```
handler()
 loop while stop_flag is 0:
   poll(uffd, 100 ms)           wait for a fault message
   read(uffd) → one message     contains the fault address
   faults++
   off = address rounded down to a chunk boundary
   fill_chunk(buf, off, addr)   :61
     pread() the chunk from the file
     ioctl UFFDIO_COPY          installs the chunk and wakes the waiting thread
     if EEXIST: UFFDIO_COPY page by page, then UFFDIO_WAKE
```

---

## 3. Milestone 2: `llama-completion` with `LLAMA_PAGER=1`

Three kinds of threads:
- **main thread:** llama.cpp's own code.
- **compute threads:** llama.cpp's 4 workers (`-t 4`). They read the weights.
- **pager threads:** our `handler()`, `LLAMA_PAGER_WORKERS` of them (default 3), started during model load. They all wait on the same userfaultfd; each fault goes to one of them.

Steps marked **[PAGER]** are ours. Everything else is unmodified llama.cpp.

**Entry:** `main()` in `tools/completion/main.cpp`, which just calls `llama_completion()`.

### Phase A: start-up and model load (main thread)

```
main()                                            tools/completion/main.cpp
└─ llama_completion()                             tools/completion/completion.cpp:86
   ├─ common_params_parse()                       reads the command-line flags
   ├─ llama_backend_init()
   └─ common_init_from_params()                   common/common.cpp:1418
      └─ new common_init_result(params)
         ├─ llama_model_load_from_file()          common.cpp:1279
         │  └─ llama_model_load()                 src/llama.cpp:316
         │     ├─ llama_model_loader ml(...)      src/llama-model-loader.cpp:533
         │     │     opens the model file and reads the GGUF header
         │     │     (tensor names and offsets) with normal file reads (:571)
         │     ├─ load_hparams(), load_vocab()
         │     └─ load_tensors(ml)                src/llama-model.cpp:1578
         │        ├─ make_cpu_buft_list()         --no-repack turns off the repack buffers
         │        ├─ ml.init_mappings()           llama-model.cpp:1890 → llama-model-loader.cpp:1411
         │        │  └─ llama_mmap::impl()        src/llama-mmap.cpp:478
         │        │     ├─ posix_fadvise(fd, SEQUENTIAL)          :488  (still runs)
         │        │     ├─ [PAGER] llama_pager_enabled()?         llama-pager.cpp:843
         │        │     │   yes → llama_pager_create(fd, size)    llama-pager.cpp:849
         │        │     │          ├─ dup(fd)                      own copy of the file handle
         │        │     │          ├─ read settings: CHUNK_KB, BUDGET_MB, BUFFER, WORKERS, AHEAD, HUGE, DEDUP
         │        │     │          ├─ eventfd() → wake_fd              wakes idle workers when ranges are queued
         │        │     │          ├─ unless DIRECT=0: open("/proc/self/fd/N", O_DIRECT) → direct_fd
         │        │     │          │    (fails → prints a note, all reads go through the page cache)
         │        │     │          ├─ mmap() empty anonymous region
         │        │     │          ├─ userfaultfd, UFFDIO_API, UFFDIO_REGISTER
         │        │     │          ├─ prints "[pager] on: region 1925 MB, chunk 8192 KB, O_DIRECT reads, 3 workers"
         │        │     │          ├─ build_layer_map()            llama-pager.cpp:197
         │        │     │          │    ├─ fopen("/proc/self/fd/N")  fresh handle, own file position
         │        │     │          │    ├─ gguf_init_from_file_ptr()  reads the GGUF header only
         │        │     │          │    ├─ list every tensor's position and layer, sort by position
         │        │     │          │    ├─ walk in file order: blk.N.* tensor after a blk.N.* tensor
         │        │     │          │    │    → extend layers[N]'s last piece, else start a new piece;
         │        │     │          │    │    other tensors → others. Also fills spans (all of them, in file order)
         │        │     │          │    └─ gguf_free()
         │        │     │          ├─ print_layer_map()            llama-pager.cpp:250
         │        │     │          │    walks spans, counts pages shared with file neighbours
         │        │     │          │    prints "[pager] layer map: 28 layers ... 1 split (29 pieces) ..."
         │        │     │          │    (+ one "[pager] map ..." line per layer with LLAMA_PAGER_MAP=1)
         │        │     │          ├─ if BUDGET_MB set: plan_budget()  llama-pager.cpp:316
         │        │     │          │    budget covers all the weights → pin every layer, no buffer, done
         │        │     │          │    otherwise other tensors + buffer (BUFFER x largest layer) must fit, else
         │        │     │          │    return MAP_FAILED (llama.cpp stops: "mmap failed")
         │        │     │          │    picks the most evenly spread pinned layers that fit
         │        │     │          │    (LLAMA_PAGER_PIN=front|back, read by pin_place_setting(): the same
         │        │     │          │     number of layers, bunched at the start or end instead; D-74)
         │        │     │          │    prints "[pager] budget 962 MB: ... pinned 8 of 28 layers ..."
         │        │     │          │    then "[pager] loading ahead: on, with tripwires" (or off)
│        │     │          │    (DEDUP=0: also a note that queued ranges a fault reads are read again)
         │        │     │          ├─ WORKERS x std::thread(handler).detach() ──► pager threads start
         │        │     │          │                    (last, so they see the finished map and plan)
         │        │     │          ├─ if HUGE=1: std::thread(collapser)  llama-pager.cpp:648
         │        │     │          │    every 0.5 s: each 2 MB block never dropped that is fully loaded
         │        │     │          │    → madvise(MADV_COLLAPSE), one huge page (region starts 2 MB-aligned)
         │        │     │          └─ atexit(report)               print stats at exit
         │        │     │   no  → original mmap() of the file      :495
         │        │     ├─ [PAGER] posix_madvise hints skipped
         │        │     └─ [HINTS] no pager and llama_hints_enabled()?   llama-pager.cpp:949
         │        │           → llama_hints_attach(addr, fd, size)       llama-pager.cpp:954  (section 4b)
         │        ├─ ggml_backend_dev_buffer_from_host_ptr(region)  llama-model.cpp:1944
         │        │     wraps our region as a CPU buffer (no copy)
         │        ├─ ml.load_all_data()           llama-model.cpp:2028 → llama-model-loader.cpp:1553
         │        │  ├─ for each tensor: ggml_backend_tensor_alloc(buf, tensor, region + offset)  :1723
         │        │  │     the tensor now points into our region; no bytes are read yet
         │        │  └─ unmap_fragment() on the unused start and end      :1848
         │        │        munmap leaves holes in the region (why D-28 exists)
         │        └─ the model takes ownership of the mapping
         │     `ml` goes out of scope → llama.cpp closes the model file (why D-27 exists)
         ├─ llama_init_from_model()               common.cpp:1372   creates the context (KV cache)
         │     └─ llama_context::llama_context()  src/llama-context.cpp:227
         │           [HINTS] no cb_eval given and llama_hints_enabled()?
         │           → cparams.cb_eval = llama_hints_eval_cb  (the scheduler calls it, section 4b)
         └─ threadpools.init()                    common.cpp:1382   logs "llama threadpool init"
```

### Phase B: warmup, the first time the weights are touched

```
common_init_from_params(), continued
└─ if (params.warmup)                             common.cpp:1493
   └─ llama_process(DECODE) on a BOS/EOS token batch
        compute threads read every weight for the first time
        → about 7,675 faults → the pager threads fill the whole region (section 4)
        In pager_run1.txt this is the 1.7 s gap between "threadpool init" and "system_info".
        With a budget, eviction starts here: only BUFFER streamed layers stay at once.
        With loading ahead, each streamed layer's start also queues the next one (section 4).
```

### Phase C: generating text

```
llama_completion(), continued                     completion.cpp
├─ prints system_info                             :202
├─ tokenizes the prompt
├─ generation loop                                :544
│  ├─ common_prompt_batch_decode()                :646   compute threads read the weights;
│  │                                                      no budget: all pages present, no faults;
│  │                                                      budget: every streamed layer is read again,
│  │                                                      ahead of time (loading ahead) or on its faults
│  └─ common_sampler_sample()                     :667   picks the next token (greedy with --temp 0)
└─ common_perf_print()                            :950   prints load / prompt / eval times
```

### Phase D: exit

```
├─ llama_backend_free()                           completion.cpp:952
└─ return 0
     llama_init is destroyed → model freed → llama_mmap::impl::~impl() munmaps the region
main() returns → exit() runs the atexit handlers
     → [PAGER] report()                           llama-pager.cpp:175
        prints "[pager] faults served: ..., MB installed: ..., layers evicted: ...,
                joined a load in progress: ..., MB loaded ahead: ..., tripwire faults: ..."
        with a budget also "[pager] queued ranges a fault read first: ...,
                ranges dropped after a late load: ..."   (D-78, D-79)
process ends; the detached pager threads end with it
```

**Exit:** `main()` returns 0. The pager's last output is the `report()` line.

---

## 4. The pager threads: faults and loading ahead

Each pager thread runs `handler()`. Page faults always come first; when there are none, it loads ranges queued ahead; when there's nothing to do, it sleeps. Shown for llama.cpp; `pager_test.c` has only the fault part, with `fill_chunk()` instead of `serve()`.

```
handler()  llama-pager.cpp:610          (each worker, forever)
 1. read(uffd), non-blocking
      got a fault message → handle_fault(A)   (below), then back to 1
 2. take_job()  llama-pager.cpp:597     lock mu; pop a queued range, add it to in_flight
      (queue empty → reset wake_fd so poll() sleeps)
      got one → serve(start, len, 0), count it as loaded ahead,
                lock mu, remove it from in_flight,
                drop_if_evicted(layer, range)  llama-pager.cpp:411: its layer no longer kept?
                  it was evicted during the read → drop_pages() on the range, late_drops++ (D-79)
                unlock, back to 1
 3. poll(uffd, wake_fd)               sleep until a fault arrives or ranges are queued
```

The fault path:

```
compute thread (llama.cpp)                    one pager thread: handle_fault(A)  llama-pager.cpp:528
──────────────────────────                    ───────────────────────────────────────
reads a weight at address A
  page is missing → CPU page fault
  kernel sees the region is registered:
  queues "fault at A", thread sleeps  ───────► read(uffd) in some worker gets the message
                                               (address A, page-aligned); faults++
                                               mincore(A): page already there? another worker
                                                 installed it and woke the thread: joined++, return
                                               [off, end) = the chunk holding A
                                               lock mu  ── bookkeeping, one worker at a time ──
                                               if a budget is on:
                                                 find_span(A)       llama-pager.cpp:379  which layer piece
                                                                    or other tensor A is in
                                                 streamed layer?
                                                   loading ahead on: layer != current →
                                                     layer_started(l)   llama-pager.cpp:510
                                                       current = l; keep l + the next BUFFER-1 streamed
                                                       layers (next_streamed, wraps to layer 0)
                                                       evict(x) for every other loaded layer
                                                         llama-pager.cpp:399: drop its queued ranges,
                                                         drop_pages()  llama-pager.cpp:389:
                                                         madvise(MADV_DONTNEED) on each piece,
                                                         rounded inward (shared edge pages stay)
                                                       queue_layer(next)  llama-pager.cpp:493: its pieces
                                                         in chunk-sized ranges, minus each piece's
                                                         tripwire page and the page before it;
                                                         write wake_fd → idle workers wake (step 2)
                                                   loading ahead off: not loaded? it has just started:
                                                     buffer full → evict(oldest); add it to loaded
                                                 cut [off, end) to that span's pages
                                                 A is the piece's tripwire (first whole page)?
                                                   → serve just that page; tripwires++
                                               A inside a range in in_flight? another worker is
                                                 loading it: joined++, return (its UFFDIO_COPY
                                                 wakes this thread too)
                                               DEDUP on (default): remove queued ranges wholly
                                                 inside [off, end), this read covers them;
                                                 skipped += how many (D-78)
                                               add [off, end) to in_flight, unlock
                                               serve(buf, off, len, A)  llama-pager.cpp:419
                                                 (outside the lock: several workers serve at once,
                                                  each with its own buf)
                                                 pread(direct_fd)   O_DIRECT: disk → buf, no page cache
                                                   (error → use_direct off for every worker,
                                                    normal reads from now on)
                                                 pread(file_fd)     only for what O_DIRECT didn't read
                                                                    (end of the file, or no direct_fd)
                                                 memset             zero buf past the end of the file
                                                 ioctl UFFDIO_COPY  kernel installs the pages
  thread wakes up  ◄────────────────────────────  and wakes threads waiting on them
continues computing                              if EEXIST, ENOENT or EAGAIN (partial copy):
                                                   install the rest around pages already there,
                                                   skipping only those pages; then UFFDIO_WAKE at A
                                               lock mu, remove [off, end) from in_flight
                                               streamed layer? drop_if_evicted(l, off, end)
                                                 (as in step 2 of handler(), D-79)
                                               unlock
```

With loading ahead working, compute mostly finds the next layer already in memory and faults only on its tripwire. A thread that touches an evicted page just takes the fault path again: the page is missing, the pager reads it from the file again. Slower, never wrong.

---

## 4b. The hints baseline: `LLAMA_HINTS=<mode>` (D-73)

No userfaultfd and no pager threads: llama.cpp keeps its own `mmap()` of the file, and every missing page is a normal kernel fault served from the page cache. Our code only gives the kernel hints. Threads: main, compute, and with `stream` or `cb` one helper thread, `hinter()`.

```
llama_hints_attach(addr, fd, size)  llama-pager.cpp:954      main thread, during load
 ├─ read LLAMA_HINTS: random | sequential | pin | stream | cb   (anything else: exit)
 ├─ dup(fd)                                    own handle, for posix_fadvise
 ├─ random / sequential → madvise(MADV_RANDOM / MADV_SEQUENTIAL) on the whole mapping
 ├─ pin / stream → needs LLAMA_PAGER_BUDGET_MB (else exit)
 │    ├─ build_layer_map(), print_layer_map(), plan_budget()    the pager's own, same plan
 │    └─ hint_lock() = mlock() each non-layer tensor and each pinned layer's pieces
 │         (rounded outward; prints "[hints] locked ... MB")
 ├─ stream / cb → std::thread(hinter).detach() ──► helper thread starts
 └─ atexit(hints_report)                       prints "[hints] layer starts: ..., MB asked for ahead: ..."
```

During each pass over the weights (warm-up, prompt, every token):

```
main thread: ggml_backend_sched_compute_splits()   ggml/src/ggml-backend.cpp:1903 (callback branch)
 for each node t of the graph:
   llama_hints_eval_cb(t, ask = true)            llama-pager.cpp:1018
     t named "attn_norm-<il>" (a layer's first node)? → true, otherwise false
   compute the nodes up to t together (compute threads), synchronize
   llama_hints_eval_cb(t, ask = false)
     events++; push il onto started; notify ─────────► hinter()  llama-pager.cpp:825   helper thread
   continue with the next nodes                         wait for started; take the latest il, clear
                                                        stream: hint_layer_started(il)  llama-pager.cpp:805
                                                          pinned layer or same layer → nothing
                                                          keep il + the next BUFFER-1 streamed layers
                                                          hint_drop(x) for every other kept layer  :791
                                                            madvise(MADV_DONTNEED) + posix_fadvise(
                                                            POSIX_FADV_DONTNEED), rounded inward
                                                          hint_willneed(next)  :782
                                                            madvise(MADV_WILLNEED): kernel reads it
                                                            into the page cache in the background
                                                        cb: nothing (measures the callback's cost)
```

`random`, `sequential` and `pin` don't install layer events: the callback answers false to every node, so the scheduler computes each graph in one piece as usual.

---

## 5. Who calls what

`pager/llama-pager.h` declares the public entry points: two for the pager, three for the hints baseline (D-73). Definitions and internal helpers live in `pager/llama-pager.cpp`; runtime call order is unchanged by the source split (D-70).

| File | Function | Called by | Runs on |
|---|---|---|---|
| `tests/pager_test.c` | `main` | the OS | main thread |
| | `make_file`, `check_page` | `main` | main thread |
| | `handler` → `fill_chunk` | `pthread_create` in `main` | handler thread |
| `pager/llama-pager.cpp` | `llama_pager_enabled`, `llama_pager_create` | `llama_mmap::impl` (patched `llama-mmap.cpp`) | main thread, during load |
| | `build_layer_map`, `print_layer_map`, `plan_budget` | `llama_pager_create` | main thread, during load |
| | `handler` → `handle_fault` (→ `find_span`, `layer_started` → `evict` → `drop_pages`, `queue_layer`; `drop_if_evicted` → `drop_pages`), `take_job`, `serve`, `drop_if_evicted` | `std::thread` in `llama_pager_create`, once per worker | pager threads |
| | `report` | `atexit`, at process exit | main thread |
| | `llama_hints_enabled`, `llama_hints_attach` (→ `build_layer_map`, `print_layer_map`, `plan_budget`, `hint_lock`) | `llama_mmap::impl` (patched `llama-mmap.cpp`); `llama_hints_enabled` also from `llama_context` (patched `llama-context.cpp`) | main thread, during load |
| | `llama_hints_eval_cb` | the ggml scheduler, as `cb_eval` | main thread, every pass |
| | `hinter` → `hint_layer_started` (→ `next_streamed`, `hint_drop`, `hint_willneed`) | `std::thread` in `llama_hints_attach` (`stream`, `cb`) | helper thread |
| | `hints_report` | `atexit`, at process exit | main thread |
| `tests/check_layer_map.py` | script (uses gguf-py's `GGUFReader`) | you, to check the layer map | separate program |
| `pager/apply_pager_patch.py` | script | you or `setup.sh` | build time |
| `setup.sh` | script | you | build time |

---

## Not in the flow yet

Loading ahead and tripwires exist (section 4). The swap baseline adds no code: it's unmodified llama.cpp with `--load-mode none`. The madvise/fadvise baseline, cut for the November 10 deadline (D-68), now exists (section 4b, D-73). Not built: the token_embd change for models with a separate output layer. If it is added, update this file in the same change.
