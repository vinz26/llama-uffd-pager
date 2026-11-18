# Vineeta — 10-minute rehearsal script

Timing restarts at the beginning of this presenter's section.

## 1. Layer-aware paging makes limited memory go further (0:00–0:20)

“Our project changes how llama.cpp brings model weights into memory. On our 8B test at a fifty-percent weight budget, it decoded 2.68 times faster with the same compute-thread count, while preserving the tested output. I’ll explain the problem and design; Smruthi will then evaluate the evidence and limitations.”

## 2. A memory cap can turn decoding into disk I/O (0:20–1:05)

“The starting point was a simple observation. In an early 3B baseline test, decode throughput fell from about fifteen tokens per second without a cap to less than one under a 1.2-GiB cap. We observed approximately the model’s entire size being read for each generated token. Memory mapping makes the file look like memory, but it does not guarantee that the useful pages stay resident. When the weights are repeatedly evicted, decoding spends its time bringing the same bytes back from storage. This early result motivated the project; our later controlled experiments use their own standardized settings.”

## 3. Repeated layer scans can evict the next useful data (1:05–2:00)

“During decoding, a token passes through the transformer layers in order. The next token starts the same sequence again. If the entire working set does not fit, a page used early in the scan may be evicted before the next scan reaches it. The diagram illustrates that cycle. We later traced the default kernel path: in the tested constrained configurations, almost every layer was evicted between uses, and the runs loaded roughly seventeen model equivalents across eighteen passes. That supports the rereading explanation. It does not mean Linux always behaves this way: our newer hint experiments show that changing the mapping advice can preserve a subset of layers.”

## 4. Keep some layers; stream the rest ahead of use (2:00–3:00)

“We split the weight budget into two jobs. A selected set of layers stays resident across tokens. The remaining layers pass through a small streaming window. With a two-layer window, one streamed layer is being used while the next streamed layer can be loaded ahead of time. After the computation advances, the old streamed layer can be discarded and its space reused. Keeping selected layers avoids rereads; loading ahead overlaps some of the remaining I/O with computation. These are separate benefits, and the evaluation will measure both. The selection is spread through compute order, so the resident work can also create opportunities to prepare the next streamed layer.”

## 5. Replace the weight mapping, preserve the computation (3:00–3:50)

“The integration point is the model’s weight mapping. Normally, llama.cpp maps the model file and lets the kernel populate it. In our path, it gets an anonymous address range registered with userfaultfd. Tensor offsets still identify the same weight bytes, and the compute code reads through those addresses as before. When an absent page is touched, the kernel notifies our pager, which supplies the data. We also use no-repack so weights are not copied into a separate packed representation that bypasses this mapping. This lets us change residency and loading while leaving the actual model computations unchanged.”

## 6. A fault becomes a large read, then computation resumes (3:50–4:55)

“First, a compute thread touches an absent page and blocks. The kernel sends a userfaultfd event. A pager worker maps that address to a file region and reads the required data into an aligned scratch buffer. The normal path uses direct I/O and reads chunks of up to eight MiB, rather than repeatedly issuing tiny reads. UFFDIO_COPY installs the bytes into the registered mapping and wakes the blocked thread. Other workers can handle pending faults or load ahead. The important distinction is that we still copy the bytes into memory; this is not zero-copy. The benefit comes from controlling which bytes stay resident and making the remaining transfers efficient.”

## 7. A layer can occupy several pieces of the file (4:55–5:55)

“A transformer layer is a logical unit, but its tensors are not guaranteed to form one neat interval in the model file. We parse the GGUF metadata, identify the layer for each tensor, and build a list of file pieces for each layer. File order and compute order are kept separate. In our 3B example, twenty-eight layers require twenty-nine pieces. There is also a page-boundary issue: one operating-system page can contain bytes from two different pieces. Evicting that whole page could remove data the neighboring layer still needs. We therefore discard only complete pages inside a piece and preserve shared boundary pages.”

## 8. Reserve runtime and streaming space before pinning (5:55–6:55)

“This is the actual budget structure for the 3B fifty-percent case. The total cap is 1128 MiB. We reserve 166 MiB for runtime allocations, leaving a 962-MiB weight budget. Within that, non-layer tensors take about 308 MiB, and the two-layer streaming buffer reserves 122 MiB. The remaining capacity lets the policy retain eight layers, using about 453 MiB, with some slack left over. So fifty-percent weight memory does not mean half of the transformer layers can be pinned. Runtime overhead, non-layer tensors, and the active streaming window all have to fit before we choose the retained layers.”

## 9. One missing page signals that a layer has started (6:55–8:05)

“If we preloaded every byte, the computation could move between layers without generating any faults, so the pager would lose its progress signal. Our solution deliberately leaves the first whole page of each streamed piece absent while loading the later pages ahead. When computation touches that missing page, the fault tells the pager that this streamed layer is now active. It updates the streaming window, evicts data outside that window, and schedules the next streamed layer. It then supplies the missing page so computation continues. The marker is a normal missing-page fault, not a special instruction inserted into the compute kernels. It is chosen at a whole-page boundary so that neighboring tensor data is not used as the marker.”

## 10. Load the next streamed layer while computation runs (8:05–9:00)

“Without loading ahead, the critical path alternates between waiting for weights and computing with them. With prefetching, a worker can prepare the next streamed layer while the compute threads use the current one or pass through retained layers. Demand faults still take priority, because those directly block progress. The benefit depends on the balance: the disk must be able to deliver the next weights in time, and the workers need enough CPU to process faults and copies. That is why large reads, several workers, and compute-thread allocation all matter. Smruthi’s ablation and thread experiments will separate their measured effects.”

## 11. Correct bytes and bounded residency guide the design (9:00–10:00)

“There are three constraints behind the design. First, the computation must see the original weight bytes at the expected offsets, including after eviction and refault. Second, residency must fit the budget: non-layer data and retained layers stay, while streamed pieces are reclaimed as the window advances. Third, concurrent workers must coordinate so stale or overlapping work does not break that policy. We check the mechanism with focused loading and refault tests, then check actual inference output and memory behavior in the experiments. The implementation choices are now clear: retain useful data, move the rest efficiently, and load ahead. Smruthi will show whether each choice paid off, where it helped, and where the evidence is still limited.”
