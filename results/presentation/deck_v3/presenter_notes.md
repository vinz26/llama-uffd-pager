# Presenter notes

One section per slide. apply_presenter_notes.py puts these notes into the PPTX.

Slides 1 to 11 start with their time slot in the 15-minute talk. Result slides there (2, 7, 8 and 11) are split into HOW WE DID IT, WHERE, WHAT IT MEANS and WHY IT MATTERS, said in order, and the others have one SAY part. Each ends with short answers IF ASKED.

Slides 12 to 19 have 7 minutes in total. Each starts with its share of those 7 minutes, then READ ALOUD, a script to say word for word. At a calm pace (130 words a minute) the eight scripts take about 5.5 minutes, which leaves time to point at the charts and to slow down. Below each script, TO UNDERSTAND explains the experiment and its numbers in plain words, and IF THE PROFESSOR ASKS has likely questions with answers. Those two parts are for preparing, not for reading out.

The long version, with every detail of each experiment and where its files are, is results/presentation/deck_v3/presenter_notes_detailed.md.
## Slide 1 — Title

[0:00–0:15] Smruthi

SAY
We're Smruthi and Vineeta. llama.cpp gets very slow when the model doesn't fit in memory. Our pager keeps some layers in memory and streams the rest in just in time, with the same output.

IF ASKED
- The squares under the title are the 3B model's 28 layers. The filled ones stay in memory. The outlined pair is the two layers being streamed.

## Slide 2 — A memory limit made llama.cpp 16× slower

[0:15–1:05]

HOW WE DID IT
We ran unmodified llama.cpp on the 3B model with no memory limit and with a 1.2 GB limit. Later, we traced which layers Linux threw out.

WHERE
On 4-CPU virtual machines from NCSU's VCL.

WHAT IT MEANS
With the limit it was 16 times slower, under one token per second, and it read the whole model, about 2 GB, for every token. Linux decides what stays in memory, and it throws out the page used longest ago. But decoding loops through layers 0 to 27. So Linux throws out layer 0, the very next one needed. The trace showed each layer thrown out about half a second before it was needed again.

WHY IT MATTERS
Adding memory doesn't fix this, because Linux keeps throwing out the wrong layer. That's the problem our pager solves.

IF ASKED
- This first test was one run with the limit and one without, with a longer prompt and 100 tokens. The later experiments use their own fixed settings.
- How did you trace it? A kernel tracing tool (bpftrace) logged when pages of the model file entered and left memory. We matched file positions to layers.
- Is Linux really "least recently used"? Not exactly, its rules are more complex. But the trace shows the same effect.

## Slide 3 — Our pager decides what stays in memory, not Linux

[1:05–2:10]

SAY
The top path is what llama.cpp does today. It doesn't read the model into its own memory. It calls mmap, which makes the file look like memory. Linux loads a page from disk the first time a thread touches it, and Linux decides what stays.

Our idea is to take that decision away from Linux. In the bottom path, llama.cpp gets an empty memory region instead, and our pager fills it.

userfaultfd is the Linux feature that makes this possible. When a thread touches a page in that region that isn't filled yet, Linux pauses the thread and tells our pager. The pager copies in the right bytes from the file, and the thread carries on.

The change to llama.cpp is small: we replace one mmap call. The compute code doesn't change. And since every page gets the file's real bytes, the output stays the same. We checked the output text in our runs, and it always matched.

IF ASKED
- Why not just load the whole model into RAM? It doesn't fit. That's the "swap" system in our results, and it was the slowest.
- For a Linux-hints experiment (not on the slides), we also added a small hook that tells us when a layer starts. The pager itself doesn't need it.

## Slide 4 — Keep some layers and stream the rest

[2:10–3:00]

SAY
The policy has two parts. Some layers are kept in memory for the whole run, so they're read once and never again. At a 50% budget on 3B, that's 8 of the 28 layers, spread evenly.

Every other layer goes through a window of two layers: one being computed, and the next one loading. When compute moves on, the pager drops the old layer. It gets read again on the next token.

We spread the kept layers out. In a simulation, spreading them was never worse than keeping them in one block.

