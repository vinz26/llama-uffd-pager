# Vineeta — motivation and design

Slides 1–11 target 10 minutes. Only SAY is the timed script. Everything else is preparation, diagram guidance, implementation detail, and answers to likely questions. References belong in these notes, not on the visible slides. Smruthi presents the measured ablation and evaluation after this section.

## Slide 1 | Layer-aware paging makes limited memory go further | 20 seconds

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

## Slide 9 | One missing page tells the pager that a layer has started | 70 seconds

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

## Slide 11 | Correct bytes and bounded residency are the design constraints | 60 seconds

### SAY
“There are three constraints behind the design. First, the computation must see the original weight bytes at the expected offsets, including after eviction and refault. Second, residency must fit the budget: non-layer data and retained layers stay, while streamed pieces are reclaimed as the window advances. Third, concurrent workers must coordinate so stale or overlapping work does not break that policy. We check the mechanism with focused loading and refault tests, then check actual inference output and memory behavior in the experiments. The implementation choices are now clear: retain useful data, move the rest efficiently, and load ahead. Smruthi will show whether each choice paid off, where it helped, and where the evidence is still limited.”

### Walk through the three constraints
The first card concerns data integrity: correct file offsets, correct copies, tensor pointers into the managed region, and safe shared-page treatment. Numerical kernels can be unchanged while a paging bug still delivers wrong bytes, so correctness must be tested at the data path and at the final generated output.

The second card concerns resource control: the plan reserves runtime space, non-layer tensors, and the streaming buffer before selecting retained layers. MADV_DONTNEED reclaims full interior pages from streamed pieces outside the window. Preserved shared boundary pages and temporary read buffers are real costs; bounded residency is a measured property of the tested configurations rather than an algebraic proof that ignores these costs.

The third card concerns concurrent progress: a thread may fault while another worker is loading nearby data; queued work can become stale after the window moves. The implementation uses residency checks, shared bookkeeping, and in-flight-load coordination. Known queue duplication and eviction/in-flight race concerns remain documented. Do not imply the project has formally proved all interleavings safe. Saved inference tests are strong practical evidence within their scope.

### Validation and current project status
Focused pager tests exercise load, eviction, and refault with known byte patterns. The layer-map checker supplies an independent check of the metadata mapping. End-to-end evaluation compares generated output against deterministic references and records memory/I/O/latency measurements. Smruthi’s first results slide explains the exact tested scope instead of conflating unit checks and output comparisons.

The current source was split into .h and .cpp files after the older results. E12 tested the split against the older implementation on Linux: all 36 saved runs matched the expected output, and constrained-budget means were close within observed variation. That is useful regression evidence, not a proof of performance equivalence. The main graphs retain their original experiment snapshots; no benchmark was rerun just to build this deck.

The hints baseline has now been implemented and measured. E14 (60 runs, 3 rounds, every output identical) is now complete: at a 50% budget, MADV_SEQUENTIAL alone makes unmodified llama.cpp 2.01x (8B) and 1.97x (3B) faster, the full hints baseline (pin + stream) 2.15x and 2.08x, and the pager 3.10x and 3.23x, so the pager is 1.44x (8B) and 1.55x (3B) faster than the best hints while reading as much or more (results/e14_hints/summary.txt). Do not end this section by asserting that userfaultfd is uniquely necessary; the measured contribution is a working application-aware policy and an investigation of its mechanisms and limits.

### Handoff
Turn to Smruthi after the final sentence. Her opening slide is “Does the pager deliver?” She owns the ablation chart, avoiding duplicate explanations of the same measured result in both halves.

### Sources
tests/pager_test.c; pager/llama-pager.cpp; flow.md; results/e12_split_check/summary.txt; results/e13_evict_trace/summary.txt; decisions.md D-70 through D-73; results/e14_hints/summary.txt.
