# Evaluation slide deck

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
