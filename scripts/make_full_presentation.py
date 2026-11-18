#!/usr/bin/env python3
"""Prepend Vineeta's design section to the evaluation; embed detailed notes."""
import json
import math
import re
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches

import make_evaluation_deck as ev

BASE = ev.BASE
OUT = BASE / "full_deck"
ASSETS = OUT / "assets"
T, R = ev.text, ev.rect
INK, BLUE, GREEN, ORANGE, MUTED = ev.INK, ev.BLUE, ev.GREEN, ev.ORANGE, ev.MUTED
PALE, TEAL, WARM = "EAF1F7", "E4F3EE", "FAEDE4"


def heading(title):
    return [T(.8,.55,14.5,.9,title,33,INK,True)]


def box(x,y,w,h,label,color=PALE,size=25,ink=INK):
    return [R(x,y,w,h,color), T(x+.22,y+.26,w-.44,h-.4,label,size,ink,True)]


def arrow(x,y,w=.7):
    return T(x,y,w,.6,"→",32,MUTED)


def design_specs():
    slides = {}
    slides[1] = [R(0,0,16,9,INK), R(.85,1.05,.95,.09,"79B9F5"),
        T(.85,1.65,14.3,1.8,"Layer-aware paging makes\nlimited memory go further",44,"FFFFFF",True),
        T(.85,4.25,5.4,1.5,"2.68×",82,"79B9F5",True),
        T(6.2,4.65,8.8,1.25,"faster decoding on 8B\nat a 50% weight budget",30,"FFFFFF",True),
        T(.85,6.55,14.3,.5,"Equal compute threads · Identical tested output",25,"D5E1EB"),
        T(.85,7.75,14.3,.45,"Vineeta  ·  Motivation & design     /     Smruthi  ·  Evaluation",19,"D5E1EB")]

    slides[2] = heading("A memory cap can turn decoding into disk I/O")
    slides[2] += [T(1.0,2.25,5.6,.6,"No memory cap",26,MUTED),
        T(1,3.1,5.6,1.2,"15.19",72,BLUE,True), T(1,4.6,5.6,.5,"tokens / second",26,MUTED),
        T(6.85,3.3,1.4,1.0,"→",65,MUTED),
        T(9.0,2.25,6,.6,"1.2-GiB cap",26,MUTED),
        T(9,3.1,6,1.2,"0.96",72,ORANGE,True), T(9,4.6,6,.5,"tokens / second",26,MUTED),
        R(.8,6.25,14.4,1.7,WARM),
        T(1.1,6.55,13.8,.65,"Early 3B test: roughly a model’s worth of reads per token",26,INK,True),
        T(1.1,7.3,13.8,.4,"Repeated weight loading dominates the capped run",22,MUTED)]

    slides[3] = heading("Repeated layer scans can evict the next useful data")
    slides[3] += [T(.8,2.1,2.2,.5,"Token t",24,INK,True),T(.8,4.15,2.2,.5,"Token t + 1",24,INK,True)]
    for row,y in enumerate([1.95,4.0]):
        for i in range(6):
            x=3.0+i*2.0
            slides[3] += box(x,y,1.45,1.1,f"L{i}",WARM if row and i==0 else PALE,25)
            if i<5: slides[3].append(arrow(x+1.5,y+.18,.5))
    slides[3] += [T(3,5.45,12.2,.55,"L0 is needed again — but its pages may already be evicted",25,ORANGE,True),
        R(.8,6.65,14.4,1.2,PALE),T(1.1,6.98,13.8,.65,"Default-path traces: ~17 model equivalents loaded in 18 passes",25,INK,True)]

    slides[4] = heading("Keep some layers; stream the rest ahead of use")
    for i in range(8):
        color=BLUE if i in [1,4,6] else GREEN if i in [0,2] else PALE
        slides[4] += box(.8+i*1.83,2.2,1.55,1.1,f"L{i}",color,26,"FFFFFF" if color in [BLUE,GREEN] else INK)
    slides[4] += [R(.85,3.8,.25,.25,BLUE),T(1.25,3.72,4.0,.5,"Retained across tokens",22,BLUE),
        R(6.15,3.8,.25,.25,GREEN),T(6.55,3.72,4.2,.5,"Streamed window",22,GREEN),
        R(11.4,3.8,.25,.25,PALE),T(11.8,3.72,3.6,.5,"Loaded later",22,MUTED)]
    slides[4] += box(.8,5.1,6.7,1.7,"CURRENT\nCompute with this layer",TEAL,26)
    slides[4] += box(8.2,5.1,7,1.7,"NEXT STREAMED LAYER\nLoad while computation runs",TEAL,26)
    slides[4] += [arrow(7.55,5.65),T(.8,7.55,14.4,.6,"Retain to avoid rereads. Prefetch to hide the remaining wait.",27,INK,True)]

    slides[5] = heading("Replace the weight mapping, preserve the computation")
    slides[5] += [T(.8,2.05,14.4,.5,"Default path",25,MUTED,True)]
    for x,w,label in [( .8,3.4,"Model file"),(4.9,5.1,"File-backed mmap"),(10.7,4.5,"Compute kernels")]:
        slides[5] += box(x,2.8,w,1.15,label,PALE,24)
    slides[5] += [arrow(4.3,3.0),arrow(10.1,3.0),T(.8,4.65,14.4,.5,"Pager path",25,BLUE,True)]
    for x,w,label in [(.8,3.4,"Model file"),(4.9,5.1,"Anonymous mapping"),(10.7,4.5,"Same kernels")]:
        slides[5] += box(x,5.4,w,1.15,label,TEAL,24)
    slides[5] += [arrow(4.3,5.6),arrow(10.1,5.6),T(4.9,6.9,5.6,.55,"userfaultfd supplies missing pages",20,GREEN,True),
        T(.8,7.95,14.4,.45,"Same tensor offsets · Original weight bytes · No repacked weight copy",24,INK,True)]

    slides[6] = heading("A fault becomes a large read, then computation resumes")
    slides[6][0]["size"] = 31
    steps=[("1", "Compute touches\nan absent page",PALE),
           ("2", "Kernel reports\nthe fault",PALE),
           ("3", "Worker reads\nup to 8 MiB",TEAL)]
    for i,(n,label,c) in enumerate(steps):
        x=.8+i*5.0
        slides[6] += [T(x,2.1,1,.6,n,34,BLUE,True)]+box(x,3.0,4.4,1.6,label,c,26)
        if i<2: slides[6].append(arrow(x+4.5,3.45,.5))
    slides[6] += box(.8,5.75,6.7,1.6,"4   UFFDIO_COPY\nInstall bytes into the mapping",TEAL,25)
    slides[6] += box(8.3,5.75,6.9,1.6,"5   Compute resumes\nThe blocked thread wakes",PALE,25)
    slides[6] += [arrow(7.55,6.25),T(.8,8.05,14.4,.4,"Aligned direct reads → worker buffer → registered pages",24,MUTED)]

    slides[7] = heading("A layer can occupy several pieces of the file")
    slides[7] += [T(.8,2.05,2.8,.5,"File order",25,INK,True)]
    for x,w,label,c in [(3.1,2.4,"L0",PALE),(5.65,3.2,"L1 · part A",TEAL),(9,2.4,"L2",PALE),(11.55,3.65,"L1 · part B",TEAL)]:
        slides[7] += box(x,1.9,w,1.1,label,c,24)
    slides[7] += [T(.8,3.65,3.4,.5,"Logical layer L1",25,GREEN,True),
        T(4.5,3.65,10.4,.6,"Part A + Part B  →  one layer, two file pieces",26,INK,True),
        R(.8,4.75,14.4,.025,"D6DFE7"),T(.8,5.25,5.2,.6,"At a piece boundary",25,INK,True)]
    for i in range(6):
        slides[7] += box(6.3+i*1.4,5.2,1.2,1.1,"" if i==2 else "4K",WARM if i==2 else PALE,20)
    slides[7] += [T(6.3,6.65,8.9,.7,"Keep shared pages; evict whole interior pages",22,ORANGE,True),
        T(.8,7.95,14.4,.45,"3B example: 28 logical layers → 29 file pieces",26,INK,True)]
    # Explicitly split the shared page between its two owners.
    slides[7] += [R(9.1,5.2,.6,1.1,GREEN),R(9.7,5.2,.6,1.1,BLUE),T(9.15,5.5,1.1,.4,"4K",20,"FFFFFF",True)]

    slides[8] = heading("Reserve runtime and streaming space before pinning")
    slides[8] += [T(.8,2.0,14.4,.6,"3B at 50%: 1128 MiB total cap",29,INK,True)]
    runtime=14.4*166/1128
    slides[8] += [R(.8,3.0,runtime,.85,"A4B1BD"),R(.8+runtime,3.0,14.4-runtime,.85,BLUE),
        T(.85,4.05,3.3,.5,"166 runtime",23,MUTED,True),T(5.3,4.05,9.9,.5,"962 weight budget",26,BLUE,True)]
    x=.8
    for value,c in [(308.2,"A4B1BD"),(453.1,BLUE),(122,GREEN),(78.7,"DCE4EA")]:
        w=14.4*value/962
        slides[8].append(R(x,5.1,w,1.0,c)); x+=w
    labels=[(.8,4.3,"308.2\nNon-layer tensors",MUTED),(5.7,5.5,"453.1\n8 retained layers",BLUE),
            (11.25,2.0,"122\nStreaming",GREEN),(13.5,1.8,"78.7\nSlack",MUTED)]
    for x,w,label,c in labels: slides[8].append(T(x,6.4,w,1.2,label,21,c,True))
    slides[8].append(T(.8,8.0,14.4,.5,"All values in MiB; the bars show planned capacity",22,MUTED))

    slides[9] = heading("One missing page signals that a layer has started")
    slides[9] += [T(.8,2.1,14.4,.5,"A streamed piece, loaded ahead",26,INK,True),
        R(.8,3.0,1.4,1.3,WARM), T(1.02,3.35,1.1,.7,"4 KiB",23,ORANGE,True),
        R(2.3,3.0,12.9,1.3,TEAL),T(2.65,3.35,12.2,.7,"Later pages are already present",30,GREEN,True),
        T(.8,4.65,14.4,.6,"Each streamed piece keeps its first whole page missing",25,ORANGE,True)]
    for i,label in enumerate(["Touch marker", "Advance window", "Queue next layer", "Supply the page"]):
        x=.8+i*3.75
        slides[9] += box(x,6.05,3.2,1.15,label,PALE,20)
        if i<3: slides[9].append(arrow(x+3.25,6.3,.5))
    slides[9].append(T(.8,8.0,14.4,.5,"A normal page fault reveals progress; eviction re-arms the marker",24,INK,True))

    slides[10] = heading("Load the next streamed layer while computation runs")
    slides[10] += [T(.8,2.1,2.8,.7,"Without\nprefetch",23,INK,True)]
    for x,w,label,c in [(3.7,2.3,"Load A",WARM),(6,2.9,"Compute A",PALE),(8.9,2.3,"Load B",WARM),(11.2,3.6,"Compute B",PALE)]:
        slides[10] += box(x,2.0,w,1.1,label,c,22)
    slides[10] += [T(.8,4.15,2.8,.7,"Compute",23,INK,True),T(.8,5.65,2.8,.7,"Pager I/O",23,GREEN,True)]
    slides[10] += box(3.7,4,4.9,1.1,"Compute A",PALE,25)+box(8.8,4,4.9,1.1,"Compute B",PALE,25)
    slides[10] += box(3.7,5.5,4.0,1.1,"Load B",TEAL,25)+box(8.8,5.5,4.0,1.1,"Load next",TEAL,25)
    slides[10] += [T(.8,7.3,14.4,.6,"Demand faults take priority; useful overlap depends on CPU and I/O",25,INK,True),
        T(.8,8.1,14.4,.4,"Conceptual schedule — block widths are not measured durations",20,MUTED)]

    slides[11] = heading("Correct bytes and bounded residency guide the design")
    cards=[("Original bytes", "Correct file offsets\nSafe shared pages\nEviction + refault",BLUE),
           ("Bounded residency", "Reserve runtime space\nRetain selected layers\nReclaim old streamed data",GREEN),
           ("Worker coordination", "Prioritize demand faults\nCheck resident pages\nCoordinate active loads",ORANGE)]
    for i,(title,body,c) in enumerate(cards):
        x=.8+i*5
        slides[11] += [R(x,2.15,4.4,4.4,PALE),R(x,2.15,4.4,.08,c),T(x+.25,2.6,3.9,.8,title,25,c,True),
            T(x+.25,3.85,3.9,2.0,body,21,INK)]
    slides[11] += [T(.8,7.45,14.4,.8,"Next: does the design improve real inference?",32,INK,True)]
    return slides


