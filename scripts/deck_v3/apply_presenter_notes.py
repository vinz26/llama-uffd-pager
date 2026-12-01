#!/usr/bin/env python3
"""Embed the authoritative Markdown notes in the deck, preserving slide content."""
import re
import shutil
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("presenter_notes.md")
OUT = ROOT / "results/presentation/deck_v3"
DECK = OUT / "llama_pager_15min.pptx"
NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


def main():
    sections = re.split(r"^## Slide (\d+) — [^\n]+\n", SOURCE.read_text(), flags=re.M)
    notes = {int(sections[i]): sections[i + 1].strip() for i in range(1, len(sections), 2)}
    with ZipFile(DECK) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
    slide_count = sum(bool(re.fullmatch(r"ppt/slides/slide\d+\.xml", i.filename)) for i, _ in entries)
    if set(notes) != set(range(1, slide_count + 1)):
        raise ValueError("Notes must cover every slide exactly once")
    updated = []
    seen = set()
    for info, data in entries:
        match = re.fullmatch(r"ppt/notesSlides/notesSlide(\d+)\.xml", info.filename)
        if match:
            number = int(match[1])
            root = ET.fromstring(data)
            bodies = [shape.find("p:txBody", NS) for shape in root.findall(".//p:sp", NS)
                      if (ph := shape.find(".//p:ph", NS)) is not None and ph.get("type") == "body"]
            if len(bodies) != 1 or bodies[0] is None:
                raise ValueError(f"Slide {number} needs exactly one notes body")
            body = bodies[0]
            for paragraph in list(body.findall("a:p", NS)):
                body.remove(paragraph)
            for line in notes[number].splitlines():
                paragraph = ET.SubElement(body, f"{{{NS['a']}}}p")
                run = ET.SubElement(paragraph, f"{{{NS['a']}}}r")
                ET.SubElement(run, f"{{{NS['a']}}}t").text = line
            data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            seen.add(number)
        updated.append((info, data))
    if seen != set(notes):
        raise ValueError("Deck has missing notes slides")
    with tempfile.NamedTemporaryFile(dir=OUT, suffix=".pptx", delete=False) as temp:
        temp_path = Path(temp.name)
    try:
        with ZipFile(temp_path, "w") as archive:
            for info, data in updated:
                archive.writestr(info, data)
        with ZipFile(temp_path) as archive:
            if archive.testzip() is not None:
                raise ValueError("Invalid PPTX archive")
        temp_path.replace(DECK)
    finally:
        temp_path.unlink(missing_ok=True)
    shutil.copyfile(SOURCE, OUT / "presenter_notes.md")
    print(f"Embedded presenter notes for {len(notes)} slides in {DECK}")


if __name__ == "__main__":
    main()
