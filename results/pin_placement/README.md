# Placement of pinned layers

**In the report:** Section 3.8.

## What it answers

Is it better to spread the pinned layers evenly through the model, or to bunch them together?

## What it runs

The pager with 3 threads and `LLAMA_PAGER_PIN` set to `spread` (the default), `front` or `back`, with the same budget. Both models at the 50% and 75% limits. 5 rounds in shuffled order, on machine 6.

## What we found

Spreading was never slower. At 75% it was 1.11 times faster on 8B and 1.07 times faster on 3B than the better bunched plan. Bunched plans also read more from disk.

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

From the root of the repository, run `bash reproduce.sh pin_placement`. It took about 25 minutes on our machine. It needs the 8B model. Your results go to `~/reproduced/pin_placement/`, separate from ours, so you can compare your `summary.txt` with the one here.