IF ASKED
- How does the pager know where each layer is in the file? When the model loads, it reads the table of tensors at the start of the file. Layers aren't stored in order, and in 3B layer 20 is split into two pieces. So the pager stores each layer as a list of file pieces. We checked this map against llama.cpp's own Python reader.
- What about a page that two layers share? A layer can end in the middle of a 4 KB page. When the pager drops a layer, it never drops a page another layer also uses.
- Why only 8 layers at 50%? The non-layer tensors and the window come out of the budget first. The next slide shows the split.

## Slide 5 — Planning the memory budget

[3:00–3:45]

SAY
How does the pager split its memory? Here's the 3B model with half of its weights allowed in memory. Part of the memory limit goes to llama.cpp's own memory, and the rest is the weight budget.

The pager fills the weight budget in a fixed order. First the non-layer tensors, because every token uses them. Then the window, with room for two of the largest layers, 2 × 61 MB. Then as many whole layers as fit, spread evenly. That's 8 layers here, and a little is left over.

IF ASKED
- Exact sizes in this example: the memory limit is 1,128 MB. llama.cpp's own memory gets 166 MB, and the weight budget is 962 MB. Inside the budget, the non-layer tensors take 308 MB, the 8 kept layers 453 MB and the window 122 MB, leaving 79 MB spare.
- 8B at a 50% budget: a 2,346 MB weight budget, 693 MB of non-layer tensors, a window of 2 × 132.5 MB, and 10 of 32 layers kept.
- How do you know llama.cpp's own memory? We ran without a limit, measured the peak memory, and subtracted the weights. It's 166 MB for 3B and 179 MB for 8B.
- What is the weight budget? A setting you give when you start llama.cpp: how much of the weights may stay in memory.
- Why is some left over? Only whole layers are kept, and one more layer didn't fit.
- Slides 7 and 8 were measured earlier, with 143 MB for llama.cpp's own memory, so their limit was 1,105 MB, not 1,128 MB.

## Slide 6 — Serving one page fault

[3:45–4:25]

SAY
Here's one page fault, step by step. A compute thread touches a page that isn't there, and it blocks. The kernel sends a message on the userfaultfd. One of our three worker threads picks it up and reads 8 MB around that page, straight from the file. It uses O_DIRECT, which skips Linux's own file cache, so the data isn't kept in memory twice.

Then the worker installs the bytes with UFFDIO_COPY, and that wakes the compute thread. The next two slides show why 8 MB and why three workers.

IF ASKED
- Can a read cross into another layer? No. A read stops at the edge of the layer's piece of the file.
- What if two threads fault on the same area? The workers keep track of what's already being loaded, so nothing is loaded twice.
- What do the workers do when there's no fault? Load-ahead work, or they wait. Faults always go first.

## Slide 7 — Read-size experiment

[4:25–4:50]

HOW WE DID IT
On 3B, with half its weights allowed in memory, we tried pager reads of 4, 8 and 16 MB, 3 runs each.

WHERE
On a 4-CPU VCL virtual machine.

WHAT IT MEANS
8 MB was the fastest, 1.48 times faster than unmodified llama.cpp. 16 MB wasn't faster and used more memory.

WHY IT MATTERS
Bigger reads mean thousands fewer page faults. 8 MB became our default.

IF ASKED
- Is 8 MB clearly better than 16? No, they're close (733 and 747 ms per token). 8 MB is as fast and uses less buffer memory.
- How much does unmodified llama.cpp read at a time? Up to 256 KB. We worked that out from the machine's settings. We didn't measure it.
- This was before loading ahead existed, with 1 worker and 4 compute threads.

## Slide 8 — Worker-count experiment

[4:50–5:15]

HOW WE DID IT
Same setup with 8 MB reads. We tried 1, 2, 3 and 4 pager worker threads, 3 runs each.

WHERE
The same VCL machine, on the same day.

WHAT IT MEANS
Three workers took us from 807 to 715 milliseconds per token. A fourth didn't help.

WHY IT MATTERS
Extra workers alone help only a little. They pay off with loading ahead, the next idea. 3 became our default.

IF ASKED
- Are 2, 3 and 4 workers really different? Not much, the runs overlap. 3 had the lowest average.
- The workers are extra threads, on top of the 4 compute threads.

