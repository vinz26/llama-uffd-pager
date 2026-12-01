# Our results, explained

What we found, why it happened, and what it means. Every number here comes from `results/README.md` (the full index of experiments) or from an experiment's own folder in `results/`. Times are **milliseconds per generated token**, so lower is better.

## 1. The question and the short answer

**The problem.** When a language model is bigger than the memory it's allowed to use, llama.cpp leaves it to the Linux kernel to decide which parts of the model stay in memory. The kernel throws out whatever was used least recently. But every token reads all the layers in the same order, so the layer thrown out is always the one needed again soonest. The result is that almost the whole model is re-read from disk for every token.

**What we built.** A pager inside llama.cpp, using Linux `userfaultfd`. It knows the layer order, so it:
- keeps some layers in memory permanently (pinned)
- streams the rest through a small two-layer buffer
- loads the next layer while the current one is being computed

llama.cpp's compute code is unchanged.

**The proposal's two success tests, and how we did:**

| Test | Target | Result |
|---|---|---|
| Correctness | Generated text identical to unmodified llama.cpp | **Met.** Identical in every pager run we made, on both models and at every limit |
| Speed | At least 2x faster on the 8B model at a 50% memory limit | **Met.** 2.68x in the main grid, and **3.15x** when each system uses its best thread count (E9) |

## 2. How we measured

- **Models:** Llama 3.2 3B and Llama 3.1 8B, both quantized to 4 bits (Q4_K_M), on the CPU only.
- **Memory limits:** set with a Linux cgroup. "50% limit" means the memory left for weights is half the model's size.
- **Fair start:** the file cache was cleared before every run, so no system starts with the model already in memory.
- **What we recorded:** the time per token, the bytes read from disk, and the peak memory, then compared the generated text byte for byte with unmodified llama.cpp running with no limit.
- **The systems compared:**
  - unmodified llama.cpp
  - llama.cpp with weights in ordinary memory and the kernel swapping them out ("swap")
  - our pager

Everything ran on NCSU VCL virtual machines with 4 vCPUs and 7.8 GB of RAM. Absolute times differ between machines, so we only compare numbers measured on the same machine.

## 3. Result 1: the output never changes

The pager only changes *where* the weights' bytes come from, never their values. So the generated text should match unmodified llama.cpp exactly, and it always did:

- **The grid:** all 108 runs had identical output, on both models, at every limit.
- **E3:** two longer prompts at 128 tokens, including one long enough that the prompt is processed in several batches. All identical.
- **E4, E6 to E9 and P6:** identical in every run.
- **E10:** 3 more prompts on both models: a code request, a list, and a 244-token passage processed in 8 batches of 32 tokens. 128 tokens each, with the pager at the 25% and 50% limits. **All 12 pager runs identical.**

This matters because a pager that occasionally returned a wrong byte would still "work" but produce subtly different text.

## 4. Result 2: the pager is much faster when memory is tight

### The headline (E9, one session, 9 November)

Each system at both thread counts, shuffled, on one machine, 50% limit. Mean of 5 runs for 8B and 3 runs for 3B. All 32 runs had identical output.

| 50% limit | Unmodified `-t 4` | Unmodified `-t 3` | Pager `-t 4` | Pager `-t 3` | Best vs best |
|---|---|---|---|---|---|
| **8B** | **3841** | 4766 | 1433 | **1219** | **3.15x** |
| 3B | **1756** | 2101 | 639 | **539** | **3.26x** |

- **The pager is fastest with 3 compute threads, and unmodified with 4.** Section 8 explains why.
- With both at 4 threads, the pager is **2.68x** faster on 8B and 2.75x on 3B. That matches the grid, which used 4 threads throughout.
- The runs were steady: every 8B pager run at `-t 3` fell between 1196 and 1262 ms.

### The full grid (VCL-3, 108 runs, all at `-t 4`)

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

Charts: `results/charts/time_per_token.png` and `results/charts/disk_reads.png`.

