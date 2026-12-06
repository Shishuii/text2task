"""Difficulty calibrator: pilot-build every level, evaluate a reference model, check the ladder.

  python -m vtf.harness.calibrate --generator gauge_3d --n 30 --client openai \
      --model Qwen/Qwen3-VL-30B-A3B-Instruct-FP8 --out data/calib --workers 8 --concurrency 16

Target: accuracy falls level by level along TARGET (easy to very hard). The calibrator reports where
the ladder is too flat, inverted or out of range, per level and per question family, and names the
generator's knobs to move. It recommends; a person (or the build agent) edits the ranges, then
reruns this. No answers are ever produced by the model under test.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
from pathlib import Path

from vtf.generators.registry import get_generator
from vtf.harness.build import build
from vtf.harness.evaluate import run as evaluate

TARGET = {0: (0.75, 1.00), 1: (0.45, 0.80), 2: (0.20, 0.55)}  # accuracy band per level


def calibrate(name: str, n: int, levels: list[int], client: str, model: str, out: Path,
              workers: int, concurrency: int) -> dict:
    gen = get_generator(name)
    per_level, per_family = {}, collections.defaultdict(dict)
    for lv in levels:
        d = out / name / f"l{lv}"
        if not (d / "tasks.jsonl").exists():
            print(f"[build] {name} l{lv}:", build(gen, n, 50_000, lv, d, workers=workers))
        n_tasks = sum(1 for _ in open(d / "tasks.jsonl"))
        asyncio.run(evaluate(d, client, model, n_tasks, False, None, concurrency))
        tag = f"{client}-{model}-default".replace("/", "_")
        rows = [json.loads(x) for x in open(d / f"results-{tag}.jsonl")]
        per_level[lv] = sum(r["correct"] for r in rows) / max(1, len(rows))
        by = collections.defaultdict(list)
        for r in rows:
            by[r["family"]].append(r["correct"])
        for fam, xs in by.items():
            per_family[fam][lv] = sum(xs) / len(xs)

    advice = []
    for lv, acc in per_level.items():
        lo, hi = TARGET.get(lv, (0, 1))
        if acc > hi:
            advice.append(f"level {lv} too easy ({acc:.2f} > {hi}): push its semantic knobs harder")
        elif acc < lo:
            advice.append(f"level {lv} too hard ({acc:.2f} < {lo}): ease its knobs")
    accs = [per_level[lv] for lv in sorted(per_level)]
    if any(b > a + 0.05 for a, b in zip(accs, accs[1:])):
        advice.append("ladder is not monotonic: a higher level scores better than a lower one")
    for fam, by_lv in per_family.items():
        if len(by_lv) > 1 and max(by_lv.values()) - min(by_lv.values()) < 0.1:
            advice.append(f"family {fam} barely changes across levels "
                          f"({', '.join(f'{v:.2f}' for v in by_lv.values())}): its difficulty is "
                          "not driven by the level knobs")
    knobs = [f"{k.name} ({k.kind}): {k.levels}" for k in gen.knobs()]
    result = {"generator": name, "model": model, "client": client, "n_per_level": n,
              "target": TARGET, "accuracy_by_level": per_level,
              "accuracy_by_family": per_family, "advice": advice or ["ladder within target"],
              "knobs": knobs}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}_calibration.json").write_text(json.dumps(result, indent=2, default=str))
    md = [f"# Calibration: {name} with {model}", "",
          "| level | accuracy | target |", "|---|---|---|"]
    md += [f"| {lv} | {a:.2f} | {TARGET.get(lv)} |" for lv, a in per_level.items()]
    md += ["", "| family | " + " | ".join(f"l{lv}" for lv in levels) + " |",
           "|---" * (len(levels) + 1) + "|"]
    md += [f"| {f} | " + " | ".join(f"{v.get(lv, float('nan')):.2f}" for lv in levels) + " |"
           for f, v in per_family.items()]
    md += ["", "## Advice", ""] + [f"- {a}" for a in result["advice"]]
    md += ["", "## Knobs available", ""] + [f"- {k}" for k in knobs]
    (out / f"{name}_calibration.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--generator", required=True)
    p.add_argument("--n", type=int, default=30, help="Scenes per level.")
    p.add_argument("--levels", type=int, nargs="+", default=[0, 1, 2])
    p.add_argument("--client", default="openai")
    p.add_argument("--model", required=True)
    p.add_argument("--out", default="data/calib")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--concurrency", type=int, default=8)
    a = p.parse_args()
    calibrate(a.generator, a.n, a.levels, a.client, a.model, Path(a.out), a.workers, a.concurrency)