## Slide 9 — Loading ahead

[5:15–5:45]

SAY
Even with big reads, compute still stopped at every streamed layer to wait for it to load. Loading ahead fixes that. While layer 10 is computed, the workers already load layer 11. When compute gets there, it's mostly in memory.

It doesn't always help. The workers need CPU time, and the disk has to be fast enough. Vineeta will show what happens on a slow disk.

IF ASKED
- Is this picture measured? No, it's a drawing. The block widths aren't real times. The measured gain is on slide 11.
- What if a fault and a load-ahead job are both waiting? The fault always goes first, because a compute thread is stuck on it.

## Slide 10 — Tripwire pages

[5:45–6:25]

SAY
There's a catch with loading ahead. llama.cpp never tells us which layer it's computing. So how do we know when to start the next load?

Our trick: when we load a layer ahead, we leave its first page out on purpose. When compute reaches that layer, it touches that page and faults. That fault is our signal that layer N has started. The pager drops the old layer, queues the next one, and fills in the missing page. The cost is one small fault per layer.

IF ASKED
- A layer stored in two pieces of the file gets one tripwire per piece.
- How much does a tripwire cost? We didn't measure it alone. Slide 11 measures loading ahead and tripwires together.

## Slide 11 — What each idea gained

[6:25–7:30] Handover to Vineeta at the end.

HOW WE DID IT
We built five versions, adding one idea at a time from top to bottom. Each ran 3 times on 3B at a 50% budget, in random order.

WHERE
On one 4-CPU VCL machine, in one session, so all five bars compare directly.

WHAT IT MEANS
A plain pager was slower than Linux: 0.77 times. Big direct reads made it 1.7 times faster than unmodified. Three workers alone didn't help: 1,112 against 1,075 milliseconds, but the runs overlap, so that's noise. Loading ahead put the workers to work, and brought us to 2.63 times faster.

WHY IT MATTERS
The speedup comes from two ideas, big direct reads and loading ahead, not from adding threads.

So that's how it works. Vineeta will now show how well it performs.

IF ASKED
- What was the "first pager"? Small 256 KB reads through Linux's file cache, one worker and no loading ahead. We rebuilt it by turning features off in the current code.
- The "big direct reads" step changed two things at once (O_DIRECT and 8 MB reads), so we can't split their effects.
- Why are these times different from slides 7 and 8? A different machine and a slightly different memory limit. Only compare bars within one chart.
- All outputs matched.

## Slide 12 — How we measured

[about 35 seconds · 0:00–0:35 of your 7 minutes]

READ ALOUD
Here's how we tested. We used two Llama models, with 3 billion and 8 billion parameters, on 4-CPU virtual machines from NCSU's VCL. Each run gets a memory limit, and our main setting allows half of the model's weights in memory. We compare unmodified llama.cpp, llama.cpp using swap, and our pager. Before each run we clear the cache, so the model starts on disk, and we check that the output text matches exactly.

TO UNDERSTAND (not read aloud)
The models are Llama 3.2 3B (a 1.9 GB file) and Llama 3.1 8B (4.6 GB). Both are stored in 4 bits per weight for most weights (the format is called Q4_K_M), which is why an 8-billion-parameter model fits in 4.6 GB. We used llama.cpp version b11744, on the CPU only.

The machines are VCL virtual machines with 4 CPUs (Intel Xeon), 7.8 GB of RAM, Ubuntu 24.04 and Linux 6.8. Every VCL reservation is a fresh machine, so different experiments ran on different VMs. That's why we only compare times within one chart, never across charts.

The memory limit is a Linux cgroup, set with systemd-run (the MemoryMax setting). Linux counts both normal memory and the file cache that the process fills, so unmodified llama.cpp can't keep more of the model file in RAM than the limit allows. The limit is llama.cpp's own memory (166 MB for 3B, 179 MB for 8B, measured) plus a weight budget of 25, 50, 75 or 100 percent of the model file.

The three systems. Unmodified llama.cpp maps the model file (mmap), so Linux decides what stays in RAM. Swap is llama.cpp told to copy the weights into normal memory instead (the option --load-mode none). Whatever doesn't fit under the limit is pushed out to the swap area on disk. Only this system is allowed to swap. Our pager takes over the mapped memory with userfaultfd.