**How to read it:**
- **Below 100%, the pager wins everywhere,** and wins more as the limit rises. At 75% it can pin more layers, so it streams fewer.
- **Unmodified barely improves from 25% to 75%:** 8B goes from 4515 to 4274 ms. This is the core problem. Giving the kernel's eviction policy more memory hardly helps, because with this access pattern it still evicts the layer that's needed next.
- **Swap is the worst option at every limit below 100%,** up to 5x slower than unmodified on 8B at 25%. Writing pages out to swap and reading them back costs more than simply re-reading the model file.
- **8B at 25% is about 2x at the grid's settings:** 1.91x in the grid, and 1.99x over 5 runs in E7. At that limit only 1 of 32 layers can be pinned. With each system at its best thread count, it is **2.21x** (E11, section 10).

**Best vs best on 8B** (unmodified `-t 4`, pager `-t 3`, each limit in one session): **2.21x at 25%, 3.15x at 50%, 4.10x at 75%.**

## 5. Why the pager is faster

**It reads less.** With the limit set, the pager pins some layers and never reads them again. Unmodified llama.cpp has nothing pinned and re-reads almost everything:

| 50% limit, per run of 64 tokens | Unmodified | Pager | Reduction |
|---|---|---|---|
| 8B (E9) | 202.6 GB | 132.0 GB | 35% less |
| 3B (E9) | 123.7 GB | 74.8 GB | 40% less |

**It also reads better.** Reading 35 to 40% less doesn't explain a 2.7 to 3x speedup on its own. E2 added each idea one at a time (3B, 50% limit, one session):

| Version | ms per token | vs unmodified |
|---|---|---|
| Unmodified llama.cpp | 1832 | 1.00x |
| First pager: reads through the kernel's cache, 256 KB at a time, 1 thread | 2394 | slower |
| + direct reads (`O_DIRECT`) of 8 MB at a time | 1075 | 1.70x |
| + 3 worker threads | 1112 | about the same |
| **+ loading the next layer ahead** | **697** | **2.63x** |

- **A pager on its own is slower than unmodified llama.cpp.** Handling every 4 KB page fault one by one in user space costs more than it saves.
- **Big direct reads were the first big win.** They replace thousands of small faults with a few large reads, and skip the kernel's cache entirely.
- **Loading ahead was the second.** Small "tripwire" pages tell the pager which layer compute has reached. It then loads the next streamed layer *while* the current one computes, so compute rarely waits for the disk.

## 6. Where the pager doesn't help

**When the whole model fits (100% and no limit), the pager is a little slower,** for example 0.84x with no limit in the grid. There's nothing to save, and serving pages through `userfaultfd` has a small cost.

E8 looked closer and found that most of that gap is noise. With 4 compute threads on 4 vCPUs, runs vary by up to 4x: when one CPU is briefly taken, the other three threads spin while they wait. Comparing each system's *best* run:
- 3B: the pager costs about 11% (122 vs 110 ms)
- 8B: nothing measurable (244 vs 242 ms)

The pager is a tool for tight memory. When the model fits, it should be left off, which is the default.

## 7. On a slower disk, the lead shrinks to the read saving

The VCL disk is very fast, 12 to 25 GB/s, which is probably the host's memory rather than a real SSD. To see what a real disk would do, E5 and E6 capped disk reads with the cgroup:

| 50% limit | No cap | 2000 MB/s (3B) / 1000 MB/s (8B) | 500 MB/s |
|---|---|---|---|
| 3B, pager vs unmodified | 2.29x | 2.27x | **1.63x** |
| 8B, pager vs unmodified | 2.60x | 1.62x | **1.42x** |

At 500 MB/s both systems spend all their time waiting for the disk. The speedup then equals the ratio of bytes read: 1.63x on 3B and 1.43x on 8B.

**What it means:** on a slow disk the pager is still faster, with identical output, but only because it reads less. On a fast disk it gains extra by hiding the wait. On a real SSD, expect a speedup between these two.

Under a cap, the 8B pager reads about 10% more than usual (141 GB vs 128). Our guess, which we haven't checked: layers loaded ahead are evicted before they're used and then read again.