def read_design_notes():
    raw=(BASE/"vineeta_presenter_notes.md").read_text()
    pattern=re.compile(r"^## Slide (\d+) \| (.+?) \| (\d+) seconds\n",re.M)
    matches=list(pattern.finditer(raw)); slides=[]
    for i,m in enumerate(matches):
        body=raw[m.end():matches[i+1].start() if i+1<len(matches) else len(raw)].strip()
        script=re.search(r"### SAY\n(.+?)(?=\n### |\Z)",body,re.S)[1].strip()
        slides.append(dict(number=int(m[1]),title=m[2],seconds=int(m[3]),body=body,script=script,backup=False,speaker="Vineeta"))
    assert len(slides)==11 and sum(s["seconds"] for s in slides)==600
    return slides


def hints_backup():
    title="Kernel hints can also reduce rereads"
    specs=heading(title)
    specs += [T(.8,1.8,14.4,.55,"Weight-equivalent page-cache loads over 18 model passes",25,MUTED)]
    for x,model,default,hinted in [(1.0,"3B",17.9,10.2),(8.4,"8B",17.0,8.8)]:
        specs.append(T(x,2.65,6.5,.6,model+" · 50% weight budget",27,INK,True))
        for j,(label,value,c) in enumerate([("Default",default,ORANGE),("Sequential hint",hinted,BLUE)]):
            y=3.8+j*1.6
            specs += [T(x,y,6.4,.4,label,22,MUTED),R(x,y+.55,5.0*value/18,.5,c),T(x+5.15*value/18,y+.45,1.4,.5,str(value),23,c,True)]
    specs += [T(.8,7.35,14.4,.8,"Hints can preserve a subset of weights; the full comparison is unfinished",25,INK,True),
        T(.8,8.15,14.4,.4,"Short traced runs; these bars measure loads, not decoding speed",21,MUTED)]
    body="""### SAY
“This newer trace experiment shows why the hints comparison matters. Across eighteen passes, the default path loaded about seventeen to eighteen model equivalents. Sequential mapping advice reduced that to about ten for 3B and nine for 8B by retaining a subset of layers. This is evidence that kernel advice can help. It is not yet the completed repeated comparison of every hints strategy against the pager.”

### Walk through the bars
These are page-cache additions for the model inode, expressed relative to the model weight size, not a new throughput benchmark. All displayed runs use four compute threads, the 50% weight-budget setting, the short Hello prompt, and 16 generated tokens. The saved trace summary counts 18 passes including warm-up and prompt work. 3B is 17.9 versus 10.2 weight equivalents; 8B is 17.0 versus 8.8. The drop is about 43% and 48%, respectively, using rounded values. The y-equivalent metric is loads over the whole run, not reads per generated token. Values were rounded in the source summary.

### What the trace supports
The default cases showed essentially every layer being evicted between uses. With MADV_SEQUENTIAL, 15 of 28 layers in 3B and 14 of 32 in 8B were read only once. That shows a retained subset can arise through kernel advice as well as through the custom pager. The distribution is by file position, rather than the pager's spread across compute order. An additional 3B MADV_RANDOM run had similarly low loaded bytes but was much slower, illustrating that byte volume alone does not determine latency. Do not add it to this compact figure as a speed claim.

### Limits and next experiment
These are short single-run traces per displayed configuration, collected with bpftrace at 50-ms by 2-MiB resolution. Measured tracing overhead varied from roughly 3% to 27% across the saved cases. Their absolute latencies should not be spliced into E9's chart. Page-cache additions are also not interchangeable with every other experiment's whole-process read counter. The complete E14 repeated comparison is not present in the saved snapshot used for this deck. It includes whole-mapping hints, pinning, layer-aware streaming, a callback-only control, and pager configurations. That is the experiment needed before claiming userfaultfd adds value over a simpler hints policy.

### Likely questions
Does this invalidate the old speedup? No: the historical comparison remains a measured result against its stated baseline. It narrows the conclusion, because a stronger baseline could reduce the incremental benefit. Does the trace prove an exact kernel-policy explanation? No. The source-based hypothesis in the project notes was not verified on this kernel. State observed residency and loads, not an unverified internal cause.

### Sources
results/e13_evict_trace/summary.txt; decisions.md D-72 and D-73; results/e14_hints. New evidence kept separate from the historical evaluation graphs.
"""
    return specs,dict(number=26,title=title,seconds=0,body=body,script="",backup=True,speaker="Either presenter")


