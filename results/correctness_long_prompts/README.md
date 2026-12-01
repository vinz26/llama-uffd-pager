# Correctness on two longer prompts

**In the report:** Table 8 (section 3.2).

## What it answers

Is the pager's output identical to unmodified llama.cpp when it generates more tokens, and when a long prompt is processed in several batches?

## What it runs

Both models and two prompts, with 128 generated tokens. The long prompt is processed in batches of 64 tokens, so prompt processing reads every layer several times. The pager runs at the 25% and 50% limits, and its text is compared with unmodified llama.cpp at no limit. On machine 4.

## What we found

All 8 pager runs produced exactly the reference text.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `*.out`, `*.err`, `*.done` | One set of files per run, including the reference outputs (`*_ref.out`) that `correctness_final_code/` also uses |
| `summary.txt` | The numbers quoted in the report |

## How to rerun it

From the root of the repository, run `bash reproduce.sh correctness_long_prompts`. It took about 25 minutes on our machine. It needs the 8B model. Your results go to `~/reproduced/correctness_long_prompts/`, separate from ours, so you can compare your `summary.txt` with the one here.
