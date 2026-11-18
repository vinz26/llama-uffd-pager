# Complete presentation — detailed presenter notes

22 main slides / 20 minutes, followed by four hidden backups. Only SAY is timed.

## Slide 1 | Layer-aware paging makes limited memory go further | 20 seconds

Presenter: Vineeta

### SAY
“Our project changes how llama.cpp brings model weights into memory. On our 8B test at a fifty-percent weight budget, it decoded 2.68 times faster with the same compute-thread count, while preserving the tested output. I’ll explain the problem and design; Smruthi will then evaluate the evidence and limitations.”

### Explain the opening claim precisely
The contribution is an application-aware memory-management policy, implemented with Linux userfaultfd, for CPU inference when model weights exceed the available memory budget. We do not change the mathematical model, quantization, or compute kernels. The target is repeated decoding, where the same sequence of transformer layers is traversed for each generated token. We exploit that predictable reuse pattern to retain some layers and stream the remainder.

The 2.68× headline comes from the historical 8B, 50% experiment at equal compute-thread counts. It is a ratio of baseline decode latency to pager decode latency. It is not a universal speedup across every model, machine, memory cap, or workload. “Fifty-percent weight budget” is deliberate: the total cgroup cap includes additional runtime headroom. For 8B the example is 2346 MiB for weights plus 179 MiB runtime headroom, totaling 2525 MiB. Do not say that the process used exactly half as much total RAM.

“Preserving output” means that saved generated output was compared with reference output for the tested deterministic configurations. This is empirical correctness evidence, not a proof for all prompts or future versions. The underlying computations are intended to be unchanged; paging should affect when bytes arrive, not what bytes they contain.

### Delivery and likely questions
Spend this slide establishing the question and division of the talk. Do not enumerate all headline speedups. The tuned 3.15× comparison belongs in Smruthi’s thread-allocation slide, where its different thread counts can be explained. Keep the project name and the headline together; point to the tested condition beneath the number as part of the graphic, not as a separate subtitle.

If asked whether this is GPU offloading, answer no: this evaluation is CPU inference on Linux VMs. If asked whether this is compression, answer that the models were already quantized and this work changes residency and loading, not their representation.

### Transition
“Why does the ordinary memory-mapped implementation slow down so dramatically?”

### Sources
results/presentation/figure_metadata.json, 01_performance_memory; results/e9_headline; results/presentation/presenter_notes.md, main result and methodology.

## Slide 2 | A memory cap can turn decoding into disk I/O | 45 seconds

Presenter: Vineeta

### SAY
“The starting point was a simple observation. In an early 3B baseline test, decode throughput fell from about fifteen tokens per second without a cap to less than one under a 1.2-GiB cap. We observed approximately the model’s entire size being read for each generated token. Memory mapping makes the file look like memory, but it does not guarantee that the useful pages stay resident. When the weights are repeatedly evicted, decoding spends its time bringing the same bytes back from storage. This early result motivated the project; our later controlled experiments use their own standardized settings.”

### Walk through the graphic
Read the left number first: 15.19 tokens/s without the pilot cap. Then follow the arrow to 0.96 tokens/s with the 1.2-GiB cap. The downward change is approximately 15.8× in throughput, calculated as 15.19 / 0.96. Avoid calling this the pager’s speedup: both numbers describe the early baseline motivation experiment. They are not the final 8B comparison. D-10 records MemoryMax=1.2G, interpreted as 1.2 GiB; this differs from 1200 MiB and from the rounded 1.2-GB wording in the original outline.

The roughly 2-GB-per-token observation indicates that repeated model-weight loading dominates the capped case. The early model file was about that size. The audience should leave with the intuition that simply having a substantial fraction of the weights fit in memory does not necessarily save the same fraction of I/O under the default replacement behavior.

### Conditions and limits
This is historical pilot evidence from results/baseline, using a different prompt and a 100-token request. D-09 notes that older prose and command history disagree about the flags: the command history includes --no-repack. Do not infer the runtime repacking setting from the log's compiled REPACK capability flag. The slide explicitly calls the configuration an early 3B test. Do not place these absolute throughput numbers beside the final pager numbers to construct a new cross-experiment comparison. The later evaluation is the evidence for the final speedup claim. The early read estimate comes from machine-wide /proc/vmstat deltas, so unrelated system I/O can contribute; it is not a per-process read counter.

The cap is a cgroup memory constraint rather than a claim that the VM physically contained only 1200 MiB. The unmodified path normally maps the model file; faults bring file-backed pages into the kernel’s page cache. Under pressure, the kernel can reclaim those pages, and a later access may require I/O again. Explain “page fault” simply as an access to data that is not currently available at the expected memory address. Faults are not program crashes in this design.

### If asked
Why not just buy more RAM? That is a valid practical option; the project studies how to run under an imposed memory budget. Why not use a smaller model? That changes the model and potentially its output quality; here we preserve the chosen model and change its memory management. This slide does not establish which approach is best economically.

### Transition
“The reason is the relationship between the access order and the reuse distance.”

### Sources
results/baseline/run1.txt; results/baseline/run2.txt; results/baseline/before.txt; results/baseline/after.txt; decisions.md, initial problem investigation.

## Slide 3 | Repeated layer scans can evict the next useful data | 55 seconds

Presenter: Vineeta

### SAY
“During decoding, a token passes through the transformer layers in order. The next token starts the same sequence again. If the entire working set does not fit, a page used early in the scan may be evicted before the next scan reaches it. The diagram illustrates that cycle. We later traced the default kernel path: in the tested constrained configurations, almost every layer was evicted between uses, and the runs loaded roughly seventeen model equivalents across eighteen passes. That supports the rereading explanation. It does not mean Linux always behaves this way: our newer hint experiments show that changing the mapping advice can preserve a subset of layers.”

### Diagram walkthrough
The top row shows a toy model with six layers, not the actual 28- or 32-layer model. Follow token t from L0 to L5. Then point to token t+1 starting at L0 again. The lower row shows the failure mode under memory pressure: the data needed near the start of the next pass has already been reclaimed. This is a conceptual access-order diagram, not a measured timeline or a claim that Linux implements a literal six-entry FIFO cache.

In E13, bpftrace observed page-cache additions and deletions for the model inode in 50-ms by 2-MiB buckets. The short workload generated 16 tokens and involved 18 model passes including warm-up and prompt processing. Default 3B at 50% read 17.9 model equivalents; 3B at 75% read 17.4; 8B at 50% read 17.0. Median eviction before a layer’s reread was 100% in these default cases. This directly strengthens the original inference based on aggregate I/O counters.

### Important interpretation
Do not generalize this into “the kernel can never exploit the access pattern.” E13’s sequential mapping advice retained a fixed subset and reduced page-cache load volume to 10.2 model equivalents on 3B and 8.8 on 8B. Those are separate traced runs, with measurable tracing overhead, not a completed repeated-run comparison of the final pager against all hints strategies. A backup slide covers this new evidence.

The kernel-policy explanation in the project notes is partly a hypothesis based on source inspection. The safe measured statement is that these default runs repeatedly loaded and evicted the layers. Do not claim that a particular unverified kernel internal function caused every observed eviction, or call modern Linux “pure LRU.”

### If asked
Would more memory always fix it gradually? Not necessarily: a cyclic scan can continue to churn until enough of the working set is retained or the policy changes. More memory did not automatically produce proportional I/O savings in the observed default cases. When the model fits, repeated disk reads largely disappear.

### Transition
“Our policy explicitly chooses which layers should survive that cycle.”

### Sources
results/e13_evict_trace/summary.txt; decisions.md D-72; results/e13_evict_trace/plot_e13.py. The visible diagram is schematic.

## Slide 4 | Keep some layers; stream the rest ahead of use | 60 seconds

Presenter: Vineeta

### SAY
“We split the weight budget into two jobs. A selected set of layers stays resident across tokens. The remaining layers pass through a small streaming window. With a two-layer window, one streamed layer is being used while the next streamed layer can be loaded ahead of time. After the computation advances, the old streamed layer can be discarded and its space reused. Keeping selected layers avoids rereads; loading ahead overlaps some of the remaining I/O with computation. These are separate benefits, and the evaluation will measure both. The selection is spread through compute order, so the resident work can also create opportunities to prepare the next streamed layer.”

### Diagram walkthrough
Blue boxes represent layers the pager’s policy retains. Green boxes represent the current and next streamed layers. Pale boxes represent layers that will be streamed later. Use a toy eight-layer sequence so the audience sees the policy without needing to read the actual model’s layer indices. The two large green slots below the sequence show bounded capacity, not a second full copy of the model.

“Next” means the next non-pinned layer in compute order. There can be one or more pinned layers between the current streamed layer and the next one to load. At the end of the model, the ordering wraps to the next token. Do not describe this as always fetching numerical layer k+1: that could be pinned and need no new I/O.

### Implementation detail
The primary pager calls its retained layers pinned, but this means “our replacement policy does not evict them.” It does not mean each such layer is locked with mlock. This distinction matters because the newer hints baseline has a separate pin mode that really uses mlock. Under the configured controlled tests, the pager uses an anonymous region and manages its own eviction. The outer cgroup limit still applies.

The approach does not assume all model bytes belong to repeated transformer blocks. Embedding/output and other non-layer tensors are accounted for separately and kept resident. That is a major budget cost, so a claim that half the model budget can all be spent retaining half the transformer layers would be wrong.

The resident-layer selection is a practical policy, not a demonstrated optimal cache placement algorithm. The project’s evidence supports the measured configuration, not optimality across all possible selections. Large reads, worker concurrency, and prefetching determine whether the remaining I/O is efficient enough to outweigh fault-handling overhead; the first pager version was slower than baseline.

### Transition
“We implemented this policy without rewriting the inference kernels.”

### Sources
pager/llama-pager.cpp, budget planning, pinned selection, layer_started, prefetch; flow.md; results/presentation/03_feature_ablation.png for the later measured evaluation.

## Slide 5 | Replace the weight mapping, preserve the computation | 50 seconds

Presenter: Vineeta