def overview(images,slides,path):
    sheet=Image.new("RGB",(1920,math.ceil(len(images)/3)*395),"#"+ev.BG)
    draw=ImageDraw.Draw(sheet)
    for i,(im,s) in enumerate(zip(images,slides)):
        x,y=(i%3)*640,(i//3)*395
        sheet.paste(im.resize((640,360),Image.Resampling.LANCZOS),(x,y))
        draw.text((x+10,y+367),f"{s['number']:02d}  {s['speaker']}"+(" [BACKUP]" if s["backup"] else ""),fill="#"+INK)
    sheet.save(path)


def main():
    OUT.mkdir(exist_ok=True); ASSETS.mkdir(exist_ok=True)
    slides=read_design_notes(); specs=design_specs(); chart_ids={}
    evaluation=ev.read_notes()
    for s in evaluation:
        local=s["number"]; s["number"]=local+11; s["speaker"]="Smruthi"
        s["body"]=s["body"].replace(
            "This deck is the evaluation half, not a replacement for Vineeta's architecture slides. If you merge it into a shared deck, put it immediately after the implementation section. You can omit this title slide and use the same spoken handoff on the experimental-setup slide if the combined presentation already has a section divider.",
            "This is the handoff after Vineeta's motivation and design slides. Smruthi presents slides 12–22 for ten minutes; slides 23–26 are optional backups. The ablation appears once, in this evaluation section.")
        s["body"]=s["body"].replace(" If the presentation continues with Vineeta, replace this with the agreed handoff.", "")
        if local in ev.CHARTS: chart_ids[s["number"]]=ev.CHARTS[local]
        else: specs[s["number"]]=ev.custom_slides()[local]
        slides.append(s)
    specs[26],backup=hints_backup(); slides.append(backup)
    # Use the exact visible title for the one shortened design heading.
    slides[8]["title"]="One missing page signals that a layer has started"
    slides[10]["title"]="Correct bytes and bounded residency guide the design"
    prs=Presentation(); prs.slide_width=Inches(16); prs.slide_height=Inches(9)
    prs.core_properties.title="Layer-aware paging for memory-constrained LLM inference"
    prs.core_properties.subject="Vineeta: motivation and design; Smruthi: evaluation and conclusions"
    prs.core_properties.author="Vineeta and Smruthi"
    imgs=[]; manifest=[]
    for s in slides:
        n=s["number"]; s["body"]="Presenter: "+s["speaker"]+"\n\n"+s["body"]
        slide=prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid(); slide.background.fill.fore_color.rgb=RGBColor.from_string(ev.BG)
        if n in chart_ids:
            png=BASE/(chart_ids[n]+".png")
            slide.shapes.add_picture(str(png),0,0,width=prs.slide_width,height=prs.slide_height)
        else:
            png=ASSETS/f"slide_{n:02d}.png"
            for shape in specs[n]:
                assert shape['x']>=0 and shape['y']>=0
                assert shape['x']+shape['w']<=16.01 and shape['y']+shape['h']<=9.01
            ev.add_specs(slide,specs[n]); ev.render_specs(specs[n],png)
        ev.add_specs(slide,[T(15.25,8.65,.5,.2,str(n),10,"A9BDD0" if n in [1,12] else MUTED)])
        slide.notes_slide.notes_text_frame.text=ev.plain_notes(s)
        if s["backup"]: slide._element.set("show","0")
        with Image.open(png) as im: imgs.append(im.convert("RGB"))
        manifest.append(dict(number=n,title=s["title"],speaker=s["speaker"],seconds=s["seconds"],backup=s["backup"],
                             image=str(png.relative_to(ev.ROOT)),speaker_notes=ev.plain_notes(s)))
    path=OUT/"llama_pager_complete.pptx"; prs.save(path)
    reopened=Presentation(path)
    assert len(reopened.slides)==26
    assert sum(s['seconds'] for s in slides if s['speaker']=="Vineeta")==600
    assert sum(s['seconds'] for s in slides if s['speaker']=="Smruthi")==600
    for slide,s in zip(reopened.slides,slides):
        assert slide.notes_slide.notes_text_frame.text==ev.plain_notes(s)
        assert (slide._element.get("show")=="0")==s["backup"]
    imgs[0].save(OUT/"llama_pager_complete.pdf",save_all=True,append_images=imgs[1:],resolution=160)
    imgs[0].save(OUT/"vineeta_first_half.pdf",save_all=True,append_images=imgs[1:11],resolution=160)
    overview(imgs,slides,OUT/"deck_overview.png")
    overview(imgs[:11],slides[:11],OUT/"vineeta_overview.png")
    ev.OUT=OUT; ev.notes_pdf(slides)
    (OUT/"slides_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    notes=["# Complete presentation — detailed presenter notes", "", "22 main slides / 20 minutes, followed by four hidden backups. Only SAY is timed.", ""]
    for s in slides:
        notes += [f"## Slide {s['number']} | {s['title']} | {s['seconds']} seconds", "", s["body"], ""]
    (OUT/"presenter_notes.md").write_text("\n".join(notes))
    for speaker in ["Vineeta","Smruthi"]:
        script=[f"# {speaker} — 10-minute rehearsal script", "", "Timing restarts at the beginning of this presenter's section.", ""]
        clock=0
        for s in slides:
            if s["speaker"]!=speaker or s["backup"]: continue
            end=clock+s["seconds"]
            script += [f"## {s['number']}. {s['title']} ({clock//60}:{clock%60:02d}–{end//60}:{end%60:02d})", "", s["script"], ""]
            clock=end
        (OUT/f"{speaker.lower()}_rehearsal_script.md").write_text("\n".join(script))
    (OUT/"README.md").write_text("""# Complete presentation

- `llama_pager_complete.pptx`: 26 slides with real, detailed presenter notes embedded on every slide.
- Slides 1–11: Vineeta, motivation and design, 10 minutes.
- Slides 12–22: Smruthi, evaluation and conclusions, 10 minutes.
- Slides 23–26: hidden backups (read size, worker count, disk-read grid, newer kernel-hints trace).
- `llama_pager_complete.pdf`: slide preview including backups.
- `vineeta_first_half.pdf` and `vineeta_overview.png`: review Vineeta's added section.
- `presenter_notes.pdf` / `.md`: detailed preparation, scripts, explanations, Q&A and sources.
- `vineeta_rehearsal_script.md` / `smruthi_rehearsal_script.md`: only the timed passages.
- `slides_manifest.json`: structured content and full notes.

The first section uses editable text and native shapes. Evaluation graphs retain their checked high-resolution images. No source footers or redundant subtitles have been added. Necessary experiment conditions remain visible where they are required to interpret a claim. The measured ablation appears once, in Smruthi's section.

Current evidence: E12 validates the source split with 36 matching saved outputs; E13 demonstrates default-path rereading and that mapping hints can reduce loads; the hints baseline is implemented, but the full E14 comparison was incomplete in the saved snapshot when this deck was built. These newer findings are explained in notes and the hints backup, without merging sessions into historical charts. Building slides did not run inference experiments.

Google Slides: this build is a local PowerPoint file prepared for import, not a live Google Slides presentation. A connected Google Drive/Slides integration is not available in this session. Import the PPTX and check its notes and hidden-slide behavior after conversion. Local notes have been reopened and verified against the prepared text; Google conversion has not been checked.
""")
    with zipfile.ZipFile(OUT/"complete_deck_with_notes.zip","w",zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.iterdir()):
            if p.is_file() and p.suffix!=".zip": z.write(p,p.name)
    print(json.dumps(dict(slides=len(slides),main_slides=22,backup_slides=4,
        vineeta_seconds=600,smruthi_seconds=600,notes_words=sum(len(s['body'].split()) for s in slides),
        vineeta_script_words=sum(len(s['script'].split()) for s in slides[:11]),output=str(path)),indent=2))


if __name__=="__main__":
    main()