## 8. Compute threads matter for the pager

The pager's 3 worker threads need CPU time to read data and copy it into place. With 4 compute threads on 4 vCPUs, the workers and compute threads compete for CPUs, and compute threads end up waiting for each other. With 3 compute threads, one CPU is left free for the workers:

- **Pager:** 3 threads are faster (8B: 1219 vs 1433 ms)
- **Unmodified:** 4 threads are faster (8B: 3841 vs 4766 ms), since it has no workers to leave room for

So the grid, which used 4 threads for everything, *understates* the pager. E9 confirmed this side by side, in one session, on both models. E11 (section 10) found the same at the 25% and 75% limits: the pager at `-t 3` was 12–14% faster than at `-t 4`.

## 9. Huge pages (the professor's question): no gain on this VM

The professor asked whether weights could be laid out in memory to suit the CPU better. We added an option, `LLAMA_PAGER_HUGE=1`: it merges memory that is never dropped into 2 MB pages, which are physically contiguous and need far fewer TLB entries. It works with `userfaultfd`, and the output stays identical, but it isn't faster here:

- **A microbenchmark (a sweep over 2 GB):** huge pages are 11% faster with 1 thread. With 4 threads, memory bandwidth is the limit, and every layout runs at the same speed.
- **In llama.cpp at the 50% limit:**
  - 3B: no difference (549 vs 546 ms)
  - 8B: 5% slower (1331 vs 1264 ms)
  - The streamed layers, where most of the time goes, can't use huge pages anyway, because they're dropped and reloaded every token.

On bare metal, or with hugetlbfs, the answer might differ. We didn't test either.

## 10. The last two experiments (9 November)

- **E10, correctness on new prompts** (`results/e10_prompts/`): **done.** All 12 pager runs (2 models x 3 prompts x 2 limits) produced exactly the same text as unmodified llama.cpp at no limit, including the 244-token prompt processed in 8 batches.
- **E11, thread counts at the other limits** (`results/e11_threads/`): **done.** 8B at 25% and 75%, 5 shuffled rounds in one session, all 30 runs identical. Mean ± sd, ms per token:

| 8B | Unmodified `-t 4` | Pager `-t 4` | Pager `-t 3` | Same threads | **Best vs best** | Slowest pager `-t 3` vs fastest unmodified |
|---|---|---|---|---|---|---|
| 25% limit | 3678 ± 39 | 1894 ± 48 | **1663 ± 38** | 1.94x | **2.21x** | 2.15x |
| 75% limit | 3150 ± 218 | 896 ± 16 | **769 ± 28** | 3.52x | **4.10x** | 3.63x |

  With both at 4 threads, the results match the grid and E7 (1.91x and 1.99x at 25%; 2.97x and 2.96x at 75%). With each at its best thread count, **8B at 25% is clearly above 2x**: even the slowest pager run is 2.15x faster than the fastest unmodified run.

## 11. What these results don't show

- **Virtual machines only,** not the bare-metal machine with an NVMe SSD that the proposal planned. Section 7 is our substitute.
- **The madvise/fadvise "hints" baseline wasn't built,** so we can't say how close plain kernel hints would get to the pager.
- **Repetitions:** 5 runs per setting only for the key settings (E4, E7, E9, E11). The grid has 3, or 6 for some settings.
- **Correctness:** 6 prompts in total ("Hello", 2 in E3 and 3 in E10). Strong evidence, but not proof for every input.
- **The grid used `-t 4` for every system,** which understates the pager (section 8).
- **Machines:** several VCL machines were used over the project. Compare numbers only within one experiment.
- **Known inefficiencies:** ranges read twice (about 2% extra disk reads at the default 3 workers; 24% with 1 worker, measured on 3B in A3) were fixed on 2026-12-01 (D-78). In E20 the fix made 8B 1.05x faster with 3 workers and 1.14x with reads capped at 500 MB/s. The results before E20 were measured without it. Still left in: 8B's token-embedding table takes about 280 MB of the budget; fixing that should make the pager faster, not slower.
