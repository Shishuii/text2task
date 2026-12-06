"""CPU step: gate photoreal candidates against their scene specs and write a dataset.

Each candidate is checked with photo_checks(spec, clean render of the spec, photo). Survivors keep
every question and answer of their scene unchanged (answers still come from program(spec), copied
from the source rows); failures are dropped and counted by first failing check.

    python -m vtf.photoreal.assemble --cand /data/photoreal/chart_bar/l1 --out /data/library/chart_bar_photo/l1
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from vtf.generators.linchart import core as C
from vtf.photoreal.gate import photo_checks


def _check(job: tuple[dict, dict]) -> tuple[dict, list[dict]]:
    cand, spec = job
    s = C.ChartSpec(**spec)
    clean = C.render(s).image
    photo = Image.open(Path(cand["cand_dir"]) / cand["raw"]).convert("RGB")
    checks, _ = photo_checks(s, clean, photo)
    return cand, [{"name": c.name, "passed": bool(c.passed),
                   "detail": json.loads(json.dumps(c.detail, default=float))} for c in checks]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cand", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--keep-rejected", type=int, default=24)
    a = ap.parse_args()
    cand_dir, out = Path(a.cand), Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    cands = [dict(json.loads(l), cand_dir=str(cand_dir)) for l in open(cand_dir / "candidates.jsonl")]
    rows_by_img = collections.defaultdict(list)
    for src in {c["source"] for c in cands}:
        for line in open(Path(src) / "tasks.jsonl"):
            r = json.loads(line)
            rows_by_img[(src, r["image"])].append(r)
    jobs = [(c, rows_by_img[(c["source"], c["scene_image"])][0]["provenance"]["spec"]) for c in cands]
    stats = {"requested": len(jobs), "kept": 0, "rejected_by_gate": collections.Counter()}
    rej_dir = out / "rejected"
    n_rej = 0
    with open(out / "tasks.jsonl", "w") as f, ProcessPoolExecutor(a.workers) as ex:
        for cand, checks in ex.map(_check, jobs, chunksize=4):
            failed = [c["name"] for c in checks if not c["passed"]]
            if failed:
                stats["rejected_by_gate"][failed[0]] += 1
                if n_rej < a.keep_rejected:
                    rej_dir.mkdir(exist_ok=True)
                    shutil.copy(cand_dir / cand["raw"], rej_dir / f"{failed[0]}__{Path(cand['raw']).name}")
                    n_rej += 1
                continue
            name = Path(cand["raw"]).name
            shutil.copy(cand_dir / cand["raw"], out / "images" / name)
            photo = {k: cand[k] for k in ("variant", "medium", "light", "camera", "look", "extra",
                                          "prompt", "seed", "model", "mode", "steps")}
            photo["ref"] = Path(cand["ref"]).name if cand.get("ref") else None
            photo["scene_file"] = cand.get("scene_file")       # the blank-page photo it sits on
            photo["clean_image"] = cand["scene_image"]          # the exact render, in the clean set
            for r in rows_by_img[(cand["source"], cand["scene_image"])]:
                row = json.loads(json.dumps(r))
                row["task_id"] = f"{r['task_id']}-photo{cand['variant']}"
                row["image"] = f"images/{name}"
                row["provenance"]["generator"] = r["provenance"]["generator"] + "_photo"
                row["provenance"]["photo"] = photo
                row["checks"] = r.get("checks", []) + checks
                f.write(json.dumps(row) + "\n")
            stats["kept"] += 1
    stats["rejected_by_gate"] = dict(stats["rejected_by_gate"])
    (out / "build_report.json").write_text(json.dumps(stats, indent=2))
    print(out, stats)


if __name__ == "__main__":
    main()