### SAY
“The integration point is the model’s weight mapping. Normally, llama.cpp maps the model file and lets the kernel populate it. In our path, it gets an anonymous address range registered with userfaultfd. Tensor offsets still identify the same weight bytes, and the compute code reads through those addresses as before. When an absent page is touched, the kernel notifies our pager, which supplies the data. We also use no-repack so weights are not copied into a separate packed representation that bypasses this mapping. This lets us change residency and loading while leaving the actual model computations unchanged.”

### Diagram walkthrough
Compare the two paths from top to bottom. The baseline path is model file → file-backed mapping → tensor pointers → compute. The pager path is model file → pager-managed anonymous mapping → tensor pointers → the same compute kernels. The userfaultfd branch is the control path used to fill missing pages, not a new layer in the neural network.

Anonymous here means that the mapping itself is not a file-backed mmap of the model. It does not mean the weights have no source: the pager reads the original file and copies those bytes into the registered virtual addresses. The address range can cover the model even when the amount of resident physical memory is much smaller. Distinguish virtual address space from physical residency if asked.

### Why --no-repack matters
The execution path must continue to access the memory that the pager controls. A packed or duplicated representation could consume additional memory and move the hot reads elsewhere. The controlled comparisons therefore use the intended direct weight-access path. The patch also deals with the relevant buffer/ownership integration, so “replace one mmap” is a useful conceptual summary, not a claim that the entire implementation is a one-line edit.

There is no second full-model application buffer in this design. There are temporary per-worker read buffers, runtime allocations, and kernel bookkeeping. Those still consume memory and must be included in the overall cap. In the common three-worker, 8-MiB configuration, worker scratch buffers alone account for 24 MiB; do not claim literally zero additional memory.

### If asked
Is userfaultfd a new compute backend? No, it is a Linux mechanism that lets a userspace service resolve registered memory faults. Does this require changing model parameters? No. Is it portable unchanged to any OS? No; this implementation depends on Linux APIs and the relevant permissions/configuration. Are hints a possible alternative? Yes, and the project now has a separate hints baseline under evaluation.

### Transition
“Here is what actually happens when a compute thread touches a missing page.”

### Sources
pager/apply_pager_patch.py; pager/llama-pager.cpp, mapping initialization and file ownership; pager/llama-pager.h; setup.sh; flow.md.

## Slide 6 | A fault becomes a large read, then computation resumes | 65 seconds

Presenter: Vineeta

### SAY
“First, a compute thread touches an absent page and blocks. The kernel sends a userfaultfd event. A pager worker maps that address to a file region and reads the required data into an aligned scratch buffer. The normal path uses direct I/O and reads chunks of up to eight MiB, rather than repeatedly issuing tiny reads. UFFDIO_COPY installs the bytes into the registered mapping and wakes the blocked thread. Other workers can handle pending faults or load ahead. The important distinction is that we still copy the bytes into memory; this is not zero-copy. The benefit comes from controlling which bytes stay resident and making the remaining transfers efficient.”

### Diagram walkthrough
Follow the numbered path: compute touch → missing-page event → worker read → install pages → resume compute. The disk arrow points to the worker’s temporary buffer. UFFDIO_COPY points from that buffer into the registered mapping. A direct-I/O label describes the file-read path, not the userfaultfd copy operation.

Eight MiB is a configured maximum chunk size in the evaluated design. Individual reads can be smaller because they are clipped to the relevant span or piece, encounter a file tail, or service the deliberately missing tripwire page. Do not say every fault always issues exactly eight MiB. Workers have separate aligned scratch buffers, permitting concurrent operations without sharing one mutable data area.

### What direct I/O does and does not imply
O_DIRECT is used to bypass the ordinary file page-cache path for the main reads, avoiding the same weight data being retained both in that cache and in the pager-managed anonymous region. The code has a regular-read fallback, including relevant tail/error handling. Therefore this is a description of the intended normal path, not a guarantee that every byte in every environment bypasses the cache.

The handler uses UFFDIO_COPY to make data available at the faulting virtual addresses. The kernel can then resume the blocked computation. This means the handler must deliver the exact bytes at the exact offsets. It is not sufficient to issue a prefetch request and assume the page is installed. Error handling and partial/already-present cases are part of the correctness work.

### Concurrency and limits
Bookkeeping is protected while slow read/copy operations can occur outside that lock. Demand faults take priority over background prefetch jobs. Already-resident checks and coordination of overlapping in-flight loads avoid some redundant work. The implementation still has documented queue/race limitations; do not describe its scheduling as a formally verified concurrent state machine. Explain the intended ordering here and keep edge cases for questions.

### Transition
“To read and evict the right bytes, we first need a reliable map from addresses to model layers.”

### Sources
pager/llama-pager.cpp, serve, worker, fault dispatch, in-flight coordination; flow.md fault handling; decisions.md read-size/direct-I/O decisions.

## Slide 7 | A layer can occupy several pieces of the file | 60 seconds

Presenter: Vineeta

### SAY
“A transformer layer is a logical unit, but its tensors are not guaranteed to form one neat interval in the model file. We parse the GGUF metadata, identify the layer for each tensor, and build a list of file pieces for each layer. File order and compute order are kept separate. In our 3B example, twenty-eight layers require twenty-nine pieces. There is also a page-boundary issue: one operating-system page can contain bytes from two different pieces. Evicting that whole page could remove data the neighboring layer still needs. We therefore discard only complete pages inside a piece and preserve shared boundary pages.”

### Diagram walkthrough
The upper strip is a schematic file: L0, L1 part A, L2, L1 part B. The lower strip is the logical layer grouping used by the pager. L1 points to both of its pieces even though they are separated on disk. The example illustrates fragmentation; it does not assert that these particular labels or offsets match the model’s actual layout.

The magnified boundary shows a 4-KiB page crossing between two pieces. The boundary page remains present while whole interior pages can be reclaimed with MADV_DONTNEED. This conservatism trades a small amount of retained memory for safe eviction granularity. Page sizes and tensor sizes describe different boundaries; never assume a tensor ends exactly at a page boundary.

### Implementation detail
The parser reads GGUF metadata without allocating every model tensor. Tensor offsets are interpreted relative to the file’s data section. Layer names of the blk.N form identify transformer blocks; tensors outside that pattern are grouped separately as non-layer data. After sorting tensors by file position, the implementation coalesces neighboring tensors belonging to the same logical layer into spans/pieces. If another layer appears in between, that creates another piece.

The representative 3B log reports 28 layers, 29 pieces, and 30 shared boundary pages. These are observed properties of that model file, not constants for all GGUF files. The safe algorithm needs the parsed map rather than hardcoded assumptions. Eviction rounds the piece boundaries inward so it does not discard a page shared with neighboring data. Do not describe this as an implemented reference-count scheme; the code’s mechanism here is preserving shared edges.

### If asked
Why not reorder the model file? That is another design choice, but this project keeps the existing file layout and maps its pieces. Why does this matter for prefetching? The pager must load all relevant pieces of a logical layer while preserving the execution order. Why does it matter for tripwires? The first safe whole page is chosen per piece, which the next slides explain.

### Transition
“Once we know the layer sizes, we can plan residency within the actual budget.”

### Sources
pager/llama-pager.cpp, build_layer_map and evict; saved 3B pager logs; flow.md GGUF layout discussion.

## Slide 8 | Reserve runtime and streaming space before pinning | 60 seconds

Presenter: Vineeta

### SAY
“This is the actual budget structure for the 3B fifty-percent case. The total cap is 1128 MiB. We reserve 166 MiB for runtime allocations, leaving a 962-MiB weight budget. Within that, non-layer tensors take about 308 MiB, and the two-layer streaming buffer reserves 122 MiB. The remaining capacity lets the policy retain eight layers, using about 453 MiB, with some slack left over. So fifty-percent weight memory does not mean half of the transformer layers can be pinned. Runtime overhead, non-layer tensors, and the active streaming window all have to fit before we choose the retained layers.”

### Diagram walkthrough and arithmetic
Read the outer bar as the total cap: 166 + 962 = 1128 MiB. Then expand the weight-budget bar: 308.2 MiB non-layer data + 453.1 MiB pinned layers + 122.0 MiB streaming reserve + 78.7 MiB slack = 962.0 MiB. The segment widths are proportional to these values; the labels are shown outside narrow segments where necessary. MiB is binary memory, not decimal MB.

This is a capacity plan, not a claim that all components reached their maximum simultaneously or that the process’s measured RSS equals this arithmetic at every instant. The streaming reserve uses two times the maximum relevant layer size, approximately 61 MiB for this 3B file, to accommodate differing layer sizes. The logged pinned set contains eight layers, spread in compute order. Do not overinterpret the displayed slack as wasted memory that could necessarily hold another whole layer once all constraints and granularity are considered.

### Runtime and edge cases
Runtime headroom includes non-weight process allocations and the worker-buffer overhead accounted for by the chosen setup. Three 8-MiB worker buffers consume 24 MiB. Context/KV-cache requirements depend on the workload; the chosen headroom is a measurement-specific configuration, not a universal constant for 3B inference. A longer context could require a different budget.

If the weight budget cannot hold the required non-layer data and streaming reserve, the planner rejects the configuration rather than promising it can operate within an impossible plan. If all weights fit, it keeps them all resident and does not need the same streaming reserve. Therefore the simple constrained-case allocation picture should not be mechanically extrapolated to the all-fit path.

For the main 8B headline, the corresponding total is 2346 MiB weight budget + 179 MiB runtime = 2525 MiB. This is why every presentation claim should say “50% weight budget,” not simply “half of total RAM.” Smruthi’s methods slide repeats the budget definition for interpreting the graphs.

### Transition
“The remaining question is how the pager knows that computation has moved to the next layer.”

### Sources
Saved 3B 50% pager logs; pager/llama-pager.cpp budget planner; results/presentation/figure_metadata.json and grid configuration for the cgroup/headroom definition.

## Slide 9 | One missing page signals that a layer has started | 70 seconds

Presenter: Vineeta

### SAY
“If we preloaded every byte, the computation could move between layers without generating any faults, so the pager would lose its progress signal. Our solution deliberately leaves the first whole page of each streamed piece absent while loading the later pages ahead. When computation touches that missing page, the fault tells the pager that this streamed layer is now active. It updates the streaming window, evicts data outside that window, and schedules the next streamed layer. It then supplies the missing page so computation continues. The marker is a normal missing-page fault, not a special instruction inserted into the compute kernels. It is chosen at a whole-page boundary so that neighboring tensor data is not used as the marker.”

