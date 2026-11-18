# Detailed presenter notes

The opening script on each slide retains the 15-minute speaking schedule. The detailed explanation provides experiment setup, measurement definitions, chart interpretation and source references for preparation and questions. It is not intended to be read in full within that schedule. This file is the authoritative source embedded into the PPTX by apply_presenter_notes.py.

## Slide 1 — Title and scope

Speaking script

[0:00–0:15] Smruthi.

We're Smruthi and Vineeta. Our project changes how llama.cpp gets its model weights into memory: a userfaultfd pager decides which layers stay in memory and streams the rest in just before they're needed, so the model runs fast under a tight memory limit and still writes the same text.

The squares under the title are the 3B model's 28 layers: the filled ones stay in memory, the outlined pair is the streaming window. You'll see this picture again.

Detailed explanation

Opening and scope
A model's weights are the fixed numbers used to compute the next token. This project targets CPU inference when those weights are larger than the available memory. Introduce the two speakers and the question: can knowing the model's layer order improve memory replacement?

How to explain the visual
The layer strip is a schematic of the policy, not a performance measurement. Filled squares represent layers kept resident and the outlined pair represents the current and next streamed layers. The presentation moves from the policy and implementation to controlled measurements.

Sources: pager/llama-pager.cpp, plan_budget(). results/step3/results.txt.

## Slide 2 — Why memory pressure hurts

Speaking script

[0:15–1:05]

This is what started the project. On the 3B model with no memory limit we got 15 tokens per second. With a 1.2 GB limit we got under one token per second, which is 16 times slower. For every token it read about 2 GB from disk, which is the whole model.

Why? llama.cpp maps the model file, so Linux decides which pages stay in RAM, and when RAM is full it throws out the page used longest ago. Decoding is a loop. Every token runs layer 0 to layer 27, then starts again. If the model doesn't fit, the page used longest ago is layer 0, and that's the very next one the loop needs.

A kernel trace confirmed it. Linux evicts each layer about half a second before the next token needs it again, and over the whole run it read 17.9 times the model's size. The trace identifies unnecessary rereading as a problem. Storage speed still affects how expensive those rereads are.

Details, if asked: Left: an early test of unmodified llama.cpp. The kernel trace ran unmodified llama.cpp with half of the 3B weights allowed in memory.

Detailed explanation

How we did the initial experiment
The early baseline used unmodified llama.cpp and the 3B model, four compute threads, CPU execution, a 512-token context, greedy generation, and 100 requested tokens for the prompt “Explain how a computer stores data.” We compared an unlimited run with a run under a 1200 MB cgroup memory cap. This early test did not use --no-repack. It is separate from the later 64-token, “Hello”, 50%-budget experiments.

How we measured the slowdown
The saved eval-time lines report 6516.00 ms over 99 decode evaluations without the limit, and 103448.42 ms over 99 evaluations with the limit. These give 65.82 and 1044.93 ms per decode evaluation, or 15.19 and 0.96 tokens/s. Divide the two times to get about 15.9 times slower. These are two illustrative runs, not a repeated-run average. The before/after pgpgin snapshots record system-wide reads across the limited run. Their difference, divided by the requested token count, motivates the approximate 2 GB per token observation. It includes startup and prompt work and is not a decode-only read counter.

How we checked the explanation later
E13 was a separate experiment on another VM, with 16 requested tokens, four compute threads, a 50% weight budget, and swap disabled. bpftrace counted page-cache additions and deletions for the model file's inode in 50 ms time buckets and 2 MB file-offset buckets. A Python parser used an independently checked layer map to associate file offsets with layers. The trace summary found a median 500 ms between 90% eviction and the next reread across 477 layer rereads. The slide builder also checks a representative layer-0 interval, using more than half of its pages resident as its occupancy threshold. Both support the rounded half-second statement, with different definitions.

Interpretation and limits
The layer loop explains the observed eviction order. It is a conceptual simplification of Linux reclaim, not a claim that the kernel implements only textbook LRU. Tracing changes timing, and the 16× baseline and the trace are not measurements from the same run.

Sources: results/baseline/run1.txt, run2.txt, before.txt and after.txt. results/e13_evict_trace/e13.sh, summary.txt and plot_e13.py. scripts/deck_v3/prep_data.py.

## Slide 3 — Where userfaultfd fits

Speaking script

[1:05–2:10]

The top path is what llama.cpp does today. It doesn't read the model into its own buffers. It calls mmap, so the file looks like memory. Linux brings pages in from disk the first time a thread touches them, and Linux decides what stays.

Our idea is to take that decision away from Linux. In the bottom path, llama.cpp gets an empty memory region instead of mapping the file, and our pager fills it.

userfaultfd is the Linux feature that makes this possible. When a thread touches a page in that region that isn't filled yet, Linux pauses the thread and tells our pager. The pager copies in the bytes from the file, and the thread carries on.

Two things worth saying. The change to llama.cpp is one mmap call, and the compute code doesn't change. And because every page is filled with the file's real bytes, a correct implementation preserves the output. We also checked the generated text against the baseline. Unnecessary eviction costs time.

Detailed explanation

Walk through the diagram
Start with the model file on the left and the same computation on the right. In the ordinary path, mmap creates a file-backed virtual mapping. A first access can fault, and Linux fills the page cache. In the pager path, we allocate an anonymous virtual region, register missing-page notifications with userfaultfd, and point the model tensors into that region. Missing pages are supplied by our workers.

What we implemented and checked
The pager integration replaces the model-file mapping path in llama.cpp b11744. It does not change the model's arithmetic. Later hints experiments also add a layer callback, so “one mmap call” describes the pager's central integration point rather than every repository change. The diagram describes control flow, not a timed experiment. Correctness evidence comes from comparing generated output files byte for byte against the unmodified reference under deterministic generation.

Sources: pager/apply_pager_patch.py, pager/llama-pager.cpp, flow.md and the saved output comparisons for each experiment.

## Slide 4 — Keep some layers and stream the rest

Speaking script

[2:10–3:00]

The policy has two parts. Some layers are kept in memory for the whole run, so they're read once and never again. Here, at a 50% budget on 3B, that's 8 of the 28 layers, spread evenly.

Every other layer passes through a two-layer window: one layer being computed while the next one loads. When compute moves on, the old streamed layer is dropped, and it'll be read again on the next token.