Each run clears Linux's file cache first, then generates 64 tokens from the prompt "Hello". Decoding is greedy (it always picks the most likely next token), so the same input always gives the same text. We record three things. Time per token is from llama.cpp's own timer, which only counts generating tokens. Disk reads come from a Linux counter, read before and after the run. Peak memory comes from /usr/bin/time. Most settings ran 3 times in shuffled order, and the error bars are plus or minus one standard deviation.

IF THE PROFESSOR ASKS
Q: How do you enforce the memory limit?
A: With a cgroup, through systemd-run and MemoryMax. It counts the file cache too, so the limit really limits how much of the model stays in RAM. Swap is off (MemorySwapMax=0) except for the swap system.
Q: Why clear the cache before each run?
A: Otherwise the model could still be in RAM from the previous run, and the run would start warm. Clearing it makes every run start with the model on disk.
Q: Why only 64 tokens and the prompt "Hello"?
A: Each limited run takes minutes, and we needed hundreds of runs. Time per token is steady after the first few tokens. We checked correctness separately with five other prompts, some of them long, and 128 tokens.
Q: Are 3 runs enough?
A: The gaps we report are much bigger than the spread between runs. We repeated the key result with 5 runs on another machine and got 2.56 times, with every round between 2.28 and 2.80.
Q: Did every output really match?
A: Yes. All 128 outputs we checked matched unmodified llama.cpp byte for byte, including longer prompts.
Q: Why VMs and not real hardware?
A: The course gives us VCL machines. Their disk is very fast, probably served from the host's memory. That's why we also tested a slowed-down disk (slide 17).

## Slide 13 — Performance across memory budgets

[about 60 seconds · 0:35–1:35 of your 7 minutes]

READ ALOUD
This is our main result, 3B on the left and 8B on the right. Going across, the model gets more memory. Going up is the time per token, so lower is better. Orange is unmodified llama.cpp, green is swap, and blue is our pager.

Whenever the model doesn't fully fit, the pager is the fastest. On 8B with half the weights in memory, it's 2.68 times faster, which meets our proposal's goal. Swap is the slowest everywhere.

Now look at the orange line. From 25 to 75 percent it barely moves. More memory doesn't help Linux, because it keeps throwing out the layer it needs next. Our pager uses every extra megabyte to keep more layers. And once the whole model fits, there's nothing left to gain.

TO UNDERSTAND (not read aloud)
This is one experiment of 108 runs on one VM, all with 4 compute threads, so every point is directly comparable. The y-axis is a log scale, because the times range from about 0.1 seconds to 25 seconds per token.

Time per token in milliseconds, at 25, 50 and 75 percent:
3B unmodified 2,567, 2,320, 2,349. Pager 1,220, 935, 645. Swap 4,314, 4,434, 3,221.
8B unmodified 4,515, 4,630, 4,274. Pager 2,366, 1,729, 1,439. Swap 24,501, 14,980, 9,339.
So the pager's speedup is 2.10, 2.48 and 3.64 times on 3B, and 1.91, 2.68 and 2.97 times on 8B. It grows with the budget, because more memory means more kept layers and less streaming.

Why the orange line is flat: decoding runs layer 0 to the last layer, then starts again for the next token. Linux throws out the page used longest ago, and on a loop that's always the layer needed next. Our kernel trace (slide 2) showed that at both 50 and 75 percent, Linux throws out every layer before it's used again. At 75 percent it just happens a little later. So unmodified llama.cpp rereads the whole model for every token at any budget below 100 percent.

Why swap is so slow: it has to write pages out to the swap area and then read them back, and that costs more than simply rereading the model file. On 8B at 25 percent it's 5 times slower than unmodified.

At 100 percent and with no limit, everything fits. The pager is then slightly slower (0.73 to 0.90 times), because serving pages through userfaultfd has a small cost and there's nothing to save.

The proposal's success test was at least 2 times faster on 8B at a 50 percent budget, with identical output. We got 2.68 times here, and 2.56 times when we repeated it with 5 runs on another VM.

