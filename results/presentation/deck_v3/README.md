# 15-minute presentation (deck v3)

- `llama_pager_15min.pptx`: the deck, 22 slides, with no backup slides. Speaker notes on every slide give the time slot and what to say.
- `llama_pager_15min_preview.pdf`: how it looks, exported from Keynote. It was exported on the morning of 2026-11-18, before the later changes below, so it still shows the layer map slide. Re-export it from Keynote before sharing it.
- `assets/`: the chart images; `data.json`: every number they show (E14's are read from `results/e14_hints/runs`).
- `presenter_notes.md`: the detailed script for all 22 slides, also embedded as presenter notes in the PPTX. Each chart explains the experiment, controls, run count, measurement method, statistics, interpretation and saved sources. The opening scripts retain the 15-minute timing. The longer explanations are for preparation and questions.

Built on 2026-11-17 from saved results; updated the same evening with E13's other traces and the finished E14. The old deck in `../full_deck/` is unchanged.

## Slides and timing

| Part | Slides | Time |
|---|---|---|
| 1. Problem and design (Smruthi) | 1 Title · 2 The problem: 16× slower, and why · 3 userfaultfd · 4 Keep some, stream the rest · 5 Budget · 6 One page fault · 7 Read size (A1) · 8 Workers (A2) · 9 Loading ahead · 10 Tripwires · 11 What each idea gained (E2) | 0:00–7:30 |
| 2. Evaluation (Vineeta) | 12 How we measured · 13 Main result (grid) · 14 Threads (E9) · 15 Reads at 50% (E9) · 16 Reads across budgets (grid) · 17 Slow disk (E5, E6) · 18 No limit (E8) · 19 Huge pages (P6, P6c) · 20 Linux hints (E13) · 21 Pager vs the best hints (E14) · 22 Conclusion | 7:30–15:00 |

10 of the 11 figures from `../presentation_graphs.pdf` are main slides. Figure 08 (correctness and peak memory) was dropped on 2026-11-18, see below. They are redrawn from the same data (`../plotted_data.csv`) with the same chart types and colors, but with larger text.

## Changes on 2026-11-18

- **Detailed presenter notes on every slide.** Experiment-specific notes now distinguish decode timing from whole-run reads, means from medians, standard deviations from ranges, and measurements from illustrations. They also clarify the trace normalization, process RSS limitation and decimal GB/s used by the memory-sweep benchmark. Slide artwork is unchanged by this notes update.

- **Slide 22 chart:** removed the speedup labels above each bar. Each bar now shows only milliseconds per token, matching the axis. The separate comparison against the best hints remains in the slide headline and callouts.

Slide numbers in the entries below, and in "Changes from the earlier decks", are from before the layer map slide was removed (the first entry). Subtract one from slide 6 onward to get today's number. Merging the old slides 2 and 3 had already moved every later main slide up by one, and removing the correctness slide moved every slide after 13 up by one more.

- **Removed the layer map slide** (old slide 5, "Layers are scattered across the file": the 3B file drawn to scale, and the shared 4 KB page at a layer edge), at Smruthi's request. The deck is now 22 slides, and every later slide moved up by one. Its 30 seconds went to its neighbors: slide 4 (policy) now runs 2:10–3:00 and slide 5 (budget) 3:00–3:45. Part 2's timing didn't change. The facts are now an "If asked" paragraph in slide 4's notes: the pager reads the tensor table at load, layers are stored out of order (layer 20 of 3B is in two pieces), the map was checked against gguf-py, and eviction never drops a page two layers share. Slide 4's detailed explanation keeps the counts (3B: 28 layers in 29 pieces, 30 shared pages, 8B: 32 layers in 34 pieces) and the sources. References to later slides in the notes were renumbered.
- **Slide 11 (What each idea gained):** the chart's x axis label is now "Time per token in ms (lower is better)" instead of "ms per token (lower is better)", at Smruthi's request. Only that chart was redrawn. The other charts' axes still say "ms per token".

- **Slide 1:** the title and a one-line description, plus both full names with Unity IDs. The "CSC 501 course project" line and the 2.7× headline are gone, so the first number appears later in the talk.
- **Old slides 2 and 3 merged into slide 2**, "A memory limit made llama.cpp 16× slower". They made the same point twice (why LRU fails on a loop, then the trace showing it) and ended on the same sentence. The left side has the numbers (15.19 vs 0.96 tokens/s). The right side has the L0…L27 loop picture, plus one line from the E13 trace: Linux evicts each layer about 0.5 s before the next token needs it. The old file → mmap → page cache → threads row was dropped, because slide 3's "Today" path shows the same thing. Its explanation moved to slide 3's speaker notes, and slide 3 now runs 1:05–2:10.
- **Backup slide with the one-layer strip** (added, then removed the same day, see below): layer 0 over five tokens, blue while in memory (0.6 s in memory, evicted, needed again 0.5 s later, matching E13's medians). It replaced the full E13 trace that used to be on slide 3, which had hundreds of strokes and was too hard to read in a talk.
- **Slide 3** was redrawn and reworded. Its new title is "Our pager decides what stays in memory, not Linux". The model file and the compute threads are drawn once, with today's path (mmap, Linux page cache) above ours (pager, userfaultfd region). Only the "What userfaultfd does" box is below it. "A small change to llama.cpp" and "The output can't change" moved to the speaker notes.
- **Slide 4:** the line "3B model, layers 0–27, at a 50% weight budget" was removed.
- **Slides 8 and 9:** the Unmodified bar now gives its setting like the other bars: "up to 256 KB reads" and "no workers". The 256 KB is inferred, not measured. The VMs have `read_ahead_kb=128`, llama.cpp's `posix_fadvise(SEQUENTIAL)` doubles that for the model file, and a fault on a mapped file reads at most that window around the page. The speaker notes say so.
- **Slide 10:** the two cards ("Faults always go first", "Overlap needs spare CPU and disk") became one plain box, "When loading ahead doesn't help". The fault-priority point moved to the speaker notes.
- **Slide 12** now says what the "+ 3 workers" bar shows: workers alone didn't help (1,112 vs 1,075 ms). The runs overlap (1,073-1,164 vs 1,053-1,089), so it is noise, not a real slowdown. Before, the slide skipped this bar. The A2 summary agrees: workers alone help about 10%, within noise, and pay off once loading ahead gives them work.
- **Slide 13 (How we measured)** now has five cards, and every card is full sentences (Smruthi asked for no phrases). Models and Machines became one card, and "both 4-bit" became "Most of their weights are stored in 4 bits instead of 16." "Three systems" is twice as wide, because every later chart uses these three colors, and each system is one sentence. "Swap: weights in ordinary memory" became "Swap loads the model into RAM. Linux moves what doesn't fit to disk." (the part over the limit, about half the model at a 50% budget, sits in swap and is read back every token). The memory-limit formula ("cgroup limit = …, 179 + 2,346 = 2,525 MiB") became a sentence that names the weight budget. "Each run" is now full sentences. Q4_K_M, llama.cpp b11744, greedy decoding, the 8B example and "over 30 experiments" moved to the speaker notes.
- **Units are GB, MB and KB everywhere** (slides, charts, notes, alt text), at Smruthi's request. The numbers didn't change: they are still binary (1 GB = 1,024 MB, strictly GiB, MiB and KiB), so they match the logs. Slide 2's "1.2 GB" limit was already binary (`MemoryMax=1200M`). Slide 13's notes explain this in case someone asks.
- **Removed the correctness slide** (old 14: the table of matched outputs and the peak-memory chart, figure 08), at Smruthi's request: the audience takes correctness as understood. Its 35 seconds went to the main result (now 8:10–9:45). The counts (128 of 128 outputs matched: 108 main experiment, 8 longer prompts, 12 new prompts) and the highest peak memory (99.7% of the limit, 3B at 100%) are in slide 13's notes in case someone asks. Slide 13's Correctness card and the conclusion still say the output must match. The chart (`c15_memory`) is no longer drawn. `data.json` still has its numbers (`fig08`).
- **Slide 14 (main result) notes** now answer "why 50%?": it was the proposal's test point, not an optimal setting. The budget stands for the memory the machine has free, the chart shows every budget, and the gain is largest at 75% (3.64x on 3B, 2.97x on 8B).
- **Slide 14 (main result):** the big green "3.24×" for swap became a sentence, "Swap is the slowest. On 8B at 50%, it takes 3.24× as long as unmodified." Under two speedups, a big green number read as a win: Smruthi asked why unmodified was slower than swap. The two speedup labels are now sentences too.
- **Slide 15 (threads):** the two bars that aren't each system's best (unmodified at 3 threads, pager at 4) are faded, so the comparison stands out. The chart titles lost "best vs best 3.26×". The box now says it in sentences: "At their best (the bright bars), the pager is 3.26× faster on 3B and 3.15× faster on 8B." The notes answer "why only 3 and 4 threads?" (4 CPUs, 3 frees one for the workers, 2 was never tried).
- **Removed all three backup slides** (the layer 0 strip and the E13 traces at 75% and with `MADV_SEQUENTIAL`), at Smruthi's request. The deck ends at the conclusion. Slide 2's notes no longer point to a backup slide. Slide 2 still quotes the trace's 0.5 s gap, which `prep_data.py` (`e13_layer0`) still computes. `make_charts.py` no longer draws the trace charts (`c26_trace75`, `c27_trace_seq`), and the empty "Backup" section is gone. The traces themselves are still in `results/e13_evict_trace/`.
- **Linux-hints slides removed, then restored** at Smruthi's request. Slide 21's chart was redrawn because Smruthi found it unclear. It showed "model size read in 18 passes" (17.9× vs 10.2×), and now it shows the **share of the model read from disk per token**: total read / 18 passes, so 99% vs 57% on 3B and 94% vs 49% on 8B, with a dashed "the whole model" line. Its three boxes are sentences: what a hint is (`madvise()`), that the sequential hint keeps about half the model, and that one line makes llama.cpp about 2× faster. Slide 22's labels are sentences too ("Full hints follow the plan from our proposal…", with no "=" shorthand). The conclusion (23) keeps its third point against the best hints and runs 14:35–15:00 again.
- **No semicolons** on any slide, in the speaker notes or in the image alt text.
- **No internal labels on the slides.** Labels no longer show experiment numbers (E2–E14, A1, A2, P6), VM names, file paths, setting names or shorthand like "n = 3". Speaker notes and alt text still use the experiment numbers, so the slides can be traced back to `results/`.
- **No bottom line on any slide**, at Smruthi's request. Each slide's small grey caption (the setting, the number of runs, "Error bars show ±1 standard deviation", "A GB here is 1,024 MB", "Illustration: block widths are not measured times") is now the last paragraph of that slide's speaker notes, starting "Details, if asked:". `caption()` in `build_deck.js` no longer draws anything. It collects the text for the notes.

## Changes from the earlier decks

- **No "about 11% overhead" claim when the model fits.** That number compared best runs. The E8 runs vary too much for one exact number, so slide 19 shows every run and the medians.
- **Added slide 21 (Linux's own hints, from E13).** `MADV_SEQUENTIAL` alone keeps about half of the model in memory. With E14 finished, the slide gives its measured speedup (2.01x on 8B, 1.97x on 3B).
- **Added slide 22 (E14, the hints baseline the proposal promised).** Unmodified vs `MADV_SEQUENTIAL` vs the full pin-and-stream hints vs the pager, each at its best thread count: the pager is 1.44x (8B) and 1.55x (3B) faster than the best hints.
- **Conclusion (23)** now states the result against the best hints instead of "not yet compared".
- **Backup slides with the E13 traces** at a 75% budget and with `MADV_SEQUENTIAL` were added on 2026-11-17 and removed on 2026-11-18.
- **Slide 2 uses the E13 kernel trace** as direct evidence that Linux evicts each layer just before it's needed again (since 2026-11-18 as one line).

## Rebuilding

`scripts/deck_v3/build.sh` runs these steps in order:
- `prep_data.py`: reads the numbers.
- `make_charts.py`: draws the charts with matplotlib.
- `build_deck.js`: builds the slides with pptxgenjs. The diagrams and all slide text are editable shapes.

The authoritative notes are in `scripts/deck_v3/presenter_notes.md`. After writing the deck, `build_deck.js` runs `apply_presenter_notes.py` to embed that text and copy it to this folder. For notes-only changes, edit the source Markdown and run `python3 scripts/deck_v3/apply_presenter_notes.py`. This updates only the notes inside the PPTX and preserves its charts and slide content. If slides are added or reordered, update the numbered notes sections to match.

The NC State banner at the top is part of the three slide layouts, so it appears on every slide. It is a red bar (#BB271A) with the wordmark centered on it. The wordmark (`assets/ncstate_wordmark.png`) was cut from the banner image Smruthi supplied, with its red background made transparent so it matches the bar.

The charts are images, not PowerPoint charts. Keynote 13 shows pptxgenjs bar and line charts as blank boxes, and images look the same in PowerPoint, Keynote, Google Slides and PDF. To change a chart, edit `make_charts.py` and rebuild.
