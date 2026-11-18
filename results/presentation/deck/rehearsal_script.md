# Ten-minute speaking script

Use this for rehearsal. The full notes are embedded in the PPTX and included separately. Backups are not part of the 10-minute clock.

## 1. Does the pager deliver? (0:00–0:15)

“Vineeta has explained how the pager works. I’ll now evaluate three things: whether it preserves the output, whether it improves performance when memory is tight, and which design choices explain the improvement. I’ll also show where the benefit becomes smaller, including our investigation of the professor’s page-layout suggestion.”

## 2. Three systems, tested under the same memory cap (0:15–1:00)

“We used the 3B and 8B Llama models, both in Q4_K_M format, on a four-vCPU Linux virtual machine. We compared ordinary llama.cpp, anonymous weights with swap, and our pager. A 50% budget means half the model-file size is available for weights; we add separately measured runtime headroom to obtain the cgroup limit. We cleared the guest file cache before runs, compared generated output byte for byte, and recorded decode time, disk reads, and peak process memory. The figures show repeated runs, and we compare absolute times only within the same experiment.”

## 3. All tested outputs matched the reference (1:00–1:45)

“Every output in the 108-run grid matched its reference, including all 42 pager runs. We also tested longer prompts and additional prompt types: eight pager runs in E3 and twelve in E10, all matching. Those extra tests matter because batched prompt processing exercises the layer sequence differently from a short prompt. On the right, the highest measured pager RSS stayed below the configured cap at each budget. This is process RSS, not a recorded cgroup peak, and the correctness claim applies to the workloads we tested.”

## 4. At a 50% weight budget, 8B runs 2.68× faster (1:45–3:05)

“This is the main memory-budget sweep. The horizontal axis is the fraction of the model available for weights. The vertical axis is decode milliseconds per token, so lower is better, and it uses a logarithmic scale. Orange is ordinary llama.cpp, green is swap, and blue is the pager. At the 8B model's 50% budget, the baseline takes about 4,630 milliseconds per token and the pager about 1,729, giving 2.68 times the throughput. Both use four compute threads. Notice the pattern below 100%: giving the pager more memory helps it retain more layers and read less. The baseline improves much less over the same range. Once the whole model fits, all systems improve sharply, and the pager's advantage disappears. So our claim is specifically about memory-constrained inference.”

## 5. At a 50% budget, the pager reads 35–40% less (3:05–4:00)

“In the later E9 session, we measured disk traffic for the tuned configurations at the 50% budget. For 3B, reads fell from about 123.7 to 74.8 GiB per run, a 40% reduction. For 8B, they fell from about 202.6 to 132.0 GiB, a 35% reduction. This is what pinning is intended to accomplish: resident layers do not need to be repeatedly reloaded. But reading 35% less does not, by itself, explain a threefold speedup. We also need to examine how the reads are issued and whether loading overlaps computation.”

## 6. Large reads and prefetching speed up 3B at 50% (4:00–5:15)

“This experiment adds the features cumulatively on 3B at the 50% budget. The orange bar is ordinary llama.cpp at about 1,832 milliseconds per token. Our basic pager is actually worse, at about 2,394. Adding direct I/O and larger eight-mebibyte reads lowers that to about 1,075. Adding three workers alone does not improve this particular experiment: the mean is about 1,112. The large next improvement comes from loading ahead, which brings the mean to about 697, or 2.63 times faster than baseline. So the result is not ‘user-space paging is automatically faster.’ The request strategy and the ability to overlap loading with computation are central to the gain.”

## 7. Thread tuning lifts the 8B speedup to 3.15× (5:15–6:15)

“The VM has four virtual CPUs, but the pager also needs worker threads to read and install data. We therefore tested both systems at three and four compute threads in one session. The baseline prefers four. The pager prefers three: on 8B its mean improves from about 1,433 to 1,219 milliseconds per token. With both at four compute threads, the speedup is 2.68 times. Comparing each system's best tested configuration gives 3,841 divided by 1,219, or 3.15 times. Both use the same VM resources. We interpret the improvement as reducing competition between inference and paging work; three threads are the best of the two settings tested here, not a universal optimum.”

## 8. At 500 MB/s, the speedup falls to 1.4–1.6× (6:15–7:20)

“Our VCL storage was unusually fast, so we capped read bandwidth while keeping the 50% memory budget. The blue line is decode speedup; the purple line is baseline bytes divided by pager bytes. On 3B, speedup goes from about 2.29 times uncapped to 1.63 at 500 megabytes per second. On 8B, it goes from 2.60 to 1.42. At the lowest cap, speedup is close to the read ratio. That is consistent with transfer time becoming the dominant cost: when both systems are limited by the same bandwidth, reading fewer bytes explains most of the remaining advantage. The pager still wins, but we cannot claim the roughly threefold fast-VM result for every storage device.”

## 9. Huge pages did not improve inference on this VM (7:20–8:30)

“The professor asked whether the weights could be placed in memory pages in a way that works better with the CPU's hardware prefetcher. We explored huge pages as one way to change the layout and translation behavior. On the left, a single-thread memory sweep improves from 7.43 to 8.24 gigabytes per second, about 11%. But the actual inference result on the right is different. For 3B, the pager and huge-page version are almost the same, about 546 and 549 milliseconds per token. For 8B, the huge-page version is slower on average, about 1,331 versus 1,264. So the optimization worked technically, but we found no consistent end-to-end inference gain on this VM.”

## 10. When weights fit, overhead is hard to isolate (8:30–9:05)

“When the model fits in memory, there is little repeated disk traffic for the pager to eliminate. These are all five no-limit runs for each system; the black lines show medians. The spread is substantial, especially for 8B. Earlier notes quoted about 11% overhead on 3B by comparing the best runs, but this distribution does not support treating that as a stable overhead percentage. Our strongest result is therefore the constrained-memory case, not a claim that the pager is preferable when everything already fits.”

## 11. Layer-aware paging helps when memory is tight (9:05–10:00)

“The main conclusion is that layer-aware paging improved decode performance under the memory limits we tested while preserving the recorded output. On the target 8B, 50% setting, we measured 2.68 times speedup at equal compute-thread counts, and 3.15 with each system at its best tested count. The pager reads less, and the ablation shows that read strategy and loading ahead are important. But the benefit depends on storage bandwidth and CPU allocation, and huge pages did not improve inference on our VM. The hints baseline has now been implemented, but its full comparison is not finished in the saved results. Completing that comparison and validating on physical hardware are the next steps I would prioritize.”
