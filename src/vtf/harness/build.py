"""Shared harness: sample -> render -> gates -> questions -> answers -> JSONL. Domain-agnostic.

  python -m vtf.harness.build --generator gauge_3d --n 200 --level 1 --out data/g3d_l1 --workers 6
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
from pathlib import Path

from vtf.core.contract import TaskGenerator
from vtf.generators.registry import get_generator


def _make(gen: TaskGenerator, seed: int, level: int, out: Path, keep_rejected: bool) -> dict:
    """One scene: returns {"seed", "failed": [...], "rows": [...]}. Never raises."""
    try:
        spec = gen.sample_spec(seed, level)
        render = gen.render(spec)
        checks = gen.domain_checks(spec, render)
    except Exception as e:  # a renderer crash drops the task like a failed gate
        return {"seed": seed, "failed": ["render_error"], "rows": [], "error": str(e)[:500]}
    failed = [c.name for c in checks if not c.passed]
    if failed:  # never hand-fix: drop and count
        if keep_rejected:
            (out / "rejected").mkdir(exist_ok=True)
            render.image.save(out / "rejected" / f"{gen.name}-{seed}.png")
            (out / "rejected" / f"{gen.name}-{seed}.json").write_text(
                json.dumps([c.__dict__ for c in checks], default=float))
        return {"seed": seed, "failed": failed, "rows": []}
    img_path = out / "images" / f"{gen.name}-{spec.seed}.png"
    render.image.save(img_path)
    rows = [{
        "task_id": f"{gen.name}-{spec.seed}-{fam.name}",
        "image": str(img_path.relative_to(out)),
        "question": fam.template(spec),
        "family": fam.name, "skill": fam.skill, "answer_type": fam.answer_type,
        "answer": fam.program(spec), "tolerance": fam.tolerance(spec),
        "provenance": {"generator": gen.name, "version": gen.version,
                       "seed": spec.seed, "level": level, "spec": spec.model_dump()},
        "checks": [c.__dict__ for c in checks],
    } for fam in gen.families()]
    return {"seed": seed, "failed": [], "rows": rows}


def _worker(args: tuple) -> dict:
    name, seed, level, out, keep = args
    return _make(get_generator(name), seed, level, out, keep)


def build(gen: TaskGenerator, n: int, seed0: int, level: int, out: Path, workers: int = 1,
          keep_rejected: bool = False) -> dict:
    (out / "images").mkdir(parents=True, exist_ok=True)
    seeds = range(seed0, seed0 + n)
    if workers > 1:  # generators are rebuilt from the registry inside each process
        with mp.get_context("spawn").Pool(workers) as pool:
            results = pool.map(_worker, [(gen.name, s, level, out, keep_rejected) for s in seeds],
                               chunksize=1)
    else:
        results = [_make(gen, s, level, out, keep_rejected) for s in seeds]
    kept, rejected, errors = 0, {}, []
    with open(out / "tasks.jsonl", "w") as f:
        for r in results:  # seed order, whatever order the workers finished in
            for name in r["failed"]:
                rejected[name] = rejected.get(name, 0) + 1
            if "error" in r:
                errors.append({"seed": r["seed"], "error": r["error"]})
            for row in r["rows"]:
                f.write(json.dumps(row, default=float) + "\n")
            kept += bool(r["rows"])
    stats = {"requested": n, "kept": kept, "rejected_by_gate": rejected}
    if errors:
        stats["render_errors"] = errors[:10]
    (out / "build_report.json").write_text(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--generator", default="analog_gauge")
    p.add_argument("--n", type=int, default=50)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--level", type=int, default=1)
    p.add_argument("--out", default="data/pilot")
    p.add_argument("--workers", type=int, default=1, help="Parallel processes.")
    p.add_argument("--keep-rejected", action="store_true",
                   help="Save images that fail a gate to <out>/rejected for inspection.")
    a = p.parse_args()
    print(build(get_generator(a.generator), a.n, a.seed, a.level, Path(a.out), a.workers,
                a.keep_rejected))