If asked how the pager knows where each layer is: at load it reads the tensor table in the model file's header. Layers aren't stored in order in the file, and in 3B layer 20 is split in two, so the pager treats each layer as a list of file pieces. We checked this map against llama.cpp's own Python reader. Layer edges can fall in the middle of a 4 KB page, so when the pager drops a layer it rounds inward and never drops a page that two layers share.

Detailed explanation

Explain the policy precisely
At the example 3B budget, the planner keeps layers 1, 5, 8, 12, 15, 19, 22 and 26 resident. It also retains non-layer tensors. The rest are streamed in execution order. Two largest-layer slots are reserved so loading the next layer can overlap use of the current layer. This is why a 50% weight budget does not mean exactly half of the numbered layers can be pinned.

Where the numbers come from
This is a policy illustration based on the pager's logged budget plan, not a sampled timeline or a benchmark. The evenly spaced squares represent layer identities, not equal byte sizes. Explain one transition from the current streamed layer to the next, then point out that the same kept layers are reused on the following token.

Where each layer is in the file
We read the GGUF tensor table and obtained each tensor's file offset, byte size and layer name. Tensors named blk.N belong to layer N. Sorting them by offset and merging consecutive tensors of the same layer produces the file pieces. tests/check_layer_map.py used gguf-py's GGUFReader to rebuild the map independently and checked that every tensor was contained in exactly one piece of its own layer. The 3B map has 28 layers in 29 pieces and 30 pages shared by two layers. The 8B map has 32 layers in 34 pieces. Eviction rounds the start of each piece up and the end down to whole 4 KB pages, so it never discards bytes that belong to a neighbor. These are fixed properties of the two model files, so repeated runs and error bars do not apply.

Sources: results/step3/results.txt and pager/llama-pager.cpp, plan_budget(). For the layer map: tests/check_layer_map.py, results/milestone3/layer_map_3B_pager.txt, layer_map_3B_python.txt and layer_map_3B_python_checks.txt, and results/layer_map_8b/.

## Slide 5 — Planning the memory budget

Speaking script

[3:00–3:45]

How much does each part get? Here's 3B at a 50% budget. The memory limit is 1,128 MB: 166 for llama.cpp's own runtime memory, and 962 for weights.

The pager fills that in a fixed order. First the non-layer tensors, because they're read every token. Then the two-layer window. Then as many layers as fit, spread evenly. That's 8 layers here, with 79 MB to spare. On 8B the same rule keeps 10 of 32 layers.

Details, if asked: All sizes are in MB, taken from the pager's logs. The weight budget is a setting you choose when you start llama.cpp.

Detailed explanation

How we measured and chose the memory limits
We first measured peak process RSS with /usr/bin/time -v for an unlimited pager run, then subtracted the weight bytes reported installed by the pager to estimate runtime headroom. The later grid used 166 MB for 3B and 179 MB for 8B. This is an empirical allowance for the tested workload, not a universal constant for every prompt length or model.

How the graph is calculated
For 3B, the file-size budget calculation is floor(1925 × 0.50) = 962 MB. Adding 166 MB gives the 1128 MB cgroup cap. Within the 962 MB weight budget, the logged plan contains about 308.2 MB of non-layer tensors, 453.1 MB of kept layers and a 122 MB streaming reserve, leaving about 78.7 MB. The lower bar is this accounting split, not an RSS measurement at one instant. We reserve two times the largest layer before selecting whole layers to keep, which can leave spare space.

How it is enforced
systemd-run sets MemoryMax for the whole workload and MemorySwapMax=0 for the pager. LLAMA_PAGER_BUDGET_MB gives the separate weight allowance to the planner. Worker buffers, page tables and other runtime allocations also consume memory. The early read-size and worker-count studies used a 143 MB runtime allowance and therefore a 1105 MB cap. Their limits must not be silently described as 1128 MB.

Sources: scripts/run_grid.sh, results/step3/results.txt, saved pager budget logs and HANDOFF.md section 5.

## Slide 6 — Serving one page fault

Speaking script

[3:45–4:25]

Here's one fault, step by step. A compute thread touches a page that isn't there and blocks. The kernel sends a message on the userfaultfd. One of our three worker threads picks it up, finds which layer piece the page belongs to, and reads 8 MB around it straight from the file with O_DIRECT, which skips the kernel's page cache.

Then it installs those bytes with the UFFDIO_COPY ioctl, and that wakes the compute thread. The next two slides show why 8 MB and why three workers.

Details, if asked: The 3 workers share one userfaultfd. They handle faults first, then load-ahead jobs, and otherwise wait in poll(). A read never crosses the edge of a layer's piece.

Detailed explanation

Walk through one fault
The compute thread performs a normal memory access. If the page is absent, Linux blocks it and queues a userfaultfd event. A worker reads the fault address, locates its layer piece, and serves an aligned chunk from the model file. O_DIRECT avoids a second file-cache copy. UFFDIO_COPY installs the bytes into the registered region and permits the blocked thread to continue.

What the arrows do and do not measure
The arrows are an implementation sequence. Their lengths and vertical spacing do not represent measured latency. Eight MB is the configured maximum chunk size, and a read is clipped at a piece boundary. Tripwire handling can serve a single page instead. Three workers share the userfaultfd and coordinate bookkeeping so concurrent faults need not trigger duplicate loads. Actual performance evidence follows in the read-size, worker-count and ablation charts.

Sources: pager/llama-pager.cpp, handle_fault(), serve() and handler(). flow.md.

## Slide 7 — Read-size experiment

Speaking script

[4:25–4:50]

Why 8 MB? We tried 4, 8 and 16 MB reads, all with O_DIRECT, before loading ahead existed. 8 MB had the lowest time, 1.48 times faster than unmodified. 16 MB used more buffer memory without being faster, so 8 is the default.

If asked about the first bar: unmodified llama.cpp has no pager, so Linux reads up to 256 KB around each missing page. We worked that out from the VM's readahead setting (128 KB, doubled because llama.cpp asks for sequential reads). We didn't measure it.

Details, if asked: 3B model, 50% budget, 4 compute threads, measured before loading ahead was added. Average of 3 runs.

Detailed explanation

