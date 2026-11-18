#!/usr/bin/env bash
# setup.sh - rebuild the project environment on a fresh VCL machine.
#
# Run from the root of this repo:   bash setup.sh
#
# What it does:
#   1. installs build tools            (skip with SKIP_APT=1)
#   2. clones llama.cpp at tag b11744  into ~/llama.cpp
#   3. installs the pager and patches llama-mmap.cpp
#   4. builds llama.cpp                (skip with SKIP_BUILD=1)
#   5. downloads the 3B model          (skip with SKIP_MODEL=1)
#
# Safe to run twice: each step checks whether it is already done.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LLAMA_DIR="${LLAMA_DIR:-$HOME/llama.cpp}"
LLAMA_TAG="b11744"
MODEL_DIR="${MODEL_DIR:-$HOME/models}"
MODEL_FILE="Llama-3.2-3B-Instruct-Q4_K_M.gguf"
# This URL worked on 2026-10-29. If the download fails, put the
# URL you used originally here (see commands_history.txt).
MODEL_URL="${MODEL_URL:-https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/$MODEL_FILE}"

say() { printf '\n== %s\n' "$*"; }

# 1. Build tools
if [ -z "${SKIP_APT:-}" ]; then
    say "Installing build tools (needs sudo)"
    sudo apt-get update
    sudo apt-get install -y build-essential cmake git python3 tmux fio time wget
fi

# 2. llama.cpp at the pinned tag
if [ ! -d "$LLAMA_DIR/.git" ]; then
    say "Cloning llama.cpp at $LLAMA_TAG"
    git clone --depth 1 --branch "$LLAMA_TAG" https://github.com/ggml-org/llama.cpp.git "$LLAMA_DIR"
else
    say "llama.cpp already cloned at $LLAMA_DIR"
fi

# 3. The pager
say "Installing the pager"
python3 "$REPO_DIR/pager/apply_pager_patch.py" --llama-dir "$LLAMA_DIR"

# 4. Build
if [ -z "${SKIP_BUILD:-}" ]; then
    say "Building llama-completion (a few minutes; run this inside tmux so a dropped connection does not kill it)"
    # Only the program the experiments use. Building every target fails since
    # 2026-11-17 in llama.cpp's web-UI asset step, which b11744 can't satisfy (D-71).
    (cd "$LLAMA_DIR" && cmake -B build && cmake --build build -j"$(nproc)" --target llama-completion)
fi

# 5. Model
if [ -z "${SKIP_MODEL:-}" ]; then
    mkdir -p "$MODEL_DIR"
    if [ -f "$MODEL_DIR/$MODEL_FILE" ]; then
        say "Model already downloaded"
    else
        say "Downloading the model (about 2 GB)"
        wget -O "$MODEL_DIR/$MODEL_FILE" "$MODEL_URL"
    fi
fi

say "Done. Test the pager with:"
cat <<EOF
cd $LLAMA_DIR
LLAMA_PAGER=1 ./build/bin/llama-completion -m $MODEL_DIR/$MODEL_FILE -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p "Hello"
EOF
