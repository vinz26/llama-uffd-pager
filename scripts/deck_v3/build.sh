#!/bin/bash
# Build results/presentation/deck_v3/llama_pager_15min.pptx from saved results (no inference runs).
# Needs: a python3 with matplotlib, numpy and Pillow (PYTHON), and node with pptxgenjs
# (NODE_MODULES = the node_modules folder that holds it).
# Optional: APPLY_THEME_JS = the pptx skill's apply_theme.js (writes the deck's theme colors);
#           VALIDATE_PY = the pptx skill's office/validate.py.
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=${PYTHON:-python3}
$PY scripts/deck_v3/prep_data.py
MPLCONFIGDIR=${MPLCONFIGDIR:-/tmp/mpl-deck} $PY scripts/deck_v3/make_charts.py
NODE_PATH=${NODE_MODULES:?set NODE_MODULES to the node_modules folder holding pptxgenjs} \
  APPLY_THEME_JS=${APPLY_THEME_JS:-} node scripts/deck_v3/build_deck.js
if [ -n "${VALIDATE_PY:-}" ]; then $PY "$VALIDATE_PY" results/presentation/deck_v3/llama_pager_15min.pptx; fi
