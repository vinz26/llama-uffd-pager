# Disk speed

**In the report:** Table 5 (section 3.1).

## What it answers

How fast is the virtual machine's disk?

## What it runs

fio reads the 3B model file sequentially with `O_DIRECT`, with read sizes of 256 KB to 8 MB, one read at a time or several at once. On machine 2.

## What we found

One 256 KB read at a time reached 2.6 GB/s, and 8 MB reads in parallel reached 25 GB/s. The disk is far faster than a real SSD, probably because the host serves it from memory, so our main results show the pager in a favourable setting.

## Files

| File | What it is |
|---|---|
| `summary.txt` | The read speed of each test |
| `*.terse` | fio's raw output |

## How to rerun it

Run fio by hand, as `summary.txt` describes.
