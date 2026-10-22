 #!/usr/bin/env python3
# Run from ~/llama.cpp:  python3 ~/apply_pager_patch.py
# Edits src/llama-mmap.cpp so llama.cpp uses the userfaultfd pager when LLAMA_PAGER=1.
# Needs src/llama-pager.h to be in place (copy it there first).
import sys

path = "src/llama-mmap.cpp"
s = open(path).read()

if "llama-pager.h" in s:
    sys.exit("already patched")

edits = [
    ('#include "ggml.h"\n',
     '#include "ggml.h"\n#include "llama-pager.h"\n'),

    ('        addr = mmap(NULL, file->size(), PROT_READ, flags, fd, 0);\n',
     '        const bool use_pager = llama_pager_enabled();\n'
     '        if (use_pager) {\n'
     '            addr = llama_pager_create(fd, file->size());\n'
     '        } else {\n'
     '            addr = mmap(NULL, file->size(), PROT_READ, flags, fd, 0);\n'
     '        }\n'),

    ('        if (prefetch > 0) {\n            for (const auto & range : ranges_complement',
     '        if (prefetch > 0 && !use_pager) {\n            for (const auto & range : ranges_complement'),

    ('        for (const auto & range : lazy_ranges) {\n            advise(range.first, range.second, POSIX_MADV_RANDOM',
     '        for (const auto & range : lazy_ranges) {\n            if (use_pager) { break; }\n            advise(range.first, range.second, POSIX_MADV_RANDOM'),

    ('        if (numa) {\n            if (posix_madvise(addr, file->size(), POSIX_MADV_RANDOM)) {',
     '        if (numa && !use_pager) {\n            if (posix_madvise(addr, file->size(), POSIX_MADV_RANDOM)) {'),
]

for old, new in edits:
    n = s.count(old)
    if n != 1:
        sys.exit("could not find (found %d times):\n%s" % (n, old))
    s = s.replace(old, new)

open(path, "w").write(s)
print("patched", path)