IF THE PROFESSOR ASKS
Q: Why did you pick 50 percent?
A: It was the test point in our proposal, not a tuned setting. The budget stands for how much memory the machine has free. The chart shows every budget, and the gain is actually largest at 75 percent.
Q: Why is the pager slower when the model fits?
A: There's nothing to save, and handling pages through userfaultfd has a small cost. With no limit the runs are very noisy (up to 4 times between runs of the same setting), so we can't give one exact number. The pager is off by default and meant for tight memory only.
Q: Why does swap do so badly?
A: It writes pages out to disk and reads them back, which costs more than rereading the model file. Unmodified llama.cpp never writes, because the model file is already on disk.
Q: Is the difference real with only 3 runs?
A: Yes. On 8B at 50 percent, the pager takes 1.7 seconds per token and unmodified 4.6, far apart compared with the spread. The 5-run repeat gave 2.56 times, with every round above 2.28.
Q: What happens at 25 percent?
A: The pager can keep at most one layer there, so most of its gain comes from reading more efficiently. It's still about 2 times faster.

## Slide 14 — Compute-thread experiment

[about 40 seconds · 1:35–2:15 of your 7 minutes]

READ ALOUD
The machines have 4 CPUs, and our pager has 3 worker threads of its own that read from disk. So we tried running the model's math on 3 threads instead of 4. Unmodified llama.cpp is fastest with all 4. Our pager is fastest with 3, because that leaves a CPU free for its workers. Comparing each one at its best, the bright bars, the pager is 3.26 times faster on 3B and 3.15 times on 8B.

TO UNDERSTAND (not read aloud)
This was a separate session on a different VM, at a 50 percent budget. We ran unmodified and the pager, each with 3 and with 4 compute threads, in shuffled order: 3 runs per bar on 3B and 5 on 8B.

Time per token in milliseconds:
3B unmodified 1,756 with 4 threads and 2,101 with 3. Pager 539 with 3 and 639 with 4.
8B unmodified 3,841 with 4 and 4,766 with 3. Pager 1,219 with 3 and 1,433 with 4.

Why this happens. llama.cpp's compute threads work in lockstep: they split each operation between them and wait for each other at the end of it. If one of them loses its CPU to a pager worker, the other three sit waiting. With 3 compute threads, the fourth CPU is free for the workers, so nobody waits. Unmodified llama.cpp has no workers. Linux reads the file inside page faults on the compute threads themselves, so it does best with all 4.

The 3.15 here and the 2.68 on the main chart answer different questions. 2.68 is with both systems on 4 threads. 3.15 is each system at its own best thread count. They also come from different VMs, so don't compare times across the two charts.

IF THE PROFESSOR ASKS
Q: Isn't it unfair to give the two systems different thread counts?
A: Each one gets its best tested setting, which is the fair comparison. With equal threads it's 2.68 times, on the main chart.
Q: Why not try 2 threads?
A: We didn't test it. Our guess is the math would slow down more than the workers gain, but we haven't measured it.
Q: Did you pin threads to specific CPUs?
A: No. Linux schedules them freely.
Q: Why are the times different from the main chart?
A: It's a different VM and session. Only compare bars within one chart.

## Slide 15 — Disk reads at 50%

[about 35 seconds · 2:15–2:50 of your 7 minutes]

READ ALOUD
So why is the pager faster? First, it reads less from disk. With half the weights in memory, it reads 40 percent less on 3B and 35 percent less on 8B, because the layers it keeps are read only once. But reading a third less can't explain a 3 times speedup on its own. The rest comes from reading better, with big direct reads and loading ahead.

TO UNDERSTAND (not read aloud)
These are the same runs as slide 14: unmodified with 4 threads and the pager with 3. Linux keeps a counter of everything read from disk (pgpgin in /proc/vmstat). We read it before and after each run, so a number covers the whole run: loading, the prompt and all 64 tokens.

Per run: 3B unmodified 123.7 GB and pager 74.8 GB. 8B unmodified 202.6 GB and pager 132.0 GB. The 3B file is 1.9 GB, so unmodified reads the whole model about 65 times, once for each pass (64 tokens, a warm-up and the prompt). The pager rereads only the streamed layers.