### Diagram walkthrough
Show the strip for one streamed piece. The narrow orange cell is the missing 4-KiB tripwire; the larger green region contains prefetched later pages. The picture is not to scale: a page is tiny relative to a tens-of-MiB layer. The four steps below are touch marker → advance the logical window → queue the next streamed layer → supply marker data and resume. Some worker activity can overlap; the diagram explains the dependency, not a measured microsecond schedule.

The exact marker address is the piece start rounded upward to the next page boundary, or that address itself if already aligned. That is the first whole page that can safely be associated with the piece. The preceding shared edge page, when present, is not used as the marker. A logical layer with multiple pieces can have multiple markers. Say “per piece,” rather than promising exactly one marker for every whole layer.

### Implementation detail and accuracy
Prefetch skips the marker and begins after it. The current implementation supplies a tripwire through the ordinary serving path using a 4-KiB read; do not claim that it always comes from a separately cached in-memory copy. That distinction differs from an attractive conceptual optimization in some earlier planning descriptions.

A fault in a streamed layer that differs from the recorded current layer can trigger layer_started. The implementation does not rely exclusively on recognizing a magic tagged page. The missing marker makes progress observable even when most of the layer has been prefetched, while the layer map identifies which logical layer the address belongs to. Reclaiming the old piece’s interior pages makes its marker absent again for a future pass.

### Tradeoff and limits
The deliberately missing page introduces a small synchronous interruption. Its value is the progress signal that enables bounded residency and scheduling. It is not free. Stale queued faults and concurrent loads require coordination; the code checks residency and in-flight work, but this presentation should not claim that every possible race is eliminated. If asked whether callbacks could provide the same signal, yes: the newer hints stream baseline explores an explicit callback route. The original pager demonstrates progress detection through faults without changing the inference kernels.

### Transition
“That signal lets the workers overlap loading with useful computation.”

### Sources
pager/llama-pager.cpp, tripwire, prefetch, layer_started, serve, worker; flow.md tripwire discussion. The strip is schematic, not to scale.

## Slide 10 | Load the next streamed layer while computation runs | 55 seconds

Presenter: Vineeta

### SAY
“Without loading ahead, the critical path alternates between waiting for weights and computing with them. With prefetching, a worker can prepare the next streamed layer while the compute threads use the current one or pass through retained layers. Demand faults still take priority, because those directly block progress. The benefit depends on the balance: the disk must be able to deliver the next weights in time, and the workers need enough CPU to process faults and copies. That is why large reads, several workers, and compute-thread allocation all matter. Smruthi’s ablation and thread experiments will separate their measured effects.”

### Diagram walkthrough
The top timeline is a schematic serial schedule: load A, compute A, load B, compute B. The lower timeline has separate compute and I/O rows so that load B overlaps compute A. Do not read exact durations off the blocks; there is no measured time axis. A and B are successive streamed layers, which may have pinned layers between them. The diagram explains the opportunity for latency hiding, not a promise of perfect overlap.

The resident set and the streaming window solve different problems. Retention reduces how many bytes must be loaded across repeated tokens. Prefetching changes when some of the remaining bytes arrive. If the disk is continuously saturated and data cannot arrive fast enough, there will still be waiting. If computation is much faster than I/O, the next layer can remain on the critical path even with prefetching.

### Worker and CPU details
The tested configuration uses multiple pager workers, with demand-fault work prioritized ahead of background prefetch. Workers own separate scratch buffers. Synchronization coordinates metadata and active loads, but read and copy operations are not all serialized under one long-held lock. This allows concurrency without claiming that every stage executes simultaneously on a four-vCPU machine.

Compute threads and pager workers compete for finite CPU scheduling time. Leaving one fewer compute thread can help the pager even though there are still more total runnable threads than vCPUs. Do not describe the three-compute-thread configuration as a hard reservation of one dedicated core unless explicit affinity evidence exists; it is a thread-count choice. The measured effect belongs in Smruthi’s section, including the distinction between equal-thread and best-tested-thread comparisons.

### If asked
Does faster storage guarantee the same speedup? No; the relative time spent in reads, copies, fault handling, and model computation changes. Does an extra worker always help? No; worker count has diminishing returns and overhead. Is this a pipeline with a guaranteed period? No; the slide is conceptual and the evaluation supplies the actual timings.

### Transition
“These mechanisms only help if we preserve both the bytes and the memory bound.”

### Sources
pager/llama-pager.cpp worker scheduling; E2 ablation; E9 compute-thread comparison; read-size and worker-count sweeps. Measured charts are in the evaluation and backup slides.

## Slide 11 | Correct bytes and bounded residency guide the design | 60 seconds

Presenter: Vineeta

### SAY
“There are three constraints behind the design. First, the computation must see the original weight bytes at the expected offsets, including after eviction and refault. Second, residency must fit the budget: non-layer data and retained layers stay, while streamed pieces are reclaimed as the window advances. Third, concurrent workers must coordinate so stale or overlapping work does not break that policy. We check the mechanism with focused loading and refault tests, then check actual inference output and memory behavior in the experiments. The implementation choices are now clear: retain useful data, move the rest efficiently, and load ahead. Smruthi will show whether each choice paid off, where it helped, and where the evidence is still limited.”

### Walk through the three constraints
The first card concerns data integrity: correct file offsets, correct copies, tensor pointers into the managed region, and safe shared-page treatment. Numerical kernels can be unchanged while a paging bug still delivers wrong bytes, so correctness must be tested at the data path and at the final generated output.

The second card concerns resource control: the plan reserves runtime space, non-layer tensors, and the streaming buffer before selecting retained layers. MADV_DONTNEED reclaims full interior pages from streamed pieces outside the window. Preserved shared boundary pages and temporary read buffers are real costs; bounded residency is a measured property of the tested configurations rather than an algebraic proof that ignores these costs.

The third card concerns concurrent progress: a thread may fault while another worker is loading nearby data; queued work can become stale after the window moves. The implementation uses residency checks, shared bookkeeping, and in-flight-load coordination. Known queue duplication and eviction/in-flight race concerns remain documented. Do not imply the project has formally proved all interleavings safe. Saved inference tests are strong practical evidence within their scope.

### Validation and current project status
Focused pager tests exercise load, eviction, and refault with known byte patterns. The layer-map checker supplies an independent check of the metadata mapping. End-to-end evaluation compares generated output against deterministic references and records memory/I/O/latency measurements. Smruthi’s first results slide explains the exact tested scope instead of conflating unit checks and output comparisons.

The current source was split into .h and .cpp files after the older results. E12 tested the split against the older implementation on Linux: all 36 saved runs matched the expected output, and constrained-budget means were close within observed variation. That is useful regression evidence, not a proof of performance equivalence. The main graphs retain their original experiment snapshots; no benchmark was rerun just to build this deck.

The hints baseline has now been implemented, and preliminary trace results already show kernel advice can help. The complete repeated comparison is unfinished in the saved snapshot. Do not end this section by asserting that userfaultfd is uniquely necessary; the measured contribution is a working application-aware policy and an investigation of its mechanisms and limits.

### Handoff
Turn to Smruthi after the final sentence. Her opening slide is “Does the pager deliver?” She owns the ablation chart, avoiding duplicate explanations of the same measured result in both halves.

### Sources
tests/pager_test.c; pager/llama-pager.cpp; flow.md; results/e12_split_check/summary.txt; results/e13_evict_trace/summary.txt; decisions.md D-70 through D-73; results/e14_hints saved run records.

## Slide 12 | Does the pager deliver? | 15 seconds

Presenter: Smruthi

### Purpose
Take over from Vineeta and tell the audience exactly what the evaluation will establish. Avoid repeating the full architecture explanation.

### SAY
“Vineeta has explained how the pager works. I’ll now evaluate three things: whether it preserves the output, whether it improves performance when memory is tight, and which design choices explain the improvement. I’ll also show where the benefit becomes smaller, including our investigation of the professor’s page-layout suggestion.”

### Explain in depth
The project changes how model weights become resident in memory; it does not introduce approximate weights or a new inference algorithm. The evaluation therefore has two central obligations. First, changing memory management must preserve the bytes supplied to computation and the resulting output on the tested workloads. Second, it must improve performance under a clearly defined and enforced memory constraint.

The original performance goal was at least 2× speedup on the 8B model with a 50% weight budget. The equal-thread grid result is 2.68×. The tuned E9 comparison is 3.15×, with the baseline at four compute threads and the pager at three. These are different comparisons; do not silently exchange their denominators. The 35–40% read reduction comes from E9's whole-run disk-traffic measurements.

This is the handoff after Vineeta's motivation and design slides. Smruthi presents slides 12–22 for ten minutes; slides 23–26 are optional backups. The ablation appears once, in this evaluation section.

### Likely questions
Q: What does “speedup” mean? A: Baseline mean decode milliseconds per token divided by pager mean decode milliseconds per token. A value above one means the pager is faster. Under the same token workload, this also represents the corresponding throughput improvement.

Q: Does “3.15× faster” mean the application is always three times faster? A: No. It is the measured decode comparison for 8B at the 50% budget in E9, with each system at its best tested compute-thread count. Loading, prefill, and other operating conditions are separate.

### Transition
“First, here is what we held constant and how we defined the memory limit.”

### Sources
results.md sections 2–5; results/e9_headline/e9.sh; results/grid/grid.csv.

## Slide 13 | Three systems, tested under the same memory cap | 45 seconds

Presenter: Smruthi

### Purpose
Make the evaluation understandable and fair before introducing performance numbers. In particular, define the difference between the weight budget and the whole-process memory cap.

### SAY
“We used the 3B and 8B Llama models, both in Q4_K_M format, on a four-vCPU Linux virtual machine. We compared ordinary llama.cpp, anonymous weights with swap, and our pager. A 50% budget means half the model-file size is available for weights; we add separately measured runtime headroom to obtain the cgroup limit. We cleared the guest file cache before runs, compared generated output byte for byte, and recorded decode time, disk reads, and peak process memory. The figures show repeated runs, and we compare absolute times only within the same experiment.”

