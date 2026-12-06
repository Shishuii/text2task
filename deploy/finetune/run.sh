#!/usr/bin/env bash
# Runs inside the vtf-finetune Job (job.yaml): score the base small model, fine-tune it on the
# factory's training data (/data/ft_data, built by deploy/worker/build_train.sh), score it again.
# Test sets are fixed subsets of /data/library (seeds 0..199); training seeds start at 1,000,000.
set -uo pipefail
export HOME=/data/home HF_HUB_CACHE=/data/hf HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
export PYTHONPATH=/data/pylib-gpu:/data/vtf/src
BASE=$(ls -d /data/hf/models--Qwen--Qwen3-VL-2B-Instruct/snapshots/* | head -1)
FT=/data/ft/qwen3vl-2b-vtf
EV=/data/ft_eval
P=/data/logs/progress_finetune
LOG=/data/logs/finetune.log
mkdir -p "$HOME" /data/ft
echo "finetune job start $(date -u)" >> "$P"
python3 -c "import accelerate, dotenv" 2>/dev/null || \
  python3 -m pip install -q --no-deps --target /data/pylib-gpu accelerate python-dotenv >> "$LOG" 2>&1

[ -f "$EV/READY" ] || { python3 -m vtf.train.make_sft eval --lib /data/library --out "$EV" --images "${EVAL_IMAGES:-60}" >> "$LOG" 2>&1 && touch "$EV/READY"; }

serve_and_eval() {  # $1 model path, $2 served name
  vllm serve "$1" --served-model-name "$2" --port 8000 --max-model-len 16384 \
    --gpu-memory-utilization 0.85 --limit-mm-per-prompt '{"image":1}' > "/data/logs/vllm_$2.log" 2>&1 &
  local pid=$!
  until python3 -c "import urllib.request as u; u.urlopen('http://localhost:8000/health', timeout=3)" 2>/dev/null; do sleep 5; kill -0 $pid 2>/dev/null || { echo "vllm died" >> "$P"; return 1; }; done
  echo "serving $2 $(date -u)" >> "$P"
  for d in "$EV"/*/l*; do
    VLLM_BASE_URL=http://localhost:8000/v1 python3 -m vtf.harness.evaluate --data "$d" --client openai \
      --model "$2" --limit 100000 --concurrency 64 >> "/data/logs/eval_$2.log" 2>&1
  done
  echo "scored $2 $(date -u)" >> "$P"
  kill $pid; wait $pid 2>/dev/null; sleep 5
}

[ "${SKIP_BASE:-0}" = 1 ] || serve_and_eval "$BASE" qwen3vl-2b-base

until [ -f /data/ft_data/READY ]; do sleep 30; done
echo "train start $(date -u) $(wc -l < /data/ft_data/train.jsonl) conversations" >> "$P"
if [ ! -f "$FT/DONE" ]; then
  # logits are batch x tokens x 152k vocab in fp32: batch 4 fits, batch 2 is the fallback
  python3 -m vtf.train.sft --model "$BASE" --data /data/ft_data/train.jsonl --out "$FT" \
    --epochs "${EPOCHS:-1}" --lr "${LR:-1e-5}" --batch "${BATCH:-4}" --accum "${ACCUM:-4}" >> "$LOG" 2>&1 \
  || { echo "train retry with batch 2 $(date -u)" >> "$P"; rm -f "$FT/progress.jsonl"
       python3 -m vtf.train.sft --model "$BASE" --data /data/ft_data/train.jsonl --out "$FT" \
         --epochs "${EPOCHS:-1}" --lr "${LR:-1e-5}" --batch 2 --accum 8 >> "$LOG" 2>&1; } \
  || { echo "train FAILED $(date -u)" >> "$P"; exit 1; }
fi
echo "train done $(date -u)" >> "$P"
serve_and_eval "$FT" qwen3vl-2b-vtf
echo "DONE $(date -u)" >> "$P"
