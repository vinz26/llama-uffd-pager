#!/usr/bin/env python3
"""Build the evaluation deck with embedded notes and a portable slide manifest.

Requires python-pptx, matplotlib, numpy, Pillow. No remote writes are performed.
Input: results/presentation/presenter_notes.md and previously generated graphs.
Output: results/presentation/deck/{PPTX, PDF, preview, manifest, README, ZIP}.
"""
import json
import re
import textwrap
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "results/presentation"
OUT = BASE / "deck"
ASSETS = OUT / "assets"
NOTES = BASE / "presenter_notes.md"
BG, INK, MUTED = "FCFCFB", "172B3A", "566574"
BLUE, ORANGE, GREEN = "2475C5", "C85B28", "15856B"

CHARTS = {
    3: "08_correctness_memory", 4: "01_performance_memory", 5: "02_disk_traffic_e9",
    6: "03_feature_ablation", 7: "04_compute_threads", 8: "05_storage_bandwidth",
    9: "06_huge_pages", 10: "07_no_limit_variability", 12: "09_backup_read_size",
    13: "10_backup_worker_count", 14: "11_backup_disk_reads_grid",
}


def text(x, y, w, h, value, size=24, color=INK, bold=False):
    return dict(type="text", x=x, y=y, w=w, h=h, text=value, size=size, color=color, bold=bold)


def rect(x, y, w, h, color):
    return dict(type="rect", x=x, y=y, w=w, h=h, color=color)


def custom_slides():
    cover = [
        rect(0,0,16,9,INK), rect(.85,2.0,.95,.09,"79B9F5"),
        text(.85,2.6,14.3,1.2,"Does the pager deliver?",52,"FFFFFF",True),
    ]
    for i,label in enumerate(["Correct output", "Faster decoding", "Where it helps"]):
        x=.85+i*4.85
        cover += [rect(x,5.3,4.5,.025,"506A7E"), text(x,5.75,4.5,.7,label,25,"D5E1EB")]

    setup = [text(.8,.55,14.5,.85,"Three systems, tested under the same memory cap",34,INK,True),
             rect(.8,2.05,6.9,3.7,"F0F4F7"), rect(8.0,2.05,7.2,3.7,"F0F4F7"),
             text(1.1,2.35,6.3,.45,"Models and machine",20,BLUE,True),
             text(1.1,3.1,6.3,2.1,"3B and 8B Llama models\nQ4_K_M · CPU only\n4-vCPU Linux VM\nUnmodified / swap / pager",25),
             text(8.3,2.35,6.6,.45,"Run conditions",20,BLUE,True),
             text(8.3,3.1,6.6,2.1,"Cold guest cache before each run\nGreedy output checked byte for byte\nSwap enabled only for swap runs\nRepeated runs; error bars show SD",22),
             rect(.8,6.35,14.4,1.6,"EAF1F7"),
             text(1.1,6.65,13.8,.55,"Total cap = weight budget + runtime headroom",29,INK,True),
             text(1.1,7.35,13.8,.4,"8B at 50%: 2346 MiB + 179 MiB = 2525 MiB",23,MUTED)]

    conclusion = [text(.8,.55,14.5,.85,"Layer-aware paging helps when memory is tight",34,INK,True)]
    claims = [("01", "2.68× faster at equal threads", "8B at a 50% weight budget;\n3.15× after tuning compute threads."),
              ("02", "35–40% fewer bytes read", "Keeping layers resident reduces rereads.\nPrefetching helps hide the remaining wait."),
              ("03", "The benefit has limits", "Slower storage reduces the speedup.\nHuge pages gave no inference gain here.")]
    for i,(n,h,b) in enumerate(claims):
        y=2.15+i*1.65
        conclusion += [text(.8,y,.65,.6,n,26,BLUE,True), text(1.6,y,7.7,.5,h,25,INK,True),
                       text(1.6,y+.57,7.7,.85,b,20,MUTED)]
    conclusion += [rect(10,2.05,5.2,4.55,"F3EDE7"),
                   text(10.3,2.4,4.6,.5,"Limits of the evidence",21,ORANGE,True),
                   text(10.3,3.25,4.6,2.6,"VM-only measurements\nTwo models; limited workloads\nHints comparison unfinished",21,INK),
                   text(.8,7.6,14.4,.8,"Next: finish the hints comparison and test on a physical SSD.",25,INK,True)]
    return {1:cover,2:setup,11:conclusion}


