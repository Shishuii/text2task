#!/usr/bin/env bash
# prep assets and numbers, build the pptx, validate, render previews to deck/render
set -euo pipefail
cd "$(dirname "$0")/.."
S=${PPTX_SKILL:?set PPTX_SKILL to the pptx skill directory (scripts/office, scripts/apply_theme.js)}
P=${PYQA:-$HOME/anaconda3/envs/py11/bin/python}
.venv/bin/python deck/prep.py > /dev/null
cd deck
NODE_PATH=$PWD/node_modules node diagrams/build_diagrams.js > /dev/null   # architecture and flow diagrams
$P diagrams/render.py > /dev/null                                       # HTML to assets/diagram_*.png
PPTX_SKILL=$S NODE_PATH=$PWD/node_modules node build_deck.js
$P $S/scripts/office/validate.py Text_2_Task_submission.pptx | tail -1
mkdir -p render && cd render && rm -f slide-*.jpg
$P $S/scripts/office/soffice.py --headless --convert-to pdf ../Text_2_Task_submission.pptx > /dev/null 2>&1
pdftoppm -jpeg -r 80 Text_2_Task_submission.pdf slide
