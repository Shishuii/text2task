#!/usr/bin/env bash
# Photoreal chart variants on the server, after deploy/imagegen has photographed the blank pages.
# No Claude usage. Steps: composite exact charts onto the pages, gate every photo against its spec,
# write /data/library/<gen>_photo/l*, contact sheets, then (vLLM must be back up) score the photo
# sets and their clean counterparts with the served model.
#   oc -n vtf-models exec <worker> -- bash /data/vtf/deploy/worker/pipeline_photoreal.sh
set -u
cd /data/vtf
export PYTHONPATH=/data/vtf/src:/data/pylib
M=${MODEL:-Qwen/Qwen3-VL-30B-A3B-Instruct-FP8}
GENS=${GENS:-"chart_bar chart_line chart_scatter"}
PER_CHART=${PER_CHART:-3}
LIMIT=${LIMIT:-600}
LOG=/data/logs
P=$LOG/progress_photoreal
echo "photoreal start $(date -u)" > "$P"

SRCS=""
for g in $GENS; do for l in l0 l1 l2; do SRCS="$SRCS /data/library/$g/$l"; done; done
python -m vtf.photoreal.composite --scenes /data/photoreal/scenes --src $SRCS \
  --out-root /data/photoreal --per-chart "$PER_CHART" --workers 14 > "$LOG/composite.log" 2>&1
echo "composited $(date -u) $(head -1 $LOG/composite.log)" >> "$P"

for g in $GENS; do for l in l0 l1 l2; do
  python -m vtf.photoreal.assemble --cand "/data/photoreal/${g}_composite/$l" \
    --out "/data/library/${g}_photo/$l" --workers 14 >> "$LOG/assemble.log" 2>&1
  python scripts/contact_sheet.py "/data/library/${g}_photo/$l/images" \
    "/data/library/${g}_photo/$l/contact.png" 12 384 > /dev/null 2>&1
done; done
echo "assembled $(date -u)" >> "$P"

if [ "${SCORE:-1}" = 1 ]; then
  for g in $GENS; do for l in l0 l1 l2; do
    for d in "/data/library/${g}_photo/$l" "/data/library/$g/$l"; do
      python -m vtf.harness.evaluate --data "$d" --client openai --model "$M" --limit "$LIMIT" \
        --concurrency 32 >> "$LOG/eval_photoreal.log" 2>&1
      python -m vtf.harness.report --data "$d" > /dev/null 2>&1
    done
    echo "scored $g $l $(date -u)" >> "$P"
  done; done
fi
echo "DONE $(date -u)" >> "$P"
