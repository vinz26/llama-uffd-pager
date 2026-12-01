# Correctness of the final code

**In the report:** Table 8 (section 3.2).

## What it answers

Does the final code produce exactly the same text as unmodified llama.cpp on prompts other than "Hello"?

## What it runs

Both models and five prompts: the two from `correctness_long_prompts/` and the three from `correctness_more_prompts/`, with 128 generated tokens. Unmodified llama.cpp with no limit gives the reference text. Then the pager runs at the 25% and 50% limits, and the full kernel hints at the 50% limit. On machine 6.

## What we found

All 30 runs produced exactly the reference text. The references also matched the ones recorded earlier on other machines.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run: `.out` is the generated text, `.err` is llama.cpp's log (with the pager's own lines), `.done` is the one-line result |
| `summarize.py` | Turns the runs into `summary.txt` |
| `summary.txt` | The numbers quoted in the report |

## How to rerun it

From the root of the repository, run `bash reproduce.sh correctness_final_code`. It took about 1 hour on our machine. It needs the 8B model. Your results go to `~/reproduced/correctness_final_code/`, separate from ours, so you can compare your `summary.txt` with the one here.
