# Complete presentation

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

Google Slides: this build is a local PowerPoint file prepared for import, not a live Google Slides presentation. A connected Google Drive/Slides integration was not available when this deck was built. Import the PPTX and check its notes and hidden-slide behavior after conversion. Local notes have been reopened and verified against the prepared text; Google conversion has not been checked.
