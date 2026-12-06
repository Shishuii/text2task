#!/usr/bin/env bash
# Copy the repo (code only: no data, secrets, kubeconfig or venv) into the worker pod's /data/vtf.
set -euo pipefail
cd "$(dirname "$0")/../.."
export KUBECONFIG=${KUBECONFIG:-$PWD/.kube/config}
W=$(oc -n vtf-models get pod -l app=vtf-worker -o name | head -1 | cut -d/ -f2)
tar c --exclude=.venv --exclude=./data --exclude=./runs --exclude=.kube --exclude=server_details.txt \
      --exclude=.env --exclude=.pytest_cache --exclude=__pycache__ --exclude=deploy/backup \
      --exclude=.git . \
  | oc -n vtf-models exec -i "$W" -- sh -c 'umask 002; mkdir -p /data/vtf && tar x -m --no-same-owner --no-same-permissions -C /data/vtf'
echo "synced to $W:/data/vtf"
