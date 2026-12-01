# Giving Linux hints instead of using the pager

**In the report:** Table 12 (section 3.6).

## What it answers

Can the kernel do as well as the pager if we give it the pager's plan as hints, without userfaultfd?

## What it runs

At the 50% limit, both models, 3 rounds in shuffled order, on machine 6. Unmodified llama.cpp, then the layer callback alone, `MADV_RANDOM` and `MADV_SEQUENTIAL` on the whole file, pinning with `mlock`, the full hints (pin, load the next layer early with `MADV_WILLNEED`, drop finished layers), and the pager for comparison. Each runs with 3 or 4 compute threads.

## What we found

Turning readahead off (`MADV_RANDOM`) made llama.cpp 3 times slower. `MADV_SEQUENTIAL` alone made it 2.01 times faster on 8B, and the full hints 2.15 times. The pager was 3.10 times faster, so the best hints stayed 1.44 to 1.55 times slower than the pager. All 60 outputs matched.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run: `.out` is the generated text, `.err` is llama.cpp's log (with the pager's own lines), `.done` is the one-line result |
| `summarize.py` | Turns the runs into `summary.txt` |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh kernel_hints`. It took about 1.3 hours on our machine. It needs the 8B model. Your results go to `~/reproduced/kernel_hints/`, separate from ours, so you can compare your `summary.txt` with the one here.
