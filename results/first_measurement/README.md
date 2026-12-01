# First measurement

**In the report:** Section 1.1.

## What it answers

How much slower is llama.cpp when the model does not fit in memory? This was measured before the pager existed.

## What it runs

Unmodified llama.cpp on the 3B model, once with no limit and once with a 1.2 GB memory limit, on machine 1.

## What we found

It generated 15.19 tokens per second with no limit and 0.96 with the limit, 16 times slower. The limited run read about 2 GB from disk per token, which is the whole model.

## Files

| File | What it is |
|---|---|
| `run1.txt` | llama.cpp's log with no limit |
| `run2.txt` | llama.cpp's log with the 1.2 GB limit |
| `before.txt`, `after.txt` | The kernel's read counters (`pgpgin`, in KB) before and after the limited run |

## How to rerun it

These runs were made by hand. The README's section "Under a memory limit" shows the same kind of command.
