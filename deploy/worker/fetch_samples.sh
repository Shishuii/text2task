#!/usr/bin/env bash
# Copy a browsable sample of the server datasets to data/server_samples/ (not the full sets):
# per generator and level: contact sheet, 12 images, the tasks for those images, report.md and
# build report; plus calibration reports, the library build report and pipeline logs.
# The archive is built on the pod first, then downloaded as one file and size-checked.
set -euo pipefail
cd "$(dirname "$0")/../.."
export KUBECONFIG=${KUBECONFIG:-$PWD/.kube/config}
W=$(oc -n vtf-models get pod -l app=vtf-worker -o name | head -1 | cut -d/ -f2)
DEST=data/server_samples
mkdir -p "$DEST"
oc -n vtf-models exec -i "$W" -- python3 - <<'EOF'
import json, os, shutil, tarfile
lib, logs, stage = "/data/library", "/data/logs", "/data/out/samples_stage"
shutil.rmtree(stage, ignore_errors=True)
os.makedirs(stage)
for f in os.listdir(lib):
    if f.endswith(("_calibration.md", "_calibration.json")) or f == "library_build_report.json":
        shutil.copy(os.path.join(lib, f), stage)
os.makedirs(f"{stage}/logs")
for f in os.listdir(logs):
    if f.endswith(".log") or f == "progress":
        shutil.copy(os.path.join(logs, f), f"{stage}/logs")
for gen in sorted(os.listdir(lib)):
    gdir = os.path.join(lib, gen)
    if not os.path.isdir(gdir):
        continue
    for lv in sorted(os.listdir(gdir)):
        d = os.path.join(gdir, lv)
        if not os.path.exists(os.path.join(d, "tasks.jsonl")):
            continue
        out = os.path.join(stage, gen, lv)
        os.makedirs(os.path.join(out, "images"))
        for f in ("contact.png", "report.md", "build_report.json"):
            if os.path.exists(os.path.join(d, f)):
                shutil.copy(os.path.join(d, f), out)
        imgs = sorted(os.listdir(os.path.join(d, "images")),
                      key=lambda s: int(s.rsplit("-", 1)[-1].split(".")[0]))[:12]
        for f in imgs:
            shutil.copy(os.path.join(d, "images", f), os.path.join(out, "images"))
        keep = set(imgs)
        with open(os.path.join(out, "tasks_sample.jsonl"), "w") as fo:
            for line in open(os.path.join(d, "tasks.jsonl")):
                if os.path.basename(json.loads(line)["image"]) in keep:
                    fo.write(line)
        for f in os.listdir(d):  # model answers for the sampled tasks, for browsing
            if f.startswith("results-") and f.endswith(".jsonl"):
                ids = {json.loads(l)["task_id"] for l in open(os.path.join(out, "tasks_sample.jsonl"))}
                with open(os.path.join(out, f), "w") as fo:
                    for line in open(os.path.join(d, f)):
                        if json.loads(line)["task_id"] in ids:
                            fo.write(line)
with tarfile.open("/data/out/samples.tar.gz", "w:gz") as t:
    t.add(stage, arcname=".")
print(os.path.getsize("/data/out/samples.tar.gz"))
EOF
SIZE=$(oc -n vtf-models exec "$W" -- stat -c %s /data/out/samples.tar.gz)
TMP=$(mktemp)
oc -n vtf-models exec "$W" -- cat /data/out/samples.tar.gz > "$TMP"
GOT=$(stat -c %s "$TMP")
[ "$SIZE" = "$GOT" ] || { echo "download incomplete: $GOT of $SIZE bytes" >&2; exit 1; }
tar xzf "$TMP" -C "$DEST"
rm -f "$TMP"
echo "samples in $DEST ($GOT bytes)"
