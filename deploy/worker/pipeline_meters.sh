#!/usr/bin/env bash
# Library generators on the server (meters by default; set GENS and TAG for others) (no Claude usage): build 200 scenes per level, calibrate
# against the vLLM model, add a blind baseline on level 2, then reports and contact sheets.
#   oc -n vtf-models exec <worker> -- bash /data/vtf/deploy/worker/pipeline_meters.sh
set -u
cd /data/vtf
M=${MODEL:-Qwen/Qwen3-VL-30B-A3B-Instruct-FP8}
OUT=${OUT:-/data/library}
LOG=/data/logs
GENS=${GENS:-"analog_clock dial_meter thermometer measuring_cylinder"}
TAG=${TAG:-meters}   # charts: TAG=charts GENS="chart_bar chart_line chart_scatter"
mkdir -p "$LOG"
echo "$TAG start $(date -u)" > "$LOG/progress_$TAG"

python -m vtf.generators.library build-all $GENS --n 200 --levels 0 1 2 --out "$OUT" \
  --workers 14 > "$LOG/build_$TAG.log" 2>&1
echo "built $(date -u)" >> "$LOG/progress_$TAG"

for g in $GENS; do
  python -m vtf.harness.calibrate --generator "$g" --client openai --model "$M" --out "$OUT" \
    --concurrency 32 > "$LOG/calib_$g.log" 2>&1
  echo "calibrated $g $(date -u)" >> "$LOG/progress_$TAG"
  python -m vtf.harness.evaluate --data "$OUT/$g/l2" --client openai --model "$M" --limit 300 \
    --blind --concurrency 32 > "$LOG/blind_$g.log" 2>&1
  for d in "$OUT/$g"/l*; do
    python -m vtf.harness.report --data "$d" > /dev/null 2>&1
    python scripts/contact_sheet.py "$d/images" "$d/contact.png" 12 384 > /dev/null 2>&1
  done
done
echo "DONE $(date -u)" >> "$LOG/progress_$TAG"
