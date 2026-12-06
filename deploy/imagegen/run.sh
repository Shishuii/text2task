#!/usr/bin/env bash
# Runs inside the vtf-imagegen Job (see job.yaml). SRCS, SCENES, PER_SCENE come from the Job env.
set -euo pipefail
export HOME=/data/home HF_HUB_CACHE=/data/hf HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
export PYTHONPATH=/data/pylib-gpu:/data/vtf/src
mkdir -p "$HOME" /data/logs /data/photoreal
LOG=/data/logs/imagegen.log
echo "imagegen start $(date -u) SCENES=$SCENES" | tee -a "$LOG"
if ! python3 -c "import diffusers, peft" 2>/dev/null; then
  # --no-deps: keep the image's torch, numpy and transformers; their other deps are already present
  python3 -m pip install -q --no-deps --target /data/pylib-gpu diffusers peft 2>&1 | tail -2 | tee -a "$LOG"
fi
python3 -c "import torch, diffusers, peft, transformers; print('torch', torch.__version__, 'diffusers', diffusers.__version__, 'transformers', transformers.__version__, 'cuda', torch.cuda.is_available())" | tee -a "$LOG"
python3 -m vtf.photoreal.generate scenes --n "$SCENES" --out /data/photoreal/scenes --refs /data/photo_refs \
  2>&1 | tee -a "$LOG"
echo "imagegen DONE $(date -u)" | tee -a "$LOG"
