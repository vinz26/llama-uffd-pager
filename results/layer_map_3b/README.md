# Layer map check, 3B model

**In the report:** Section 3.2.

## What it answers

Does the pager find every layer's weights in the right place in the model file?

## What it runs

The pager prints its map of where each layer lies in the file (`LLAMA_PAGER_MAP=1`). `tests/check_layer_map.py` builds the same map separately, with llama.cpp's own GGUF reader, and checks it. On machine 2.

## What we found

The two maps are identical. Every tensor lies inside exactly one piece of its own layer, and 30 pages are shared between neighbouring layers.

## Files

| File | What it is |
|---|---|
| `layer_map_3B_pager.txt` | The pager's map |
| `layer_map_3B_python.txt` | The map from llama.cpp's GGUF reader |
| `layer_map_3B_python_checks.txt` | The checks |
| `pager_run_with_map.txt` | The pager run that printed its map |

## How to rerun it

Run `tests/check_layer_map.py` as the README's section "Tests" shows, and compare its output with the map the pager prints with `LLAMA_PAGER_MAP=1`.