How we did the experiment
A1 used the 3B Q4_K_M model on one VM, four compute threads, the prompt “Hello”, 64 requested tokens, a 512-token context, CPU execution, greedy generation and --no-repack. Every setting ran under a 1105 MB memory cap with swap disabled. The pager received a 962 MB weight budget. This version used one worker and did not yet load ahead. We changed only the pager's maximum direct-read chunk between 4, 8 and 16 MB and also ran unmodified llama.cpp.

Run procedure and measurement
We ran three rounds in the fixed interleaved order unmodified, 4 MB, 8 MB, 16 MB. Before each run we called sync and cleared the guest page cache. We read decode ms/token from the final eval-time line, not prompt-eval time or the shell's wall-clock duration. Each bar is the arithmetic mean of the three per-run values. Error bars are plus or minus one sample standard deviation, not a confidence interval. Output files were compared with the same reference, and all 12 matched.

How to read the result
Lower is better. The means are about 1088, 834, 733 and 747 ms/token. The 8 MB setting has the lowest observed mean. Its reported 1.48× gain is 1088 divided by 733, comparing with unmodified. The 8 and 16 MB results are close, so do not claim a statistically proven optimum. Eight MB also uses a smaller per-worker read buffer than 16 MB. Unmodified's “up to 256 KB” label is inferred from the readahead configuration and llama.cpp's sequential file advice, not measured by tracing read sizes in this experiment.

Sources: results/a1_chunk/a1.sh, summary.txt and err_*.txt. scripts/make_presentation_charts.py.

## Slide 8 — Worker-count experiment

Speaking script

[4:50–5:15]

And why three workers? Going from one to three workers took us from 807 to 715 milliseconds per token. A fourth didn't help. On their own, extra workers only matter a little. They pay off once there's work to do in the background, which is the next idea.

The first bar is unmodified llama.cpp. It has no workers, so the thread that touched the page waits while Linux reads it.

Details, if asked: 3B model, 50% budget, 8 MB direct reads, 4 compute threads, measured before loading ahead was added. Average of 3 runs.

Detailed explanation

How we did the experiment
A2 held direct reads at 8 MB and varied the number of pager workers from one to four, with unmodified llama.cpp as the reference. It used the same 3B model, four compute threads, “Hello”, 64 requested tokens, a 512-token context, greedy CPU generation, --no-repack, a 962 MB weight budget, a 1105 MB cgroup cap and no swap. Loading ahead had not yet been added.

How we measured it
Each of three rounds ran unmodified, then one, two, three and four workers in that order. We cleared the guest page cache before each run. We extracted the decoder's eval-time ms/token, averaged three values per setting, and drew plus or minus one sample standard deviation. These are worker threads in addition to the four compute threads. All 15 generated outputs matched the reference. /usr/bin/time -v recorded peak process RSS, and pgpgin deltas recorded whole-run system reads, though neither is the vertical axis here.

Interpretation and supporting profiles
The worker means are approximately 807, 748, 715 and 729 ms/token. Three has the lowest mean, but the results for two through four overlap. Each extra worker needs an 8 MB buffer. Separate 16-token perf profiles of one and four workers examined where CPU samples went. Those profiles are not included in the timing bars. They showed work being spread across workers, while fault-driven work often left the workers idle. This motivated loading ahead. This chart alone does not prove three workers is best on all hardware.

Sources: results/a2_workers/a2.sh, summary.txt and err_*.txt.

## Slide 9 — Loading ahead

Speaking script

[5:15–5:45]

Even with fast reads, compute still stopped at every streamed layer to wait for its load. Loading ahead fixes that: while layer 10 computes, the workers already load layer 11, so when compute gets there it's mostly in memory.

It doesn't always help. The workers need CPU time, and the disk has to be fast enough to load the next layer in time. Vineeta will show what happens on a slow disk.

If asked: a page fault that a compute thread is waiting on always goes before any load-ahead work.

Details, if asked: Illustration: block widths are not measured times.

Detailed explanation

Explain the timeline
In the top sequence, computation and loading take turns because the next read begins only when computation faults. In the lower sequence, workers begin loading the next streamed layer while computation uses the current one. When the layer changes, useful bytes are already present.

How to describe the evidence
This drawing is an illustration, not a trace. Block widths and the amount of overlap were not measured. The controlled evidence for the combined load-ahead and tripwire change is E2 on slide 11, which holds the chunk size and worker count fixed. The slow-disk experiment later tests when the benefit is reduced. Workers need available CPU and I/O capacity, but the experiment does not dedicate a physical core to them. Faults blocking compute take priority over speculative jobs.

Sources: pager/llama-pager.cpp, queue_layer(), take_job() and handler(). results/e2_versions/e2.sh.

## Slide 10 — Tripwire pages

Speaking script

[5:45–6:25]

There's a catch with loading ahead: llama.cpp never tells us which layer it's computing, so how do we know when to start the next load?

Our trick: when we load a streamed layer ahead, we leave the first whole page of each file piece out on purpose. When compute reaches that layer, it faults on that page. That fault is our signal: layer N has started. The pager drops the old streamed layer, queues the next one, and fills that single page. It adds a small fault at each tripwire. A layer can have more than one file piece.

Detailed explanation

Explain why the tripwire is needed
Loading a layer fully in advance removes the missing-page fault that would otherwise reveal when compute reaches it. The pager deliberately leaves the first whole page of each streamed piece absent. The next real access generates a fault, so the pager can advance its window, evict old streamed pages and queue the next layer without adding a callback to the model's computation.

What is measured and what is illustrated
The missing page in this diagram is schematic. Because a layer may have multiple file pieces, the mechanism is per piece and should not be described as exactly one fault per layer in every case. E2 compares loading ahead with tripwires enabled against the same three-worker pager with loading ahead disabled. That measures their combined effect, not the isolated cost of a single tripwire fault. This slide has no measured fault-latency axis.

Sources: pager/llama-pager.cpp, tripwire(), layer_started() and handle_fault(). results/e2_versions/e2.sh.

## Slide 11 — Feature ablation

Speaking script

[6:25–7:20]

Here's what each idea bought, measured in one session on 3B at a 50% budget. A first, plain user-space pager was actually slower than Linux: 0.77 times. Big O_DIRECT reads made it 1.7 times faster than unmodified. Adding 3 workers alone did nothing yet. It even looks a little slower, 1,112 versus 1,075 milliseconds, but the runs overlap, so we do not have evidence of a meaningful slowdown. The workers are there so that loading ahead can read the next layer while compute runs. Loading ahead with tripwires brought it to 2.63 times.