Why the pager is 3 times faster while reading only a third less. There are three reasons.
1. Big reads. The pager reads 8 MB at a time straight from the disk (O_DIRECT, which skips Linux's file cache). Unmodified llama.cpp loads at most about 256 KB per page fault, through the cache (our estimate from the machine's settings, not measured). On our newest VM, a disk benchmark (fio) read the model file at 14.5 GB/s with 8 MB direct reads, but only 1.9 GB/s through the cache.
2. Parallel reads. Three workers read at the same time.
3. Overlap. Loading ahead reads the next layer while the current one computes. In unmodified llama.cpp, the compute threads stop and wait inside every page fault.

IF THE PROFESSOR ASKS
Q: Why does the pager still read 75 GB for a 2 GB model?
A: It rereads the streamed layers on every pass, about 65 passes. Only the kept layers are read once.
Q: Is the disk counter per process?
A: No, it covers the whole machine. The VM was otherwise idle, and repeated runs agree within half a GB.
Q: What is O_DIRECT?
A: A way to read a file that skips Linux's file cache: the data goes straight into our buffer. That avoids keeping a second copy in RAM and allows big reads.
Q: Does 40 percent less reading mean 40 percent faster?
A: No. It's bytes, not time. Time also depends on how the bytes are read.

## Slide 16 — Disk reads across budgets

[about 30 seconds · 2:50–3:20 of your 7 minutes]

READ ALOUD
Here are the reads at every memory budget. Unmodified llama.cpp reads almost the same amount at 25, 50 and 75 percent. The extra memory is simply wasted. The pager's reads keep falling, on 3B from 103 to 75 to 42 gigabytes, because each step up lets it keep more layers. At 100 percent everything fits, so the model is read just once.

TO UNDERSTAND (not read aloud)
These are the same 108 runs as the main result (slide 13), with disk reads per run instead of time.

GB read per run, at 25, 50 and 75 percent:
3B unmodified 124.1, 123.8, 122.8. Pager 103.3, 74.6, 41.8. Swap 124.8, 124.7, 81.6.
8B unmodified 202.7, 202.6, 177.3. Pager 178.1, 128.5, 70.3. Swap 246.9, 206.1, 132.5.
At 100 percent everyone reads the model once: 1.9 GB for 3B and about 4.5 GB for 8B.

This is the same loop problem as slide 2, seen in bytes. Below 100 percent, Linux throws out every layer before its next use, so unmodified llama.cpp rereads the whole model every token no matter how much memory it gets. The pager turns each extra megabyte into kept layers that are never read again.

IF THE PROFESSOR ASKS
Q: Why isn't the 100 percent point zero?
A: The model still has to be read from disk once at the start.
Q: 8B unmodified reads a bit less at 75 percent. Why isn't it faster?
A: A few more pages survive, so it reads about 13 percent less, and it is a little faster (4,274 against 4,630 ms). The loop eviction still dominates.
Q: What does swap's line count?
A: Only reads. Swap also writes pages out to the swap area, which this chart doesn't show.

## Slide 17 — Storage-bandwidth experiment

[about 45 seconds · 3:20–4:05 of your 7 minutes]

READ ALOUD
Our virtual machines have an unusually fast disk, so we also limited how fast the disk could read. The blue line is the speedup, and the purple dashed line is how many times less the pager reads. With no limit, the speedup is well above the read saving, because the pager also reads more efficiently. At 500 megabytes per second both systems just wait on the disk, and the speedup drops to the read saving, about 1.4 to 1.6 times. So on a slow disk, the pager wins only by reading less.

TO UNDERSTAND (not read aloud)
Two experiments on one VM, 3B and 8B, at a 50 percent budget with 4 compute threads. We compared unmodified and the pager with the disk capped at different read speeds: none, 2,000 and 500 MB/s for 3B, and none, 1,000 and 500 MB/s for 8B. There were 3 shuffled rounds at each speed.

