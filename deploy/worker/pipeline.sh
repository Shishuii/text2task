#!/usr/bin/env bash
# Server pipeline, run inside the vtf-worker pod (no Claude usage: the model under test is the
# open-weight model served by vLLM in the same namespace).
#   1. build every library generator, 200 scenes x levels 0-2 (the 3D build doubles as its
#      200-per-level contract pass-rate run)
#   2. calibrate: evaluate every task with the server model and check the difficulty ladder
#   3. blind baseline on level 2, reports and contact sheets
set -u
cd /data/vtf
M=${MODEL:-Qwen/Qwen3-VL-30B-A3B-Instruct-FP8}
OUT=${OUT:-/data/library}
LOG=/data/logs
mkdir -p "$LOG"
echo "start $(date -u)" > "$LOG/progress"

python -m vtf.generators.library build-all analog_gauge gauge_panel log_bar_chart \
  --n 200 --levels 0 1 2 --out "$OUT" --workers 8 > "$LOG/build2d.log" 2>&1
echo "2d built $(date -u)" >> "$LOG/progress"

# GPU work on the 2D sets runs while the CPU renders the 3D set
(
  for g in analog_gauge gauge_panel log_bar_chart; do
    python -m vtf.harness.calibrate --generator "$g" --client openai --model "$M" --out "$OUT" \
      --concurrency 32 > "$LOG/calib_$g.log" 2>&1
    echo "calibrated $g $(date -u)" >> "$LOG/progress"
  done
) &

VTF_BLENDER_THREADS=2 python -m vtf.generators.library build-all gauge_3d \
  --n 200 --levels 0 1 2 --out "$OUT" --workers 14 > "$LOG/build3d.log" 2>&1
echo "3d built $(date -u)" >> "$LOG/progress"
wait
python -m vtf.harness.calibrate --generator gauge_3d --client openai --model "$M" --out "$OUT" \
  --concurrency 32 > "$LOG/calib_gauge_3d.log" 2>&1
echo "calibrated gauge_3d $(date -u)" >> "$LOG/progress"

for g in analog_gauge gauge_panel log_bar_chart gauge_3d; do
  python -m vtf.harness.evaluate --data "$OUT/$g/l2" --client openai --model "$M" --limit 300 \
    --blind --concurrency 32 > "$LOG/blind_$g.log" 2>&1
done
echo "blind done $(date -u)" >> "$LOG/progress"

for d in "$OUT"/*/l*; do
  python -m vtf.harness.report --data "$d" > /dev/null 2>&1
  python scripts/contact_sheet.py "$d/images" "$d/contact.png" 12 384 > /dev/null 2>&1
done
echo "DONE $(date -u)" >> "$LOG/progress"