def read_notes():
    raw = NOTES.read_text()
    pattern = re.compile(r"^## Slide (\d+) \| (.+?) \| (\d+) seconds\n", re.M)
    matches = list(pattern.finditer(raw))
    metadata=json.loads((BASE/"figure_metadata.json").read_text())
    custom_titles={1:"Does the pager deliver?",2:"Three systems, tested under the same memory cap",
                   11:"Layer-aware paging helps when memory is tight"}
    slides=[]
    for i,m in enumerate(matches):
        body=raw[m.end():matches[i+1].start() if i+1<len(matches) else len(raw)].strip()
        script=re.search(r"### SAY\n(.+?)(?=\n### |\Z)",body,re.S)
        assert script
        number=int(m[1])
        title=custom_titles.get(number,m[2])
        if number in CHARTS:
            info=metadata[CHARTS[number]]
            title=info["title"]
            body += "\n\n### Measurement details retained off-slide\n"+info["context"]+"\n\n"+info["measurement_notes"]
            body += "\n\nSource files: "+"; ".join(info["sources"])
        slides.append(dict(number=number,title=title,seconds=int(m[3]),
                           body=body,script=script[1].strip(),backup=int(m[1])>11))
    assert len(slides)==14 and sum(s["seconds"] for s in slides)==600
    assert all(len(s["body"].split())>250 for s in slides)
    return slides


def add_specs(slide,specs):
    for s in specs:
        if s["type"]=="rect":
            shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(s["x"]),Inches(s["y"]),Inches(s["w"]),Inches(s["h"]))
            shape.fill.solid(); shape.fill.fore_color.rgb=RGBColor.from_string(s["color"])
            shape.line.fill.background()
        else:
            shape=slide.shapes.add_textbox(Inches(s["x"]),Inches(s["y"]),Inches(s["w"]),Inches(s["h"]))
            tf=shape.text_frame
            tf.word_wrap=False
            tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
            for i,line in enumerate(s["text"].split("\n")):
                p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
                p.text=line; p.font.name="Arial"; p.font.size=Pt(s["size"])
                p.font.bold=s["bold"]; p.font.color.rgb=RGBColor.from_string(s["color"])
                p.line_spacing=Pt(s["size"]*1.18)
                p.space_before=Pt(0); p.space_after=Pt(0)


def render_specs(specs,path):
    fig=plt.figure(figsize=(16,9),facecolor="#"+BG)
    ax=fig.add_axes([0,0,1,1]); ax.set_xlim(0,16); ax.set_ylim(9,0); ax.axis("off")
    for s in specs:
        if s["type"]=="rect":
            ax.add_patch(Rectangle((s["x"],s["y"]),s["w"],s["h"],facecolor="#"+s["color"],edgecolor="none"))
        else:
            ax.text(s["x"],s["y"],s["text"],va="top",fontsize=s["size"],color="#"+s["color"],
                    weight="bold" if s["bold"] else "normal",family="DejaVu Sans",linespacing=1.22)
    fig.savefig(path,dpi=160); plt.close(fig)


def plain_notes(s):
    timing=f"TARGET: {s['seconds']} seconds" if s["seconds"] else "BACKUP: use only if asked, or in the extended talk"
    body=re.sub(r"^### (.+)$",lambda m:m[1].upper(),s["body"],flags=re.M)
    return f"SLIDE {s['number']}: {s['title']}\n{timing}\n\nOnly SAY is the timed script. The remaining sections are detailed preparation and Q&A notes.\n\n{body}"


