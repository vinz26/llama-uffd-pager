#!/bin/bash
# Prepare a fresh VCL VM (vclvm177-159) for E9: tools, llama.cpp + pager, both models.
set -euo pipefail
REPO=/mnt/ncsudrive/v/vbhujle/OS_project
date
sudo apt-get -o DPkg::Lock::Timeout=1800 update
sudo apt-get -o DPkg::Lock::Timeout=1800 install -y build-essential cmake git python3 tmux fio time wget
cd "$REPO" && SKIP_APT=1 bash setup.sh
F=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
[ -f ~/models/$F ] || wget -q -O ~/models/$F https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF/resolve/main/$F
cd ~/models && sha256sum -c <(grep -E "gguf$" "$REPO/results/models_sha256.txt")
# avahi used ~33% CPU on this VM at idle; stop it so it doesn't skew timings
sudo systemctl stop avahi-daemon.socket avahi-daemon || true
date
echo PREP DONE
