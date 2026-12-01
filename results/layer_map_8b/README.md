# Layer map check, 8B model

**In the report:** Section 3.2.

## What it answers

The same check as `layer_map_3b/`, on the 8B model.

## What it runs

As in `layer_map_3b/`, on machine 4.

## What we found

The two maps are identical. Every tensor lies inside exactly one piece of its own layer, and 36 pages are shared between neighbouring layers.

## Files

| File | What it is |
|---|---|
| `pager_map.txt` | The pager's map |
| `py_map.txt` | The map from llama.cpp's GGUF reader |
| `py_checks.txt` | The checks |

## How to rerun it

Run `tests/check_layer_map.py` on the 8B model, as for `layer_map_3b/`.