Handover: "So that's how it works. Vineeta will show how it performs."

Details, if asked: 3B model, 50% budget. Ideas are added one at a time, from top to bottom. Average of 3 runs.

Detailed explanation

How we did the experiment
E2 reran five configurations in a single session on one VM, using 3B, a 962 MB weight budget, a 1128 MB cap, no swap, four compute threads, “Hello”, 64 requested tokens, a 512-token context, greedy generation and --no-repack. Three rounds shuffled the five configurations, clearing the guest page cache before every run.

What changed between bars
Unmodified uses the normal mapping. “First pager” uses buffered reads, 256 KB chunks, one worker and no loading ahead. The next setting enables O_DIRECT and 8 MB reads together. Then we increase the worker count to three. Finally we enable loading ahead with tripwires. The first-pager setting is a reconstruction using feature switches on the then-current implementation, not an exact checkout of the earliest code. The direct-read step combines two changes and therefore cannot isolate O_DIRECT from chunk size.

How we measured and summarized
The horizontal axis is decode ms/token from llama.cpp's eval-time line, excluding prompt and initial load time. Bars are arithmetic means of three runs with plus or minus one sample standard deviation. Any speedup annotation divides the mean unmodified time by the setting's mean. All 15 output files matched the reference. Use within-experiment comparisons because A1 and A2 ran separately with a different cap and machine/session conditions.

What to say about the worker bar
The means move from 1075 to 1112 ms/token after adding workers, while the observed ranges overlap. This does not establish a meaningful slowdown or improvement. Enabling loading ahead with those workers lowers the mean to about 697 ms/token. Attribute that final change to the combined loading-ahead mechanism, not to more workers alone.

Sources: results/e2_versions/e2.sh and *.done. results/presentation/plotted_data.csv, 03_feature_ablation.

## Slide 12 — Shared experimental method

Speaking script

[7:30–8:10] Vineeta.