### Explain in depth
The models are Llama 3.2 3B Instruct and Llama 3.1 8B Instruct, using the Q4_K_M quantization format. They have different parameter counts and model-file sizes, but belong to the same broad model family. This is evidence across two sizes, not across every model architecture. Computation ran on the CPU: the command uses -ngl 0. The tested llama.cpp revision was tag b11744.

The unmodified comparison uses llama.cpp's normal file-mapped loading path with the pager disabled. The swap comparison uses --load-mode none to load weights into ordinary anonymous memory and allows the kernel to swap. The pager uses an anonymous userfaultfd region and supplies model bytes itself. The baseline and pager have swap disabled. The swap system must have swap enabled; never summarize all three systems as “swap off.”

The basic experimental command uses a context size of 512, greedy decoding through --temp 0, --no-repack, and normally 64 requested output tokens with the short prompt “Hello.” --no-repack matters because repacking would create another representation of the weights and undermine the memory-management experiment. Longer-prompt correctness runs are separate and use 128 requested tokens. The decode timing usually covers 63 evaluation steps after the first token; use the saved eval time rather than dividing wall-clock runtime by 64.

The cgroup cap equals weight budget plus measured non-weight headroom. For the main grid, 3B has a 962 MiB weight budget at 50%, plus 166 MiB of runtime headroom, giving a 1128 MiB cap. For 8B, the corresponding values are 2346 + 179 = 2525 MiB. The old notes often say MB, but these memory settings use binary megabytes. “50%” is not half of the VM's total RAM, nor half of total process memory. The budget is based on the GGUF file size; the file includes small amounts of metadata as well as weights.

The total RAM available to the VM was approximately 7.8 GB as described in the project notes, but each process ran under its assigned cgroup cap. Cache clearing helps ensure one configuration does not simply inherit warm guest file pages from a previous run. It does not guarantee that the host's backing storage cache is cold. That distinction motivates the storage-bandwidth experiment later.

### Measurement details
Decode time is taken from llama.cpp's non-prompt eval time. Disk traffic comes from the change in system-wide pgpgin around the whole run. It includes loading and prefill and is not a per-process physical-device trace. Peak process RSS comes from /usr/bin/time -v. It is not the same as cgroup memory. Correctness uses byte-for-byte comparison with saved no-limit reference output.

Most grid cells have three repetitions; baseline and pager at 100% and no limit have six. E9 has five per configuration for 8B and three for 3B. Other experiment-specific counts are retained in these notes. Error bars are one sample standard deviation, not a confidence interval or a formal significance test.

### Likely questions
Q: Why a VM? A: That was the available VCL environment. It limits conclusions about physical SSDs and hardware counters. We state that limitation and separately vary the read-bandwidth cap.

Q: Why not report only tokens per second? A: Milliseconds per token makes stalls and speedup calculations easy to interpret. Lower is better. Throughput is the reciprocal after unit conversion.

### Transition
“Before discussing speed, we checked that the pager still produces the expected output.”

### Sources
scripts/run_grid.sh; scripts/collect.py; HANDOFF.md section 5; results/e9_headline/e9.sh; results/e3_correctness/e3.sh; results/e10_prompts/e10.sh.

## Slide 14 | All tested outputs matched the reference | 45 seconds

Presenter: Smruthi

### Purpose
Show that performance is not being purchased by changing answers or silently exceeding the intended process-memory envelope. Be precise about the scope of the correctness and memory evidence.

### SAY
“Every output in the 108-run grid matched its reference, including all 42 pager runs. We also tested longer prompts and additional prompt types: eight pager runs in E3 and twelve in E10, all matching. Those extra tests matter because batched prompt processing exercises the layer sequence differently from a short prompt. On the right, the highest measured pager RSS stayed below the configured cap at each budget. This is process RSS, not a recorded cgroup peak, and the correctness claim applies to the workloads we tested.”

### Read the figure
Start with the table on the left. The 108 includes all three systems, not 108 pager runs. There are 42 pager runs within that total; the simplified table does not repeat the subset as a separate row. The longer-prompt and new-prompt rows come from E3 and E10. E3's eight runs cover two models, two prompts, and two budgets. E10's twelve cover two models, three prompts, and two budgets. The additional budgets are 25% and 50%, not a complete correctness sweep across every budget and prompt combination.

Move to the right-hand plot. The horizontal axis is weight budget. The vertical axis is the maximum observed process RSS across repetitions, divided by that setting's total cgroup cap. Blue is 3B and purple is 8B. The dashed line at 100% marks the cap used as the denominator. These bars show maxima, not means, and therefore have no standard-deviation error bars.

The approximately 99.7% value for 3B at 100% shows that recorded RSS was close to the cap. It is not evidence of a large safety margin. The fact that runs completed under an enforced cap is useful evidence, but RSS excludes some memory charged to a cgroup. We did not save a cgroup peak counter in this dataset, so do not describe these bars as “peak total cgroup usage.”

### Explain in depth
Returning the wrong weight bytes, dropping a shared page too early, or incorrectly handling an eviction could produce output differences even if the process does not crash. Greedy decoding is useful here because it reduces sampling variation: the reference and pager should produce the same saved output under the controlled settings. Matching text is a practical regression check, not a proof that every possible tensor read is correct or that every numerical intermediate is identical.

E10 includes a code prompt, a list prompt, and a 244-token passage. The long passage was processed in batches of 32 tokens, giving eight prompt batches. Longer prompt processing forces repeated traversals of layers before ordinary token-by-token decode. That is especially relevant to a layer-aware eviction and prefetch scheme. E3/E10 requested 128 generated tokens, longer than the grid's 64-token workload.

The chart generator independently compared the 108 saved grid output files against their saved references. For E3 and E10, this figure uses the saved successful completion records and log entries. It does not claim that fresh model executions were performed while preparing the slides.

### Likely questions
Q: Could greedy output still match despite a hidden defect? A: Yes. Output equality is strong evidence for these tests, but it does not replace exhaustive fault-injection or race testing. Known robustness work remains.

Q: Why is RSS lower than the cap? A: The cap is an upper bound, while actual residency depends on pinned layers, buffer contents, runtime allocations, and measurement timing. The pager does not need to fill every byte of the allowance.

Q: Are the tests comprehensive? A: No. The evidence covers two model sizes and six prompts across the grid, E3, and E10. It does not cover all architectures, long contexts, concurrent requests, or every budget/prompt combination.

### Transition
“With those checks in place, the main question is how decode time changes as available memory increases.”

