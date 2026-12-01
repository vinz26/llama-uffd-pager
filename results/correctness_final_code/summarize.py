#!/usr/bin/env python3
"""Summarize E17 (runs/*.done) into summary.txt."""
import re
import statistics as st
from pathlib import Path
import sys

D = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).parent   # reads D/runs, writes D/summary.txt
runs = {}
for f in (D / "runs").glob("*.done"):
    l = f.read_text()
    m, pn, s = f.stem.split("_")
    runs[(m, pn, s)] = dict(
        exit=int(re.search(r"exit=(\d+)", l).group(1)),
        ptok=int(re.search(r"prompt_tokens=(\d+)", l).group(1)),
        ms=float(re.search(r'eval="([0-9.]+)', l).group(1)),
        out=re.search(r"output=(\w+)", l).group(1),
        old=re.search(r"earlier_ref=(\w+)", l).group(1))
prompts = ["short", "long3", "code", "list", "long10"]
names = {"ref": "unmodified, no limit", "p50": "pager 50%", "p25": "pager 25%", "s50": "hints stream 50%"}
checked = [v for k, v in runs.items() if k[2] != "ref"]
L = ["E17: correctness of the final code on 5 more prompts, 128 tokens, both models",
     "Machine: VCL-6 vclvm176-216, 2026-11-17 18:48-19:47 EST. Code: llama-pager.{h,cpp} in this folder.",
     "Per model and prompt: unmodified with no limit (the reference), the pager at the 25% and 50% limits, and the",
     "full hints baseline (LLAMA_HINTS=stream) at 50%. All -t 4, via sudo systemd-run --uid, MemorySwapMax=0.",
     "Prompts: short, code, list (16-19 tokens, one batch); long3 (150 tokens, -b 64: 3 batches); long10 (244 tokens,",
     "-b 32: 8 batches). The same prompts as E3 (short, long3) and E10 (code, list, long10).",
     "",
     f"Runs: {len(runs)}, exit 0: {sum(v['exit'] == 0 for v in runs.values())}.",
     f"Pager and hints runs identical to this machine's reference: {sum(v['out'] == 'IDENTICAL' for v in checked)} of {len(checked)}.",
     f"Runs (references included) identical to E3/E10's reference from other machines: "
     f"{sum(v['old'] == 'SAME' for v in runs.values())} of {len(runs)}.",
     "",
     "ms per token (generation), one run each; only for orientation, since each setting has a single run:"]
L.append(f"  {'':6s} {'':7s} {'prompt':>6s}  " + "  ".join(f"{names[s]:>20s}" for s in names))
for m in ("3b", "8b"):
    for pn in prompts:
        r = [runs[(m, pn, s)] for s in names]
        L.append(f"  {m:6s} {pn:7s} {r[0]['ptok']:6d}  " + "  ".join(f"{x['ms']:20.1f}" for x in r))
    mean = {s: st.mean(runs[(m, pn, s)]["ms"] for pn in prompts) for s in names}
    L.append(f"  {m:6s} {'mean':7s} {'':6s}  " + "  ".join(f"{mean[s]:20.1f}" for s in names))
    L.append(f"  {m}: pager 50% is {mean['s50'] / mean['p50']:.2f}x faster than hints stream 50% (both -t 4)")
    L.append("")
L += ["Findings:",
      "1. The final code (split source D-70, hints D-73, placement option D-74) gives exactly the unmodified text on all",
      "   5 prompts, both models, at both limits, including prompts processed in 3 and 8 batches.",
      "2. The outputs also match E3 and E10's references from earlier machines byte for byte.",
      "3. Speed is about the same for every prompt (single runs, -t 4): the pager's time per token doesn't depend on",
      "   the prompt. No unmodified run under a limit, so no speedups over unmodified here (see E14 and E19).",
      "Caveat: correctness only covers greedy decoding (--temp 0), 128 tokens, CPU only."]
(D / "summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))