We tested two Llama models, quantized to 4 bits (llama.cpp's Q4_K_M format: most weights in 4 bits, a few parts in 6, about 5 bits per weight on average), on 4-CPU virtual machines from NCSU's VCL, with llama.cpp version b11744. Each run gets a memory limit, set with a cgroup. It is llama.cpp's own runtime memory plus a weight budget of 25, 50, 75 or 100 percent of the model, the same split as on slide 5. For example, 8B at a 50% budget gets 179 plus 2,346, so 2,525 MB.

We compared three systems. Unmodified llama.cpp maps the model file, and Linux decides what stays in memory. Swap is llama.cpp told to copy the model into ordinary memory instead of mapping it. The part that doesn't fit under the limit, about half the model at a 50% budget, goes to swap space on disk, and every token has to read it back. And our pager. These colors stay the same on every chart.

Before every run we cleared the page cache, so nobody starts with the model in memory. Generation is greedy, always the most likely next token, so the output is repeatable. We compared the generated text byte for byte against unmodified llama.cpp with no limit. We ran over 30 experiments. Repetition counts vary by chart, from a single traced run to six timing runs per setting. If asked about correctness: all 128 outputs we checked matched byte for byte (108 in the main experiment, 8 with longer prompts processed in batches, 12 with new prompts). The saved grid runs completed under their enforced limits. The highest recorded process peak RSS was 99.7% of the cap, on 3B at a 100% budget. We did not save the cgroup peak-memory counter, so RSS is not a measurement of total cgroup memory usage. If asked about units: memory sizes and disk-read volumes use binary units, so 1 GB is 1,024 MB in those charts (strictly GiB, MiB and KiB). The memory-sweep bandwidth on slide 19 is an exception: its benchmark reports decimal GB/s, dividing bytes per second by one billion.

Details, if asked: Repetition counts are given in the experiment notes for each slide. Times differ between machines, so each chart only compares runs from one experiment. Error bars show ±1 standard deviation. A GB here is 1,024 MB.

Detailed explanation

Common protocol for the quantitative charts
The two files are Llama-3.2-3B-Instruct-Q4_K_M.gguf and Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf. We used llama.cpp b11744 on Ubuntu VCL virtual machines with four virtual CPUs. Most inference charts request 64 tokens from “Hello”, with context size 512, no GPU layers, greedy generation and repacking disabled. The early motivating baseline and the E13 trace are explicit exceptions. The code snapshots saved with each experiment identify the implementation actually measured.

What “cold” means here
Before each timed run the scripts call sync and write 3 to /proc/sys/vm/drop_caches. This clears the guest's file cache, so a previous process does not leave the model cached and charged outside the new cgroup. It does not clear a hypervisor or storage-host cache. The fast VM disk can still be served by host memory.

Exact metric definitions
Decode time is the ms/token value in llama.cpp's eval-time line, which divides its decode evaluation duration by the reported number of decode runs. Prompt processing, initial model loading and sampling have separate timings. Do not divide total command duration by 64 and call it the plotted metric. Disk volume is the change in the system-wide pgpgin counter before and after the full command. That counter is in KB, so the scripts divide by 1024 to save binary MB, and charts divide by another 1024 to show binary GB. It includes loading, warm-up, prompt work, decode and unrelated system reads during the interval. It is not a per-process or per-layer disk counter.

Statistics and checks
Most bars are means of per-run values with sample standard deviation. Ratios use the ratio of those means. A standard deviation describes run spread and is not a confidence interval or a significance test. Individual exceptions are described in their slide notes. Deterministic output is checked with cmp against a saved unmodified reference. Peak process RSS comes from /usr/bin/time -v, and must not be equated with cgroup memory.current or memory.peak. The 128-output count refers to the earlier grid and correctness datasets cited in this deck, not every experiment ever run.

Sources: scripts/run_grid.sh, scripts/collect.py, results/README.md and each experiment's saved shell script.

## Slide 13 — Performance across memory budgets

Speaking script

[8:10–9:45]

This is the main result. Left is 3B, right is 8B. The x-axis is how much of the model fits in memory, and the y-axis is time per token on a log scale, so lower is better. Orange is unmodified, green is swap, blue is the pager.

Below 100%, the pager is faster at every budget. At 50% on 8B it's 2.68 times faster, with the same 4 threads, and 2.56 times over 5 alternating runs in a separate experiment. Swap is slower than unmodified at every limited budget. On 8B at 50%, it takes 3.24 times as long as unmodified.

Notice that unmodified llama.cpp barely improves from 25 to 75%: more memory doesn't help it. Once the model fits, at 100%, everything is fast and the pager has nothing to add.

If asked why 50%: 50% was the test point from our proposal. It isn't an optimal setting. The budget stands for how much memory the machine has free, and this chart shows every budget. The pager is faster at all of them below 100%, and the gain is actually largest at 75%: 3.64 times on 3B and 2.97 times on 8B.

Details, if asked: 108 runs with 4 compute threads. Each point is the average of 3 runs. Unmodified and pager have 6 runs at 100% and no limit. Swap has 3 runs at each limited budget. Swap wasn't tested without a limit.

Detailed explanation

How we did the experiment
The grid compares unmodified mapping, anonymous loading with swap, and the pager for both models at 25%, 50%, 75% and 100% weight budgets. It also has unlimited unmodified and pager runs. All use four compute threads, “Hello”, 64 requested tokens, a 512-token context, greedy CPU generation and --no-repack. The weight allowance is floor(file_size_MB × percentage / 100). Add 166 MB runtime headroom for 3B or 179 MB for 8B to obtain MemoryMax. Swap is disabled for unmodified and pager. The swap baseline uses --load-mode none and allows swapping, while retaining the same RAM cap.

Run order and measurement
The grid shuffles model, budget and system combinations within rounds and clears the guest page cache before every run. The saved dataset contains 108 runs. Each limited swap setting has three runs. Unmodified and pager have three at 25%, 50% and 75%, and six at 100% and no limit. Each point averages the decoder's eval-time ms/token values. Error bars are plus or minus one sample standard deviation. All 108 output files matched their model's unlimited unmodified reference.

Read the axes and calculate the headline
The time axis is logarithmic, so equal vertical distances represent multiplicative changes. The budget positions are categories, and “no limit” is not another numeric percentage. On 8B at 50%, divide unmodified's mean of about 4630 ms by the pager's 1729 ms to get 2.68×. Swap's roughly 14980 ms divided by 4630 is 3.24× as long. The separate five-round E4 result of 2.56× is corroboration, not extra samples pooled into this chart.

Limits of the claim
Fifty percent was the proposal's test condition, not an optimized budget. At 100% and without a limit, the pager has no demonstrated benefit. The chart does not show unlimited swap, and missing measurements should not be interpreted as zero. The comparatively flat unmodified curve below 100% motivates the later trace investigation.

Sources: results/grid/grid.csv and saved .err/.meta/.out files. scripts/run_grid.sh. results/e4_8b_5runs/e4.sh for the separate confirmation.

## Slide 14 — Compute-thread experiment

Speaking script

[9:45–10:25]

The grid used 4 compute threads for everything, but the pager also has 3 worker threads that need CPU. In one session we tried 3 and 4 compute threads for both systems.

Unmodified is fastest with 4 threads. The pager is fastest with 3, which reduces competition for CPU time with its workers. We did not reserve or pin a CPU for them. Comparing each at its best, the pager is 3.26 times faster on 3B and 3.15 times on 8B. This separate experiment shows the benefit of tuning the compute-thread count. The grid and this experiment have different absolute timings, so compare systems within each experiment. The faded bars are the setting each system is slower with.

If asked why only 3 and 4: the machines have 4 CPUs. 4 threads use all of them, and 3 leave one free for the pager's workers. We didn't try 2 threads. Our guess is that computing each layer would then take longer and cancel the gain, but we didn't measure it.

Details, if asked: 50% budget on a 4-CPU virtual machine. The pager also runs 3 I/O workers. Averages of 3 runs (3B) and 5 runs (8B).

Detailed explanation

How we did the experiment
E9 tested four combinations in the same session for each model: unmodified with three or four compute threads, and pager with three or four compute threads. Pager I/O workers stayed at three. All settings used a 50% weight budget, a 1128 MB cap for 3B or 2525 MB for 8B, no swap, “Hello”, 64 requested tokens, context 512, greedy CPU generation and --no-repack.

How we measured it
The script shuffled the four combinations in each round, running five rounds on 8B and three on 3B, with the guest cache cleared before each run. Bars show arithmetic mean decode ms/token and plus or minus one sample standard deviation. All generated text matched the reference. Only the completed E9 final-session runs are included, not vm178_partial.

How to explain the comparison
The bright bars are unmodified with four compute threads and pager with three. The faded bars show the alternative settings. The 3.26× and 3.15× values are mean unmodified-t4 time divided by mean pager-t3 time for 3B and 8B respectively. These are the best among the tested thread counts, not a search over every possible thread count. Using fewer compute threads can reduce contention with workers, but neither CPU pinning nor a dedicated worker core was part of this experiment. This chart does not measure per-core utilization directly.

Sources: results/e9_headline/e9.sh and results/e9_headline/runs/*.done.

## Slide 15 — Disk reads at 50%

Speaking script

[10:25–11:00]

Why is it faster? First, it reads less. At a 50% budget the pager reads 40% less from disk on 3B and 35% less on 8B. Kept layers are read once, but unmodified llama.cpp rereads nearly the whole model every token.

But 35–40% less reading doesn't explain a 3x speedup alone. The rest comes from reading better: big direct reads and loading ahead.

Details, if asked: 50% budget. Unmodified llama.cpp uses 4 threads and the pager 3, each its fastest. Reads cover the whole run, including loading and the prompt. Averages of 3 runs (3B) and 5 runs (8B).

Detailed explanation

How we did the experiment
These bars reuse the E9 runs from the preceding chart, selecting unmodified with four compute threads and pager with three. Both models have a 50% weight budget, no swap, “Hello” and 64 requested tokens. There are three runs per selected 3B setting and five per selected 8B setting. The memory caps and cache-clearing procedure are the same as on slide 14. This is a second metric from the same runs, not another independent benchmark.

How we measured disk traffic
Immediately before launching the command, the script records pgpgin from /proc/vmstat. After the process exits it records the counter again. Subtracting gives whole-machine KB read during that command. Divide by 1024 to get the saved read_MB and by 1024 again for the plotted GB. The bars average these whole-run volumes, with plus or minus one sample standard deviation. They include model loading, warm-up, prompt processing and decoding, unlike the decode-only timing metric.

How to compute the saving
For each model, calculate 100 × (1 − mean_pager_reads / mean_unmodified_reads). This produces about 40% less on 3B and 35% less on 8B. Do not call these numbers a 40% or 35% speedup. Lower traffic is consistent with keeping some weights resident. The larger timing benefit suggests other gains, but this plot alone cannot quantify how much comes from direct I/O, concurrency or overlap.

Measurement limits
pgpgin is system-wide and may include unrelated activity. These are guest-visible reads, not proof that the same number of bytes reached physical SSD media. We did not isolate steady-state per-token disk traffic in these E9 measurements.

Sources: results/e9_headline/e9.sh, runs/*.done and results/presentation/plotted_data.csv, 02_disk_traffic_e9.

## Slide 16 — Disk reads across budgets

Speaking script

[11:00–11:35]

This shows the same thing across all budgets. Unmodified llama.cpp reads about the same amount at 25, 50 and 75 percent: the extra memory doesn't stop the kernel from evicting what's needed next. The pager's reads fall steadily, because every extra megabyte lets it keep another layer. At 100% everything fits and nobody rereads.

Details, if asked: 64 tokens per run. Reads cover the whole run, including loading and the prompt. Averages of 3 runs. Unmodified and pager have 6 runs at 100% and no limit, while swap has 3 at each limited budget.

Detailed explanation

How we did the experiment
This chart uses the same 108-run grid as slide 13 and plots reads instead of decode time. Both models run with four compute threads and 64 requested “Hello” tokens. We compare the three systems at 25%, 50%, 75% and 100% budgets, with unlimited runs for unmodified and pager. The total cap adds runtime headroom to the weight allowance. Only the anonymous-load swap baseline is allowed to swap. Settings were shuffled within rounds and the guest cache was cleared between runs.

How we measured and summarized
For each run we subtract the before counter from the after counter for pgpgin in /proc/vmstat. The script saves the delta as binary MB and the chart converts it to binary GB. The line points are means with plus or minus one sample standard deviation. There are three runs per setting, except unmodified and pager at 100% and no limit, which have six. Swap has no unlimited measurement. Lines connect budget categories rather than representing measurements at all intermediate budgets.

What the pattern means
The unmodified curve changes little while the weights do not fit. The pager can retain more layers as the budget grows and therefore generally rereads less. At a fitting budget, startup still requires reads, so a low point is not zero disk use. Even the swap line is the recorded whole-system pgpgin delta. The script separately records pswpin and pswpout, but this figure does not plot swap writes or all I/O combined.

Limits
The whole-run counter includes startup and prompt processing and can include other system activity. The flat baseline is evidence consistent with rereading. E13's later file-specific trace gives the more direct view of which layers are evicted.

Sources: scripts/run_grid.sh, results/grid/grid.csv and .meta files. results/presentation/plotted_data.csv, 11_backup_disk_reads_grid.

## Slide 17 — Storage-bandwidth experiment

Speaking script

[11:35–12:20]

Our VMs have a very fast virtual disk, so we also capped the read bandwidth. The blue line is the speedup, and the purple dashed line is how many times fewer bytes the pager reads.

Uncapped, the speedup is well above the read ratio, consistent with benefits from loading ahead and how reads are issued. This chart does not measure overlap directly. As the disk gets slower, both systems end up waiting on the disk, and at 500 MB/s the speedup approximately matches the read ratio: 1.63 times on 3B and 1.42 times on 8B. So on a slow disk, the read-volume difference largely explains the gain in these capped runs.

Details, if asked: 50% budget. We capped the disk read speed with a cgroup I/O limit. Each point compares averages of 3 rounds, and the bars show the range.

Detailed explanation

How we did the experiment
E5 on 3B and E6 on 8B compared unmodified and pager at a 50% weight budget, four compute threads, no swap, “Hello”, 64 requested tokens, context 512, greedy CPU generation and --no-repack. The caps were 1128 MB and 2525 MB respectively. We tested uncapped reads and caps of 2000 and 500 MB/s on 3B, and uncapped, 1000 and 500 MB/s on 8B. Every cap/system combination ran in three shuffled rounds with the guest cache cleared each time.

How we applied the disk limit
The script identified the device holding the model with findmnt and used a system-level systemd unit with IOReadBandwidthMax for that device. The process still ran as the experiment user. A user-level unit could not enforce this controller on that VM. A separate 1 GB read check under a 200 MB/s cap took about 5.4 seconds versus about 0.3 seconds without the cap, checking that the restriction had an effect. A bandwidth cap emulates a throughput constraint, not all latency and queueing properties of a physical SSD.

How each plotted quantity is computed
For the blue line, read decode ms/token from the eval-time lines and calculate mean_unmodified_time / mean_pager_time at each cap. For the purple dashed line, use whole-run pgpgin deltas and calculate mean_unmodified_reads / mean_pager_reads. Both are ratios, so 1× means equal values. The blue whiskers span the minimum and maximum of the three same-round timing ratios. They are not standard deviations or confidence intervals. The blue center is still a ratio of means, not the average of those three ratios.

What the convergence means
At 500 MB/s the ratios nearly coincide, around 1.63× on 3B and 1.42× on 8B. This is consistent with transfer volume dominating runtime when throughput is constrained. It does not prove that the entire decode interval was spent waiting on storage. Reads cover the full command, while timing covers decoding. The chart also does not independently measure compute/I/O overlap.

Sources: results/e5_slow_disk/e5.sh and *.done. results/e6_8b_slow_disk/e6.sh and *.done. scripts/deck_v3/prep_data.py, fig05.

## Slide 18 — No-limit variability

Speaking script

[12:20–12:55]

What does the pager cost when there's enough memory? We ran with no limit, five times each, and show every run. The runs vary a lot, up to 4 times for the same setting, and profiling found substantial OpenMP waiting. CPU scheduling interference is a plausible explanation on these shared virtual machines.

By median, the pager is a bit slower on 3B, 140 versus 112 milliseconds, and in between on 8B. It's too noisy to give one exact overhead number. Our advice: use the pager only when memory is tight. It's off by default.

Details, if asked: No memory limit, 4 compute threads. All 5 runs per system are shown. "Anonymous load" copies the weights into ordinary memory instead of mapping the file.

Detailed explanation

How we did the experiment
E8 removed the memory cap and compared three loading paths: normal file mapping, --load-mode none which copies weights into anonymous memory, and the pager without a weight budget. With no budget the pager need not cycle layers out. All use four compute threads, CPU inference, “Hello”, 64 requested tokens, context 512, greedy generation and --no-repack. Swap remained disabled. Five rounds shuffled all six model/system combinations and cleared the guest page cache before each run.

How the chart is measured and drawn
Each dot is the decoder's eval-time ms/token from one run. The small left-right offsets only keep dots apart and do not encode another variable or a time trend. The horizontal mark and label show the median of the five values. These are not mean bars with error bars. All generated output files matched the reference.

Why the anonymous-load control is useful
It changes the backing of the weights without using userfaultfd. If it behaves similarly to the pager, some behavior may be related to anonymous memory or scheduling rather than to missing-page handling. The scatter is large, so a ratio of the fastest runs would give an unreliable overhead claim. Medians summarize these five runs but do not establish a universal percentage cost.

Supporting measurements
Separate 3B profiling runs used perf record and perf stat. Samples showed substantial time in OpenMP waiting, consistent with scheduling interference among four compute threads on four virtual CPUs. Those profiled runs are not the five timing dots and the scatter alone does not prove the scheduler is the only source of variation.

Sources: results/e8_overhead/e8.sh, *.done and saved perf/stat reports.

## Slide 19 — Huge-page experiments

Speaking script

[12:55–13:40]

The professor asked whether laying the weights out better in memory would help. We tried 2 MB huge pages, which need far fewer TLB entries. They work with userfaultfd, and they took effect: an unlimited 3B run promoted 958 of 962 eligible 2 MB blocks. That is a separate validation run, not the promotion count for the limited inference bars.

In a one-thread memory sweep they were 11% faster. But in real inference at a 50% budget: no gain on 3B, and about 5% slower on average on 8B, with overlapping run variation. One reason the benefit may be limited is that promotion covers retained blocks. Streamed layers are repeatedly dropped and are not promoted by this implementation. The chart does not isolate the cause of the small timing difference. On bare metal the answer might differ, but we couldn't test that.

Details, if asked: Left: one thread reading 2 GB of memory, median of 5 rounds, bars show the range. Right: 3 compute threads, average of 5 runs. Tested on virtual machines only.

Detailed explanation

How we did the left experiment
P6 is a memory-read microbenchmark, not llama.cpp. It allocates and fills 2048 MB, then compares ordinary 4 KB pages with transparent 2 MB huge pages. MADV_NOHUGEPAGE is used for the ordinary-page mode and MADV_HUGEPAGE for the huge-page mode. Each mode runs in a separate process, with five shuffled rounds. The benchmark performs a warm-up sweep and ten measured sweeps with one thread, and also performs four-thread sweeps that are not plotted here.

How left-panel bandwidth is measured
CLOCK_MONOTONIC measures elapsed time around a pass that launches the reader thread, sequentially reads and sums the region, and joins the thread. Bandwidth equals bytes swept divided by elapsed seconds divided by 1,000,000,000. Thus this axis uses decimal GB/s, unlike the binary GB used for disk volumes elsewhere. Allocation, filling and page promotion happen outside the timed pass. For ten samples, the C program sorts them and reports the upper middle value at index five as its round “median”. The bar is the median of the five reported round values, and its whiskers show their minimum and maximum. It is not a mean with standard deviation.

How we did the right experiment
P6c reran real inference on both models at a 50% weight budget, three compute threads, “Hello”, 64 requested tokens, context 512, greedy CPU generation and --no-repack. The caps were 1128 MB for 3B and 2525 MB for 8B, with swap disabled. We compared the pager with and without LLAMA_PAGER_HUGE=1 across five shuffled rounds, clearing the cache before each run. The enabled implementation uses MADV_COLLAPSE once a retained 2 MB block is fully populated. Streamed blocks are not promoted by this implementation.

How right-panel time and promotion are measured
Bars are means of the five decode ms/token values from the eval-time logs, with plus or minus one sample standard deviation. Output files matched the reference. The microbenchmark also checks AnonHugePages in /proc/self/smaps_rollup, and inference logs report successful promotions. The spoken 958-of-962 figure comes from a separate unlimited 3B validation run. It does not describe all memory in these 50%-budget runs.

Interpretation
Higher is better on the left and lower is better on the right. A roughly 11% gain in sequential memory-read bandwidth did not translate into a clear inference gain. The two panels use different workloads, metrics and summaries. The result is specific to the tested virtual machines and does not isolate the hardware prefetcher or prove that huge pages never help.

Sources: tests/page_layout_bench.c. results/p6_page_layout/run.sh, bench.log, p6c.sh, p6c/*.done and p6b/ validation logs.

## Slide 20 — Linux-hint trace experiment

Speaking script

[13:40–14:05]

One newer finding we want to be upfront about. A program can give Linux advice about its memory with madvise. One such hint is MADV_SEQUENTIAL on llama.cpp's mapping. Without it, Linux reads almost the whole model from disk for every token. With it, Linux keeps one fixed block of the file (on 3B, layers 3 to 9 and 20 to 27) and reads only about half the model per token.

In full runs that one line makes unmodified llama.cpp about twice as fast, with the same output. So the fair question is how much of our gain is left against Linux plus its best hint. That's the next slide.

Details, if asked: Unmodified llama.cpp at a 50% budget, one traced run per model. Each bar is everything read during the run divided by its 18 passes over the model (16 tokens, plus the warm-up and the prompt).

Detailed explanation

How we did the experiment
E13 compared ordinary mapping with and without MADV_SEQUENTIAL on both models at a 50% weight budget. It used four compute threads, the prompt “Hello”, 16 requested tokens, context 512, greedy CPU generation and --no-repack. The caps were 1128 MB for 3B and 2525 MB for 8B, with swap disabled. The guest page cache was cleared before each run. There was one traced run for each plotted model/hint combination, followed by one corresponding untraced run to assess tracing overhead.

How we measured these bars
bpftrace attached to the filemap page-cache add and delete tracepoints, filtered by the model file's inode. Events were aggregated into 50 ms by 2 MB file-offset buckets. A folio of order k contributed 2^k base pages, so event counts were converted to 4 KB page equivalents. The parser totaled additions and normalized their bytes by the model-weight size. This produced 17.9 and 10.2 model-equivalents for 3B without and with the hint, and 17.0 and 8.8 for 8B.

How the percentages are calculated
The plot divides each model-equivalent count by 18 and multiplies by 100. E13 accounts for 18 weight passes: warm-up, prompt and 16 requested output tokens. This gives approximately 99% versus 57% on 3B and 94% versus 49% on 8B. The dashed 100% line means an average of one model's worth of page additions per pass. Despite the short “per token” axis label, this is a whole-run average per weight pass that includes warm-up and prompt work, not an isolated measurement for each generated token.

What to infer and what not to infer
These are file-specific page-cache additions used as a read-volume proxy, not direct block-device byte measurements or sampled instantaneous residency percentages. There are no error bars because each setting has one trace. The layer-level trace shows some layers loaded once and retained. Tracing overhead varied, so the roughly 2× timing statement on the slide comes from E14's separate untraced 64-token, three-round timings, not from the height of these bars. The exact kernel explanation for why the hint changes reclaim remains a hypothesis.

Sources: results/e13_evict_trace/e13.sh, plot_e13.py, summary.txt and runs/*_summary.txt. results/e14_hints/summary.txt for the timing statement.

## Slide 21 — Pager versus full hints

Speaking script

[14:05–14:35]

This is the comparison our proposal promised. In one session we ran unmodified llama.cpp, Linux with the sequential hint, the full hints baseline from our proposal, where we lock the same layers the pager keeps and tell Linux to read the next layer and drop the old one, and the pager.

Both kinds of hints help: about twice as fast as unmodified. The pager is 1.44 times faster than the best hints on 8B and 1.55 on 3B. The hints read about as much as the pager, or less, so against Linux with good hints, our gain is in how we read: big direct reads by our own workers and loading ahead, not how much we read.

Details, if asked: 50% budget. Each system runs at its fastest thread count (3 for the pager and full hints, 4 for the others). Averages of 3 runs. All outputs matched.

Detailed explanation

How we did the experiment
E14 compared the pager against kernel-hint alternatives on both models in one session, using a 50% weight budget, “Hello”, 64 requested tokens, context 512, greedy CPU generation and --no-repack. MemoryMax was 1128 MB for 3B and 2525 MB for 8B, with swap disabled. Every system used the same system-level launch method and LimitMEMLOCK=infinity, allowing the full-hints baseline to lock its retained weights without changing the cgroup cap. The script shuffled settings within three rounds per model and cleared the guest page cache before every run.

What the four bars mean
Unmodified uses normal llama.cpp mapping and its existing advice. Sequential hint adds MADV_SEQUENTIAL to the whole mapping. Full hints locks the weights selected by the pager's budget plan, requests the next streamed layer with MADV_WILLNEED, and drops finished streamed layers. The pager uses its own userfaultfd region, direct reads, three workers and tripwires. The full experiment also tested random advice, pinning alone and a callback-only control. The slide selects the four main comparisons.

Thread selection
Unmodified and sequential hint are shown at four compute threads. Full hints and pager are shown at three, the faster of the three/four-thread settings tested for those systems. E14 did not sweep every thread count for every hint. Describe these as the selected configurations, rather than globally optimal settings on any machine.

How we measured the chart
The vertical axes show decode ms/token from llama.cpp's eval-time line. Bars are arithmetic means of three runs and whiskers are plus or minus one sample standard deviation. The numbers above the bars are rounded milliseconds only. All 60 full-experiment output files matched the corresponding 64-token reference. The two model panels use different vertical ranges, so compare numeric values rather than apparent cross-panel bar heights.

How to compute the remaining gain
The relevant comparison is full hints versus pager: on 3B, approximately 524.5 / 338.4 = 1.55×. On 8B, approximately 1095.6 / 760.4 = 1.44×. The calculation uses unrounded means in data.json. It is a ratio of mean times, not an average of per-round speedups. This is different from comparing with the unmodified bar.

Supporting disk measurement and interpretation
E14 also recorded whole-command pgpgin deltas. Full hints and pager read about 75.8 versus 76.0 GB on 3B and 129.6 versus 135.1 GB on 8B. Sequential hint reads still less. Therefore lower read volume cannot explain the pager's remaining timing advantage over these hints. The result is consistent with benefits from the way the pager issues and overlaps reads, but E14 does not independently apportion that gain among chunk size, direct I/O, workers and tripwires. The disk is the same unusually fast VM storage environment.

Sources: results/e14_hints/e14.sh, summary.txt and runs/*.done. scripts/deck_v3/prep_data.py, e14.

## Slide 22 — Conclusions and limits

Speaking script

[14:35–15:00]

To sum up. Our pager makes llama.cpp 2.68 times faster on 8B at a 50% budget, 3.15 with tuned threads, and it never changed the output. It works because it reads 35 to 40 percent less and loads the next layer while the current one computes. Against Linux with its best hints it is still 1.44 to 1.55 times faster.

Our evidence comes from VMs with a fast virtual disk, two models and short prompts. On a slow disk the gain falls to the read saving, and when the model fits there's nothing to gain. Thank you. We're happy to take questions.

Detailed explanation

Tie each conclusion to the measurement
The 2.68× result is the grid's ratio of mean decode times on 8B at 50%, with four compute threads for both systems. The 3.15× result is from E9's same-session comparison of unmodified with four compute threads against pager with three. The 35–40% read reduction is from E9's whole-run pgpgin deltas. The 1.44–1.55× result is E14's comparison with full hints. These are separate experiments, so they should not be combined into one synthetic timing result.

Answer likely questions
Why use the pager? It helps when weights do not fit and repeated reads dominate. Why not always use it? When weights fit, the evidence does not show a stable benefit. Would the gains hold on a physical SSD? We do not know from these VM runs. Bandwidth-limited tests suggest smaller gains when storage is the bottleneck. Does matching output prove correctness for all inputs? No, it validates the saved deterministic test cases alongside the implementation's byte-preserving design.

Close
The contribution is a working layer-aware paging policy and measured improvements under controlled memory limits. Present the evidence within its scope: two quantized models, CPU inference, mostly short prompts, and virtual machines. Physical-storage tests, longer workloads and additional models would test how broadly the conclusions hold.

Sources: results/grid/grid.csv, results/e9_headline/runs/, results/e14_hints/summary.txt and results/e5_slow_disk/ plus results/e6_8b_slow_disk/.