The cap is the Linux cgroup I/O controller (systemd's IOReadBandwidthMax on the disk that holds the model). We checked that it works: reading 1 GB took 5.4 seconds with a 200 MB/s cap and 0.3 seconds without.

Speedup, then read ratio, from no cap to 500 MB/s:
3B: speedup 2.29, 2.27, 1.63. Read ratio 1.66, 1.65, 1.63.
8B: speedup 2.60, 1.62, 1.42. Read ratio 1.58, 1.51, 1.43.

Why they meet. When the disk is the bottleneck, time is roughly bytes divided by disk speed. So the ratio of times becomes the ratio of bytes. At 500 MB/s both systems read at the cap (about 472 MB/s each on 3B). With a fast disk, the pager also gains from big reads, parallel workers and overlap, which is why the blue line is higher there.

How fast are real disks? Our VM disk measured 12 to 25 GB/s, probably the host's memory. A SATA SSD reads about 0.5 GB/s, and NVMe SSDs about 3 to 7 GB/s. So on real hardware, expect a speedup somewhere between the two ends of this chart.

IF THE PROFESSOR ASKS
Q: Is a bandwidth cap the same as a slow SSD?
A: Not exactly. It limits throughput, but a real SSD also has its own delay per request and its own queueing. Testing real SSDs is future work.
Q: Why does the speedup fall exactly to the read ratio?
A: Because when both systems are waiting on the disk the whole time, the time is decided by how many bytes each one reads.
Q: Does the pager read the same amount under a cap?
A: On 8B it reads about 10 percent more under a cap (141 against 128 GB). Our guess, not checked: layers loaded ahead get thrown out before they're used and are read again.
Q: Would the pager still beat the Linux hints on a slow disk?
A: We didn't test that. With the sequential hint (see the hints answer in the conclusion's notes), Linux reads less than the pager, so on a slow disk the hint might do as well or better.

## Slide 18 — Huge-page experiment

[about 45 seconds · 4:05–4:50 of your 7 minutes]

READ ALOUD
We also asked whether a better memory layout would help, so we tried huge pages. Memory normally comes in 4-kilobyte pages, and the CPU has to translate the address of each one. Huge pages are 2 megabytes, so it needs far fewer translations. In a simple memory test, huge pages were 11 percent faster. But in real inference, the bars are almost the same height. Most of the time goes to the layers we stream, and those are thrown away every token, so they never become huge pages.

TO UNDERSTAND (not read aloud)
Background. The CPU translates every memory address through page tables and caches recent translations in a small cache called the TLB. With 4 KB pages, one TLB entry covers 4 KB. With a 2 MB huge page, one entry covers 2 MB, 512 times more, so there are far fewer misses.

How we turned it on. After a kept 2 MB block is fully loaded, the pager asks Linux to merge it into one huge page (madvise with MADV_COLLAPSE). This works on userfaultfd memory. In a 3B run with no limit, 958 of 962 possible blocks became huge pages, so the feature really took effect.

The chart. The pager at a 50 percent budget with 3 compute threads, 5 runs each, with and without huge pages. 3B: 546 ms per token with normal pages and 549 with huge pages. 8B: 1,264 and 1,331, about 5 percent slower, but the thin error bars overlap, so that's within the normal run-to-run variation.

The simple memory test (said aloud, not on the chart). Our own small C program reads 2 GB of memory in order with one thread. Normal pages: 7.43 GB/s. Huge pages: 8.24 GB/s, 11 percent faster (median of 5 rounds). With 4 threads, normal and huge pages both reached about 35 to 38 GB/s, the memory's bandwidth limit, with no difference.

Why there's no gain in inference. Two reasons. The streamed layers, where most of the time goes, are dropped every token and refilled, so this implementation never merges them into huge pages. And with several threads, reading memory is limited by memory bandwidth, not by address translations, as the 4-thread test showed.

IF THE PROFESSOR ASKS
Q: What is a TLB?
A: A small cache in the CPU that remembers recent address translations. A miss means walking the page tables, which is slow. Bigger pages mean fewer misses.
Q: Why did the simple test improve but inference didn't?
A: The simple test used one thread, where translations matter. Inference uses several threads, which hit the memory bandwidth limit first. And the streamed layers never become huge pages.
Q: Why was 8B 5 percent slower?
A: It's within the run-to-run noise. One possible cost is the merge itself, since Linux copies the block into a new huge page, but we didn't measure that.
Q: How do you know huge pages were really used?
A: In a 3B run with no limit, 958 of 962 possible 2 MB blocks became huge pages.
Q: Would huge pages help on real hardware?
A: Maybe. We could only test on VMs.