### Sources
results/grid/grid.csv and saved .out files; results/e3_correctness/*_p*.done; results/e10_prompts/e10.log; results/presentation/summary_statistics.csv, chart 08.

### Measurement details retained off-slide
Correctness checks across prompts and budgets • memory evidence from the grid

Sources: grid CSV + output files; E3 completion records; E10 log. The 108 grid runs include 42 pager runs.
RSS bars are the maximum across repetitions, not cgroup memory. All grid runs exited successfully; cgroup peak was not recorded.

Source files: results/grid/grid.csv; results/grid/**/*.out; results/e3_correctness/*_p*.done; results/e10_prompts/e10.log

## Slide 15 | At a 50% weight budget, 8B runs 2.68× faster | 80 seconds

Presenter: Smruthi

### Purpose
Present the central result and the original success criterion. Explain the axes carefully enough that the audience understands the pattern rather than only remembering a speedup number.

### SAY
“This is the main memory-budget sweep. The horizontal axis is the fraction of the model available for weights. The vertical axis is decode milliseconds per token, so lower is better, and it uses a logarithmic scale. Orange is ordinary llama.cpp, green is swap, and blue is the pager. At the 8B model's 50% budget, the baseline takes about 4,630 milliseconds per token and the pager about 1,729, giving 2.68 times the throughput. Both use four compute threads. Notice the pattern below 100%: giving the pager more memory helps it retain more layers and read less. The baseline improves much less over the same range. Once the whole model fits, all systems improve sharply, and the pager's advantage disappears. So our claim is specifically about memory-constrained inference.”

### Read the figure
There are two model panels with the same vertical scale. Start with the right panel because the 8B/50% setting was the proposal's success test. Locate 50% on the horizontal axis, point to the orange and blue markers, and then point to the 2.68× annotation. Explain that log-axis tick marks move by factors of ten: 100, 1,000, and 10,000 ms. Equal vertical distances represent multiplicative differences, not equal millisecond differences.

The grid's 8B 50% means are approximately 4630 ms/token for baseline, 14980 for swap, and 1729 for pager. The speedup uses baseline divided by pager: 4630/1729 ≈ 2.68. The corresponding 3B value is about 2320/935 ≈ 2.48. Both are equal-compute-thread comparisons at four threads, on the grid's VM session.

At 25%, 50%, and 75%, the pager consistently beats the baseline in the saved grid. The exact advantage varies: about 1.91×, 2.68×, and 2.97× for 8B. Do not claim every constrained result is above 2×: the 8B 25% equal-thread grid result is below it. The success target was specifically 8B at 50%.

At 100%, the budget can cover all model weights. The pager's full-budget path pins every layer instead of retaining an unnecessary streaming buffer. “No limit” means no cgroup memory cap, not an extra percentage beyond 100. The plot has no unlimited-swap data point; the missing green extension is intentional.

### Explain in depth
Dense inference repeatedly traverses the model's layers. When the useful weight working set exceeds the available memory, ordinary file-backed paging can repeatedly evict and reload weights. The baseline's relatively flat constrained-memory curve is consistent with substantial rereading. The pager deliberately retains a selected subset of layers and cycles the others through a bounded buffer. Increasing its budget therefore directly reduces the amount that must be streamed.

Do not describe Linux's real reclaim algorithm as a mathematically exact single LRU queue. The evaluation supports the observed rereading behavior; it does not prove every kernel eviction decision or establish that a particular layer is always evicted immediately before reuse. The project's policy uses knowledge of the model access pattern; later disk measurements support the proposed explanation.

The swap baseline performs poorly here. Anonymous weights can incur swap-out and swap-in traffic, while clean file-backed weights can be discarded and reread from the model file. This is a plausible explanation consistent with the setup, but the chart itself only measures elapsed decode time. The original swap configuration was not fully documented, which limits reproducibility of that baseline.

### Replication and uncertainty
The grid has three repetitions in each constrained-memory cell. E4 separately repeated the 8B/50% comparison five times and reported about 2.56×, with every paired round above 2×. That supports the central finding, but it is a separate session. Do not average E4's absolute times with the grid or substitute E9's later tuned times into this plot.

The 100% and no-limit error bars are relatively large. That is not a reason to remove inconvenient points; it motivates the dedicated variability slide later. One sample SD describes run-to-run spread, not a 95% interval and not proof that overlapping bars imply equivalence.

### Transition
“The timing improvement is clear. Next, we can ask whether the pager actually reduces the work performed by storage.”

### Sources
results/grid/grid.csv; scripts/run_grid.sh; results/e4_8b_5runs/; results.md section 4; results/presentation/summary_statistics.csv, chart 01.

### Measurement details retained off-slide
Both models • 4 compute threads • same memory limit for all systems

Source: grid, 108 runs; mean ± 1 sample SD; n=3, or 6 at 100% / no limit for baseline and pager.
64 requested tokens; cold guest cache; swap enabled only for the swap system; no unlimited swap measurement.

Source files: results/grid/grid.csv; scripts/run_grid.sh

## Slide 16 | At a 50% budget, the pager reads 35–40% less | 55 seconds

Presenter: Smruthi

### Purpose
Provide a measured explanation for part of the performance gain. Make the distinction between fewer bytes and faster handling of those bytes explicit.

### SAY
“In the later E9 session, we measured disk traffic for the tuned configurations at the 50% budget. For 3B, reads fell from about 123.7 to 74.8 GiB per run, a 40% reduction. For 8B, they fell from about 202.6 to 132.0 GiB, a 35% reduction. This is what pinning is intended to accomplish: resident layers do not need to be repeatedly reloaded. But reading 35% less does not, by itself, explain a threefold speedup. We also need to examine how the reads are issued and whether loading overlaps computation.”

### Read the figure
Each panel has two bars: ordinary llama.cpp and the pager. Lower is better because the vertical axis is total disk reads over the run. These are E9 results, not the grid measurements from the previous slide. E9 uses baseline at four compute threads and pager at three for this figure. The 3B panel averages three runs and the 8B panel averages five; error bars are one sample SD.

The bars count the entire run around 64 requested output tokens. They include initial loading and prompt processing. Do not label them “disk reads per decoded token” or divide them by 64 and present the result as an isolated steady-state measurement. A precise per-token trace would require instrumentation that separates phases.

The units are GiB: the source scripts divide a KiB counter by 1024 to obtain values labeled read_MB, which are actually MiB; the chart divides once more to obtain GiB. Some historical narrative tables called those numbers GB. The presentation labels the units consistently.

### Calculations
Read reduction = 1 − pager reads / baseline reads. For 8B, 1 − 132.0/202.6 ≈ 0.348, or 35%. For 3B, 1 − 74.8/123.7 ≈ 0.395, or 40%. A percentage reduction in bytes is not numerically the same as a throughput multiplier.

If time were entirely proportional to bytes at the same effective bandwidth, a 35% read reduction would imply a speedup of approximately 1/0.65 = 1.54×, not 3×. The comparison is only a simple explanatory model: real time also depends on I/O request sizes, service overhead, copies, CPU scheduling, and overlap with computation. The ablation and bandwidth-cap experiments test pieces of that explanation.

### Explain in depth
Not every byte of the 50% weight budget becomes pinned transformer-layer storage. The planner first accounts for always-resident non-layer tensors and the streaming buffer. Whole layers are selected subject to that plan. This is why “half the weights fit” does not imply exactly half the bytes are avoided. The two models also have different layer and embedding layouts.

The read measurement is the system-wide pgpgin change around the run. It can include other activity on the VM and should not be advertised as a device-level or per-process ground truth. Keeping the comparison in a controlled session and repeating it reduces some ambiguity, but does not change what the counter measures.

### Likely questions
Q: Why are reads far larger than the model file? A: The same streamed weights are needed repeatedly across token generation. Whole-run traffic accumulates many traversals.

Q: Does “pinned” mean mlock? A: In the pager policy it means layers the pager chooses not to evict. Do not imply the use of an mlock mechanism unless discussing a specific implementation that actually does so.

Q: Does reducing bytes explain all the gain? A: No. It explains one component; the next two experiments explore request handling and overlap.

### Transition
“To separate the design contributions, we enabled the features step by step in one session.”

### Sources
results/e9_headline/runs/*.done; results/e9_headline/e9.sh; pager/llama-pager.cpp plan_budget; results/presentation/summary_statistics.csv, chart 02.

### Measurement details retained off-slide
E9 • 50% weight budget • baseline: 4 compute threads; pager: 3

Source: E9 final session only; mean ± 1 SD; n=3 for 3B, n=5 for 8B.
Whole-run reads, including load and prefill; 64 requested tokens. read_MB logs store MiB; plotted as GiB.

Source files: results/e9_headline/runs/*.done; results/e9_headline/e9.sh

## Slide 17 | Large reads and prefetching speed up 3B at 50% | 75 seconds

Presenter: Smruthi

### Purpose
Show that the performance gain comes from specific design choices, not simply replacing the kernel with a user-space handler. This is the main implementation-evaluation link.

### SAY
“This experiment adds the features cumulatively on 3B at the 50% budget. The orange bar is ordinary llama.cpp at about 1,832 milliseconds per token. Our basic pager is actually worse, at about 2,394. Adding direct I/O and larger eight-mebibyte reads lowers that to about 1,075. Adding three workers alone does not improve this particular experiment: the mean is about 1,112. The large next improvement comes from loading ahead, which brings the mean to about 697, or 2.63 times faster than baseline. So the result is not ‘user-space paging is automatically faster.’ The request strategy and the ability to overlap loading with computation are central to the gain.”

### Read the figure
Read the bars from top to bottom. Each blue or green configuration includes the features above it. The basic pager uses buffered reads, a 256 KiB read chunk, one worker, and no loading ahead. The next configuration jointly enables O_DIRECT and 8 MiB reads. The following one has three workers, still without prefetching. The final configuration adds tripwire-driven loading ahead.

The x-axis is mean decode ms/token. Shorter bars are better. The multiplier beside every bar is relative to the same experiment's unmodified baseline, not relative to the preceding row. Therefore 2.63× means 1832/697; it does not mean the last feature alone makes the previous version 2.63× faster. The incremental prefetch change is about 1112/697 ≈ 1.60× in this experiment.

### Explain the mechanisms
Direct I/O makes the model read path bypass the guest file page cache where supported by the tested file setup. The pager installs the loaded data into its anonymous region using UFFDIO_COPY. This avoids maintaining the same weight data through the normal buffered file-cache path as well as the pager's region. It does not mean there are zero copies: UFFDIO_COPY still copies data, and the pager has per-worker buffers.

Larger read requests amortize per-request work over more bytes. These are read-chunk sizes, not hardware memory-page sizes. An 8 MiB read is made up of many ordinary 4 KiB pages; choosing a large read does not itself create a huge page. Avoid mixing this experiment with the later 2 MiB huge-page experiment.

Extra worker threads provide potential concurrency, but without queued work ahead of demand, multiple workers may wait while compute is blocked on the same missing region. That is why the result should not be narrated as “every additional feature improved performance.” The E2 worker-only step has a slightly higher mean. The earlier worker sweep shows a modest trend, but it is a different configuration and session.

Loading ahead creates work before compute demands it. The pager deliberately leaves a tripwire page missing at the start of a streamed piece. When compute reaches that page, the fault signals that execution has reached the layer. The pager updates its streaming window, drops completed streamed layers, and queues upcoming data. Workers can then load the next streamed layer while compute uses the current one. This is a mechanism description; E2 does not include a timeline proving the exact amount of overlap or that all stalls vanish.

### What this ablation does not isolate
O_DIRECT and read size change together, so E2 cannot assign independent percentages to each. The basic configuration is a reconstruction using the later code with features disabled, not necessarily the exact source of the first prototype. The test is on 3B at one constrained budget, with three repetitions. The saved snapshots and configuration switches define what was measured.

### Likely questions
Q: Why not just issue large reads from the kernel path? A: The original E2/grid comparison did not include a layer-aware hints baseline. It has since been implemented in E14, but the full comparison is not complete in the saved results. E13 already shows that whole-mapping hints can reduce rereads. These historical results do not prove userfaultfd is necessary or uniquely capable of the gain.

Q: Are the extra worker threads useless? A: No. Their value depends on queued work and overlap. The measured worker-only increment is small here; the complete prefetched configuration is faster.

### Transition
“Since the pager adds CPU work as well as I/O work, we next checked how many compute threads each system should use.”

### Sources
results/e2_versions/*.done; results/e2_versions/e2.sh; pager/llama-pager.cpp queue_layer, layer_started, handle_fault; results/presentation/summary_statistics.csv, chart 03.

### Measurement details retained off-slide
E2 • 3B • 50% weight budget • features enabled cumulatively

Source: E2, one session; mean ± 1 SD; n=3 per configuration. Speedup = baseline mean / configuration mean.
Direct I/O and read size change together. The basic configuration is a feature-disabled reconstruction.

Source files: results/e2_versions/*.done; results/e2_versions/e2.sh

## Slide 18 | Thread tuning lifts the 8B speedup to 3.15× | 60 seconds

Presenter: Smruthi

### Purpose
Explain the distinction between the controlled equal-thread result and the best-tested configuration result. Prevent the audience from mistaking thread tuning for an unreported change in available hardware.

### SAY
“The VM has four virtual CPUs, but the pager also needs worker threads to read and install data. We therefore tested both systems at three and four compute threads in one session. The baseline prefers four. The pager prefers three: on 8B its mean improves from about 1,433 to 1,219 milliseconds per token. With both at four compute threads, the speedup is 2.68 times. Comparing each system's best tested configuration gives 3,841 divided by 1,219, or 3.15 times. Both use the same VM resources. We interpret the improvement as reducing competition between inference and paging work; three threads are the best of the two settings tested here, not a universal optimum.”

### Read the figure
Each model panel has two groups: three compute threads and four compute threads. Within each group, orange is baseline and blue is pager. Look horizontally across the orange bars: four compute threads reduce baseline time. Then look across blue: three compute threads reduce pager time. This opposite direction is the key observation.

The 8B means are baseline t3 ≈ 4766, baseline t4 ≈ 3841, pager t3 ≈ 1219, and pager t4 ≈ 1433 ms/token. The 3B means are approximately 2101, 1756, 539, and 639 in the same order. E9 has five repetitions per 8B setting and three per 3B setting, with shuffled configuration order within rounds.

### Calculations and fairness
For 8B, the equal-thread t4 result is 3841/1433 ≈ 2.68×. The best-tested result is 3841/1219 ≈ 3.15×. The reduction in pager time from t4 to t3 is 1 − 1219/1433 ≈ 15%. Its throughput increase is 1433/1219 − 1 ≈ 18%; do not confuse these two percentages. For 3B, the tuned result is 1756/539 ≈ 3.26×.

The baseline is not deliberately handicapped at three threads to inflate the headline. The 3.15× comparison uses baseline's faster tested setting, four threads. Conversely, the equal-thread experiment is useful for isolating the paging configuration while holding compute-thread count fixed. Reporting both answers two different questions: performance under a common setting, and performance after modest tuning.

Three compute threads do not mean exactly one physical core is permanently reserved for pager workers. There was no claim of dedicated CPU affinity in this experiment. On a four-vCPU VM, reducing the runnable compute population can leave scheduling capacity for read/copy work and reduce synchronization interference. Profiling elsewhere in the project found substantial OpenMP waiting in slow runs, supporting this interpretation, but this chart alone is not a scheduler trace.

### Likely questions
Q: Why does paging need CPU time? A: Workers handle faults, issue reads, copy/install data through UFFDIO_COPY, update metadata, and evict old regions. Even fast storage does not make those operations free.

Q: Did we test one or two compute threads? A: Not in E9. Say “best tested among three and four,” not “globally optimal.”

Q: Is this reproducible outside one setting? A: E11 checked 8B at 25% and 75% and also found the three-thread pager faster. The tuned speedups there were 2.21× and 4.10×, respectively. Those absolute timings belong to E11 and are not plotted in E9's figure.

### Transition
“The VM's storage was unusually fast, so we also tested how much the result depends on available read bandwidth.”

### Sources
results/e9_headline/runs/*.done; results/e9_headline/e9.sh; results/e11_threads/; results/e8_overhead/perf_3b_*.top.txt; results/presentation/summary_statistics.csv, chart 04. Partial E9 data under vm178_partial are excluded.

### Measurement details retained off-slide
E9 • 50% weight budget • same session • pager has 3 I/O workers

Source: E9 final session; mean ± 1 SD; 3B n=3, 8B n=5 per setting; 4-vCPU VM.
Best tested = unmodified at 4 compute threads / pager at 3; only 3 and 4 were tested here.

Source files: results/e9_headline/runs/*.done; results/e9_headline/e9.sh

## Slide 19 | At 500 MB/s, the speedup falls to 1.4–1.6× | 65 seconds

Presenter: Smruthi

### Purpose
Address the strongest environmental limitation directly: a fast virtual disk may hide transfer costs. Show how the benefit changes under controlled read-bandwidth limits without claiming that a cap perfectly emulates a physical SSD.

### SAY
“Our VCL storage was unusually fast, so we capped read bandwidth while keeping the 50% memory budget. The blue line is decode speedup; the purple line is baseline bytes divided by pager bytes. On 3B, speedup goes from about 2.29 times uncapped to 1.63 at 500 megabytes per second. On 8B, it goes from 2.60 to 1.42. At the lowest cap, speedup is close to the read ratio. That is consistent with transfer time becoming the dominant cost: when both systems are limited by the same bandwidth, reading fewer bytes explains most of the remaining advantage. The pager still wins, but we cannot claim the roughly threefold fast-VM result for every storage device.”

### Read the figure
The panels are separate experiments: E5 on 3B and E6 on 8B. The horizontal axis has three configured conditions, not equally spaced numerical bandwidth measurements. The middle cap is 2000 MB/s for 3B and 1000 MB/s for 8B. The rightmost cap is 500 MB/s for both. Uncapped does not mean infinite physical bandwidth; it means no imposed cap.

The vertical axis is a ratio. One means no improvement. The blue line uses baseline mean decode time divided by pager mean decode time. Faint dots show the paired-round time ratios, while the labeled line is the ratio of means. Those need not be numerically identical summaries. The purple line is baseline whole-run reads divided by pager whole-run reads. These are not error bars, and the figure does not manufacture uncertainty for a ratio from unrelated SD values.

For 3B the blue ratios are about 2.29, 2.27, and 1.63. For 8B they are about 2.60, 1.62, and 1.42. The E5 2000 MB/s cap changes little because the recorded average throughput was already below that cap. The lower caps are more restrictive. Each system/cap configuration has three repetitions.

### Mechanism and interpretation
A simple transfer-dominated model is T ≈ R/B, where R is bytes read and B is effective storage bandwidth. If both systems operate near the same B, then T_baseline/T_pager ≈ R_baseline/R_pager. The observed convergence is consistent with this model. It is not an exact identity because one metric covers the decode phase and the other covers the whole run, and some computation and management costs remain.

When reads are less constrained, request overhead, page handling, copying, CPU scheduling, and overlap become relatively more important. Thus the fast-storage speedup can exceed the simple read ratio. The ablation supports the role of the implementation choices, but none of these plots measures a complete causal decomposition of all milliseconds.

The 8B pager's whole-run reads rise under the lower cap, from roughly 128 GiB uncapped in E6 to roughly 141 GiB at 500 MB/s. The project notes suggest that timing-dependent prefetch or eviction behavior could contribute, but that cause was not established. Do not say the experiment proves premature eviction. Known duplicate-read behavior is another reason to avoid treating installed bytes and storage reads as identical quantities.

### Limitations to say if asked
The experiment limits read bandwidth through the cgroup I/O controller on the VM's backing device. It does not reproduce a specific SSD's latency distribution, queue behavior, internal caching, write interference, or failure behavior. Guest cache clearing does not necessarily clear host caches. The correct phrase is “storage-bandwidth sensitivity,” not “we tested a real 500 MB/s SSD.”

Q: Would a slower real disk make the pager more advantageous? A: Not automatically. In these capped experiments the multiplier becomes smaller, because the advantage approaches the ratio of bytes transferred. The absolute amount of time saved can still matter, but the percentage or multiplier need not increase.

### Transition
“We also investigated the professor's suggestion about how the weights are laid out in memory.”

### Sources
results/e5_slow_disk/*.done and e5.sh; results/e6_8b_slow_disk/*.done and e6.sh; results/README.md slower-disk section; results/presentation/summary_statistics.csv, chart 05.

### Measurement details retained off-slide
50% weight budget • throughput speedup compared with the ratio of bytes read

Sources: E5 (3B) and E6 (8B); n=3 per system/cap. Lines = ratios of means; faint dots = paired-round speedups.
Bandwidth caps do not reproduce all physical SSD behavior. Read ratio uses whole-run traffic; speedup uses decode time.

Source files: results/e5_slow_disk/*.done; results/e6_8b_slow_disk/*.done

## Slide 20 | Huge pages did not improve inference on this VM | 70 seconds

Presenter: Smruthi

### Purpose
Explicitly close the loop on the professor's feedback. Present the negative application result as evidence about this environment, rather than treating a successful implementation as proof of a performance benefit.

### SAY
“The professor asked whether the weights could be placed in memory pages in a way that works better with the CPU's hardware prefetcher. We explored huge pages as one way to change the layout and translation behavior. On the left, a single-thread memory sweep improves from 7.43 to 8.24 gigabytes per second, about 11%. But the actual inference result on the right is different. For 3B, the pager and huge-page version are almost the same, about 546 and 549 milliseconds per token. For 8B, the huge-page version is slower on average, about 1,331 versus 1,264. So the optimization worked technically, but we found no consistent end-to-end inference gain on this VM.”

### Read the figure
The left panel is a synthetic sequential read sweep over 2 GiB with one thread. Higher bandwidth is better. Each bar is the median across five rounds, where each round contributes its logged within-round median. The dots show individual round values. These are not mean ± SD bars. The plotted huge-page mode uses the microbenchmark's transparent-huge-page setup.

The right panel is real llama.cpp inference from P6c at the 50% budget with three compute threads. Lower time is better. Blue is the normal pager; purple is the pager with huge-page promotion enabled. Each mean uses five repetitions, and error bars show one sample SD. These are two distinct experiments with different dependent variables, not a single shared-axis comparison.

The left improvement is (8.24/7.43 − 1) × 100 ≈ 10.9%. For 3B inference, 549/546 − 1 is around 0.5%, small compared with the observed variation. For 8B, 1331/1264 − 1 is about 5.3% higher mean latency. Say “no consistent gain”; do not announce a proven universal 5% penalty or a formal significance result.

### Explain the design
Ordinary pages here are 4 KiB; huge pages are 2 MiB. A huge page covers 512 ordinary-page-sized regions. It can reduce the number of address-translation entries needed to cover a region and changes physical contiguity within the guest mapping. That makes it a reasonable experiment for a page-layout question. It does not isolate hardware prefetching from TLB behavior, memory bandwidth, or other effects.

The pager's normal UFFDIO_COPY path installs ordinary pages. The optional implementation identifies eligible aligned regions that will not be deliberately evicted, waits for the block to be populated, and requests MADV_COLLAPSE. The streamed regions are not the target because the policy repeatedly drops and reloads them. Huge-page promotion is therefore applied to suitable resident regions, not to every byte of the model on every token.

A complete layer is not necessarily one physically contiguous block; GGUF tensors are only modestly aligned and a layer can span several pieces. The design must handle boundaries and avoid treating a partially populated region as ready for collapse. The logs confirm substantial promotion, so “no gain” was not simply a toggle that never did anything. P6c promoted roughly 371–374 eligible blocks on 3B and 835 on 8B, with different numbers of candidates.

### Why the microbenchmark and application can differ
The sweep mostly reads memory; quantized inference also performs arithmetic and synchronization. The pager's critical path under a tight budget includes streaming and installation of layers that are not promoted. The full microbenchmark also included four-thread runs and several layouts; their behavior suggested that bandwidth and layout effects depended on concurrency. We did not have the necessary VM hardware counters to conclusively attribute the application result to TLB misses or hardware-prefetch behavior.

Do not state that all CPU prefetchers stop at exactly 4 KiB boundaries or that huge pages necessarily improve prefetching on this CPU. Those are hardware-specific claims not established by this experiment. The safe interpretation is that a layout-related improvement in an isolated read test did not translate into an observed inference gain here.

### Likely questions
Q: Does this answer the professor's question completely? A: It evaluates one concrete approach. Bare metal, explicitly reserved huge pages, and model-file layouts aligned to larger page boundaries remain untested.

Q: Is a negative result worth including? A: Yes. It shows that we tested a plausible optimization end to end rather than assuming a microbenchmark improvement would carry over.

### Transition
“The other important boundary case is when memory is no longer tight and the entire model fits.”

### Sources
PROJECT_NOTES.md, professor feedback; results/p6_page_layout/bench.log; tests/page_layout_bench.c; results/p6_page_layout/p6c/*.done; pager/llama-pager.cpp collapser; results/presentation/summary_statistics.csv, chart 06.

### Measurement details retained off-slide
Professor’s page-layout question • P6 microbenchmark and P6c application measurements

Left: P6, 2 GiB sweep; median of 5 round medians; dots show each round. Right: P6c, mean ± 1 SD, n=5.
P6c uses 3 compute threads; huge-page promotion covers eligible resident regions, not the streamed layers.

Source files: results/p6_page_layout/bench.log; results/p6_page_layout/p6c/*.done; tests/page_layout_bench.c

## Slide 21 | When weights fit, overhead is hard to isolate | 35 seconds

Presenter: Smruthi

### Purpose
Show the workload boundary and avoid presenting a noisy best-run comparison as a precise overhead estimate.

### SAY
“When the model fits in memory, there is little repeated disk traffic for the pager to eliminate. These are all five no-limit runs for each system; the black lines show medians. The spread is substantial, especially for 8B. Earlier notes quoted about 11% overhead on 3B by comparing the best runs, but this distribution does not support treating that as a stable overhead percentage. Our strongest result is therefore the constrained-memory case, not a claim that the pager is preferable when everything already fits.”

### Read the figure
Dots are individual runs. Their small horizontal offsets separate observations visually and do not encode time or another variable. Black horizontal bars and adjacent numbers are medians, not means or confidence intervals. Both panels share a vertical scale that includes every observation, including the slowest pager run. Do not drop outliers merely to make the pager appear more stable.

The three systems are the normal file-mapped baseline, anonymous loading through --load-mode none, and the userfaultfd pager without a weight budget. The anonymous system here is a no-limit control, not the memory-constrained swap baseline from the grid. Its purpose is to help distinguish the effect of an anonymous backing representation from the additional pager mechanism.

Medians for 3B are approximately 112, 125, and 140 ms/token. For 8B they are approximately 304, 348, and 336. The 8B pager's slowest saved run is about 936 ms/token, while its fastest is about 244. Displaying the full distribution matters because a single chosen best run would hide that spread.

### Explain in depth
The intended benefit is avoiding repeated reads when the working set exceeds the allowed memory. Once weights stay resident, that source of benefit largely disappears. Remaining differences may reflect how pages were populated, memory layout, synchronization, and VM scheduling. The dedicated E8 profiles found substantial OpenMP waiting in some slow runs, consistent with scheduling and synchronization sensitivity, but the profiles do not justify attributing every slow point to a single cause.

The original approximately 11% number came from best 3B pager time 122 versus best baseline time 110: 122/110 − 1 ≈ 11%. That is a descriptive comparison between selected minima. It is not a stable population-level overhead estimate, and a different summary can give a different apparent gap. We avoid both “always 11% slower” and “zero overhead” claims.

### Likely questions
Q: Should the pager always be enabled? A: The evaluation motivates it when memory is constrained. With enough memory, ordinary loading is a reasonable default; the pager is opt-in in the project.

Q: How could we measure overhead better? A: Repeat on a more controlled environment, account for CPU scheduling and thread settings, distinguish warm steady-state decode from startup, and predefine the statistical summary. That is future methodology, not something this plot already establishes.

### Transition
“I’ll close with the findings we can defend and the comparisons that remain open.”

### Sources
results/e8_overhead/*.done; results/e8_overhead/e8.sh and perf summaries; results/presentation/summary_statistics.csv, chart 07.

### Measurement details retained off-slide
E8 • no memory limit • 4 compute threads • every measured run is shown

Source: E8; n=5 per system/model; dots = individual runs; black bars and numbers = medians.
Anonymous load uses --load-mode none. No runs discarded; best-run comparisons are not overhead estimates.

Source files: results/e8_overhead/*.done; results/e8_overhead/e8.sh

## Slide 22 | Layer-aware paging helps when memory is tight | 55 seconds

Presenter: Smruthi

### Purpose
Finish with a small number of evidence-backed claims. Acknowledge the unfinished hints comparison and VM limitation before the audience has to ask about them.

### SAY
“The main conclusion is that layer-aware paging improved decode performance under the memory limits we tested while preserving the recorded output. On the target 8B, 50% setting, we measured 2.68 times speedup at equal compute-thread counts, and 3.15 with each system at its best tested count. The pager reads less, and the ablation shows that read strategy and loading ahead are important. But the benefit depends on storage bandwidth and CPU allocation, and huge pages did not improve inference on our VM. The hints baseline has now been implemented, but its full comparison is not finished in the saved results. Completing that comparison and validating on physical hardware are the next steps I would prioritize.”

### Defensible takeaways
1. The original performance target is met by the equal-thread 8B/50% experiment. The tuned result is an additional result, with its changed compute-thread settings made explicit.
2. Every saved output in the tested grid matches its reference, and the additional E3/E10 checks also match according to their saved records. This is workload-specific correctness evidence.
3. Reduced disk traffic is directly observed. The cumulative ablation demonstrates that the final feature combination outperforms the basic pager, while not fully isolating every component's contribution.
4. The lower-bandwidth result is still positive but smaller. The full-memory case offers little opportunity for the intended benefit, and is noisy in this environment.
5. The professor's page-layout suggestion was investigated through a microbenchmark and a real application experiment; the end-to-end result was not an improvement on this VM.

### Limitations, in order of importance
The hints comparison matters because it asks whether a simpler approach using the normal kernel mapping plus layer-aware advice can approach the same gains. The baseline was absent from the original grid and E9, but the current implementation includes it. E14's saved full-run records remain incomplete; smoke checks are not the full repeated comparison. E13 traces show that sequential/random mapping hints can retain a fixed subset and substantially reduce rereads. We can establish improvement over the historical measured baselines, but cannot claim that userfaultfd is essential or that kernel hints cannot help.

The environment was a VCL VM with unusually fast virtual storage. Bandwidth throttling explores one dimension but is not equivalent to running on physical NVMe or another actual SSD. CPU scheduling and unavailable hardware counters limit mechanistic conclusions.

The workload scope is two models from one broad family, Q4_K_M, CPU execution, a short context for the main grid, and greedy output checks. The results do not establish GPU behavior, mixture-of-experts behavior, long-context scaling, multi-user serving, or all possible prompts. Repetition counts vary by experiment, so do not claim five runs for every grid cell.

The charts describe historical measured code snapshots. E12 subsequently compared the split .cpp/.h source with the older header-only implementation on Linux: all 36 saved runs matched output, and the constrained-budget means were close within the observed variation. It is a separate session, so do not mix its absolute times into E9's chart or call it proof of equivalence. Generating this deck did not run inference again.

### Implementation work still open
Avoiding redundant queued reads could reduce wasted I/O. On-demand handling of 8B's separate token-embedding table could free some of the budget currently reserved for it. The project also documents an in-flight-load/eviction race and broader robustness work. These are opportunities and known limitations, not demonstrated future speedup numbers.

### Likely questions
Q: What is the single next experiment? A: Complete the repeated E14 hints comparison under the same budget and workload. The implementation is now present; the full saved experiment is not yet complete. This most directly tests the added value of userfaultfd over simpler kernel advice.

Q: What result surprised you? A: The basic pager was slower, more workers alone did not improve E2, and huge-page microbenchmark gains did not translate to inference. Those results helped identify where optimization actually mattered.

Q: What should the audience remember? A: Knowledge of the model's access pattern can improve paging under tight memory, but the mechanism must be evaluated under the actual CPU and storage constraints.

### Closing
“That completes the evaluation. We’re happy to take questions.”

### Sources
results.md; results/README.md; results/e12_split_check/summary.txt; results/e13_evict_trace/summary.txt; decisions.md D-73; results/e14_hints/e14.sh and available completion records. Older NEXT_TASKS.md status is superseded where these later records disagree.

## Slide 23 | For 3B at 50%, 8 MiB reads had the lowest mean | 0 seconds

Presenter: Smruthi

### When to use
Use if asked why the default read chunk is 8 MiB, whether larger reads always help, or whether read-chunk size means memory-page size. Allow 45–60 seconds if adding this to the extended talk.

### SAY
“Before adding prefetching, we swept direct-I/O read sizes on 3B at the 50% budget. The baseline was about 1,088 milliseconds per token. Four-mebibyte reads gave about 834, eight gave 733, and sixteen gave 747. Eight had the lowest mean in this small sweep. Sixteen did not improve the measured time and required a larger buffer. That supports our default choice, but the error bars and three repetitions do not establish a universal optimum.”

### Read and explain
The bars show a single historical experiment, A1. All configurations use four compute threads and the same 1105 MiB total cap with a 962 MiB weight budget. This total differs from later grid headroom; do not merge the absolute values with later E2 or E9 runs. The direct-I/O configurations use the pre-worker-sweep version of the pager and no loading-ahead optimization.

The x-axis is request size. Increasing a request means fetching more adjacent bytes per issued read. It does not change the operating system's page size. An 8 MiB chunk can cover many separate ordinary pages. That distinction matters because a later slide discusses 2 MiB huge pages, which are an address-translation and allocation property.

Larger requests can amortize request-handling costs, but they also require larger temporary buffers and may fetch more data than needed in some patterns. In this tested pattern, disk traffic is similar across the read-size configurations. The measured difference is mainly in time rather than a large difference in total bytes. Avoid claiming that 16 MiB is statistically worse from such a small sweep; the practical conclusion is that it showed no useful measured improvement over 8 MiB while using more buffer space.

### Calculations
Relative to A1's own baseline, 1088/733 ≈ 1.48× for the selected read size. This is an earlier configuration's speedup, not the final pager's result. The 8 MiB mean is approximately 12% lower than the 4 MiB mean: 1 − 733/834 ≈ 0.12. The bars show mean ± one sample SD across three runs.

### Likely questions
Q: Why not test still larger requests? A: The measured gain had leveled off by 8–16 MiB, and larger buffers consume memory needed by the pager. More sizes could be tested, but no result is claimed for them.

Q: Does the default remain optimal with another SSD or model? A: We do not know. It is a measured default in this environment, not a general storage rule.

### Sources
results/a1_chunk/a1.log; results/a1_chunk/err_*.txt; results/a1_chunk/summary.txt; results/presentation/summary_statistics.csv, chart 09.

### Measurement details retained off-slide
3B • 50% weight budget • direct I/O • before loading-ahead optimization

Source: a1_chunk; mean ± 1 SD; n=3 per setting; 4 compute threads; cgroup cap 1105 MiB; weight budget 962 MiB.
Historical configuration: compare within this experiment, not against absolute times from later VM sessions.

Source files: results/a1_chunk/err_*.txt; results/a1_chunk/a1.log

## Slide 24 | For 3B at 50%, extra workers give modest gains | 0 seconds

Presenter: Smruthi

### When to use
Use if asked why the pager has three workers, why adding workers did not help E2, or how worker threads differ from compute threads. Allow 45–60 seconds in an extended talk.

### SAY
“This earlier sweep varied pager workers while holding inference at four compute threads and using eight-mebibyte direct reads. The pager's mean fell from about 807 milliseconds with one worker to 715 with three, then was about 729 with four. Three had the lowest mean, but the differences among two, three, and four workers were small compared with variation. This was before loading ahead; extra workers only help when there is independent work available for them.”

### Read and explain
The orange bar is A2's baseline, approximately 1056 ms/token. The four blue bars use one through four pager workers: approximately 807, 748, 715, and 729 ms/token. Every point represents three runs with a 1105 MiB cap and a 962 MiB weight budget on the historical VM configuration. Error bars are one sample SD.

Compute threads perform model inference. Pager workers service missing memory, read model chunks, and install pages. The number of pager workers is not the number of reserved CPUs. They share CPU resources with the compute threads and other work. Three compute threads in E9 is a separate knob from three pager workers in A2.

Each worker needs a read buffer, so adding workers is not free under a memory cap. At the chosen 8 MiB read size, three buffers alone account for approximately 24 MiB, before other metadata and runtime allocations. The weight budget does not automatically describe all of these non-weight allocations; the total cap includes measured headroom.

Before prefetching, fault-driven workers may lack independent outstanding work: compute can block at one region, and multiple workers can contend or wait. Loading ahead changes the supply of work by placing upcoming reads in the queue while computation continues. Therefore A2's worker sweep and E2's cumulative worker increment need not show the same magnitude or even direction within noise. They were measured in different sessions and configurations.

### Calculations and caveats
The chosen three-worker configuration is about 1056/715 ≈ 1.48× faster than A2's own baseline. Its mean latency is around 11% lower than one worker: 1 − 715/807 ≈ 0.11. The experiment does not support saying each extra worker produces a monotonic improvement. Four workers have a slightly higher mean than three.

### Likely questions
Q: Why not use as many workers as CPU threads? A: The best balance depends on available queued work, memory-copy costs, compute demand, and buffers. The sweep selected a reasonable tested default; it was not a general proof that three workers is ideal.

Q: Is worker concurrency enough to hide all I/O? A: No. Useful overlap requires issuing work early enough, and it can still be limited by storage bandwidth or CPU availability.

### Sources
results/a2_workers/a2.log; results/a2_workers/err_*.txt; results/a2_workers/summary.txt; results/presentation/summary_statistics.csv, chart 10.

### Measurement details retained off-slide
3B • 50% weight budget • direct I/O • before loading-ahead optimization

Source: a2_workers; mean ± 1 SD; n=3 per setting; 4 compute threads; cgroup cap 1105 MiB; weight budget 962 MiB.
Historical configuration: compare within this experiment, not against absolute times from later VM sessions.

Source files: results/a2_workers/err_*.txt; results/a2_workers/a2.log

## Slide 25 | More memory means fewer rereads | 0 seconds

Presenter: Smruthi

### When to use
Use if asked how storage traffic changes with memory, whether swap reads more, or why the 50% budget does not halve the read count. Allow 45–60 seconds in an extended talk.

### SAY
“This is the disk-traffic counterpart to the main grid. Unlike the earlier E9 two-bar comparison, all three systems here use four compute threads. As the pager's budget increases, it retains more layers and its read traffic falls. At 100%, repeated streaming largely disappears and the reads are close to the initial model load. The baseline can keep rereading a large amount below that point. These are whole-run reads in GiB, not per-token device traces.”

### Read the figure
The x-axis is the same set of weight budgets as the main time graph: 25%, 50%, 75%, 100%, and no limit. The y-axis is total reads per requested 64-token run. Orange is ordinary mmap loading, green is anonymous weights with swap, and blue is the pager. The two panels have different y-axis ranges, so compare values using ticks rather than directly comparing heights across panels.

For 8B at 50%, the grid reports roughly 203 GiB for baseline and 128 GiB for pager. E9's tuned disk plot instead shows roughly 202.6 and 132.0. That is not a contradiction: these are different experiments, configurations, and sessions. Use the numbers attached to the plotted dataset rather than mixing them into a single trend.

The pager must reserve space for non-layer tensors and streamed layers before selecting pinned transformer layers. Half the model file size as a weight allowance therefore does not imply that precisely half of all weights are permanently resident. Whole-layer selection and model-specific layout also matter. The saved grid reports 10 of 32 8B layers pinned at 50%, and 8 of 28 on 3B.

At 100% and no limit the total reads do not become zero because the process must still obtain weights initially. The graph includes that initial activity. Some differences between model-file size and measured reads can also reflect which pages were touched and what the system-wide counter captured. Avoid treating whole-file size as an exact required read count for every configuration.

### Limits of the measurement
The counter is system-wide pgpgin measured around each run. Background activity can contribute. The plot shows reads, not total reads plus writes; it therefore does not provide a complete accounting of swap costs. If someone asks why swap is much slower, point to the possible additional paging work and the time graph, but do not claim this read graph alone proves a particular amount of swap-write overhead.

The grid's repetitions are three per setting, except six for baseline and pager at 100% and no limit. There is no unlimited-swap measurement, so the missing green segment is deliberate. Error bars are one sample SD. The 8B baseline at 75% has substantial read variability; it should not be hidden.

### Sources
results/grid/grid.csv; scripts/run_grid.sh; scripts/collect.py; results/presentation/summary_statistics.csv, chart 11.

### Measurement details retained off-slide
Both models • 4 compute threads • same memory limit for all systems

Source: grid, 108 runs; mean ± 1 sample SD; n=3, or 6 at 100% / no limit for baseline and pager.
64 requested tokens; cold guest cache; swap enabled only for the swap system; no unlimited swap measurement.

Source files: results/grid/grid.csv; scripts/run_grid.sh

## Slide 26 | Kernel hints can also reduce rereads | 0 seconds

Presenter: Either presenter

### SAY
“This newer trace experiment shows why the hints comparison matters. Across eighteen passes, the default path loaded about seventeen to eighteen model equivalents. Sequential mapping advice reduced that to about ten for 3B and nine for 8B by retaining a subset of layers. This is evidence that kernel advice can help. It is not yet the completed repeated comparison of every hints strategy against the pager.”

### Walk through the bars
These are page-cache additions for the model inode, expressed relative to the model weight size, not a new throughput benchmark. All displayed runs use four compute threads, the 50% weight-budget setting, the short Hello prompt, and 16 generated tokens. The saved trace summary counts 18 passes including warm-up and prompt work. 3B is 17.9 versus 10.2 weight equivalents; 8B is 17.0 versus 8.8. The drop is about 43% and 48%, respectively, using rounded values. The y-equivalent metric is loads over the whole run, not reads per generated token. Values were rounded in the source summary.

### What the trace supports
The default cases showed essentially every layer being evicted between uses. With MADV_SEQUENTIAL, 15 of 28 layers in 3B and 14 of 32 in 8B were read only once. That shows a retained subset can arise through kernel advice as well as through the custom pager. The distribution is by file position, rather than the pager's spread across compute order. An additional 3B MADV_RANDOM run had similarly low loaded bytes but was much slower, illustrating that byte volume alone does not determine latency. Do not add it to this compact figure as a speed claim.

### Limits and next experiment
These are short single-run traces per displayed configuration, collected with bpftrace at 50-ms by 2-MiB resolution. Measured tracing overhead varied from roughly 3% to 27% across the saved cases. Their absolute latencies should not be spliced into E9's chart. Page-cache additions are also not interchangeable with every other experiment's whole-process read counter. The complete E14 repeated comparison is not present in the saved snapshot used for this deck. It includes whole-mapping hints, pinning, layer-aware streaming, a callback-only control, and pager configurations. That is the experiment needed before claiming userfaultfd adds value over a simpler hints policy.

### Likely questions
Does this invalidate the old speedup? No: the historical comparison remains a measured result against its stated baseline. It narrows the conclusion, because a stronger baseline could reduce the incremental benefit. Does the trace prove an exact kernel-policy explanation? No. The source-based hypothesis in the project notes was not verified on this kernel. State observed residency and loads, not an unverified internal cause.

### Sources
results/e13_evict_trace/summary.txt; decisions.md D-72 and D-73; results/e14_hints. New evidence kept separate from the historical evaluation graphs.