def notes_pdf(slides):
    # Portable full notes for rehearsal, independent of any slide software.
    with PdfPages(OUT/"presenter_notes.pdf") as pdf:
        for s in slides:
            text_lines=[]
            for paragraph in plain_notes(s).splitlines():
                text_lines.extend(textwrap.wrap(paragraph,width=98,break_long_words=False) if paragraph else [""])
            pages=[text_lines[i:i+54] for i in range(0,len(text_lines),54)]
            for i,lines in enumerate(pages):
                fig=plt.figure(figsize=(8.5,11),facecolor="white")
                fig.text(.07,.965,f"Slide {s['number']:02d} · {s['title']}",fontsize=12,weight="bold",va="top",color="#"+INK)
                fig.text(.07,.925,"\n".join(lines),fontsize=9.5,va="top",linespacing=1.35,color="#"+INK)
                fig.text(.07,.035,f"Preparation notes · {i+1}/{len(pages)} for this slide",fontsize=9,color="#"+MUTED)
                pdf.savefig(fig); plt.close(fig)


def main():
    OUT.mkdir(parents=True,exist_ok=True); ASSETS.mkdir(exist_ok=True)
    slides=read_notes(); specs=custom_slides()
    prs=Presentation(); prs.slide_width=Inches(16); prs.slide_height=Inches(9)
    prs.core_properties.title="Layer-aware paging — evaluation and conclusions"
    prs.core_properties.subject="Smruthi's evaluation section; 10-minute main talk plus backups"
    prs.core_properties.author="Smruthi Bangalore Thandava Murthy"
    prs.core_properties.keywords="llama.cpp,userfaultfd,paging,evaluation,CSC 501"
    manifest=[]; preview_paths=[]
    for s in slides:
        slide=prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid(); slide.background.fill.fore_color.rgb=RGBColor.from_string(BG)
        if s["number"] in CHARTS:
            png=BASE/(CHARTS[s["number"]]+".png")
            assert png.exists()
            slide.shapes.add_picture(str(png),0,0,width=prs.slide_width,height=prs.slide_height)
        else:
            add_specs(slide,specs[s["number"]])
            png=ASSETS/f"slide_{s['number']:02d}.png"
            render_specs(specs[s["number"]],png)
        # Small editable slide number, outside the figure's source text.
        add_specs(slide,[text(15.25,8.65,.5,.2,str(s["number"]),10,"A9BDD0" if s["number"]==1 else MUTED)])
        notes=plain_notes(s)
        slide.notes_slide.notes_text_frame.text=notes
        if s["backup"]:
            slide._element.set("show","0")
        preview_paths.append(png)
        manifest.append(dict(number=s["number"],title=s["title"],seconds=s["seconds"],backup=s["backup"],
                             image=str(png.relative_to(ROOT)),speaker_notes=notes))
    path=OUT/"llama_pager_evaluation.pptx"
    prs.save(path)
    # Reopen and verify actual embedded notes, rather than only the source markdown.
    reopened=Presentation(path)
    assert len(reopened.slides)==len(slides)
    for slide,s in zip(reopened.slides,slides):
        assert slide.notes_slide.notes_text_frame.text==plain_notes(s)
        assert (slide._element.get("show")=="0")==s["backup"]
    imgs=[]
    for p in preview_paths:
        with Image.open(p) as im: imgs.append(im.convert("RGB"))
    imgs[0].save(OUT/"llama_pager_evaluation.pdf",save_all=True,append_images=imgs[1:],resolution=160)
    # Contact sheet for visual review, including backup slides.
    sheet=Image.new("RGB",(1920,5*395),"#"+BG); draw=ImageDraw.Draw(sheet)
    for i,(im,s) in enumerate(zip(imgs,slides)):
        x,y=(i%3)*640,(i//3)*395
        sheet.paste(im.resize((640,360),Image.Resampling.LANCZOS),(x,y))
        draw.text((x+10,y+367),f"{s['number']:02d}  {s['title']}"+(" [BACKUP]" if s["backup"] else ""),fill="#"+INK)
    sheet.save(OUT/"deck_overview.png")
    notes_pdf(slides)
    (OUT/"slides_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    expanded_notes=["# Evaluation presenter notes", "", "The visible slides are intentionally concise. Full sources and measurement details are kept here and in the embedded notes.", ""]
    for s in slides:
        expanded_notes += [f"## Slide {s['number']} | {s['title']} | {s['seconds']} seconds", "", s["body"], ""]
    (OUT/"presenter_notes.md").write_text("\n".join(expanded_notes))
    rehearsal=["# Ten-minute speaking script", "", "Use this for rehearsal. The full notes are embedded in the PPTX and included separately. Backups are not part of the 10-minute clock.", ""]
    clock=0
    for s in slides:
        if s["backup"]: continue
        end=clock+s["seconds"]
        rehearsal += [f"## {s['number']}. {s['title']} ({clock//60}:{clock%60:02d}–{end//60}:{end%60:02d})", "", s["script"], ""]
        clock=end
    (OUT/"rehearsal_script.md").write_text("\n".join(rehearsal))
    readme="""# Evaluation slide deck

This deck is Smruthi's evaluation section after Vineeta's design section.

- **llama_pager_evaluation.pptx**: 14 slides, with full speaker notes embedded on every slide. Slides 1–11 target 10 minutes; 12–14 are marked hidden backups in PowerPoint.
- **llama_pager_evaluation.pdf**: slide-only preview, including backups; this does not contain the speaker notes.
- **presenter_notes.pdf / .md**: complete detailed preparation notes, calculations, figure walkthroughs, caveats, Q&A, and transitions.
- **rehearsal_script.md**: only the timed speaking passages, in slide order.
- **deck_overview.png**: contact sheet.
- **slides_manifest.json**: structured slides and full notes for creating the native Google Slides version when access is available.

## Google Slides status

This local build does not create or upload a Google Slides file. Direct creation requires a connected Google Drive/Slides integration. The PPTX is prepared for import into Google Slides; inspect the converted speaker notes and backup-slide behavior after import. The local PPTX's notes have been reopened and verified byte for byte against the prepared text. Google conversion has not been verified here.

The three introductory/concluding slides have editable text and shapes. The charts are high-resolution images to preserve their checked labels, scales, and uncertainty display. Full speaker notes are real notes, not text printed on the audience-facing slide. This deck uses the saved experiments; it does not claim to benchmark the current refactored pager source.

The revised visual layout removes slide subtitles, source footers, and repeated takeaway sentences. Headings state the result; graphs occupy more space. Sources, repetition counts, and measurement qualifications are retained in the embedded notes. The original deck is archived at ../previous/evaluation_deck_before_cleanup.zip.

## Reproduce

Requires python-pptx, matplotlib, numpy, and Pillow. From the repository root:

```bash
MPLCONFIGDIR=/tmp/llama-pager-mpl python3 scripts/make_evaluation_deck.py
```

The graph generator and chart source data are documented in ../README.md. The notes' source is ../presenter_notes.md. Existing application code and original experiment results are not modified by this deck generator.
"""
    (OUT/"README.md").write_text(readme)
    files=["llama_pager_evaluation.pptx","llama_pager_evaluation.pdf","presenter_notes.pdf","presenter_notes.md",
           "rehearsal_script.md","deck_overview.png","slides_manifest.json","README.md"]
    with zipfile.ZipFile(OUT/"evaluation_deck_with_notes.zip","w",zipfile.ZIP_DEFLATED) as z:
        for f in files:z.write(OUT/f,arcname=f)
    words=sum(len(s["body"].split()) for s in slides)
    spoken=sum(len(s["script"].split()) for s in slides if not s["backup"])
    print(f"Created {len(slides)} slides; notes verified on all slides; main duration {clock}s.")
    print(f"Detailed notes: {words} words. Main speaking script: {spoken} words.")
    print(path)


if __name__=="__main__":main()
