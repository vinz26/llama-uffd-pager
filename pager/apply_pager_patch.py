#!/usr/bin/env python3
"""Install the pager into a llama.cpp b11744 checkout (new or already patched).

Run from llama.cpp, or pass --llama-dir /path/to/llama.cpp. Validates every
patch site (llama-mmap.cpp, llama-context.cpp, CMakeLists.txt) before changing
files, then installs the header and implementation.
"""

import argparse
from pathlib import Path
import shutil
import sys


MMAP_EDITS = [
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

    # Hints baseline (D-73): after llama.cpp's own hints, hand its mapping over.
    ('        mapped_fragments.emplace_back(0, file->size());\n    }\n\n    static void align_range(',
     '        if (!use_pager && llama_hints_enabled()) {\n'
     '            llama_hints_attach(addr, fd, file->size());\n'
     '        }\n'
     '        mapped_fragments.emplace_back(0, file->size());\n    }\n\n    static void align_range('),
]


# Hints baseline (D-73): tell the scheduler to report layer starts, unless the
# caller already set its own evaluation callback.
CONTEXT_EDITS = [
    ('#include "llama-context.h"\n',
     '#include "llama-context.h"\n#include "llama-pager.h"\n'),

    ('    cparams.cb_eval_user_data = params.cb_eval_user_data;\n',
     '    cparams.cb_eval_user_data = params.cb_eval_user_data;\n'
     '    if (!cparams.cb_eval && llama_hints_enabled()) {\n'
     '        cparams.cb_eval           = llama_hints_eval_cb;\n'
     '        cparams.cb_eval_user_data = nullptr;\n'
     '    }\n'),
]


CMAKE_EDITS = [
    ("    llama-mmap.cpp\n", "    llama-mmap.cpp\n    llama-pager.cpp\n"),
]
PAGER_FILES = ("llama-pager.h", "llama-pager.cpp")
PATCHED_FILES = (("llama-mmap.cpp", MMAP_EDITS), ("llama-context.cpp", CONTEXT_EDITS),
                 ("CMakeLists.txt", CMAKE_EDITS))


def patched_text(text, edits, path):
    """Accept each known patched form, or replace exactly one original site."""
    for old, new in edits:
        if text.count(new) == 1:
            continue
        count = text.count(old)
        if count != 1 or new in text:
            raise ValueError(f"{path}: expected one patch site (found {count}):\n{old}")
        text = text.replace(old, new, 1)
    return text


def install(llama_dir):
    source = Path(__file__).resolve().parent
    src = llama_dir / "src"
    # Read and validate everything before modifying the destination. In
    # particular, an old header-only install still needs the CMake update.
    for name in PAGER_FILES:
        if not (source / name).is_file():
            raise ValueError(f"missing pager source: {source / name}")
    updates = []
    for name, edits in PATCHED_FILES:
        path = src / name
        original = path.read_text()
        updates.append((path, original, patched_text(original, edits, path)))

    for name in PAGER_FILES:
        destination = src / name
        if not destination.exists() or destination.read_bytes() != (source / name).read_bytes():
            shutil.copyfile(source / name, destination)
            print("installed", destination)
    for path, original, updated in updates:
        if updated != original:
            path.write_text(updated)
            print("patched", path)
        else:
            print("already patched", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama-dir", type=Path, default=Path.cwd(),
                        help="llama.cpp checkout (default: current directory)")
    args = parser.parse_args()
    try:
        install(args.llama_dir)
    except (OSError, ValueError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
