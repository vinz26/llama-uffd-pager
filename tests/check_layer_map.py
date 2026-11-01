#!/usr/bin/env python3
# check_layer_map.py - independent check of the pager's layer map.
#
# Reads the GGUF file with llama.cpp's Python reader (gguf-py), a separate
# implementation from the C++ one the pager uses, and prints the layer map in
# the same format as LLAMA_PAGER_MAP=1 (without the "[pager] map " prefix):
#   blk.N bytes n_tensors start-end [start-end ...]   one entry per piece
#   other name start size
# It also checks, on stderr, that every tensor lies inside exactly one piece of
# its own layer, and prints the shared-page count to compare with the pager's.
#
# Run (on VCL):
#   PYTHONPATH=~/llama.cpp/gguf-py python3 tests/check_layer_map.py MODEL.gguf > py_map.txt
#   LLAMA_PAGER=1 LLAMA_PAGER_MAP=1 ./build/bin/llama-completion ... 2>&1 \
#       | sed -n 's/^\[pager\] map //p' > pager_map.txt
#   diff py_map.txt pager_map.txt && echo SAME

import re
import sys

from gguf import GGUFReader

PAGE = 4096

reader = GGUFReader(sys.argv[1])

# (start, size, layer or -1, name) for every tensor, in file order
tensors = []
for t in reader.tensors:
    m = re.match(r"blk\.(\d+)\.", t.name)
    tensors.append((int(t.data_offset), int(t.n_bytes), int(m.group(1)) if m else -1, t.name))
tensors.sort(key=lambda x: x[0])

layers = {}   # N -> {"pieces": [[start, end], ...], "bytes": total, "count": n_tensors}
others = []   # (name, start, size), in file order
prev = -1     # layer of the previous tensor in the file
for start, size, n, name in tensors:
    if n < 0:
        others.append((name, start, size))
    else:
        r = layers.setdefault(n, {"pieces": [], "bytes": 0, "count": 0})
        if n == prev:
            r["pieces"][-1][1] = start + size
        else:
            r["pieces"].append([start, start + size])
        r["bytes"] += size
        r["count"] += 1
    prev = n

for n in range(max(layers) + 1 if layers else 0):
    r = layers.get(n, {"pieces": [], "bytes": 0, "count": 0})
    pieces = "".join(f" {s}-{e}" for s, e in r["pieces"])
    print(f"blk.{n} {r['bytes']} {r['count']}{pieces}")
for name, start, size in others:
    print(f"other {name} {start} {size}")

# Check by a different method: test every tensor against every piece.
spans = [(s, e, n) for n, r in layers.items() for s, e in r["pieces"]]
spans += [(s, s + size, -1) for _, s, size in others]
for start, size, n, name in tensors:
    owners = [o for s, e, o in spans if s <= start and start + size <= e]
    if owners != [n]:
        sys.exit(f"FAIL: {name} (layer {n}) is inside pieces of layers {owners}")
print("check: every tensor is inside exactly one piece of its own layer", file=sys.stderr)

spans.sort()
shared = sum(1 for a, b in zip(spans, spans[1:])
             if a[2] != b[2] and (a[1] - 1) // PAGE == b[0] // PAGE)
print(f"check: {shared} pages shared between neighbours", file=sys.stderr)
