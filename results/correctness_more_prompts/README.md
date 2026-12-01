# Correctness on three more prompts

**In the report:** Table 8 (section 3.2).

## What it answers

Is the pager's output still identical to unmodified llama.cpp on different kinds of prompts?

## What it runs

Both models and three prompts: a request for C code, a request for a list, and a 244-token passage that is processed in batches of 32 tokens, so prompt processing reads every layer about 8 times. 128 generated tokens. The pager runs at the 25% and 50% limits, and its text is compared with unmodified llama.cpp at no limit. On machine 5.

## What we found

All 12 pager runs produced exactly the reference text.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run, including the reference outputs (`*_ref.out`) that `correctness_final_code/` also uses |
| `summary.txt` | The numbers quoted in the report |

## How to rerun it

From the root of the repository, run `bash reproduce.sh correctness_more_prompts`. It took about 35 minutes on our machine. It needs the 8B model. Your results go to `~/reproduced/correctness_more_prompts/`, separate from ours, so you can compare your `summary.txt` with the one here.
