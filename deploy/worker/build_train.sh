#!/usr/bin/env bash
# Training data for the small-model fine-tune, built on the worker (CPU only, no Claude).
# Fresh seeds (>= 1,000,000) so no training scene is a test scene in /data/library (seeds 0..199).
# Held out entirely, to test transfer: gauge_3d and the new chart types (grouped, stacked, pie).
#   oc -n vtf-models exec <worker> -- bash /data/vtf/deploy/worker/build_train.sh
set -u
cd /data/vtf
export PYTHONPATH=/data/vtf/src:/data/pylib
OUT=/data/ft_data
LOG=/data/logs/build_train.log
P=/data/logs/progress_train
W=${WORKERS:-24}
mkdir -p "$OUT"
echo "build_train start $(date -u)" > "$P"
# meters are where models are weakest: more scenes; charts fewer; photo charts from their own sources
METERS="analog_clock dial_meter thermometer measuring_cylinder analog_gauge gauge_panel"
CHARTS="chart_bar chart_line chart_scatter log_bar_chart"
for g in $METERS $CHARTS; do
  n=${N_METER:-900}; case " $CHARTS " in *" $g "*) n=${N_CHART:-600};; esac
  for l in 0 1 2; do
    python -m vtf.harness.build --generator "$g" --n "$n" --seed $((1000000 + 100000 * l)) \
      --level "$l" --out "$OUT/$g/l$l" --workers "$W" >> "$LOG" 2>&1
    echo "built $g l$l $(date -u) $(tr -d '\n ' < $OUT/$g/l$l/build_report.json)" >> "$P"
  done
done
# photo versions of the training charts on the photographed blank pages (composite + photo gate)
SRCS=""
for g in chart_bar chart_line chart_scatter; do for l in l0 l1 l2; do SRCS="$SRCS $OUT/$g/$l"; done; done
python -m vtf.photoreal.composite --scenes /data/photoreal/scenes --src $SRCS \
  --out-root "$OUT/photoreal" --per-chart "${PER_CHART:-1}" --workers "$W" >> "$LOG" 2>&1
for g in chart_bar chart_line chart_scatter; do for l in l0 l1 l2; do
  python -m vtf.photoreal.assemble --cand "$OUT/photoreal/${g}_composite/$l" \
    --out "$OUT/${g}_photo/$l" --workers "$W" --keep-rejected 0 >> "$LOG" 2>&1
  echo "photo $g $l $(date -u) $(tr -d '\n ' < $OUT/${g}_photo/$l/build_report.json)" >> "$P"
done; done
python -m vtf.train.make_sft train --root "$OUT" --out "$OUT/train.jsonl" >> "$LOG" 2>&1
echo "sft $(date -u) $(tail -1 $LOG)" >> "$P"
echo "DONE $(date -u)" >> "$P"
touch "$OUT/READY"