## Slide 19 — Conclusions and next steps

[about 40 seconds · 4:50–5:30 of your 7 minutes]

READ ALOUD
To sum up. Our pager makes llama.cpp 2.68 times faster on 8B with half its weights in memory, and 3.15 times with tuned threads, with exactly the same output. It wins by reading less and loading ahead, and it's faster at every memory budget where the model doesn't fit. Next, we want to get closer to the ideal speed, run models far bigger than memory, adapt as free memory changes, and test on real machines. Thank you. We're happy to take questions.

TO UNDERSTAND (not read aloud)
Where each number comes from. 2.68 times is the main chart (both systems on 4 threads). 3.15 times is the thread experiment (each at its best). 35 to 40 percent less reading is from the same thread-experiment runs. Faster at every budget below 100 percent is the main chart, and the gain is largest at 75 percent (3.64 times on 3B, 2.97 times on 8B). They're separate experiments on different VMs, so don't combine them into one number.

The "ideal speed" item. We measured how fast the disk can read (25 GB/s with three 8 MB direct reads at once) and how long the math takes with no memory limit (8B: 202 ms per token on 3 threads). A perfect pager would need only the longer of the two for each token: about 202 ms for 8B and 87 ms for 3B. Ours takes 760 and 338 ms, about 4 times that. So most of the pager's time is neither math nor raw disk transfer. An earlier profile showed that copying pages into place (UFFDIO_COPY) became the main cost. We have also traced how long compute threads wait in page faults, but haven't analyzed it yet.

Other started work, not on the slides. We tested keeping layers spread out against keeping them at the front or the back, and reran correctness with five more prompts on the final code. We also started a final grid with the hints at every budget. Those runs are done or partly done, but not analyzed yet.

The other next steps. A 70B model in 4 bits is about 40 GB, more than a 16 GB laptop has. Mixture-of-experts models use only a few of their experts for each token, so a pager could load just those. Adapting would mean growing or shrinking the kept layers when other programs need memory. The change to llama.cpp is one mmap call and the pager is off by default, so it could ship as an option.

IF THE PROFESSOR ASKS
Q: What is your main contribution?
A: A layer-aware replacement policy for the model's weights, done in user space with userfaultfd, which replaces Linux's "least recently used" for this one file. It's 2.7 to 3.2 times faster with tight memory and gives identical output.
Q: Why is it still about 4 times slower than ideal?
A: Most of the time isn't math or disk transfer. Copying pages into place is a big part. Finding the rest is our first next step.
Q: Does matching output prove it's always correct?
A: No. It shows our test cases match. But the pager never changes the bytes, only when they arrive, so the math is the same by design.
Q: Would this work on a real SSD?
A: Probably, with a smaller gain. Our slowed-disk test gave 1.4 to 1.6 times when the disk is the bottleneck.
Q: Your proposal promised a comparison with Linux's own hints. Did you do it?
A: Yes, but it's not on the slides. A hint is one line of code (madvise) that gives Linux advice about memory. The sequential hint says "I will read this in order". With it, Linux keeps about half of the model in memory, which makes unmodified llama.cpp about 2 times faster. Full hints, the plan from our proposal, also lock the layers the pager keeps and ask Linux to load the next layer early. That reaches about 2.1 times. The pager is still 1.44 times faster than the best hints on 8B and 1.55 times on 3B, while reading about the same amount, because it reads more efficiently.
Numbers, 8B at a 50 percent budget, ms per token: unmodified 2,354, sequential hint 1,171, full hints 1,096, pager 760. On 3B: 1,093, 556, 525 and 338.
Q: If one line of hints gives 2 times, why build a pager?
A: The pager is still about 1.5 times faster than the best hints. And the hint's effect isn't what Linux's manual promises, so a future kernel could change it. The pager does what it does by design.
Q: Why not use O_DIRECT with the hints instead?
A: You can't with mmap. A mapped file always goes through Linux's file cache. That's why we took over the page faults with userfaultfd.
